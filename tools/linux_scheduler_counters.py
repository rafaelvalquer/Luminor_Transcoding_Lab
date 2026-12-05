"""Capture Linux scheduling counters around an isolated lab trial."""

import os
from pathlib import Path
import sys


def read_fields(path):
    try:
        return path.read_text(encoding="ascii").splitlines()
    except OSError:
        return []


def snapshot():
    if sys.platform != "linux":
        return None
    cpu_times = {}
    for line in read_fields(Path("/proc/stat")):
        label, *values = line.split()
        if label.startswith("cpu") and label[3:].isdigit():
            cpu_times[label[3:]] = list(map(int, values[:8]))
    pressure = {}
    for line in read_fields(Path("/proc/pressure/cpu")):
        category, *fields = line.split()
        totals = [int(field[6:]) for field in fields if field.startswith("total=")]
        if totals:
            pressure[category] = totals[0]
    scopes = {}
    root = Path("/sys/fs/cgroup")
    for line in read_fields(Path("/proc/self/cgroup")):
        if not line.startswith("0::/"):
            continue
        current = (root / line[4:]).resolve()
        if not current.is_relative_to(root):
            break
        for scope in (current, *current.parents):
            rows = read_fields(scope / "cpu.stat")
            if rows:
                scopes[str(scope.relative_to(root))] = {key: int(value) for key, value in map(str.split, rows)}
            if scope == root:
                break
    return {"cpus": cpu_times, "pressure_us": pressure, "cgroups": scopes}


def trial_delta(before, after, cpu_ids):
    counters = {}
    for cpu in cpu_ids:
        if cpu in before["cpus"] and cpu in after["cpus"]:
            ticks = [new - old for old, new in zip(before["cpus"][cpu], after["cpus"][cpu], strict=True)]
            counters[cpu] = {"steal_ticks": ticks[7], "total_ticks": sum(ticks)}
    pressure = {category: total - before["pressure_us"][category]
                for category, total in after["pressure_us"].items() if category in before["pressure_us"]}
    scopes = {}
    for name, old in before["cgroups"].items():
        new = after["cgroups"].get(name, {})
        fields = ("nr_periods", "nr_throttled", "throttled_usec", "usage_usec")
        scopes[name] = {field: new[field] - old[field] for field in fields if field in old and field in new}
    return {"host_cpu_ticks_per_second": os.sysconf("SC_CLK_TCK"), "pinned_host_cpus": counters,
            "host_pressure_us": pressure, "launch_cgroups": scopes}
