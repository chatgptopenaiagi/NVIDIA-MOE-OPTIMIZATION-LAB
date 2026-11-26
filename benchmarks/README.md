# Benchmark evidence

The canonical reference rows are [individual requests](../reference-platforms/platform-001-rtx3050-6gb/results.csv) and [trial and group records](../reference-platforms/platform-001-rtx3050-6gb/results.json). Group metrics can be recomputed from the CSV using the trial ID, prompt length and output length. [Protocol](methodology/protocol.md)

A local run writes complete server logs, exact arguments, prompts, raw resource samples and generated output under `.lab/trials`. Results carry statuses even when execution fails. Export only a reviewed public subset. [Published datasets](published-results/README.md)
