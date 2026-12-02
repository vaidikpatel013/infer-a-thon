"""Launch both FastAPI (http://localhost:8000) and Next.js (http://localhost:3000) on Windows."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    env = os.environ.copy()
    env.setdefault("MUNIM_MODE", "replay")
    env.setdefault("NEXT_PUBLIC_API_BASE", "http://localhost:8000")

    venv_py = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
    py_exe = str(venv_py) if venv_py.exists() else sys.executable

    print(f"Starting Munim FastAPI backend on http://localhost:8000 (MUNIM_MODE={env['MUNIM_MODE']})...")
    api_proc = subprocess.Popen(
        [py_exe, "-m", "uvicorn", "server.app:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(REPO_ROOT),
        env=env,
    )

    web_dir = REPO_ROOT / "web"
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    print("Starting Munim Next.js frontend on http://localhost:3000...")
    web_proc = subprocess.Popen(
        [npm_cmd, "run", "dev"],
        cwd=str(web_dir),
        env=env,
    )

    def _shutdown(*_args):
        print("\nShutting down Munim...")
        for p in (web_proc, api_proc):
            if p.poll() is None:
                p.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        while True:
            if api_proc.poll() is not None:
                print(f"Backend exited with code {api_proc.returncode}")
                break
            if web_proc.poll() is not None:
                print(f"Frontend exited with code {web_proc.returncode}")
                break
            time.sleep(1.0)
    finally:
        for p in (web_proc, api_proc):
            if p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    main()
