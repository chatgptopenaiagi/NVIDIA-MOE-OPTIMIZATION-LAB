"""Portable protocol rules. All artifact identities are content based."""

import hashlib
import json
import os
from pathlib import Path
import re
from statistics import mean, median, stdev
import uuid

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".lab"
PROTOCOL = 3


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    temp.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf8",
    )
    temp.replace(path)


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def key(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def config(override=None):
    base = read(ROOT / "configs/default.json")
    path = Path(override).resolve() if override else ROOT / "configs/local.json"
    if path.exists():
        overrides = read(path)
        unknown = overrides.keys() - base.keys()
        if unknown:
            raise ValueError(f"Unknown config fields: {sorted(unknown)}")
        base.update(overrides)
    elif override:
        raise ValueError(f"Configuration missing: {path}")
    for fld in ("port", "testPort"):
        if type(base[fld]) != int or not 1 <= base[fld] <= 65535:
            raise ValueError(f"Invalid {fld}")
    for fld in (
        "promptTokens",
        "generatedTokens",
        "repetitions",
        "maxCandidates",
        "finalists",
        "maxTrialSeconds",
        "desktopReserveMiB",
        "minimumHostFreeMiB",
    ):
        if type(base[fld]) != int or base[fld] < 1:
            raise ValueError(f"Invalid {fld}")
    if base["context"] <= base["promptTokens"] + base["generatedTokens"]:
        raise ValueError(
            "Context requires space for prompt, output and one extra position"
        )
    if base["repetitions"] < 3:
        raise ValueError("Use at least three measured repetitions")
    if base["objective"] not in ("decode", "prompt", "balanced", "low-resource"):
        raise ValueError("Unknown objective")
    if base["cacheLimitMiB"] is not None and (
        type(base["cacheLimitMiB"]) != int or base["cacheLimitMiB"] < 0
    ):
        raise ValueError("Invalid cache limit")
    if not isinstance(base["searchRoots"], list):
        raise ValueError("searchRoots must be a list")
    for fld in ("model", "server", "candidateServer"):
        if base[fld]:
            base[fld] = str((ROOT / Path(base[fld]).expanduser()).resolve())
    base["searchRoots"] = [
        str((ROOT / Path(p).expanduser()).resolve()) for p in base["searchRoots"]
    ]
    if base["baselineArgs"] is not None:
        if not isinstance(base["baselineArgs"], list) or not all(
            isinstance(x, str) for x in base["baselineArgs"]
        ):
            raise ValueError("baselineArgs must be an argument list")
        for token in base["baselineArgs"]:
            if token.split("=")[0] in {
                "-m",
                "--model",
                "--host",
                "--port",
                "-c",
                "--ctx-size",
                "-np",
                "--parallel",
                "--api-key",
                "--api-key-file",
                "-hf",
                "--hf-repo",
            }:
                raise ValueError(
                    f"Managed launch argument {token} is not allowed in baselineArgs"
                )
    return base


def flags(help_text):
    return set(
        re.findall(
            r"(?m)(?:^|[ ,\t])(-[a-zA-Z][\w-]*|--[\w-]+)(?=[,= \t\r\n]|$)", help_text
        )
    )


def supported(args, available):
    return all(a in available for a in args if re.match(r"^--?[a-zA-Z]", a))


def stats(values):
    if not values:
        raise ValueError("No observations")
    return dict(
        count=len(values),
        median=median(values),
        minimum=min(values),
        maximum=max(values),
        cv_pct=100 * stdev(values) / mean(values)
        if len(values) > 1 and mean(values)
        else None,
    )


def compare(current, baseline):
    if baseline <= 0:
        raise ValueError("Baseline must be positive")
    return dict(
        delta=current - baseline,
        percent=100 * (current / baseline - 1),
        factor=current / baseline,
    )


def make_identity(model_hash, engine, hardware, args, environment, workload):
    return dict(
        protocol=PROTOCOL,
        model_sha256=model_hash,
        engine=engine,
        hardware=hardware,
        arguments=args,
        environment=environment,
        workload=workload,
        harness={
            p: digest(ROOT / "scripts" / p)
            for p in (
                "workload.py",
                "telemetry.py",
                "protocol.py",
                "engine.py",
                "model_info.py",
            )
        },
    )
