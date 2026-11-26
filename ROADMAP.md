# Roadmap

| Stage | Engineering work | Evidence needed |
|---|---|---|
| 0.1 experimental | Windows/NVIDIA CUDA, llama.cpp, GGUF discovery, autonomous benchmarking and profile selection | Published RTX 3050 reference record and hardware-independent CI |
| 0.2 planned | Additional NVIDIA platforms, adaptive search budgets, richer cache counters and contribution tooling | Matched-workload submissions from independent machines |
| 0.3 planned | Multiple models per experiment, model-specific profiles, calibrated energy measurements and runtime adapters | Replicated comparisons with tokenizer and workload identities |
| 0.4 planned | Linux discovery and process/telemetry ownership, additional backends where practical | Physical integration on each claimed OS/backend pair |
| 0.5+ planned | AMD, Intel, Vulkan and CPU-only research, distributed contributions and search under tighter budgets | Backend-specific accuracy, stability and recovery tests |

Metal remains a future architecture target. A multi-backend optimizer needs explicit evidence for each hardware, model and runtime combination.
