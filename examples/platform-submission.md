# Physical measurement submission template

Fill in the fields with observed values. Unavailable counters should be null with a reason.

| Record | Required information |
|---|---|
| Hardware | CPU model, cores and threads, RAM size/speed, GPU model, compute capability, VRAM, PCIe link under load |
| Software | OS/build, driver, engine release/commit, executable and DLL hashes, CUDA driver/runtime versions |
| Model | GGUF model name, architecture, file size, SHA-256, quantization, blocks, routed and active experts |
| Protocol | Workload and tokenizer identity, seed, context, output cap, repetition count, warm-up, cache policy, idle conditions |
| Trial | ID, arguments excluding private paths, phase, exit state, correctness/recovery tests, reason if rejected |
| Request | Trial ID, repetition, actual token counts, prompt/decode rate, TTFT and the units/scope of each resource metric |
| Findings | Baseline and finalist medians, ranges, variation, matched comparisons, best observed configuration and limitations |

Use a distinct workload group for each prompt/output length. Attach a submission with a locally reproducible command and a link to the relevant engine source. [Result schema](../schemas/results.schema.json)
