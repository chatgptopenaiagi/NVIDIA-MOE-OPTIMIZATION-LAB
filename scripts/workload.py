"""One immutable server trial. All HTTP traffic is restricted to loopback."""

import argparse
import ctypes
import datetime
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import uuid

import requests
import psutil
import win32job
from telemetry import Monitor, now
from protocol import DATA

ROOT = Path(__file__).resolve().parents[1]
SESSION = requests.Session()
SESSION.trust_env = False


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf8")
    tmp.replace(path)


def job_for(proc):
    job = win32job.CreateJobObject(None, "")
    info = win32job.QueryInformationJobObject(
        job, win32job.JobObjectExtendedLimitInformation
    )
    info["BasicLimitInformation"]["LimitFlags"] |= (
        win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    )
    win32job.SetInformationJobObject(
        job, win32job.JobObjectExtendedLimitInformation, info
    )
    win32job.AssignProcessToJobObject(job, int(proc._handle))
    return job


def post(url, route, obj, stream=False):
    prompt = obj.get("prompt")
    read_timeout = max(360, 30 + len(prompt) // 80) if isinstance(prompt, list) else 360
    if route == "/v1/chat/completions":
        text_length = sum(
            len(m.get("content", ""))
            for m in obj.get("messages", [])
            if isinstance(m, dict)
        )
        read_timeout = max(read_timeout, min(1200, 30 + text_length // 160))
    r = SESSION.post(url + route, json=obj, stream=stream, timeout=(3, read_timeout))
    r.raise_for_status()
    return r if stream else r.json()


def corpus():
    return "".join(
        f"def add_{i}(values):\n    return sum(v + {i % 7} for v in values)\n\n"
        for i in range(1500)
    )


def measure(url, tokens, n, prompt_n, rep, mon, out):
    body = dict(
        prompt=tokens[:prompt_n],
        n_predict=n,
        seed=42,
        temperature=0,
        stream=True,
        cache_prompt=False,
        ignore_eos=True,
    )
    stamp = time.perf_counter()
    first = end = None
    chunks = []
    mon.phase = f"pp{prompt_n}-tg{n}-r{rep}"
    with post(url, "/completion", body, True) as resp:
        for line in resp.iter_lines(chunk_size=1):
            if not line.startswith(b"data:"):
                continue
            msg = json.loads(line[5:])
            if msg.get("content"):
                if first is None:
                    first = time.perf_counter()
                chunks.append(msg["content"])
            if msg.get("stop"):
                end = msg
    elapsed = time.perf_counter() - stamp
    if end is None or first is None:
        raise ValueError("Missing completion or first text")
    t = end["timings"]
    record = dict(
        phase=mon.phase,
        rep=rep,
        requested_prompt=prompt_n,
        requested_generation=n,
        pp=t["prompt_per_second"],
        tg=t["predicted_per_second"],
        prompt_n=t["prompt_n"],
        generated_n=t["predicted_n"],
        ttft_s=first - stamp,
        elapsed_s=elapsed,
        timings=t,
        output="".join(chunks),
        cached=end.get("tokens_cached"),
        truncated=end.get("truncated"),
    )
    save(out / (mon.phase + ".json"), record)
    if t["prompt_n"] != prompt_n or t["predicted_n"] != n or end.get("truncated"):
        raise ValueError(f"Request accounting mismatch {t}, requested {prompt_n}/{n}")
    return record


def checks(url, out, repeats):
    listing = SESSION.get(url + "/v1/models", timeout=5).json()
    model = listing["data"][0]["id"]
    tests = [
        ("math", "Return only the integer result of 17 multiplied by 19.", "323"),
        (
            "code",
            "What does Python print for print(sum(i*i for i in range(4)))? Respond only with the integer.",
            "14",
        ),
    ]
    rows = []
    for kind, question, expected in tests:
        for rep in range(repeats):
            r = post(
                url,
                "/v1/chat/completions",
                dict(
                    model=model,
                    messages=[dict(role="user", content=question)],
                    temperature=0,
                    seed=42,
                    max_tokens=48,
                ),
            )
            answer = r["choices"][0]["message"]["content"]
            rows.append(
                dict(
                    kind=kind,
                    rep=rep,
                    answer=answer,
                    expected=expected,
                    passed=answer.strip().strip("` .\n") == expected,
                )
            )
    bad = SESSION.post(
        url + "/v1/chat/completions", json={"messages": "invalid"}, timeout=15
    )
    health = SESSION.get(url + "/health", timeout=5).status_code
    result = dict(
        models=listing,
        rows=rows,
        invalid_request_status=bad.status_code,
        recovered=health == 200,
    )
    save(out / "checks.json", result)
    return (
        all(row["passed"] for row in rows)
        and 400 <= bad.status_code < 500
        and health == 200
    )


def run(config, stage, plan, checks_n):
    cfg = json.loads(Path(config).read_text(encoding="utf-8-sig"))
    identity = dict(
        config=cfg,
        plan=plan,
        checks=checks_n,
        protocol=cfg["identity"]["protocol"],
        model_stat=[os.stat(cfg["model"]).st_size, os.stat(cfg["model"]).st_mtime_ns],
        binary_sha256=hashlib.sha256(Path(cfg["executable"]).read_bytes()).hexdigest(),
        driver=subprocess.check_output(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
            text=True,
        ).strip(),
    )
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:18]
    base = DATA / "trials" / stage
    base.mkdir(parents=True, exist_ok=True)
    previous_pressure = None
    for path in base.glob(f"{cfg['name']}-{key}-*/result.json"):
        last = json.loads(path.read_text(encoding="utf8"))
        if last.get("status") == "passed":
            print(path, flush=True)
            return 0
        if (
            last.get("error") == "Desktop resource reserve reached"
            and os.getenv("MOE_LAB_RETRY_PRESSURE") != "1"
        ):
            previous_pressure = path
    if previous_pressure:
        print(previous_pressure, "previously reached the desktop reserve", flush=True)
        return 1
    out = base / (cfg["name"] + "-" + key + "-" + uuid.uuid4().hex[:8])
    out.mkdir(parents=True)
    port = cfg["test_port"]
    url = f"http://127.0.0.1:{port}"
    argv = [
        cfg["executable"],
        "-m",
        cfg["model"],
        *cfg["arguments"],
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    res = dict(
        **identity, stage=stage, started=now(), argv=argv, records=[], status="running"
    )
    save(out / "manifest.json", res)
    proc = mon = job = timer = None
    stale = threading.Event()

    def timeout():
        stale.set()
        if proc and proc.poll() is None:
            proc.kill()

    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
        if psutil.virtual_memory().available < cfg["host_reserve"] * 2**20:
            raise RuntimeError("Host RAM reserve insufficient")
        with open(out / "server.log", "xb") as log:
            start = time.perf_counter()
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = 0
            proc = subprocess.Popen(
                argv,
                stdout=log,
                stderr=log,
                stdin=subprocess.DEVNULL,
                cwd=Path(argv[0]).parent,
                env={**os.environ, **cfg.get("environment", {})},
                creationflags=subprocess.CREATE_NEW_CONSOLE,
                startupinfo=startup,
            )
            job = job_for(proc)
            timer = threading.Timer(cfg["deadline"], timeout)
            timer.daemon = True
            timer.start()
            mon = Monitor(out / "resources.jsonl", proc.pid)
            mon.gpu_reserve = cfg["gpu_reserve"]
            mon.host_reserve = cfg["host_reserve"]
            mon.on_pressure = lambda: proc.kill() if proc.poll() is None else None
            mon.thread.start()
            while True:
                if proc.poll() is not None:
                    raise RuntimeError(
                        f"Server exited {proc.returncode} during loading"
                    )
                if time.perf_counter() - start > 300 or mon.pressure:
                    raise RuntimeError(mon.pressure or "Readiness timeout")
                try:
                    if SESSION.get(url + "/health", timeout=1).status_code == 200:
                        break
                except requests.RequestException:
                    pass
                time.sleep(0.25)
            if not any(
                c.status == psutil.CONN_LISTEN
                and c.laddr.ip == "127.0.0.1"
                and c.laddr.port == port
                for c in psutil.Process(proc.pid).net_connections(kind="inet")
            ):
                raise RuntimeError(
                    "The responding listener is outside the owned server process"
                )
            res["load_s"] = time.perf_counter() - start
            res["props"] = SESSION.get(url + "/props", timeout=10).json()
            tokens = post(url, "/tokenize", dict(content=corpus(), add_special=False))[
                "tokens"
            ]
            required = max(p for p, n, r in plan)
            tokens = (tokens * ((required + len(tokens) - 1) // len(tokens)))[:required]
            save(out / "prompt-tokens.json", tokens[: max(p for p, n, r in plan)])
            mon.phase = "warmup"
            post(
                url,
                "/completion",
                dict(
                    prompt="Write a function",
                    n_predict=8,
                    temperature=0,
                    cache_prompt=False,
                ),
            )
            for p, n, count in plan:
                for rep in range(1, count + 1):
                    if mon.pressure or mon.error:
                        raise RuntimeError(mon.pressure or mon.error)
                    res["records"].append(measure(url, tokens, n, p, rep, mon, out))
                    save(
                        out / "progress.json",
                        dict(completed=len(res["records"]), last=mon.phase),
                    )
            mon.phase = "checks"
            if checks_n and not checks(url, out, checks_n):
                raise RuntimeError("Correctness or API recovery check failed")
            if mon.pressure or mon.error:
                raise RuntimeError(mon.pressure or mon.error)
            if "--moe-cache-mib" in argv:
                import re

                log.flush()
                txt = (out / "server.log").read_text(errors="replace")
                if (
                    not re.search(r"MoE cache size\s*=\s*[1-9]", txt)
                    or "MoE cache is disabled" in txt
                ):
                    raise RuntimeError("Requested MoE cache lacks allocation evidence")
            res["status"] = "passed"
    except (Exception, KeyboardInterrupt) as ex:
        res["status"] = "failed"
        res["error"] = repr(ex)
        if stale.is_set():
            res["error"] = "Trial deadline exceeded"
    finally:
        if timer:
            timer.cancel()
        if mon:
            mon.stop.set()
            mon.thread.join(4)
        if proc and proc.poll() is None:
            try:
                ctrl = subprocess.run(
                    [sys.executable, "-B", __file__, "--stop-owned", str(proc.pid)],
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    timeout=5,
                )
                res["console_signal_exit_code"] = ctrl.returncode
                if ctrl.returncode:
                    raise OSError("Private console unavailable")
                res["shutdown_exit_code"] = proc.wait(timeout=15)
            except (OSError, subprocess.TimeoutExpired) as ex:
                res["shutdown_detail"] = str(ex)
                proc.terminate()
                res["shutdown_fallback_exit_code"] = proc.wait(timeout=20)
        if mon and mon.pressure:
            res.update(status="failed", error=mon.pressure)
        if job:
            job.Close()
        if "--moe-cache-mib" in argv:
            import re

            log_text = (
                (out / "server.log").read_text(errors="replace")
                if (out / "server.log").exists()
                else ""
            )
            events = re.findall(
                r"hits = (\d+), misses = (\d+) \((\d+) on the CPU\), hit rate = ([\d.]+)%, uploaded = ([\d.]+) MiB",
                log_text,
            )
            res["cache"] = dict(
                accepted=res.get("load_s") is not None,
                allocated_mib=[
                    float(v)
                    for v in re.findall(
                        r"CUDA\d+ MoE cache size =\s*([\d.]+) MiB", log_text
                    )
                ],
                hits=sum(int(v[0]) for v in events),
                misses=sum(int(v[1]) for v in events),
                cpu_misses=sum(int(v[2]) for v in events),
                uploaded_mib=sum(float(v[4]) for v in events),
            )
            if res["status"] == "passed" and not res["cache"]["hits"]:
                res.update(
                    status="failed", error="Cache requested but no measured cache hits"
                )
        res["ended"] = now()
        save(out / "result.json", res)
    print(out, res["status"], res.get("error", ""), flush=True)
    return int(res["status"] != "passed")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--stop-owned":
        kernel = ctypes.windll.kernel32
        pid = int(sys.argv[2])
        kernel.FreeConsole()
        if not kernel.AttachConsole(pid):
            sys.exit(2)
        members = (ctypes.c_uint32 * 8)()
        count = kernel.GetConsoleProcessList(members, 8)
        if count != 2 or set(members[:count]) != {os.getpid(), pid}:
            sys.exit(3)
        handler_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
        handle_break = handler_type(lambda event: 1)
        kernel.SetConsoleCtrlHandler(handle_break, True)
        sent = kernel.GenerateConsoleCtrlEvent(1, 0)
        time.sleep(0.2)
        sys.exit(0 if sent else 4)
    parser = argparse.ArgumentParser()
    parser.add_argument("config")
    parser.add_argument("stage", choices=["baseline", "intermediate", "optimized"])
    parser.add_argument("plan", help="prompt/generated/repeats separated by commas")
    parser.add_argument("checks", type=int)
    args = parser.parse_args()
    plan = [tuple(map(int, item.split("/"))) for item in args.plan.split(",")]
    sys.exit(run(args.config, args.stage, plan, args.checks))
