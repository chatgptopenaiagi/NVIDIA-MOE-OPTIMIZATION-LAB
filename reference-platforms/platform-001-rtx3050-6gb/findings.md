# Reference Platform 001 findings

The best verified decode profile in the workstation search generated **31.942 tokens/s**. The original generated **19.112 tokens/s**. With three repetitions at 384 input and 128 output, the measured change was **+67.13%** or **1.6713×**. The observed generation ranges were 31.83–33.17 and 18.45–19.51 tokens/s. Prompt throughput rose from 155.211 to 179.599 tokens/s. A fitted-layer profile led prompt ingestion at 186.189 tokens/s. [Request observations](results.csv) · [Trial options and groups](results.json)

| Held-out workload | Repetitions | Original decode, t/s | Winning decode, t/s |
|---|---:|---:|---:|
| 768 input / 128 output | 5 | 19.417 | 31.705 |
| 384 input / 512 output | 3 | 16.296 | 31.486 |

With b12758 and matched smaller batches, enabling the cache raised median decode from 19.706 to 29.599 tokens/s. The winning configuration also changed batch sizes. Its small-batch shutdown counters showed 109,148 hits and 106,096 misses, of which 103,236 were computed on the CPU. Dedicated memory usage rose from 2677 to 4622 MiB median. Median whole-system RAM was 30.44 GiB originally and 30.25 GiB with the winning configuration. [Cache investigation](../../research/expert-cache.md)

Of 27 workstation trials, 25 passed and two were rejected. The rejected trials identify a truncated boundary request and insufficient display memory reserve. The 65,536-window profile consumed 65,503 input tokens and generated 32, with 337.1 s to first content and 5.98 generated tokens/s. In a separate request it retrieved a unique key near the start of a 65,319-token prompt. Arithmetic, Python function and prose checks on the original and optimized launchers passed, along with the long-input retrieval check (13/13).

The available model establishes a measured lower bound of 17.28 GiB on practical model capacity for this test. Larger checkpoints, day-scale leak behavior, comparative driver performance and other GPUs remain open. The model has 128 experts with eight selected per token. Its routing pattern and the PCIe Gen 3 ×8 link influence transfer cost. [Hardware](hardware.json) · [Methodology](methodology.md)
