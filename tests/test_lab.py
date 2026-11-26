import csv
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from engine import (
    base_args,
    candidates,
    choose,
    hardware_identity,
    launch,
    score,
    utility,
)
from dashboard import local_report
from model_info import inspect
from protocol import (
    compare,
    config,
    flags,
    key,
    make_identity,
    read,
    save,
    stats,
    supported,
)
import jsonschema


def fixture():
    def string(s):
        data = s.encode()
        return struct.pack("<Q", len(data)) + data

    meta = [
        ("general.architecture", 8, "qwen3moe"),
        ("general.name", 8, "Synthetic fixture"),
        ("general.file_type", 4, 15),
        ("qwen3moe.block_count", 4, 2),
        ("qwen3moe.expert_count", 4, 4),
        ("qwen3moe.expert_used_count", 4, 2),
    ]
    b = b"GGUF" + struct.pack("<IQQ", 3, 1, len(meta))
    for name, typ, value in meta:
        b += (
            string(name)
            + struct.pack("<I", typ)
            + (string(value) if typ == 8 else struct.pack("<I", value))
        )
    b += string("weights") + struct.pack("<I Q I Q", 1, 1, 0, 0)
    return b + b"\0" * ((-len(b)) % 32) + struct.pack("<f", 1)


class ProtocolTests(unittest.TestCase):
    def test_truncated_and_quantized_payload_bounds(self):
        descriptor = struct.pack("<IQIQ", 1, 1, 0, 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "weights.gguf"
            path.write_bytes(fixture()[:-1])
            with self.assertRaisesRegex(ValueError, "Truncated tensor data"):
                inspect(path)
            # One Q4_K block has 256 elements occupying 144 bytes.
            header = fixture()[:-4].replace(descriptor, struct.pack("<IQIQ", 1, 256, 12, 0))
            path.write_bytes(header + bytes(144))
            self.assertEqual(inspect(path)["tensors"], 1)
            path.write_bytes(header + bytes(143))
            with self.assertRaisesRegex(ValueError, "Truncated tensor data"):
                inspect(path)

    def test_trial_path_for_new_and_reused_measurements(self):
        from engine import trial_result_path
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "lab passed checks" / "trial"
            folder.mkdir(parents=True)
            result = folder / "result.json"
            self.assertEqual(trial_result_path(f"{folder} passed "), result)
            self.assertEqual(trial_result_path(str(result)), result)

    def test_metadata_and_damage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "small.gguf"
            path.write_bytes(fixture())
            m = inspect(path)
            self.assertEqual(
                (m["kind"], m["experts"], m["quant"], m["tensors"]),
                ("moe", 4, "Q4_K_M", 1),
            )
            for broken in (
                b"",
                b"GGUF" + struct.pack("<I", 99),
                fixture()[:-4],
                fixture()[:44],
            ):
                path.write_bytes(broken)
                with self.assertRaises(ValueError):
                    inspect(path)

    def test_dense_and_unknown_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dense.gguf"
            path.write_bytes(
                fixture().replace(b"qwen3moe.expert_count", b"qwen3moe.other_fieldX")
            )
            self.assertEqual(inspect(path)["kind"], "dense")

    def test_config_and_portability(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            save(path, {"model": "models/sample.gguf"})
            self.assertEqual(Path(config(path)["model"]), ROOT / "models/sample.gguf")
            for change in (
                {"testPort": 0},
                {"generatedTokens": 90000},
                {"baselineArgs": ["--host", "x"]},
                {"unexpected": 1},
            ):
                save(path, change)
                with self.assertRaises(ValueError):
                    config(path)

    def test_resume_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            save(path, {"status": "running"})
            save(path, {"status": "passed"})
            self.assertEqual(read(path), {"status": "passed"})
        args = [
            "model",
            {"exe_sha256": "x", "dlls": ["a"], "source_commit": "a"},
            {"driver": "621", "cpu": "one"},
            ["-t", "4"],
            {"OMP": "x"},
            "8/4/3",
        ]
        original = key(make_identity(*args))
        for i in range(len(args)):
            new = list(args)
            new[i] = {"different": i}
            self.assertNotEqual(original, key(make_identity(*new)))
        self.assertEqual(original, key(make_identity(*args)))

    def test_stages_respect_capabilities(self):
        cfg = config(ROOT / "configs/default.json")
        available = flags(
            "-c CTX\n-np N\n-ngl N\n-t N\n-b N\n-ub N\n--fit-target N\n--flash-attn on\n-m MODEL\n--host HOST\n--port PORT"
        )
        rt = {"available": available}
        hw = {
            "gpu": [{"memory.free": "4000", "memory.total": "6000"}],
            "cpu": [{"NumberOfCores": 6}],
        }
        model = {"kind": "dense", "blocks": 12, "bytes": 9876543210}
        original = base_args(cfg, model, rt)
        opts = candidates(cfg, model, hw, rt, original)
        self.assertTrue(opts)
        self.assertTrue(
            all(
                supported(a, available)
                and "-cmoe" not in a
                and "--moe-cache-mib" not in a
                for _, a in opts
            )
        )
        with self.assertRaises(ValueError):
            base_args(cfg, model, {"available": set()})
        with self.assertRaisesRegex(ValueError, "one NVIDIA GPU"):
            choose(cfg, {"gpu": []})

    def test_missing_deps_and_launch_state(self):
        from engine import run_text

        with self.assertRaises(FileNotFoundError):
            run_text(["missing-engine-executable-404", "--version"])
        with tempfile.TemporaryDirectory() as tmp, patch("engine.DATA", Path(tmp)):
            from types import SimpleNamespace

            with self.assertRaisesRegex(ValueError, "Run BENCHMARK"):
                launch({}, SimpleNamespace(profile="selected"), {})

    def test_comparisons_and_offline_report(self):
        self.assertEqual(stats([10, 11, 90])["median"], 11)
        self.assertEqual(compare(12, 10)["delta"], 2)
        with self.assertRaises(ValueError):
            compare(10, 0)
        s = {
            "name": "example <1>",
            "generation": stats([10, 10, 12]),
            "prompt": stats([30, 30, 32]),
            "gpu_mib": 25,
            "process_cpu_pct": 40,
            "ram_mib": 125,
            "board_j_per_output": 3,
            "decode_delta": compare(10, 10),
            "cache": None,
            "source": "trial",
        }
        self.assertAlmostEqual(utility(s, s, "balanced"), 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.html"
            local_report(dict(model="Synthetic", workload="8/4/3", finalists=[s]), path)
            self.assertIn("example &lt;1&gt;", path.read_text(encoding="utf8"))
            self.assertNotIn("<script src=", path.read_text(encoding="utf8"))

    def test_reference_schema_and_medians(self):
        base = ROOT / "reference-platforms/platform-001-rtx3050-6gb"
        data = read(base / "results.json")
        jsonschema.Draft202012Validator(
            read(ROOT / "schemas/results.schema.json")
        ).validate(data)
        with (base / "results.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        ids = {t["id"] for t in data["trials"]}
        for g in data["groups"]:
            self.assertIn(g["trial_id"], ids)
            selected = [
                r
                for r in rows
                if r["trial_id"] == g["trial_id"]
                and int(r["prompt"]) == g["prompt"]
                and int(r["generation"]) == g["generation"]
            ]
            self.assertEqual(len(selected), g["repeats"])
            for metric in ("pp", "tg"):
                m = stats([float(r[metric]) for r in selected])["median"]
                self.assertAlmostEqual(m, g[metric], delta=0.00051)


if __name__ == "__main__":
    unittest.main()
