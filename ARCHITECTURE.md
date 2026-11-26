# Architecture

PowerShell owns entry points, Windows inventory, Python selection and the exclusive measurement lock. Python implements the experimental protocol. A server runs on loopback in an owned Windows job for each new trial. The public repository operates independently of the original engineering workspace.

| Component | Responsibility |
|---|---|
| `DISCOVER.ps1`, `scripts/Discover-Environment.ps1` | Query CIM, Windows counters, CPU instruction support, display memory and NVIDIA telemetry. Write local inventory under `.lab`. |
| `scripts/model_info.py` | Parse bounded GGUF metadata and tensor descriptors. Find architecture, block/expert counts, quantization and context. Weight data are skipped during metadata inspection. |
| `scripts/protocol.py` | Resolve config overrides, calculate hashes, check supported flags, write atomic state, summarize comparable samples. |
| `scripts/engine.py` | Resolve engines, inspect help and CUDA devices, form the baseline, stage the search and select a verified profile. |
| `scripts/workload.py` | Record process readiness, warm-up, time to streamed content, server timings, token accounting, API recovery and exact-answer checks. Capture shutdown cache statistics. |
| `scripts/telemetry.py` | Sample Windows process/system memory and CPU, WDDM memory, NVIDIA board usage, power, temperature and PCIe counters where present. |
| `dashboard/build.py` | Rebuild the static public dashboard from the sanitized registry. The optimizer writes a separate report for each local search. |

## Candidate search

Start with the original engine and user-supplied or detected options. Try the newer engine with the original options, fit layers, vary CPU expert placement, compare host loading modes and test a compact batch. For eligible MoE models and capable runtimes, compare a small cache, a hybrid cache and a pinned-host variant. Free dedicated memory and the configured reserve bound cache sizes. Baseline and candidates use the same workload within a search.

The best screen gets a CPU-share or thread-count refinement. The optimizer starts fresh processes for finalists, including the baseline, and adds longer output validation. Decode and prompt objectives maximize their respective median rates. The low-resource score uses relative board memory, process CPU and estimated board joules per output token where sampled. The balanced objective combines the two speed ratios and this measured cost heuristic. Selection reflects the tested settings, objective and workload.

## Extension points

A new hardware adapter must supply stable physical identifiers for comparability, available capacity and units for each counter. Keep dynamic load outside the hardware fingerprint. Give each runtime adapter an explicit capability probe and ownership rules for process startup, shutdown and telemetry. Add synthetic CI coverage, then record physical evidence for the adapter in the registry. The current GPU selection and telemetry paths assume a single NVIDIA device on Windows.

The original workstation investigation also swept KV quantization and context through 65,536 and deployed seven operating profiles. The portable alpha exposes four ranking objectives and a configurable context per run. Those broad exploratory sweeps are preserved as measured reference evidence. [Protocol](benchmarks/methodology/protocol.md) · [Reference platform](reference-platforms/README.md)
