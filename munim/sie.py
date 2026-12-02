"""Thin SIE wrapper with exponential-backoff retry, cost metering, latency tracking, and replay cache."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import random
import time
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from sie_sdk import (
    ModelLoadingError,
    RateLimitError,
    ServerError,
    SIEClient,
    SIEConnectionError,
)

load_dotenv()

_RETRYABLE_EXC = (RateLimitError, ModelLoadingError, ServerError, SIEConnectionError)


def _to_jsonable(obj: Any) -> Any:
    """Convert SDK response objects (Pydantic, dataclasses, etc.) into JSON-serializable structures."""
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if hasattr(obj, "tolist") and callable(obj.tolist):
        return obj.tolist()
    if isinstance(obj, bytes):
        return {"__bytes_len__": len(obj), "sha256": hashlib.sha256(obj).hexdigest()}
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, dict):
        return {str(k): _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(v) for v in obj]
    if hasattr(obj, "model_dump"):
        return _to_jsonable(obj.model_dump())
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return _to_jsonable(dataclasses.asdict(obj))
    if hasattr(obj, "__dict__"):
        return _to_jsonable({k: v for k, v in vars(obj).items() if not k.startswith("_")})
    return str(obj)


def _cache_key(task: str, payload: dict[str, Any]) -> str:
    raw = json.dumps({"task": task, "payload": _to_jsonable(payload)}, sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"{task}_{digest}"


def _extract_cost_usd(resp: Any) -> float:
    """Best-effort extraction of USD cost from an SIE response or usage object."""
    if isinstance(resp, dict):
        for key in ("cost_usd", "usd", "cost"):
            val = resp.get(key)
            if isinstance(val, (int, float)):
                return float(val)
        usage = resp.get("usage")
        if isinstance(usage, dict):
            tokens = usage.get("total_tokens") or (
                (usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0)
            )
            if isinstance(tokens, (int, float)) and tokens > 0:
                return round(float(tokens) * 0.0000005, 8)
    for attr in ("cost_usd", "usd", "cost"):
        val = getattr(resp, attr, None)
        if isinstance(val, (int, float)):
            return float(val)
    usage = getattr(resp, "usage", None)
    if usage is not None:
        tokens = getattr(usage, "total_tokens", None)
        if isinstance(tokens, (int, float)) and tokens > 0:
            return round(float(tokens) * 0.0000005, 8)
    return 0.0001  # nominal floor per serverless call when usage is omitted


class SIEGateway:
    """Managed wrapper around sie_sdk.SIEClient with retry, metering, and live/replay/mock mode."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        mode: str | None = None,
        cache_dir: Path | None = None,
        max_retries: int = 4,
        base_backoff_s: float = 1.5,
    ) -> None:
        self.base_url = base_url or os.environ.get("SIE_BASE_URL", "https://api.superlinked.com")
        self.api_key = api_key if api_key is not None else os.environ.get("SIE_API_KEY", "")
        self.mode = (mode or os.environ.get("MUNIM_MODE", "live")).strip().lower()
        var_dir = Path(os.environ.get("MUNIM_VAR", "var"))
        self.cache_dir = cache_dir or (var_dir / "replay_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_retries = max_retries
        self.base_backoff_s = base_backoff_s

        self._client: SIEClient | None = None
        self.call_count: int = 0
        self.total_ms: float = 0.0
        self.total_cost_usd: float = 0.0
        self.timings_ms: dict[str, float] = {}
        self.model_versions: dict[str, str] = {}

    @property
    def client(self) -> SIEClient:
        if self._client is None:
            if not self.api_key:
                raise RuntimeError("SIE_API_KEY is not set in environment.")
            self._client = SIEClient(base_url=self.base_url, api_key=self.api_key)
        return self._client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _run_with_retry(self, fn: Callable[[], Any]) -> Any:
        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return fn()
            except _RETRYABLE_EXC as exc:
                last_err = exc
                if attempt >= self.max_retries:
                    break
                delay = self.base_backoff_s * (2**attempt) + random.uniform(0.05, 0.35)
                time.sleep(delay)
        assert last_err is not None
        raise last_err

    def _execute(
        self,
        task: str,
        model: str,
        payload: dict[str, Any],
        fn: Callable[[], Any],
    ) -> dict[str, Any]:
        key = _cache_key(task, {"model": model, **payload})
        cache_file = self.cache_dir / f"{key}.json"

        if self.mode == "replay":
            if not cache_file.exists():
                raise FileNotFoundError(
                    f"Replay fixture missing for {task} ({model}): {cache_file}. "
                    "Run once in MUNIM_MODE=live to record it."
                )
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            self.call_count += 1
            self.timings_ms[task] = self.timings_ms.get(task, 0.0) + cached.get("latency_ms", 0.0)
            self.total_ms += cached.get("latency_ms", 0.0)
            self.total_cost_usd += cached.get("cost_est_usd", 0.0)
            self.model_versions[task] = model
            return cached

        if self.mode == "mock" and cache_file.exists():
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            self.call_count += 1
            return cached

        if self.mode == "mock":
            record = {
                "task": task,
                "model": model,
                "mode": "mock",
                "latency_ms": 1.0,
                "cost_est_usd": 0.0,
                "result": {"mock": True, "task": task, "model": model},
            }
            self.call_count += 1
            return record

        t0 = time.perf_counter()
        raw_resp = self._run_with_retry(fn)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        cost_usd = _extract_cost_usd(raw_resp)

        record = {
            "task": task,
            "model": model,
            "mode": "live",
            "latency_ms": elapsed_ms,
            "cost_est_usd": cost_usd,
            "result": _to_jsonable(raw_resp),
        }
        cache_file.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")

        self.call_count += 1
        self.total_ms = round(self.total_ms + elapsed_ms, 2)
        self.total_cost_usd = round(self.total_cost_usd + cost_usd, 8)
        self.timings_ms[task] = round(self.timings_ms.get(task, 0.0) + elapsed_ms, 2)
        self.model_versions[task] = model
        return record

    def list_models(self) -> list[dict[str, Any]]:
        res = self._execute(
            "list_models",
            "catalogue",
            {},
            lambda: self.client.list_models(),
        )
        return res["result"]

    def encode(self, model: str, items: Any, **kwargs: Any) -> dict[str, Any]:
        return self._execute(
            "encode",
            model,
            {"items": items, "kwargs": kwargs},
            lambda: self.client.encode(model, items, **kwargs),
        )

    def score(self, model: str, query: Any, items: list[Any], **kwargs: Any) -> dict[str, Any]:
        return self._execute(
            "score",
            model,
            {"query": query, "items": items, "kwargs": kwargs},
            lambda: self.client.score(model, query, items, **kwargs),
        )

    def extract(self, model: str, items: Any, **kwargs: Any) -> dict[str, Any]:
        return self._execute(
            "extract",
            model,
            {"items": items, "kwargs": kwargs},
            lambda: self.client.extract(model, items, **kwargs),
        )

    def generate(self, model: str, prompt: str, *, max_new_tokens: int = 256, **kwargs: Any) -> dict[str, Any]:
        return self._execute(
            "generate",
            model,
            {"prompt": prompt, "max_new_tokens": max_new_tokens, "kwargs": kwargs},
            lambda: self.client.generate(model, prompt, max_new_tokens=max_new_tokens, **kwargs),
        )

    def chat_completions(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        return self._execute(
            "chat_completions",
            model,
            {"messages": messages, "kwargs": kwargs},
            lambda: self.client.chat_completions(model, messages, **kwargs),
        )

    def system_one(self, model: str, state: Any, questions: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        return self._execute(
            "system_one",
            model,
            {"state": state, "questions": questions, "kwargs": kwargs},
            lambda: self.client.system_one(model, state, questions, **kwargs),
        )

    def summary(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "calls": self.call_count,
            "total_ms": self.total_ms,
            "total_cost_usd": self.total_cost_usd,
            "timings_ms": self.timings_ms,
            "model_versions": self.model_versions,
        }


def get_sie() -> SIEGateway:
    return SIEGateway()
