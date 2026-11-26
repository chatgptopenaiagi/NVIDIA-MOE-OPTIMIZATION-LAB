# Installation and operation

## Prepare a machine

Run in PowerShell 7 on Windows x64. The current adapter needs one NVIDIA GPU visible to `nvidia-smi`, a working CUDA-enabled `llama-server.exe` and a single-file GGUF accessible on a local drive. A CUDA toolkit is optional when using the compatible upstream runtime DLLs. Have space for that runtime and trial logs, and leave enough host and device memory for the operating system. The published hardware record documents the one physically tested combination.

```powershell
git clone https://github.com/chatgptopenaiagi/NVIDIA-MOE-OPTIMIZATION-LAB.git
Set-Location NVIDIA-MOE-OPTIMIZATION-LAB
.\INSTALL.ps1
.\DISCOVER.ps1
```

Installation reuses compatible Python 3.11+ and libraries. If necessary it installs Python with Windows Package Manager and prepares a project-local virtual environment. Discovery searches configured roots, PATH, recognized model stores and per-drive LocalAI model/runtime directories. Inspect `.lab/hardware.json` and `.lab/inventory.json`. The installer fetches digest-verified upstream Windows CUDA packages if no runtime was found. Use `.\INSTALL.ps1 -InstallRuntime` to install a separate candidate. Driver changes are outside this installer.

## Select a model and engines

Copy `examples/local-config.json` to `configs/local.json` and edit the paths to point to existing files. Paths can be absolute or relative to the repository root. Remove keys for automatic discovery. Explicit `model`, `server` and `candidateServer` identify the model, original engine and candidate respectively. Use `searchRoots` for additional model/runtime directories. The full option set and defaults are in [default.json](configs/default.json). Each entry point also accepts `-Config <file>`.

`baselineArgs` accepts an argument array from an existing launch. The lab supplies the model, loopback host, port, context and slot count. Leave those out of the array. Use `context`, `promptTokens` and `generatedTokens` to choose a workload. Keep room for an additional token. The default is three repetitions. Increase repetitions for noisy comparisons.

## Benchmark and deploy

```powershell
.\BENCHMARK.ps1
.\OPTIMIZE.ps1
.\START-OPTIMIZED-AI.ps1 -ValidateOnly
.\START-OPTIMIZED-AI.ps1
```

Keep desktop load comparable across runs. The default test port is 18891. Change `testPort` if another listener needs it. The launcher prints the profile and exact invocation, then runs in the foreground on 127.0.0.1. Use `-Port 8081` to serve on another local port. Stop the foreground process with Ctrl+C. Open `.lab/dashboard.html` to see finalist medians and paths to their evidence.

Choose `decode`, `prompt`, `balanced` or `low-resource` in `objective`. Bound the search with `maxCandidates`, `finalists` and `maxTrialSeconds`. The desktop and host reserve settings apply to the observed whole system. A busy display, memory-intensive application or WDDM paging can change the feasible search space.

## Recover or investigate a failure

Rerun the same command after an interruption. A Windows file handle serializes local measurements. Each attempt writes a new manifest and raw output under `.lab/trials`. Passed attempts with matching identities can be reused. Keep these directories when diagnosing a crash or timeout. `.lab/session.json` records the last search state. For missing CUDA support, inspect `llama-server --list-devices`, the dependencies beside the executable and the detected driver. Use the upstream package that matches the installed driver. If the server rejects a flag, inspect the help from that exact executable.

```powershell
.\scripts\Restore-Baseline.ps1 -ValidateOnly
.\scripts\Restore-Baseline.ps1 -Port 8081
```

The original model and engine are referenced in place. Back up local configuration and `.lab` to preserve observations. Keep this directory private. For the driver-specific rollback available on the original lab, consult that workstation's local recovery report.
