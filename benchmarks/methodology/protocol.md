# Measurement protocol

## Identity and setup

Hash the full GGUF once per search and inspect its metadata without reading tensor payloads into RAM. Record engine version and source commit, executable and relevant DLL digests, hardware/driver fingerprint, full arguments, inference-affecting environment fingerprint, workload and protocol. The portable harness incorporates its implementation digest in the identity. Registry version `reference-v2` describes the original experiment. Portable runs have their own versioned identity and private evidence directory.

Use one local server and one slot. Warm it with a short request, then submit deterministic token IDs from the coding corpus with greedy sampling, seed 42, prompt reuse disabled and fixed output length. Require server-reported input and output counts to match the request. Reject truncation. Server prompt tokens/s and predicted tokens/s come from the final timing event. Client TTFT measures time from request start to first nonempty streamed content. Client elapsed time includes both prefill and generation.

## Trials and statistics

Separate startup time from per-request latency. A fresh process can still benefit from the OS file cache. The first observed load on Platform 001 took about two minutes. The lab did not flush the Windows filesystem cache. Use the per-trial startup field to identify this distinction. Keep short screening, matched finalist runs, longer generation, context-boundary and endurance workloads in separate groups.

Use the median, min, max, count and sample coefficient of variation (100 × sample standard deviation / mean). Absolute change is candidate minus baseline. Percentage change is 100 × (candidate / baseline − 1). Acceleration is candidate / baseline. Compare identical model, tokenizer, prompt length, output length, concurrent slots and warm-up policy. A disjoint observed range is descriptive evidence. Three samples give limited precision for tail behavior.

## Resource interpretation

Drop unavailable sensor readings. Report the sample interval, GPU board scope, process versus whole-system CPU, dedicated memory, shared WDDM process usage and system RAM separately. Estimated board joules per output token uses mean board watts during the entire request × elapsed seconds / actual output tokens. This includes prefill and excludes CPU and wall-socket energy. Short requests can have few telemetry samples. Balanced and low-resource rankings are heuristics.

## Physical validation

Start with a passing original engine. Screen only supported options, rerun finalists in a fresh process with the baseline, use at least three repetitions and increase repetitions if ranges overlap. Check arithmetic and code output, invalid-request recovery, API model listing and clean shutdown. For cache profiles require positive allocation and hits. For attribution compare equal engine, thread and batch choices with the cache off/on. Watch VRAM/host reserves and persistent paging. A rejected attempt remains part of the record.

For long context, submit a nearly full-window prompt, check actual consumed tokens and truncation, then place a unique fact early in a separate long input and test retrieval. For endurance, issue repeated longer generations and inspect memory growth and restart behavior. Record the elapsed test length before making leak or stability claims. [Physical test coverage](../../reference-platforms/platform-001-rtx3050-6gb/methodology.md)
