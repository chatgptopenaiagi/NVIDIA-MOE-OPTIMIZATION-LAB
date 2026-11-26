"""Offline HTML report, generated from measured rows using the Python standard library."""

import html
from pathlib import Path

CSS = """
:root{color-scheme:light;font:16px/1.5 system-ui,sans-serif;color:#19332e;background:#f3f6f4}
body{max-width:1240px;margin:auto;padding:28px 4vw 60px}header{border-bottom:2px solid #23785a;padding-bottom:18px}
h1{font-size:clamp(2rem,5vw,3.4rem);line-height:1.1;margin:.35em 0}h2{font-size:1.25rem;margin-top:0}
p{max-width:85ch}a{color:#146344}nav{display:flex;flex-wrap:wrap;gap:16px}section{margin:18px 0;background:white;border:1px solid #cddbd3;border-radius:10px;padding:18px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:14px}.grid section{margin:12px 0 0}
.metric{font:700 2.1rem/1.2 system-ui}.line{display:grid;grid-template-columns:minmax(100px,40%) 1fr 60px;gap:8px;align-items:center;margin:8px 0;font-size:.84rem}.line span{overflow-wrap:anywhere}
.track{height:9px;background:#e7ede9;border-radius:3px}.track i{display:block;height:100%;background:#267455;border-radius:3px}
.num{text-align:right;font-variant-numeric:tabular-nums}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.85rem}th,td{padding:8px;border-bottom:1px solid #dde5df;text-align:left;vertical-align:top}
summary{cursor:pointer;font-weight:600}input{font:inherit;padding:7px 10px;border:1px solid #8b9c94;border-radius:4px}
small{color:#52665c}code{overflow-wrap:anywhere}.legend{color:#426457;font-weight:600}footer{padding-top:18px}
"""


def esc(x):
    return "—" if x is None else html.escape(str(x), quote=True)


def tab(headers, rows):
    return (
        '<div class="scroll"><table><thead><tr>'
        + "".join("<th>" + esc(k) + "</th>" for k in headers)
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join("<td>" + esc(v) + "</td>" for v in row) + "</tr>"
            for row in rows
        )
        + "</tbody></table></div>"
    )


def chart(rows, key, title):
    pairs = [(r["name"], r.get(key)) for r in rows if r.get(key) is not None]
    mx = max((v for _, v in pairs), default=1) or 1
    return (
        "<section><h2>"
        + esc(title)
        + "</h2>"
        + "".join(
            f'<div class="line"><span>{esc(n)}</span><div class="track"><i style="width:{max(0, 100 * v / mx):.3f}%"></i></div><b class="num">{v:.2f}</b></div>'
            for n, v in pairs
        )
        + "</section>"
    )


def page(title, head, body):
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'
        + esc(title)
        + "</title><style>"
        + CSS
        + "</style><header>"
        + head
        + "</header><main>"
        + body
        + "</main></html>"
    )


def local_report(report, path):
    rows = [
        dict(
            name=r["name"],
            tg=r["generation"]["median"],
            pp=r["prompt"]["median"],
            vram=r["gpu_mib"],
            cpu=r["process_cpu_pct"],
            energy=r["board_j_per_output"],
            ram=r["ram_mib"],
        )
        for r in report["finalists"]
    ]
    head = (
        "<h1>Local inference results</h1><p>"
        + esc(report["model"])
        + " · "
        + esc(report["workload"])
        + " prompt / generation / repetitions</p>"
    )
    body = (
        '<div class="grid">'
        + "".join(
            chart(rows, k, t)
            for k, t in [
                ("tg", "Generation · tokens/s"),
                ("pp", "Prompt processing · tokens/s"),
                ("vram", "Board memory · MiB"),
                ("cpu", "Process CPU · %"),
                ("ram", "System RAM · MiB"),
                ("energy", "Estimated board J/output token"),
            ]
        )
        + "</div>"
    )
    body += (
        "<section><h2>Verified trials</h2>"
        + tab(
            ["Configuration", "Decode ×", "Cache hits", "Evidence"],
            [
                (
                    r["name"],
                    round(r["decode_delta"]["factor"], 3),
                    (r["cache"] or {}).get("hits", "—"),
                    r["source"],
                )
                for r in report["finalists"]
            ],
        )
        + "</section>"
    )
    platform = report.get("hardware", {})
    if platform:
        body += (
            "<section><h2>Hardware and workload</h2>"
            + tab(
                ["GPU", "Driver", "CPU", "Context"],
                [
                    (
                        platform["gpu"]["name"],
                        platform["gpu"]["driver_version"],
                        ", ".join(c["Name"] for c in platform["cpu"]),
                        report["context"],
                    )
                ],
            )
            + "</section>"
        )
    if report.get("failures"):
        body += (
            "<section><h2>Rejected attempts on this platform and model</h2>"
            + tab(
                ["Candidate", "Reason", "Evidence"],
                [(r["name"], r["reason"], r["source"]) for r in report["failures"]],
            )
            + "</section>"
        )
    if report.get("unscreened"):
        body += (
            "<section><h2>Outside the capabilities, memory or search budget</h2><p>"
            + esc(", ".join(report["unscreened"]))
            + "</p></section>"
        )
    Path(path).write_text(page("Local inference results", head, body), encoding="utf8")
