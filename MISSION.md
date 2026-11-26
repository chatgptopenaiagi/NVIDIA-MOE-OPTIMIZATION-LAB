# Mission

Find the fastest stable configuration observed for a specified model, runtime, machine and workload. Preserve enough evidence to let someone repeat the experiment, compare medians and understand failed configurations.

NVIDIA-MOE-OPTIMIZATION-001 established the first physical baseline, tested GPU caching of CPU-resident experts and validated a recoverable foreground deployment. NVIDIA-MOE-GITHUB-002 generalized the measurement workflow and published a sanitized reference record. Raw workstation logs, models, driver backups and machine-specific launch files stay with the machine.

The next useful result is an independently reproduced trial on a second platform with the same model digest, workload and disclosed software differences. [Reference registry](reference-platforms/README.md)
