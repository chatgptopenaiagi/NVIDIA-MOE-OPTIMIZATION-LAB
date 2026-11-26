"""Rebuild the public demo wholly from the published reference data."""

from pathlib import Path
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from dashboard import chart, esc, page, tab
from protocol import read


def build():
    data = ROOT / "reference-platforms/platform-001-rtx3050-6gb"
    results = read(data / "results.json")
    hw, sw, model = [
        read(data / (name + ".json")) for name in ("hardware", "software", "model")
    ]
    rows = results["comparison"]
    best = max(rows, key=lambda r: r["tg"])
    head = (
        '<nav><a href="index.html">Project guide</a><a href="https://github.com/chatgptopenaiagi/NVIDIA-MOE-OPTIMIZATION-LAB">Source &amp; evidence</a></nav><h1>RTX 3050 inference measurements</h1><p>'
        + esc(model["name"])
        + " · "
        + esc(model["quant"])
        + " · driver "
        + esc(sw["driver"])
        + " · 384 input and 128 output tokens</p>"
    )
    body = '<div class="grid">'
    for title, value in [
        ("Highest median decode", f"{best['tg']:.2f} t/s"),
        ("Decode versus original", f"{best['tg_factor']:.2f}×"),
        ("Largest tested window", f"{results['max_context']:,}"),
    ]:
        body += f'<section><h2>{title}</h2><div class="metric">{value}</div></section>'
    body += (
        "</div><p>"
        + esc(hw["cpu"])
        + " · "
        + esc(hw["ram_gib"])
        + " GiB RAM · "
        + esc(hw["gpu"])
        + " · "
        + esc(hw["vram_mib"])
        + ' MiB VRAM. Rates are medians for each fresh-process finalist. The sample CSV includes individual observations.</p><div class="grid">'
    )
    body += (
        "".join(
            chart(rows, k, t)
            for k, t in [
                ("tg", "Decode · tokens/s"),
                ("pp", "Prompt processing · tokens/s"),
                ("gpu_mib", "Board memory · MiB"),
                ("process_cpu_pct", "Server CPU · %"),
                ("ram_mib", "System RAM · MiB"),
                ("board_j_per_output", "Estimated board J/output token"),
            ]
        )
        + "</div>"
    )
    body += (
        "<section><h2>Finalist rankings</h2>"
        + tab(
            [
                "Configuration",
                "N",
                "Decode t/s",
                "Min–max",
                "CV %",
                "Prompt t/s",
                "TTFT s",
                "Decode ×",
            ],
            [
                (
                    r["name"],
                    r["repeats"],
                    r["tg"],
                    f"{r['tg_min']:.2f}–{r['tg_max']:.2f}",
                    r["tg_cv_pct"],
                    r["pp"],
                    r["ttft_s"],
                    r["tg_factor"],
                )
                for r in rows
            ],
        )
        + "</section>"
    )
    body += (
        "<section><h2>Context capacity</h2>"
        + tab(
            [
                "Configuration",
                "Window",
                "Input",
                "Output",
                "Prompt t/s",
                "Decode t/s",
                "TTFT s",
            ],
            [
                (
                    r["name"],
                    r["context"],
                    r["prompt"],
                    r["generation"],
                    r["pp"],
                    r["tg"],
                    r["ttft_s"],
                )
                for r in results["contexts"]
            ],
        )
        + "</section>"
    )
    caches = [r for r in results["trials"] if r["cache"]]
    body += (
        "<section><h2>Expert cache and shutdown counters</h2>"
        + tab(
            ["Trial", "Allocated MiB", "Hits", "Misses", "CPU misses", "Uploaded MiB"],
            [
                (
                    r["name"],
                    r["cache"]["allocated_mib"],
                    r["cache"]["hits"],
                    r["cache"]["misses"],
                    r["cache"]["cpu_misses"],
                    r["cache"]["uploaded_mib"],
                )
                for r in caches
            ],
        )
        + "<small>A dash marks an unobserved shutdown counter. Counters cover the life of the server, including warm-up and checks.</small></section>"
    )
    body += (
        '<section><h2>Stability and provenance</h2><label>Find a trial <input id="filter" type="search" placeholder="Configuration or outcome"></label><div id="runs">'
        + tab(
            ["Trial", "Stage", "Result", "Checks passed", "Reason", "Evidence ID"],
            [
                (
                    r["name"],
                    r["stage"],
                    r["status"],
                    r["checks_passed"],
                    r["reason"],
                    r["id"][:16],
                )
                for r in results["trials"]
            ],
        )
        + "</div></section>"
    )
    body += "<section><h2>Coverage</h2><p>One physical Windows NVIDIA platform and one primary MoE checkpoint. Driver-only acceleration, whole-system energy, larger MoE checkpoints and other accelerator backends remain unverified.</p></section>"
    body += '<script>document.getElementById("filter").addEventListener("input",e=>{for(const r of document.querySelectorAll("#runs tbody tr"))r.hidden=!r.textContent.toLowerCase().includes(e.target.value.toLowerCase())})</script>'
    (ROOT / "docs/dashboard.html").write_text(
        page("Reference Platform 001", head, body), encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    build()
