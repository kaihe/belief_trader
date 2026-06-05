from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from dashboard.server import serve

WATCHED_PATHS = [Path(__file__).parent]


def main() -> None:
    parser = argparse.ArgumentParser(prog="dashboard")
    parser.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--reload", action="store_true", help="restart the dashboard when dashboard source files change")
    args = parser.parse_args()
    if args.reload:
        run_with_reloader(args.database, args.host, args.port)
        return
    serve(args.database, args.host, args.port)


def run_with_reloader(database: Path, host: str, port: int) -> None:
    command = [
        sys.executable,
        "-m",
        "dashboard.cli",
        "--database",
        str(database),
        "--host",
        host,
        "--port",
        str(port),
    ]
    print("Dashboard reload mode is watching src/dashboard", flush=True)
    process = subprocess.Popen(command)
    fingerprint = _source_fingerprint()
    try:
        while True:
            time.sleep(0.5)
            latest = _source_fingerprint()
            if latest != fingerprint:
                fingerprint = latest
                print("Dashboard source changed; restarting...", flush=True)
                _stop_process(process)
                process = subprocess.Popen(command)
            elif process.poll() is not None:
                print("Dashboard exited; waiting for a source change before restarting.", flush=True)
                while process.poll() is not None:
                    time.sleep(0.5)
                    latest = _source_fingerprint()
                    if latest != fingerprint:
                        fingerprint = latest
                        print("Dashboard source changed; restarting...", flush=True)
                        process = subprocess.Popen(command)
                        break
    except KeyboardInterrupt:
        _stop_process(process)


def _source_fingerprint() -> tuple[tuple[str, int], ...]:
    files = []
    for path in WATCHED_PATHS:
        files.extend(candidate for candidate in path.rglob("*") if candidate.suffix in {".py", ".html", ".css", ".js"})
    return tuple(sorted((str(path), path.stat().st_mtime_ns) for path in files))


def _stop_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


if __name__ == "__main__":
    main()
