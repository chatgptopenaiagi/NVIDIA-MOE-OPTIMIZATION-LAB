# GPU caching for host-resident MoE experts

NVIDIA App listed Studio 621.40 on 24 November 2026. It was already active when this workstation investigation began on 26 November. A Game Ready package also carries 621.40. Both engine measurements used the active driver. The difference between driver channels and the historical 621.24 driver remains unmeasured. [NVIDIA Studio release](https://www.nvidia.com/en-us/drivers/details/288692/) · [Release notes](https://us.download.nvidia.com/Windows/621.40/621.40-win11-x64-nsd-release-notes.pdf) · [Game Ready listing](https://www.nvidia.com/en-us/drivers/details/288689/)

## Upstream implementation

PR 29887 ported qvac-fabric's implementation and merged on 7 October at d6cf9acb25e6c657d6c6a4645ab7b69fce119995. The feature shipped in v0.7.0. Platform 001 used an official Windows CUDA b12758 binary built from 5a09582d80600fb5b0a8966e870061bddc8a3732. An RTX 5090 result in the PR rose from 30.8 to 67.8 generated tokens/s using a 19,000 MiB cache. That experiment explains the advertised upper-end 2.2× figure. [Upstream PR and benchmarks](https://github.com/ggml-org/llama.cpp/pull/29887) · [v0.7.0](https://github.com/ggml-org/llama.cpp/releases/tag/v0.7.0) · [Tested distribution](https://github.com/ggml-org/llama.cpp/releases/tag/b12758)

| Mechanism | Behavior |
|---|---|
| Conventional layer offload | Selected tensors occupy device memory for the session. |
| CPU-resident experts | Expert weights occupy host buffers. Backend scheduling determines where each multiplication runs. |
| Dynamic expert cache | Routes selected experts through GPU banks, reuses resident slots, uploads misses or assigns eligible misses to CPU execution. |
| Pinned host memory | Page-locked buffers permit direct CUDA transfers. Loading mode can influence allocation. |
| WDDM shared memory | Windows reports system-memory capacity and usage available to GPU processes. |
| CUDA unified memory | A CUDA-managed allocation can migrate between processors. |

In the tested revision, cache banks group matching expert layouts and eviction considers usage frequency and recency. The small-microbatch path supports up to 32. Larger batches can reuse resident slots during bulk execution. Asynchronous copies still have dependencies before use. The source establishes reactive routing, with predictive prefetch unverified. GPU/backend eligibility, host weights, slot capacity and quantization support affect whether a particular allocation can serve requests. [Pinned cache source](https://github.com/ggml-org/llama.cpp/blob/5a09582d80600fb5b0a8966e870061bddc8a3732/src/llama-moe-cache.cpp) · [Upstream cache guide](https://github.com/ggml-org/llama.cpp/blob/5a09582d80600fb5b0a8966e870061bddc8a3732/docs/moe-cache.md)

## What ran on Ampere

The GTX/RTX model name alone cannot establish runtime support. The RTX 3050 enumerated as compute capability 8.6. The deployed executable loaded CUDA 13.5 runtime/cuBLAS sidecars. The system had toolkit 13.4.3 and driver-reported CUDA compatibility 13.5. The inspected cache constructor has no cache-specific Studio channel or toolkit gate. Choose a supported driver, binary architecture and CUDA runtime for the actual model kernels. The test required no separate cache SDK. No portable minimum VRAM or RAM can be inferred from one model. [CUDA release notes](https://docs.nvidia.com/cuda/cuda-toolkit-release-notes/) · [CUDA build rules](https://github.com/ggml-org/llama.cpp/blob/5a09582d80600fb5b0a8966e870061bddc8a3732/ggml/src/ggml-cuda/CMakeLists.txt)

On the Qwen3-Coder Q4_K_M checkpoint, `-cmoe --moe-cache-mib 2048 --moe-cache-cpu-share 0.98` produced a 2043.46 MiB allocation with Q4_K and Q6_K banks. Small-batch hit rate reached 50.71%, with 7820.61 MiB uploaded over the trial. Large-batch counters were reported separately. A matched cache-off/on test raised decode from 19.706 to 29.599 tokens/s. The combined optimum reached 31.942. CLI acceptance, allocation, observed hits and matched acceleration were thus verified separately on this hardware. [Reference findings](../reference-platforms/platform-001-rtx3050-6gb/findings.md) · [Individual samples](../reference-platforms/platform-001-rtx3050-6gb/results.csv)
