# Changelog

## v0.1.0-alpha.2 · 2026-11-26

GGUF discovery now checks that every supported tensor's encoded payload fits in the file. A final partial tensor is rejected during discovery. The benchmark runner now recovers both fresh and reused result paths when a directory name contains the word `passed`. Regression fixtures cover both cases. The consolidation also documents the independently measured cache, batch and long-context effects.

The public dashboard generator now emits LF on Windows so rebuilding the same HTML also preserves a clean Git working tree. CI checks both the rendered content and the checkout state.

## v0.1.0-alpha.1 · 2026-11-26

Initial experimental source release. Includes Windows discovery, bounded GGUF inspection, CUDA runtime checks, an identity-aware staged benchmark, foreground launch and rollback, CPU/GPU telemetry, Windows CI fixtures and an offline dashboard. Reference Platform 001 contributes per-request observations, workload summaries, shutdown counters and two rejected trials. [Results](reference-platforms/platform-001-rtx3050-6gb/results.json)
