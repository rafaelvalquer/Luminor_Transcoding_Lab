"""Export compiler comparison evidence from measure_research.py."""

import argparse
import csv
from itertools import groupby
import json
from math import isfinite
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile


CONFIG_FIELDS = (
    "calls workers seconds warmup ptime batch seed wav_spread checksum telemetry "
    "spread_worker_phases"
).split()
METRIC_FIELDS = (
    "metrics_schema encodes decodes frames packets expected_packets late missing missing_frames "
    "drain_packets cpu_seconds cpu_percent_workers fps equivalent_calls cpu_us_per_frame "
    "p50_ms p95_ms p99_ms p999_ms queue_p99_ms service_p99_ms wake_p99_ms latency_overflow "
    "measurement_wall_seconds admission_seconds max_ms batch_mean timer_fallbacks "
    "decoder_batches decoder_full_batches decoder_simd_batches decoder_simd_frames "
    "decoder_scalar_batches decoder_cached_history_hits decoder_simd_frame_share"
).split()
CONFIG_CHOICES = {
    "direction": {"encode", "decode", "both"},
    "mode": {"throughput", "realtime"},
    "law": {"pcma", "pcmu"},
    "traffic": {"aligned", "staggered"},
    "audio": {"silence", "synthetic", "wav"},
    "affinity": {"none", "physical", "smt"},
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def numbers(values, keys):
    result = {}
    for key in keys:
        if key in values:
            value = values[key]
            if value is not None and type(value) not in (bool, int, float):
                raise ValueError(f"Non-numeric value in {key}")
            if type(value) is float and not isfinite(value):
                raise ValueError(f"Non-finite value in {key}")
            result[key] = value
    return result


def hex_string(value, pattern, label):
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise ValueError(f"Invalid {label}")
    return value


def trial_metrics(raw):
    metrics = numbers(raw, METRIC_FIELDS)
    for key in ("checksum", "corpus_fnv1a64"):
        value = raw.get(key)
        metrics[key] = None if value is None else hex_string(value, r"[0-9a-f]{1,16}", key)
    metrics["workers"] = []
    for worker in raw["workers"]:
        row = numbers(worker, ("id", "cpu_percent", "frames", "pinned", "worker_phase_offset_us"))
        cpu = worker["cpu_id"]
        if cpu is not None and re.fullmatch(r"[0-9]+(?::[0-9]+)?", cpu) is None:
            raise ValueError("Invalid CPU ID")
        row["cpu_id"] = cpu
        metrics["workers"].append(row)
    return metrics


def scheduler_metrics(raw):
    return {
        **numbers(raw, ("host_cpu_ticks_per_second",)),
        "pinned_host_cpus": {
            cpu: numbers(ticks, ("steal_ticks", "total_ticks"))
            for cpu, ticks in raw["pinned_host_cpus"].items()
            if re.fullmatch(r"[0-9]+", cpu)
        },
        "host_pressure_us": numbers(raw["host_pressure_us"], ("some", "full")),
        # Snapshot walks from the launch scope to the root. Its names can contain host paths.
        "launch_cgroups": [
            numbers(scope, ("nr_periods", "nr_throttled", "throttled_usec", "usage_usec"))
            for scope in raw["launch_cgroups"].values()
        ],
    }


def trial_record(directory, repeat, case, position, provenance, binaries):
    raw = read_json(directory / f"{repeat:02}-{case}.json")
    if (raw["repeat"], raw["preset_name"], raw["commit"]) != (repeat, case, provenance["commit"]):
        raise ValueError("Trial does not match the CSV and source manifest")
    build_sha = hex_string(raw["build_sha256"], r"[0-9a-f]{64}", "binary SHA-256")
    if build_sha not in binaries:
        raise ValueError("Trial binary does not appear in the manifest")
    if raw.get("dataset_sha256") != provenance.get("dataset_sha256"):
        raise ValueError("Trial dataset does not match the source manifest")
    config = numbers(raw["config"], CONFIG_FIELDS)
    for field, choices in CONFIG_CHOICES.items():
        value = raw["config"][field]
        if value not in choices:
            raise ValueError(f"Unsupported value in {field}")
        config[field] = value
    result = {"repeat": repeat, "position": position, "case": case, "build_sha256": build_sha,
              "config": config, "metrics": trial_metrics(raw["metrics"])}
    if "linux_scheduler" in raw:
        result["linux_scheduler"] = scheduler_metrics(raw["linux_scheduler"])
    return result


def read_segment(directory, cases):
    manifest = read_json(directory / "manifest.json")
    if manifest["group"] != "compiler":
        raise ValueError("Only compiler comparisons can be exported")
    provenance = {
        "commit": hex_string(manifest["commit"], r"[0-9a-f]{40}", "commit"),
        "clean_tree": manifest["workspace_changes"] == "",
        **numbers(manifest, ("seed",)),
    }
    for field in ("snapshot_sha256", "patch_sha256"):
        if field in manifest:
            provenance[field] = hex_string(manifest[field], r"[0-9a-f]{64}", field)
    for source in ("dataset", "decode_input"):
        if source in manifest:
            provenance[source + "_sha256"] = hex_string(
                manifest[source]["sha256"], r"[0-9a-f]{64}", source)
    binaries = set(manifest["binaries"].values())
    trials = []
    omitted = []
    with (directory / "metrics.csv").open(encoding="utf-8", newline="") as stream:
        groups = groupby(csv.DictReader(stream), key=lambda row: int(row["repetition"]))
        for repeat, group in groups:
            sequence = [row["case"] for row in group]
            if not set(sequence) <= cases or len(sequence) != len(set(sequence)):
                raise ValueError("Unexpected or duplicate case in a round")
            if set(sequence) != cases:
                omitted.append(repeat)
                continue
            trials.extend(trial_record(directory, repeat, case, position, provenance, binaries)
                          for position, case in enumerate(sequence, 1))
    return provenance, trials, omitted


def export(directories, cases):
    reference = None
    trials = {}
    omitted = set()
    binaries = {}
    for directory in directories:
        provenance, records, incomplete = read_segment(directory, cases)
        if reference is not None and reference != provenance:
            raise ValueError("Segments use different source, corpus or seed")
        reference = provenance
        omitted.update(incomplete)
        for record in records:
            key = (record["repeat"], record["position"])
            if key in trials:
                raise ValueError("Segments overlap on completed rounds")
            case = record["case"]
            binary = record["build_sha256"]
            if binaries.setdefault(case, binary) != binary:
                raise ValueError(f"Binary changed across trials for {case}")
            trials[key] = record
    if not trials:
        raise ValueError("No complete rounds")
    return {"schema": 1, "provenance": reference, "binaries": binaries,
            "trials": [trials[key] for key in sorted(trials)],
            "incomplete_rounds": sorted(omitted - {key[0] for key in trials})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("segments", type=Path, nargs="+", help="Run directories with manifest and metrics CSV")
    parser.add_argument("--case", action="append", required=True, help="Public preset name, repeat for every arm")
    parser.add_argument("--output", type=Path, required=True, help="New output ZIP")
    args = parser.parse_args()
    if len(set(args.case)) < 2 or any(not re.fullmatch(r"[a-z0-9][a-z0-9-]*", case) for case in args.case):
        parser.error("Supply at least two valid public preset names")
    try:
        evidence = export(args.segments, set(args.case))
        with ZipFile(args.output, "x", compression=ZIP_DEFLATED) as archive:
            archive.writestr("trials.json", json.dumps(evidence, indent=2, allow_nan=False) + "\n")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
