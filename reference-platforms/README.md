# Reference platforms

[Platform 001](platform-001-rtx3050-6gb/findings.md) is a physical Windows RTX 3050 reference. Each directory identifies one hardware platform and discloses its OS build, software, model hash and benchmark protocol. Compare like prompt and output lengths under the same tokenizer, sampling, slot and warm-up conditions. Stratify comparisons by driver, build, quantization and desktop load.

To contribute, copy the [submission checklist](../examples/platform-submission.md) into a new uniquely named platform directory. Provide hardware.json, software.json, model.json, methodology.md, results.json, results.csv and findings.md. Validate the result document against [the schema](../schemas/results.schema.json). Link each numeric observation and aggregate to a SHA-256 evidence ID. Keep original logs locally. Every measured platform must identify a physical test. Small synthetic fixtures belong under tests.
