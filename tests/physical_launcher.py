"""Exercise the actual foreground launcher and rollback on a prepared Windows workstation.

Run after OPTIMIZE.ps1. Each owned launcher gets a fresh loopback port. The report
goes into the private .lab directory. This test requires a GPU and an actual GGUF.
"""

import argparse
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid

import psutil
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from protocol import DATA, save
from workload import checks, job_for, SESSION


def exercise(profile, config):
    out = DATA / "launcher-tests" / f"{profile}-{uuid.uuid4().hex[:8]}"
    out.mkdir(parents=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    script = (
        "START-OPTIMIZED-AI.ps1"
        if profile == "selected"
        else "scripts/Restore-Baseline.ps1"
    )
    command = ["pwsh", "-NoProfile", "-File", str(ROOT / script), "-Port", str(port)]
    if config:
        command.extend(["-Config", str(Path(config).resolve())])
    url = f"http://127.0.0.1:{port}"
    result = {"profile": profile, "passed": False}
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    with (out / "launcher.log").open("xb") as log:
        proc = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            startupinfo=info,
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )
        job = None
        try:
            job = job_for(proc)
            start = time.monotonic()
            while time.monotonic() - start < 360:
                if proc.poll() is not None:
                    raise RuntimeError(
                        f"Foreground launcher exited with {proc.returncode}"
                    )
                try:
                    if SESSION.get(url + "/health", timeout=1).status_code == 200:
                        break
                except requests.RequestException:
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError("Readiness deadline")
            result["ready_s"] = time.monotonic() - start
            children = psutil.Process(proc.pid).children(recursive=True)
            server = next(c for c in children if c.name().lower() == "llama-server.exe")
            if not any(
                c.status == psutil.CONN_LISTEN and c.laddr == ("127.0.0.1", port)
                for c in server.net_connections(kind="inet")
            ):
                raise RuntimeError("Unexpected listener owner")
            if not checks(url, out, 2):
                raise RuntimeError("Correctness or invalid-request recovery failed")
            result["checks"] = len(
                json.loads((out / "checks.json").read_text(encoding="utf8"))["rows"]
            )
            result["passed"] = True
        finally:
            if job:
                job.Close()
            elif proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=20)
            save(out / "result.json", result)
    print(profile, "passed", out, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config")
    args = parser.parse_args()
    for name in ("selected", "baseline"):
        exercise(name, args.config)
