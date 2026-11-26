# NVIDIA MoE Optimization Lab

A Windows laboratory for finding the fastest stable llama.cpp configuration observed on a particular computer and GGUF model. PowerShell discovers the workstation. Python drives a loopback inference server, measures each candidate and records the evidence behind the selected profile.

On Reference Platform 001, a 6 GiB RTX 3050 and a Ryzen 5 5600G ran a 17.28 GiB Qwen3-Coder MoE checkpoint at **31.94 generated tokens/s**, up from **19.11**. The same driver served both engines. GPU expert caching, batch sizing and CPU thread selection contributed to the selected configuration. [Physical trial registry](reference-platforms/platform-001-rtx3050-6gb/findings.md)

## Run on Windows

Use PowerShell 7, a compatible NVIDIA CUDA driver and an existing single-file GGUF. The installer can obtain Python and a pinned upstream runtime. Model selection prefers a locally discovered MoE checkpoint that fits the host memory budget. Use a configuration override to reproduce a particular comparison. [Installation and configuration](QUICKSTART.md)

```powershell
git clone https://github.com/chatgptopenaiagi/NVIDIA-MOE-OPTIMIZATION-LAB.git
Set-Location NVIDIA-MOE-OPTIMIZATION-LAB
.\INSTALL.ps1
.\DISCOVER.ps1
.\BENCHMARK.ps1
.\OPTIMIZE.ps1
.\START-OPTIMIZED-AI.ps1
```

## Results on the reference workstation

Windows 11 x64, Ryzen 5 5600G (6 cores), 64 GiB DDR4, RTX 3050 (6144 MiB, Ampere SM 8.6), NVIDIA 621.40. The model has 128 routed experts with eight active per token. The measured batches had 384 input tokens and 128 generated tokens in a 4096-token window. Values are medians of three repetitions.

| Engine and placement | Prompt tokens/s | Generated tokens/s | Generation range | Time to first token |
|---|---:|---:|---:|---:|
| Original b10665 | 155.21 | 19.11 | 18.45–19.51 | 2.48 s |
| b12758, fitted layers | **186.19** | 22.79 | 22.37–23.04 | **2.06 s** |
| b12758, 2048 MiB expert cache and tuned batches | 179.60 | **31.94** | 31.83–33.17 | 2.14 s |

The winning decode configuration used 4622 MiB median dedicated board memory. A separate long-context profile accepted 65,503 input and 32 output tokens. First content took 337 seconds in that test. The upstream 2.2× observation came from different hardware and a different model. [Benchmark protocol](benchmarks/methodology/protocol.md) · [Machine-readable results](reference-platforms/platform-001-rtx3050-6gb/results.json) · [Cache investigation](research/expert-cache.md)

[![Reference dashboard showing measured generation, prompt ingestion and resource usage](docs/dashboard-preview.png)](https://chatgptopenaiagi.github.io/NVIDIA-MOE-OPTIMIZATION-LAB/dashboard.html)

[Open the interactive dashboard](https://chatgptopenaiagi.github.io/NVIDIA-MOE-OPTIMIZATION-LAB/dashboard.html). To use it offline, open `docs/dashboard.html`. After a local search, open `.lab/dashboard.html` for that machine's finalists.

## How selection works

```mermaid
flowchart LR
    A[Windows and GPU inventory] --> D[Candidate settings]
    B[GGUF metadata and identity] --> D
    C[CUDA device and runtime help] --> D
    D --> E[Measure on loopback]
    E --> F[Check output and resource pressure]
    F --> G[Refine and verify finalists]
    G --> H[Foreground launcher and evidence]
```

The portable search supports decode, prompt, balanced and low-resource objectives. It checks executable help before proposing strategies and requires observed cache hits for a cache trial to pass. Each trial has an identity that includes runtime DLLs, model, workload and hardware. Failed attempts retain their own directories. [Architecture](ARCHITECTURE.md)

## Scope and development

| Status | Scope |
|---|---|
| Physically demonstrated | One Windows workstation, one NVIDIA GPU and one Qwen3-Coder Q4_K_M checkpoint. Includes conventional offload, CPU experts, cached experts, restart and API checks. |
| Experimental | Search on other Windows NVIDIA machines and GGUF checkpoints. Each pairing requires its own hardware evidence. |
| Planned | Additional CUDA platforms, model families, runtime adapters and Linux. AMD, Intel, Vulkan, CPU-only and Metal are research targets. |

The project is independent of NVIDIA and ggml-org. Development starts with the [contribution guide](CONTRIBUTING.md), [roadmap](ROADMAP.md) and [upstream source](https://github.com/ggml-org/llama.cpp/pull/29887).
