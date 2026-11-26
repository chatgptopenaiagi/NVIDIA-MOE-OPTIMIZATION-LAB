"""Discovery, staged search and foreground deployment for the Windows CUDA adapter."""

import argparse
import collections
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
from statistics import mean, median
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

from model_info import inspect
from protocol import (
    DATA,
    ROOT,
    compare,
    config,
    digest,
    flags,
    key,
    make_identity,
    read,
    save,
    stats,
    supported,
)


def paths(cfg, hw):
    roots = [Path(p) for p in cfg["searchRoots"]]
    local = Path.home()
    roots += [
        local / ".lmstudio/models",
        local / ".cache/huggingface/hub",
        local / ".ollama/models/blobs",
        DATA / "runtime",
    ]
    for disk in hw["storage"]:
        base = Path(disk["DeviceID"] + os.sep) / "LocalAI"
        roots.extend([base / "models", base / "runtime"])
    for parent in ("LOCALAPPDATA", "ProgramFiles"):
        if os.getenv(parent):
            roots.append(Path(os.environ[parent]) / "Programs/Ollama/lib/ollama")
    servers = {
        Path(p).resolve()
        for p in (cfg["server"], cfg["candidateServer"], shutil.which("llama-server"))
        if p
    }
    models = {Path(cfg["model"]).resolve()} if cfg["model"] else set()
    for root in dict.fromkeys(roots):
        if not root.is_dir():
            continue
        for directory, children, files in os.walk(root, followlinks=False):
            d = Path(directory)
            children[:] = [
                x
                for x in children
                if x not in (".git", "node_modules", ".venv", "build")
                and not (d / x).is_symlink()
            ]
            if len(d.relative_to(root).parts) >= 6:
                children[:] = []
            for name in files:
                path = d / name
                if name.lower() == "llama-server.exe":
                    servers.add(path.resolve())
                elif name.lower().endswith(".gguf") or (
                    d.name == "blobs" and path.stat().st_size > 1024**2
                ):
                    models.add(path.resolve())
    return sorted(models), sorted(servers)


def discover(cfg, hw):
    models, servers = paths(cfg, hw)
    good = []
    issues = []
    for p in models:
        try:
            good.append(inspect(p))
        except (ValueError, OSError, UnicodeError) as e:
            issues.append(dict(file=str(p), reason=str(e)))
    inv = dict(
        models=good,
        engines=[str(p) for p in servers if p.is_file()],
        invalid=issues,
        backend=hw["backend"],
    )
    save(DATA / "inventory.json", inv)
    print(
        f"Found {len(good)} GGUF models, {len(inv['engines'])} server executables and {len(hw['gpu'])} NVIDIA GPUs."
    )
    return inv


def run_text(argv):
    r = subprocess.run(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        timeout=50,
        env=child_env(),
    )
    if r.returncode:
        raise ValueError(f"{Path(argv[0]).name} {argv[1]} failed: {r.stdout[-400:]}")
    return r.stdout


def child_env():
    return {k: v for k, v in os.environ.items() if not k.startswith("LLAMA_ARG_")}


def environment_identity(env):
    return {
        k: key(v)
        for k, v in env.items()
        if k.upper().startswith(("GGML_", "CUDA_", "OMP_", "KMP_", "NVIDIA_"))
        or k.upper() == "PATH"
    }


def runtime(path):
    exe = Path(path).resolve()
    version = run_text([exe, "--version"])
    help_text = run_text([exe, "--help"])
    available = flags(help_text)
    if "--list-devices" not in available or "CUDA0" not in run_text(
        [exe, "--list-devices"]
    ):
        raise ValueError("CUDA0 was unavailable through this llama-server executable.")
    commit = re.search(r"commit\s+([a-f0-9]{7,40})", version, re.I)
    dlls = {f.name.lower(): digest(f) for f in sorted(exe.parent.glob("*.dll"))}
    # Resolve common CUDA sidecars from the effective loader search locations as well.
    search = [Path(os.environ.get("SYSTEMROOT", ".")) / "System32"] + [
        Path(s) for s in os.environ.get("PATH", "").split(os.pathsep) if s
    ]
    for directory in search:
        if not directory.is_dir():
            continue
        for pattern in (
            "cudart64*.dll",
            "cublas*64*.dll",
            "ggml*.dll",
            "nvcuda.dll",
            "nvml.dll",
        ):
            for dll in directory.glob(pattern):
                if dll.name.lower() not in dlls:
                    dlls[dll.name.lower()] = digest(dll)
    info = dict(
        exe_sha256=digest(exe),
        version=version.strip(),
        source_commit=commit.group(1) if commit else "unknown",
        dll_sha256=dlls,
    )
    return dict(path=str(exe), available=available, info=info)


def choose(cfg, hw):
    if len(hw["gpu"]) != 1:
        raise ValueError(
            "This adapter requires exactly one NVIDIA GPU visible to nvidia-smi. Other backends are unverified."
        )
    inv = discover(cfg, hw)
    eligible = [
        m
        for m in inv["models"]
        if m["kind"] != "unknown" and m["metadata"].get("split.count", 1) == 1
    ]
    if cfg["model"]:
        eligible = [m for m in eligible if m["path"] == cfg["model"]]
    if not eligible:
        raise ValueError(
            "No usable single-file GGUF. Set model or searchRoots in configs/local.json."
        )
    available = int(hw["availableKiB"]) * 1024
    if not cfg["model"]:
        eligible = [
            m
            for m in eligible
            if m["bytes"] < available - cfg["minimumHostFreeMiB"] * 2**20
        ]
    if not eligible:
        raise ValueError("Discovered weights exceed the available host memory budget")
    model = max(eligible, key=lambda m: (m["kind"] == "moe", m["bytes"]))
    if not inv["engines"]:
        raise ValueError(
            "No llama-server.exe found. Run INSTALL.ps1 -InstallRuntime or supply server."
        )
    # Prefer the PATH installation as baseline. A supplied candidate remains independent.
    if cfg["server"]:
        first = runtime(cfg["server"])
    else:
        first = None
        errors = []
        for found in dict.fromkeys([shutil.which("llama-server"), *inv["engines"]]):
            if not found:
                continue
            try:
                first = runtime(found)
                break
            except (OSError, ValueError, subprocess.SubprocessError) as ex:
                errors.append(str(ex))
        if not first:
            raise ValueError("No compatible CUDA runtime: " + " | ".join(errors))
    orig = first["path"]
    installed = DATA / "installed-runtime.json"
    selected = cfg["candidateServer"] or (
        read(installed)["path"] if installed.exists() else orig
    )
    newer = (
        first if Path(selected).resolve() == Path(orig).resolve() else runtime(selected)
    )
    return model, first, newer


def hardware_identity(hw):
    g = hw["gpu"][0]
    return dict(
        os=hw["os"],
        build=hw["build"],
        cpu=hw["cpu"],
        isa=hw["isa"],
        memory=hw["memory"],
        gpu={
            k: g[k]
            for k in (
                "name",
                "compute_cap",
                "memory.total",
                "driver_version",
                "pcie.link.gen.max",
                "pcie.link.width.max",
            )
        },
    )


def base_args(cfg, model, rt):
    args = ["-c", str(cfg["context"]), "-np", "1"]
    if cfg["baselineArgs"] is not None:
        args += cfg["baselineArgs"]
    else:
        args += ["-ngl", "auto"]
        if model["kind"] == "moe" and "-cmoe" in rt["available"]:
            args += ["-cmoe"]
        if "--flash-attn" in rt["available"]:
            args += ["--flash-attn", "on"]
    mandatory = ["-m", "--host", "--port"]
    if not supported(args + mandatory, rt["available"]):
        raise ValueError(
            "Baseline flags incompatible with executable help. Configure baselineArgs or another release."
        )
    return args


def candidates(cfg, model, hw, rt, original):
    common = ["-c", str(cfg["context"]), "-np", "1"]
    free = int(hw["gpu"][0]["memory.free"])
    cores = sum(c["NumberOfCores"] for c in hw["cpu"])
    total = int(hw["gpu"][0]["memory.total"])
    budget = min(int(total * 0.34), free - cfg["desktopReserveMiB"] - int(total * 0.28))
    if cfg["cacheLimitMiB"] is not None:
        budget = min(budget, cfg["cacheLimitMiB"])
    budget = max(0, (budget // 128) * 128)
    offload = ["-ngl", "auto"]
    flash = ["--flash-attn", "on"] if "--flash-attn" in rt["available"] else []
    host = offload + (["-cmoe"] if model["kind"] == "moe" else []) + flash
    cases = [
        ("updated-original", original),
        (
            "fit-layers",
            common + offload + ["--fit-target", str(cfg["desktopReserveMiB"])] + flash,
        ),
    ]
    if model["kind"] == "moe" and model["blocks"]:
        count = max(
            1,
            model["blocks"]
            - max(1, int(model["blocks"] * budget * 2**20 / model["bytes"])),
        )
        cases.append(
            (
                "mixed-experts",
                common
                + ["-ngl", "all", "-ncmoe", str(count), "-t", str(cores)]
                + flash,
            )
        )
    cases.extend(
        [
            ("host-pinned", common + host + ["-lm", "none", "-t", str(cores)]),
            (
                "compact",
                common
                + host
                + ["-t", str(max(1, cores - 2)), "-b", "256", "-ub", "128"],
            ),
        ]
    )
    if model["kind"] == "moe" and budget >= 128:
        for name, size, share, extra in [
            ("cache-small", max(128, budget // 4), 0, []),
            ("cache-hybrid", budget, 0.9, []),
            ("cache-pinned", budget, 0, ["-lm", "none"]),
        ]:
            cases.append(
                (
                    name,
                    common
                    + host
                    + [
                        "--moe-cache-mib",
                        str(size),
                        "--moe-cache-cpu-share",
                        str(share),
                        "-t",
                        str(cores),
                        "-lv",
                        "4",
                    ]
                    + extra,
                )
            )
    return [(name, args) for name, args in cases if supported(args, rt["available"])][
        : cfg["maxCandidates"]
    ]


def trial_result_path(line):
    # A fresh run prints its directory and status. A reused run prints the file.
    location = Path(line.strip().removesuffix(" passed"))
    return location / "result.json" if location.is_dir() else location


def measure(cfg, name, args, rt, model, sha, hw, stage, plan):
    env = child_env()
    affect = environment_identity(env)
    identity = make_identity(
        sha,
        rt["info"],
        hardware_identity(hw),
        [
            "-m",
            model["path"],
            *args,
            "--host",
            "127.0.0.1",
            "--port",
            str(cfg["testPort"]),
        ],
        affect,
        plan,
    )
    profile = dict(
        name=name,
        model=model["path"],
        executable=rt["path"],
        arguments=args,
        context=cfg["context"],
        environment={},
        test_port=cfg["testPort"],
        gpu_reserve=cfg["desktopReserveMiB"],
        host_reserve=cfg["minimumHostFreeMiB"],
        deadline=cfg["maxTrialSeconds"],
        identity=identity,
    )
    file = DATA / "configs" / (key(profile) + ".json")
    save(file, profile)
    save(
        DATA / "session.json",
        dict(
            status="running",
            stage=stage,
            configuration=name,
            identity=key(identity),
            plan=plan,
        ),
    )
    p = subprocess.run(
        [
            sys.executable,
            "-B",
            str(ROOT / "scripts/workload.py"),
            str(file),
            stage,
            plan,
            "2",
        ],
        env=env,
        capture_output=True,
        text=True,
        errors="replace",
    )
    if p.stdout:
        print(p.stdout.strip(), flush=True)
    if p.stderr:
        print(p.stderr[-1300:], file=sys.stderr)
    if p.returncode:
        save(
            DATA / "session.json",
            dict(
                status="failed", stage=stage, configuration=name, identity=key(identity)
            ),
        )
        return None
    # Use the exact result returned by the runner; a name is insufficient identity.
    line = p.stdout.strip().splitlines()[-1]
    path = trial_result_path(line)
    r = read(path)
    if r["status"] != "passed" or r["config"]["identity"] != identity:
        raise ValueError("Returned trial identity mismatch")
    save(
        DATA / "session.json",
        dict(
            status="passed",
            stage=stage,
            configuration=name,
            result=str(path.relative_to(DATA)),
        ),
    )
    return path, r


def score(bundle, cfg):
    path, r = bundle
    rows = [
        v
        for v in r["records"]
        if v["requested_prompt"] == cfg["promptTokens"]
        and v["requested_generation"] == cfg["generatedTokens"]
    ]
    tg = stats([v["tg"] for v in rows])
    pp = stats([v["pp"] for v in rows])
    samples = [
        json.loads(line)
        for line in path.with_name("resources.jsonl").read_text().splitlines()
    ]
    request_energies = []
    for row in rows:
        watts = [
            s["gpu_w"]
            for s in samples
            if s["phase"] == row["phase"] and s["gpu_w"] is not None
        ]
        if watts:
            request_energies.append(mean(watts) * row["elapsed_s"] / row["generated_n"])
    active = [s for s in samples if s["phase"] in {row["phase"] for row in rows}]
    if not active:
        raise ValueError("No telemetry samples for the selection workload")
    return dict(
        name=r["config"]["name"],
        generation=tg,
        prompt=pp,
        ttft=stats([v["ttft_s"] for v in rows]),
        board_j_per_output=median(request_energies) if request_energies else None,
        gpu_mib=median(s["gpu_mib"] for s in active),
        process_cpu_pct=median(s["process_cpu_pct"] for s in active),
        ram_mib=median(s["ram_mib"] for s in active),
        source=str(path.relative_to(DATA)),
        cache=r.get("cache"),
    )


def utility(s, base, objective):
    if objective == "decode":
        return s["generation"]["median"]
    if objective == "prompt":
        return s["prompt"]["median"]
    ratios = [
        s[k] / max(base[k], 0.01)
        for k in ("gpu_mib", "process_cpu_pct", "board_j_per_output")
        if s[k] is not None and base[k] is not None
    ]
    cost = mean(ratios)
    if objective == "low-resource":
        return -cost
    return (
        s["generation"]["median"]
        / base["generation"]["median"]
        * s["prompt"]["median"]
        / base["prompt"]["median"]
        / max(0.01, cost)
    ) ** (1 / 3)


def tune(cfg, hw, mode):
    model, orig, rt = choose(cfg, hw)
    if model.get("context") and cfg["context"] > model["context"]:
        raise ValueError("Configured context exceeds the GGUF training metadata")
    sha = digest(model["path"])
    args = base_args(cfg, model, orig)
    plan = f"{cfg['promptTokens']}/{cfg['generatedTokens']}/{cfg['repetitions']}"
    original = measure(cfg, "original", args, orig, model, sha, hw, "baseline", plan)
    if not original:
        raise ValueError("Baseline failed. Inspect .lab/trials/baseline.")
    save(DATA / "baseline.json", original[1]["config"])
    if mode == "baseline":
        return
    base_score = score(original, cfg)
    screens = []
    for name, options in candidates(cfg, model, hw, rt, args):
        run = measure(cfg, name, options, rt, model, sha, hw, "intermediate", plan)
        if run:
            screens.append((score(run, cfg), options))
    # Screen and refine using the same prompt/output length. Verify finalists after a fresh start.
    screens.sort(
        key=lambda x: utility(x[0], base_score, cfg["objective"]), reverse=True
    )
    if screens:
        name = screens[0][0]["name"]
        options = screens[0][1].copy()
        if "--moe-cache-cpu-share" in options:
            options[options.index("--moe-cache-cpu-share") + 1] = "0.98"
        elif "-t" in options:
            options[options.index("-t") + 1] = str(
                max(1, int(options[options.index("-t") + 1]) - 1)
            )
        else:
            options += [
                "-t",
                str(max(1, sum(c["NumberOfCores"] for c in hw["cpu"]) - 1)),
            ]
        if supported(options, rt["available"]):
            run = measure(
                cfg, "refine-" + name, options, rt, model, sha, hw, "intermediate", plan
            )
            if run:
                screens.append((score(run, cfg), options))
    screens.sort(
        key=lambda x: utility(x[0], base_score, cfg["objective"]), reverse=True
    )
    finalists = [("original", args, orig)] + [
        (s["name"], o, rt) for s, o in screens[: cfg["finalists"]]
    ]
    verified = []
    extended = min(
        cfg["context"] - cfg["promptTokens"] - 1, max(cfg["generatedTokens"] * 2, 256)
    )
    verification = (
        f"{plan},{cfg['promptTokens']}/{extended}/3"
        if extended != cfg["generatedTokens"]
        else plan
    )
    for name, options, engine in finalists:
        run = measure(
            cfg, name, options, engine, model, sha, hw, "optimized", verification
        )
        if run:
            verified.append((score(run, cfg), run[1]["config"]))
    if not verified:
        raise ValueError("No passing finalist")
    if not any(s["name"] == "original" for s, _ in verified):
        raise ValueError("Fresh baseline verification failed")
    b = next(s for s, _ in verified if s["name"] == "original")
    verified.sort(key=lambda x: utility(x[0], b, cfg["objective"]), reverse=True)
    for s, _ in verified:
        s["decode_delta"] = compare(
            s["generation"]["median"], b["generation"]["median"]
        )
        s["prompt_delta"] = compare(s["prompt"]["median"], b["prompt"]["median"])
    save(DATA / "selected.json", verified[0][1])
    evaluated = {s["name"] for s, _ in screens}
    failures = []
    for trial in sorted((DATA / "trials").glob("*/*/result.json")):
        record = read(trial)
        identity = record["config"]["identity"]
        if (
            record["status"] == "failed"
            and identity["model_sha256"] == sha
            and identity["hardware"] == hardware_identity(hw)
        ):
            failures.append(
                dict(
                    name=record["config"]["name"],
                    reason=record.get("error", "Unknown"),
                    source=str(trial.relative_to(DATA)),
                )
            )
    strategies = [
        "updated-original",
        "fit-layers",
        "mixed-experts",
        "host-pinned",
        "compact",
        "cache-small",
        "cache-hybrid",
        "cache-pinned",
    ]
    unscreened = [
        name
        for name in strategies
        if name not in evaluated and not any(f["name"] == name for f in failures)
    ]
    report = dict(
        objective=cfg["objective"],
        model=model["name"],
        hardware=hardware_identity(hw),
        workload=plan,
        context=cfg["context"],
        failures=failures,
        unscreened=unscreened,
        finalists=[s for s, _ in verified],
        screening=[s for s, _ in screens],
    )
    save(DATA / "ranking.json", report)
    save(
        DATA / "session.json",
        dict(
            status="complete",
            selected=verified[0][0]["name"],
            objective=cfg["objective"],
        ),
    )
    from dashboard import local_report

    local_report(report, DATA / "dashboard.html")
    print("Selected", verified[0][0]["name"], "for", cfg["objective"])


def install(cfg):
    tag = cfg["runtimeTag"]
    cuda = cfg["cudaRuntime"]
    if not re.fullmatch(r"(?:b\d+|v\d+\.\d+\.\d+)", tag) or not re.fullmatch(
        r"\d+\.\d+", cuda
    ):
        raise ValueError("Invalid release selection")
    dest = DATA / "runtime" / (tag + "-cuda" + cuda)
    if not dest.exists():
        with urllib.request.urlopen(
            f"https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/{tag}",
            timeout=30,
        ) as f:
            r = json.load(f)
        names = [
            f"llama-{tag}-bin-win-cuda-{cuda}-x64.zip",
            f"cudart-llama-bin-win-cuda-{cuda}-x64.zip",
        ]
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            unpack = Path(tmp) / "payload"
            for name in names:
                asset = next((a for a in r["assets"] if a["name"] == name), None)
                if not asset or not asset.get("digest", "").startswith("sha256:"):
                    raise ValueError(f"Verified upstream asset unavailable: {name}")
                if not asset["browser_download_url"].startswith(
                    "https://github.com/ggml-org/llama.cpp/releases/download/"
                ):
                    raise ValueError("Unexpected upstream URL")
                file = Path(tmp) / name
                with (
                    urllib.request.urlopen(
                        asset["browser_download_url"], timeout=180
                    ) as src,
                    file.open("wb") as out,
                ):
                    shutil.copyfileobj(src, out)
                if "sha256:" + digest(file) != asset["digest"]:
                    raise ValueError("Release asset digest mismatch")
                with zipfile.ZipFile(file) as archive:
                    for member in archive.namelist():
                        if (
                            not (unpack / member)
                            .resolve()
                            .is_relative_to(unpack.resolve())
                        ):
                            raise ValueError("Unexpected archive path")
                    archive.extractall(unpack)
            if not (unpack / "llama-server.exe").is_file():
                raise ValueError("Unsupported package layout")
            unpack.rename(dest)
    exe = dest / "llama-server.exe"
    runtime(exe)
    save(DATA / "installed-runtime.json", dict(path=str(exe), tag=tag, cuda=cuda))


def launch(cfg, args, hw):
    profile = DATA / (args.profile + ".json")
    if not profile.exists():
        raise ValueError("Run BENCHMARK.ps1 and OPTIMIZE.ps1 first.")
    p = read(profile)
    current = runtime(p["executable"])
    identity = p["identity"]
    if (
        current["info"] != identity["engine"]
        or digest(p["model"]) != identity["model_sha256"]
    ):
        raise ValueError("Runtime or model changed. Benchmark again.")
    if hardware_identity(hw) != identity["hardware"]:
        raise ValueError("Platform changed. Benchmark again.")
    if environment_identity(child_env()) != identity["environment"]:
        raise ValueError("The measured runtime environment changed. Benchmark again.")
    port = args.port or cfg["port"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))
    cmd = [
        current["path"],
        "-m",
        p["model"],
        *p["arguments"],
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    print(p["name"], subprocess.list2cmdline(cmd), sep="\n", flush=True)
    if not args.validate_only:
        sys.exit(subprocess.call(cmd, env=child_env()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=["discover", "baseline", "optimize", "install-runtime", "launch"],
    )
    parser.add_argument("--config")
    parser.add_argument(
        "--profile", choices=["baseline", "selected"], default="selected"
    )
    parser.add_argument("--port", type=int)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    cfg = config(args.config)
    if args.mode == "install-runtime":
        install(cfg)
        return
    hw = read(DATA / "hardware.json")
    if args.mode == "discover":
        discover(cfg, hw)
    elif args.mode == "launch":
        launch(cfg, args, hw)
    else:
        tune(cfg, hw, args.mode)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as ex:
        sys.exit(str(ex))
