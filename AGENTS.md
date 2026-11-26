# Engineering guide

Work from the user-facing PowerShell entry points and retain their CLI compatibility. The [architecture](ARCHITECTURE.md) maps modules to responsibilities.

- Inspect running benchmarks, the measurement lock, session state and Git changes before edits. Work on independent documentation while measurements run.
- Keep immutable raw attempts, model hashes, executable and relevant DLL digests, driver, arguments, environment fingerprint, workload and protocol version. Any change to the meaning of a measurement must invalidate reuse.
- Generate configurations from model metadata and the current executable's help. Reject unsupported flags and record resource pressure, failed checks and timeout reasons. Keep comparable workloads in separate groups.
- Extend candidate generation with bounded searches and a fresh-process finalist comparison that includes the original profile. Document objective, units and tie handling. Ranking changes require a focused test.
- Test hardware adapters with synthetic fixtures in CI, then obtain real execution evidence before updating supported hardware. Use an explicit unknown value for an unavailable sensor.
- For cache claims record the accepted flags, positive allocation, observed hits/misses and a comparable cache-off control. Keep driver attribution separate from runtime effects.
- Run `.\tests\Test-PowerShell.ps1`, `python -m unittest discover -s tests -v` and `python dashboard/build.py`. Check the resulting dashboard diff. Hardware-affecting changes also require the physical procedure in the benchmark protocol.
- Keep all model files, raw logs, credentials, absolute local paths and unsanitized profiles outside publication. Submit only reviewed evidence and code. Update the registry and findings together.
- Continue interrupted work by rediscovering hardware, reading `.lab/session.json` and reusing compatible attempts. Preserve baseline executables and existing services. Bind test traffic to loopback.
