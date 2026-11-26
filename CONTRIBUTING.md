# Contributing

For code changes, state the affected entry point, reproduce the current behavior and add a regression test for the affected decision. Run the commands in [AGENTS.md](AGENTS.md) and describe which paths were tested on a physical GPU. Small synthetic GGUF fixtures are suitable for metadata tests.

For measured contributions, create a new uniquely named directory following the [registry guide](reference-platforms/README.md). Include the hardware, model digest, engine and DLL identities, workload, exact options, sample counts, raw per-request numerical observations, failed attempts and assumptions. Submit a pull request. The existing reference record is a historical snapshot. Corrections should identify the old record, reason and replacement.

Inspect every staged file before submission. Hardware model names are sufficient. Remove user directories, hostnames, serial numbers, service tokens, UUIDs from vendor tools, and credentials. Keep unredacted logs and large assets locally.
