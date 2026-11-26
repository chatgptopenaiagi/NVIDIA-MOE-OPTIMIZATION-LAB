"""Local Windows/NVIDIA counters. Values are samples, in MiB, W, C and percent."""

import csv
import ctypes as ct
import datetime as dt
import json
import os
import sys
import threading
import time

import psutil
import win32pdh as pdh


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


class Nvidia:
    def __init__(self):
        self.lib = ct.WinDLL("nvml.dll")
        self.gpu = ct.c_void_p()
        if self.lib.nvmlInit_v2() or self.lib.nvmlDeviceGetHandleByIndex_v2(
            0, ct.byref(self.gpu)
        ):
            raise RuntimeError("NVML initialization failed")

    def value(self, func, *args):
        value = ct.c_uint()
        rc = getattr(self.lib, func)(self.gpu, *args, ct.byref(value))
        return None if rc else value.value

    def read(self):
        memory = (ct.c_ulonglong * 3)()
        util = (ct.c_uint * 2)()
        mem_rc = self.lib.nvmlDeviceGetMemoryInfo(self.gpu, ct.byref(memory))
        util_rc = self.lib.nvmlDeviceGetUtilizationRates(self.gpu, ct.byref(util))
        power = self.value("nvmlDeviceGetPowerUsage")
        return dict(
            gpu_mib=None if mem_rc else memory[2] / 2**20,
            free_gpu_mib=None if mem_rc else memory[1] / 2**20,
            gpu_pct=None if util_rc else util[0],
            gpu_c=self.value("nvmlDeviceGetTemperature", 0),
            gpu_w=None if power is None else power / 1000,
            pcie_gen=self.value("nvmlDeviceGetCurrPcieLinkGeneration"),
            pcie_width=self.value("nvmlDeviceGetCurrPcieLinkWidth"),
            pcie_rx_kib_s=self.value("nvmlDeviceGetPcieThroughput", 1),
            pcie_tx_kib_s=self.value("nvmlDeviceGetPcieThroughput", 0),
        )


class Monitor:
    def __init__(self, path, pid):
        self.path, self.pid = path, pid
        self.stop = threading.Event()
        self.phase = "loading"
        self.pressure = None
        self.on_pressure = None
        self.gpu_reserve = 400
        self.host_reserve = 3072
        self.error = None
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        try:
            gpu = Nvidia()
            proc = psutil.Process(self.pid)
            query = pdh.OpenQuery()
            counters = []
            pressure_samples = 0
            paging = pdh.AddCounter(query, r"\Memory\Pages Input/sec")
            pdh.CollectQueryData(query)
            with open(self.path, "x", encoding="utf8") as out:
                while not self.stop.is_set() and proc.is_running():
                    if not counters:
                        try:
                            _, instances = pdh.EnumObjectItems(
                                None, None, "GPU Process Memory", pdh.PERF_DETAIL_WIZARD
                            )
                            counters = [
                                pdh.AddCounter(
                                    query,
                                    pdh.MakeCounterPath(
                                        (
                                            None,
                                            "GPU Process Memory",
                                            name,
                                            None,
                                            0,
                                            "Shared Usage",
                                        )
                                    ),
                                )
                                for name in set(instances)
                                if name.startswith(f"pid_{self.pid}_")
                            ]
                        except Exception:
                            pass
                    shared = None
                    pdh.CollectQueryData(query)
                    if counters:
                        try:
                            shared = (
                                sum(
                                    pdh.GetFormattedCounterValue(c, pdh.PDH_FMT_LARGE)[
                                        1
                                    ]
                                    for c in counters
                                )
                                / 2**20
                            )
                        except Exception:
                            pass
                    vm = psutil.virtual_memory()
                    try:
                        pages = pdh.GetFormattedCounterValue(
                            paging, pdh.PDH_FMT_DOUBLE
                        )[1]
                    except Exception:
                        pages = None
                    row = dict(
                        time=now(),
                        phase=self.phase,
                        cpu_pct=psutil.cpu_percent(),
                        process_cpu_pct=proc.cpu_percent() / psutil.cpu_count(),
                        ram_mib=(vm.total - vm.available) / 2**20,
                        available_mib=vm.available / 2**20,
                        rss_mib=proc.memory_info().rss / 2**20,
                        private_mib=proc.memory_info().private / 2**20,
                        process_shared_gpu_mib=shared,
                        pages_input_s=pages,
                        **gpu.read(),
                    )
                    out.write(json.dumps(row) + "\n")
                    out.flush()
                    pressure_samples = (
                        pressure_samples + 1
                        if self.phase.startswith("pp")
                        and pages is not None
                        and pages > 1024
                        and vm.available < vm.total * 0.10
                        else 0
                    )
                    if (
                        vm.available < self.host_reserve * 2**20
                        or pressure_samples >= 8
                        or (
                            row["free_gpu_mib"] is not None
                            and row["free_gpu_mib"] < self.gpu_reserve
                        )
                    ):
                        self.pressure = "Desktop resource reserve reached"
                        if self.on_pressure:
                            self.on_pressure()
                            break
                    self.stop.wait(0.8)
            pdh.CloseQuery(query)
        except Exception as ex:
            self.error = repr(ex)


if __name__ == "__main__":
    path, pid, seconds = sys.argv[1:]
    mon = Monitor(path, int(pid))
    mon.phase = "monitor"
    mon.thread.start()
    mon.thread.join(float(seconds))
    mon.stop.set()
    mon.thread.join()
    if mon.error:
        sys.exit(mon.error)
