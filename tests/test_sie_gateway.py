"""Tests for SIEGateway replay cache and mock mode."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from munim.sie import SIEGateway, _cache_key


def test_sie_mock_mode(tmp_path):
    gw = SIEGateway(mode="mock", api_key="", cache_dir=tmp_path)
    res = gw.encode("BAAI/bge-m3", [{"text": "Patil Engg"}])
    assert res["mode"] == "mock"
    assert res["result"]["mock"] is True
    assert gw.call_count == 1


def test_sie_replay_mode_reads_fixture(tmp_path):
    payload = {"model": "BAAI/bge-m3", "items": [{"text": "Patil Engg"}], "kwargs": {}}
    key = _cache_key("encode", payload)
    fixture = {
        "task": "encode",
        "model": "BAAI/bge-m3",
        "mode": "live",
        "latency_ms": 123.4,
        "cost_est_usd": 0.0001,
        "result": [{"dense": [0.1, 0.2], "sparse": {"1": 0.5}}],
    }
    (tmp_path / f"{key}.json").write_text(json.dumps(fixture), encoding="utf-8")

    gw = SIEGateway(mode="replay", api_key="", cache_dir=tmp_path)
    res = gw.encode("BAAI/bge-m3", [{"text": "Patil Engg"}])
    assert res["result"][0]["dense"] == [0.1, 0.2]
    assert gw.summary()["calls"] == 1
    assert gw.summary()["total_ms"] == 123.4


def test_sie_replay_missing_raises(tmp_path):
    gw = SIEGateway(mode="replay", api_key="", cache_dir=tmp_path)
    with pytest.raises(FileNotFoundError):
        gw.encode("BAAI/bge-m3", [{"text": "missing"}])
