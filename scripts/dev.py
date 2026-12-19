"""Cross-platform launcher for backend (:8000) and frontend (:3000) dev servers.

Usage:
    python -m scripts.dev
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"


def _resolve_npm() -> str:
    npm = shutil.which("npm")
    if npm:
        return npm
    if os.name == "nt":
        npm_cmd = shutil.which("npm.cmd")
        if npm_cmd:
            return npm_cmd
    raise RuntimeError("npm not found on PATH")


def main() -> int:
    env = os.environ.copy()
    env.setdefault("VITE_USE_MOCKS", "false")
    env.setdefault("VITE_API_URL", "http://localhost:8000/api/v1")

    npm_bin = _resolve_npm()

    backend_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--reload",
        "--host",
        "0.0.0.0",
        "--port",
        "8000",
    ]
    frontend_cmd = [npm_bin, "run", "dev"]

    procs: list[subprocess.Popen[bytes]] = []
    try:
        print("Starting backend on http://localhost:8000 ...")
        procs.append(subprocess.Popen(backend_cmd, cwd=str(ROOT), env=env))
        print("Starting frontend on http://localhost:3000 ...")
        procs.append(subprocess.Popen(frontend_cmd, cwd=str(FRONTEND), env=env))

        while True:
            for p in procs:
                rc = p.poll()
                if rc is not None:
                    print(f"Child process {p.pid} exited with code {rc}. Stopping remaining.")
                    return rc
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nShutting down dev servers...")
        return 0
    finally:
        for p in procs:
            if p.poll() is None:
                try:
                    if os.name == "nt":
                        p.terminate()
                    else:
                        p.send_signal(signal.SIGTERM)
                except OSError:
                    pass
        deadline = time.time() + 5
        for p in procs:
            remaining = max(0.1, deadline - time.time())
            try:
                p.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    raise SystemExit(main())
