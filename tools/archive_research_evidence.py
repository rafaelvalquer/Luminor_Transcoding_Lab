"""Export compiler comparison evidence from measure_research.py."""

import argparse
import csv
from itertools import groupby
import json
from math import isfinite
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

if __package__:
    from .measure_research import compiler_trial_order
else:
    from measure_research import compiler_trial_order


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


def trial_record(directory, repeat, case, position, provenance, binary, csv_row):
    raw = read_json(directory / f"{repeat:02}-{case}.json")
    if (raw["repeat"], raw["preset_name"], raw["commit"]) != (repeat, case, provenance["commit"]):
        raise ValueError("Trial does not match the CSV and source manifest")
    build_sha = hex_string(raw["build_sha256"], r"[0-9a-f]{64}", "binary SHA-256")
    if build_sha != binary:
        raise ValueError(f"Trial binary does not match the manifest for {case}")
    if raw.get("dataset_sha256") != provenance.get("dataset_sha256"):
        raise ValueError("Trial dataset does not match the source manifest")
    config = numbers(raw["config"], CONFIG_FIELDS)
    for field, choices in CONFIG_CHOICES.items():
        value = raw["config"][field]
        if value not in choices:
            raise ValueError(f"Unsupported value in {field}")
        config[field] = value
    metrics = trial_metrics(raw["metrics"])
    for field, csv_value in csv_row.items():
        if field in METRIC_FIELDS:
            value = None if csv_value == "" else json.loads(csv_value)
            if value != metrics.get(field):
                raise ValueError(f"CSV and trial disagree on {field}")
    for field in ("calls", "workers"):
        if field in csv_row and config[field] != int(csv_row[field]):
            raise ValueError(f"CSV and trial disagree on {field}")
    result = {"repeat": repeat, "position": position, "case": case, "build_sha256": build_sha,
              "config": config, "metrics": metrics}
    if "linux_scheduler" in raw:
        result["linux_scheduler"] = scheduler_metrics(raw["linux_scheduler"])
    return result


def read_segment(directory, targets):
    manifest = read_json(directory / "manifest.json")
    if manifest["group"] != "compiler":
        raise ValueError("Only compiler comparisons can be exported")
    provenance = {
        "commit": hex_string(manifest["commit"], r"[0-9a-f]{40}", "commit"),
        "clean_tree": manifest["workspace_changes"] in ("", False, []),
        **numbers(manifest, ("seed",)),
    }
    for field in ("snapshot_sha256", "patch_sha256"):
        if field in manifest:
            provenance[field] = hex_string(manifest[field], r"[0-9a-f]{64}", field)
    for source in ("dataset", "decode_input"):
        if source in manifest:
            provenance[source + "_sha256"] = hex_string(
                manifest[source]["sha256"], r"[0-9a-f]{64}", source)
    binaries = {case: hex_string(manifest["binaries"][target], r"[0-9a-f]{64}", "binary SHA-256")
                for case, target in targets.items()}
    cases = set(targets)
    plan = manifest.get("trial_order")
    remaining = set()
    if plan:
        initial = plan["initial"]
        pattern = plan["pattern"]
        start = plan["start_repetition"]
        rounds = plan["repeat"]
        if (set(initial) != cases or len(initial) != len(cases)
                or pattern not in ("alternating", "balanced")
                or type(start) is not int or type(rounds) is not int or min(start, rounds) < 1):
            raise ValueError("Invalid trial order in the manifest")
        remaining.update(range(start, start + rounds))
        plan = {"initial": initial, "pattern": pattern, "start_repetition": start, "repeat": rounds}
    trials = []
    omitted = []
    previous = 0
    with (directory / "metrics.csv").open(encoding="utf-8", newline="") as stream:
        groups = groupby(csv.DictReader(stream), key=lambda row: int(row["repetition"]))
        for repeat, group in groups:
            rows = list(group)
            sequence = [row["case"] for row in rows]
            if repeat <= previous or (plan and repeat not in remaining):
                raise ValueError("Unexpected round in CSV")
            previous = repeat
            if not set(sequence) <= cases or len(sequence) != len(set(sequence)):
                raise ValueError("Unexpected or duplicate case in a round")
            if plan and sequence != compiler_trial_order(initial, repeat, pattern)[:len(sequence)]:
                raise ValueError(f"CSV does not follow the trial order in round {repeat}")
            remaining.discard(repeat)
            if set(sequence) != cases:
                omitted.append(repeat)
                continue
            for position, row in enumerate(rows, 1):
                case = row["case"]
                trials.append(trial_record(directory, repeat, case, position, provenance, binaries[case], row))
    return provenance, plan, trials, omitted + sorted(remaining)


def export(directories, targets, expected_rounds=None):
    reference = None
    trials = {}
    omitted = set()
    binaries = {}
    configs = {}
    common = None
    plans = []
    order = None
    for directory in directories:
        provenance, plan, records, incomplete = read_segment(directory, targets)
        if reference is not None and reference != provenance:
            raise ValueError("Segments use different source, corpus or seed")
        reference = provenance
        if plan:
            plans.append(plan)
            signature = (plan["pattern"], plan["initial"])
            if order is not None and order != signature:
                raise ValueError("Trial order changed across segments")
            order = signature
        omitted.update(incomplete)
        for record in records:
            key = (record["repeat"], record["position"])
            if key in trials:
                raise ValueError("Segments overlap on completed rounds")
            case = record["case"]
            binary = record["build_sha256"]
            if binaries.setdefault(case, binary) != binary:
                raise ValueError(f"Binary changed across trials for {case}")
            config = record["config"]
            if configs.setdefault(case, config) != config:
                raise ValueError(f"Configuration changed across trials for {case}")
            metrics = record["metrics"]
            fingerprint = metrics["corpus_fnv1a64"]
            affinity = tuple((worker["pinned"], worker["cpu_id"]) for worker in metrics["workers"])
            if common is not None and common != (fingerprint, affinity):
                raise ValueError("Corpus fingerprint or CPU assignment changed across trials")
            common = (fingerprint, affinity)
            trials[key] = record
    if not trials:
        raise ValueError("No complete rounds")
    completed = {key[0] for key in trials}
    incomplete = omitted - completed
    if expected_rounds is not None:
        if len(plans) != len(directories) or incomplete or completed != set(range(1, expected_rounds + 1)):
            raise ValueError("Evidence does not cover every planned round")
        reference_config = next(iter(configs.values()))
        if any(config != reference_config for config in configs.values()):
            raise ValueError("Cases use different comparison settings")
    return {"schema": 1, "provenance": reference, "binaries": binaries,
            "plans": plans,
            "trials": [trials[key] for key in sorted(trials)],
            "incomplete_rounds": sorted(incomplete)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("segments", type=Path, nargs="+", help="Run directories with manifest and metrics CSV")
    parser.add_argument("--case", action="append", required=True,
                        help="Public preset name, optionally preset=executable, repeat for every arm")
    parser.add_argument("--expected-rounds", type=int, help="Require a recorded plan and complete rounds 1 to N")
    parser.add_argument("--output", type=Path, required=True, help="New output ZIP")
    args = parser.parse_args()
    targets = {}
    for entry in args.case:
        case, _, target = entry.partition("=")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", case) or case in targets:
            parser.error("Supply distinct public preset names")
        targets[case] = target or f"lab-{case.removesuffix('-control')}"
    if len(targets) < 2 or (args.expected_rounds is not None and args.expected_rounds < 1):
        parser.error("Supply at least two presets and a positive expected round count when specified")
    try:
        evidence = export(args.segments, targets, args.expected_rounds)
        with ZipFile(args.output, "x", compression=ZIP_DEFLATED) as archive:
            archive.writestr("trials.json", json.dumps(evidence, indent=2, allow_nan=False) + "\n")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
