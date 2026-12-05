"""Execute and capture a Linux experiment in an isolated source tree."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
from uuid import uuid4

if __package__:
    from .compiler_matrix import UBSAN_FAMILIES, WRAP_PAIRS_FAMILY
    from .measure_research import cases as research_cases
else:
    from compiler_matrix import UBSAN_FAMILIES, WRAP_PAIRS_FAMILY
    from measure_research import cases as research_cases

VALIDATION_TARGETS = (
    "lab-baseline", "lab-candidate", "lab-profile", "lab-candidate-profile",
    "simd-test", "cpu-topology-test",
)


def discover(output):
    commands = {
        "host": ["hostname"],
        "kernel": ["uname", "-srm"],
        "cpu": ["lscpu"],
        "topology": ["lscpu", "-e"],
        "affinity": ["taskset", "-pc", str(os.getpid())],
        "memory": ["free", "-h"],
        "disk": ["df", "-h", "."],
        "load": ["uptime"],
        "services": ["systemctl", "--no-pager", "--type=service", "--state=running", "--plain", "--no-legend"],
        "steal": ["head", "-n", "1", "/proc/stat"],
        "gcc": ["gcc", "--version"],
        "g++": ["g++", "--version"],
        "clang": ["clang", "--version"],
        "cmake": ["cmake", "--version"],
        "ninja": ["ninja", "--version"],
        "python": ["python3", "--version"],
        "perf": ["perf", "--version"],
    }
    report = {}
    for name, args in commands.items():
        try:
            process = subprocess.run(args, capture_output=True, text=True, check=False)
            report[name] = {"exit_code": process.returncode, "output": process.stdout,
                            "error": process.stderr}
        except FileNotFoundError:
            report[name] = {"error": f"{args[0]} not found"}
    for name in ("etc/os-release", "proc/self/cgroup", "proc/pressure/cpu"):
        path = Path("/") / name
        if path.is_file():
            report[name] = path.read_text(encoding="utf-8")
    cgroup_root = Path("/sys/fs/cgroup")
    cgroup_config = {}
    cgroup = report.get("proc/self/cgroup", "")
    unified = next((line[3:] for line in cgroup.splitlines() if line.startswith("0::")), "/")
    current = cgroup_root / unified.lstrip("/")
    for directory in (current, *current.parents):
        if not directory.is_relative_to(cgroup_root):
            break
        for entry in ("cpu.max", "cpu.stat", "cpuset.cpus.effective", "memory.max", "memory.events"):
            path = directory / entry
            if path.is_file():
                cgroup_config[str(path.relative_to(cgroup_root))] = path.read_text(encoding="utf-8").strip()
    report["cgroup_v2"] = cgroup_config
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def record(command, output, *, error=None, env=None, check=True, payload=None):
    print("+", *command, flush=True)
    with output.open("w", encoding="utf-8") as stream:
        if error is None:
            result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, env=env, input=payload)
        else:
            with error.open("w", encoding="utf-8") as diagnostics:
                result = subprocess.run(command, stdout=stream, stderr=diagnostics, env=env)
    if check and result.returncode:
        raise subprocess.CalledProcessError(result.returncode, command)
    return result.returncode


def result_from_stream(path):
    results = []
    for line in path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if isinstance(event, dict) and event.get("type") == "result":
            results.append({key: value for key, value in event.items() if key != "type"})
    if len(results) != 1:
        raise ValueError(f"expected one benchmark result in {path}")
    return results[0]


def store_result(args, item, payload, output, validate, machine, version, metadata, binary_hash):
    raw = {}
    for key, value in zip(item["args"][::2], item["args"][1::2]):
        key = key.removeprefix("--")
        if key in ("calls", "workers", "seconds", "warmup", "ptime", "batch", "seed", "numa", "scheduler-work"):
            value = int(value)
        if key in ("checksum", "telemetry"):
            value = value == "1"
        if key == "affinity":
            key = "affinity_policy"
            value = {"0": "none", "1": "logical"}.get(value, value)
        raw[key.replace("-", "_")] = value
    if raw.get("wav"):
        raw["wav"] = Path(raw["wav"]).name
    raw["engines"] = ["baseline"]
    raw["profile"] = item["target"] in ("lab-profile", "lab-candidate-profile")
    config = validate(raw)
    config.pop("engines")
    backend = raw.get("backend", "baseline")
    name = item["target"].removeprefix("lab-")
    engine = backend if name in ("baseline", "candidate", "profile", "candidate-profile") else name
    if name in ("o2", "native", "novec", "lto", "pgo"):
        engine = f"baseline-{name}"
    if name.startswith("candidate-") and name != "candidate-profile":
        engine = f"{backend}@{name}"
    result = {
        "id": uuid4().hex,
        "run_id": args.run_id or output.name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": version,
        "environment": args.environment,
        "commit": metadata.get("git_head"),
        "snapshot_sha256": metadata.get("snapshot_sha256"),
        "dataset_sha256": metadata.get("dataset_sha256") if config["audio"] == "wav" else None,
        "binary_sha256": binary_hash,
        "preset_name": item["label"],
        "engine": engine,
        "calls": config["calls"],
        "repeat": item.get("repeat", 1),
        "config": config,
        "machine": machine,
        "metrics": payload,
    }
    result["sustainable"] = (
        not config["profile"] and config["mode"] == "realtime" and config["pipeline"] == "full"
        and payload["missing"] == 0 and payload["late"] == 0 and payload["cpu_percent_workers"] <= 85
        and all(worker["cpu_percent"] <= 85 and (not config["affinity"] or worker.get("pinned"))
                for worker in payload["workers"])
    )
    (output / f"{item['label']}.record.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_plan(path, allowed_targets):
    plan = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(plan, list):
        raise ValueError("benchmark plan must be an array")
    labels = set()
    for item in plan:
        label = item["label"]
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", label) or label in labels:
            raise ValueError(f"invalid or duplicated benchmark label: {label!r}")
        labels.add(label)
        if item["target"] not in allowed_targets:
            raise ValueError(f"target must be included in the build: {item['target']!r}")
        case_args = item["args"]
        if (not isinstance(case_args, list) or len(case_args) % 2
                or not all(isinstance(arg, str) for arg in case_args)
                or not all(key.startswith("--") for key in case_args[::2])):
            raise ValueError(f"{label}: benchmark args must be option/value pairs")
    return plan


def run_matrix(args, source, output, cc, cxx, env):
    decoder_prefixes = ("decoder-batch-", "postfilter-residual-", WRAP_PAIRS_FAMILY)
    if (args.matrix_benchmark and args.family and all(f.startswith(decoder_prefixes) for f in args.family)
            and not set(args.matrix_direction or ()).intersection({"decode", "both"})):
        raise ValueError("Decoder-only benchmarks require --matrix-direction decode or both")
    work = source / "build" / "compiler-matrix"
    flags = ["--work-dir", str(work), "--jobs", str(args.jobs), "--cc", cc, "--cxx", cxx,
             "--train-seconds", str(args.train_seconds)]
    for family in args.family:
        flags.extend(["--family", family])
    for variant in args.variant:
        flags.extend(["--variant", variant])
    if args.source_metadata:
        flags.extend(["--source-metadata", str(args.source_metadata)])
    if args.training_wav:
        flags.extend(["--training-wav", str(args.training_wav)])
    if args.sanitizers:
        if not args.family or set(args.family) - set(UBSAN_FAMILIES):
            raise ValueError("--matrix --sanitizers requires fixed-wrap-derived families")
        flags.append("--fixed-wrap-ubsan")
    try:
        record(["python3", "tools/compiler_matrix.py", *flags], output / "compiler-matrix.log", env=env)
        if args.matrix_benchmark:
            build = work / "build"
            record(["cmake", "--build", str(build), "--target", "lab-baseline", "--parallel", str(args.jobs)],
                   output / "matrix-benchmark-runner.log", env=env)
            command = ["python3", "tools/measure_research.py", "compiler", "--build-dir", str(build),
                       "--environment", args.environment, "--output", str(output),
                       "--repeat", str(args.matrix_benchmark), "--seconds", str(args.matrix_seconds),
                       "--warmup", str(args.matrix_warmup)]
            if args.source_metadata:
                command.extend(["--source-metadata", str(args.source_metadata)])
            if args.matrix_wav:
                command.extend(["--wav", str(args.matrix_wav), "--wav-spread"])
            manifest = json.loads((work / "manifest.json").read_text(encoding="utf-8"))
            available, _ = research_cases("compiler", {})
            selected = []
            for key, result in manifest["validation"].items():
                kind, mode = key.split("/", 1)
                if (not result.get("passed") or mode != "baseline" or not result.get("pitch_simd_executed", True)
                        or not result.get("decoder_simd_executed", True)):
                    continue
                if kind == "fixed-wrap-o3":
                    kind = "fixed-wrap"
                if kind == "baseline-native" or kind == "baseline-lto":
                    kind += "-control"
                if kind in available:
                    selected.append(kind)
            if not selected:
                raise ValueError("No validated builds match the paired compiler benchmark")
            def command_for(direction):
                cases = [case for case in selected
                         if direction in {"decode", "both"} or not case.startswith(decoder_prefixes)]
                if not cases:
                    raise ValueError(f"No validated builds match the {direction} benchmark")
                return [*command, *(part for case in cases for part in ("--case", case))]

            if args.matrix_workers:
                for workers in dict.fromkeys(args.matrix_workers):
                    for direction in dict.fromkeys(args.matrix_direction or ["encode"]):
                        placement = f"{workers}w-{direction}"
                        record([*command_for(direction), "--matrix-workers", str(workers), "--direction", direction,
                                "--output", str(output / placement)],
                               output / f"matrix-benchmark-{placement}.log", env=env)
            elif args.matrix_direction:
                for direction in dict.fromkeys(args.matrix_direction):
                    record([*command_for(direction), "--direction", direction, "--output", str(output / direction)],
                           output / f"matrix-benchmark-{direction}.log", env=env)
            else:
                record(command_for("encode"), output / "matrix-benchmark.log", env=env)
    finally:
        if work.is_dir():
            artifacts = output / "matrix"
            artifacts.mkdir()
            for path in work.iterdir():
                if path.suffix in (".json", ".log", ".trace", ".wav") and path.is_file():
                    shutil.copyfile(path, artifacts / path.name)
            profiles = work / "profiles"
            if profiles.is_dir():
                # GCC encodes absolute object paths in .gcda names. The archive
                # preserves them on hosts with shorter individual path limits.
                with tarfile.open(artifacts / "profiles.tar.gz", "x:gz") as archive:
                    archive.add(profiles, arcname="profiles")


def run(args, output):
    source = Path(__file__).resolve().parents[1]
    os.chdir(source)
    build = source / "build"
    env = os.environ.copy()
    if args.toolchain:
        toolchain = source.parent / "toolchain"
        setup = (source / "tools" / "aws_toolchain.sh").read_text(encoding="utf-8")
        record(["bash", "-s", "--", str(toolchain)], output / "toolchain.log", payload=setup.encode("utf-8"))
        shutil.copyfile(toolchain / "packages" / "checksums.sha256", output / "toolchain-packages.sha256")
        env["PATH"] = f"{toolchain / 'bin'}{os.pathsep}{env['PATH']}"
        os.environ["PATH"] = env["PATH"]
        discover(output / "environment-toolchain.json")

    if args.itu_archive:
        families = tuple(dict.fromkeys(["fixed-wrap", *(args.family or ["phi-fused"])]))
        if set(families) - set(UBSAN_FAMILIES):
            raise ValueError("Annex A screening requires fixed-wrap-derived families")
        variants = args.variant or ["o3"]
        if len(variants) != 1 or variants[0] not in ("o3", "native-lto"):
            raise ValueError("Annex A screening requires one variant, o3 or native-lto")
        annex_variant = variants[0]
        targets = ["itu-annex-a-baseline", *(f"itu-annex-a-{family}-{annex_variant}" for family in families)]
    elif args.soa:
        targets = ['lab-baseline', 'lab-baseline-lto', 'lab-candidate-native-lto',
                   'codec-trace-baseline', 'codec-trace-candidate-native-lto']
    elif args.process_topology or args.scheduler:
        targets = ["lab-baseline"]
    else:
        targets = args.targets or list(VALIDATION_TARGETS)
    if not (args.itu_archive or args.process_topology or args.scheduler or args.soa or args.skip_validation
            or set(VALIDATION_TARGETS) <= set(targets)):
        raise ValueError("validation requires the default build targets in --targets")
    plan = validate_plan(args.plan, set(targets)) if args.plan else []
    if args.smoke:
        if "lab-baseline" not in targets:
            raise ValueError("smoke requires lab-baseline")
        plan = [{"label": "smoke", "target": "lab-baseline", "args": ["--mode", "realtime",
                 "--calls", "1", "--workers", "1", "--seconds", "1", "--warmup", "0"]}]
    cc, cxx = ("gcc", "g++") if args.compiler == "gcc" else ("clang", "clang++")
    record(["python3", "tools/prepare.py"], output / "prepare.log", env=env)
    if args.matrix:
        run_matrix(args, source, output, cc, cxx, env)
        return
    config = ["cmake", "-S", ".", "-B", str(build), "-G", "Ninja",
              f"-DCMAKE_BUILD_TYPE={args.config}", f"-DCMAKE_C_COMPILER={cc}",
              f"-DCMAKE_CXX_COMPILER={cxx}", "-DLAB_BUILD_RESEARCH_MATRIX=ON",
              "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"]
    if args.sanitizers and args.itu_archive:
        config.append("-DLAB_RESEARCH_FIXED_WRAP_UBSAN=ON")
    elif args.sanitizers:
        flags = "-fsanitize=address,undefined -fno-omit-frame-pointer"
        config.extend([f"-DCMAKE_C_FLAGS={flags}", f"-DCMAKE_CXX_FLAGS={flags}"])
    config.extend(args.cmake_arg)
    record(config, output / "configure.log", env=env)
    for filename in ("CMakeCache.txt", "compile_commands.json"):
        shutil.copyfile(build / filename, output / filename)
    record(["cmake", "--build", str(build), "--parallel", str(args.jobs), "--target", *targets],
           output / "build.log", env=env)

    binaries = {name: build / "bin" / name for name in targets}
    if args.soa:
        for backend, target in [('baseline', 'codec-trace-baseline'), ('avx2-soa', 'codec-trace-candidate-native-lto')]:
            record([str(binaries[target]), backend, str(output / f'{backend}.trace')],
                   output / f'{backend}-trace.log', env=env)
        if (output / 'baseline.trace').read_bytes() != (output / 'avx2-soa.trace').read_bytes():
            raise ValueError('Persistent SoA failed the byte-for-byte codec trace')
        command = ['python3', 'tools/measure_research.py', 'soa', '--build-dir', str(build),
                   '--environment', args.environment, '--output', str(output), '--soa-control', 'lab-baseline-lto',
                   '--repeat', str(args.soa_repeats), '--seconds', '2']
        if args.source_metadata:
            command.extend(['--source-metadata', str(args.source_metadata)])
        record(command, output / 'soa.log', env=env)
        return
    if args.scheduler:
        command = ["python3", "tools/measure_research.py", "scheduler", "--build-dir", str(build),
                   "--environment", args.environment, "--output", str(output),
                   "--repeat", str(args.scheduler_repeats)]
        if args.source_metadata:
            command.extend(["--source-metadata", str(args.source_metadata)])
        record(command, output / "scheduler.log", env=env)
        return
    if args.process_topology:
        command = ["python3", "tools/measure_process_topology.py", str(binaries["lab-baseline"]),
                   "--output", str(output), "--repeat", str(args.topology_repeats)]
        if args.source_metadata:
            command.extend(["--source-metadata", str(args.source_metadata)])
        record(command, output / "process-topology.log", env=env)
        return
    if args.itu_archive:
        command = ["python3", "tools/itu_annex_a.py", str(args.itu_archive),
                   "--report", str(output / "itu-annex-a.json")]
        for target, binary in binaries.items():
            name = target.removeprefix("itu-annex-a-").removesuffix(f"-{annex_variant}")
            command.extend(["--engine", f"{name}={binary}"])
        record(command, output / "itu-annex-a.log", env=env)
        return
    if not args.skip_validation:
        record(["ctest", "--test-dir", str(build), "--output-on-failure"], output / "ctest.log", env=env)
        record(["python3", "tools/verify.py"], output / "verify.log", env=env)
        validation = build / "validation.json"
        shutil.copyfile(validation, output / "validation.json")
        if json.loads(validation.read_text(encoding="utf-8"))["status"] != "passed":
            raise ValueError("full differential validation did not pass")
        record(["python3", "-m", "unittest", "discover", "-s", "tests", "-v"],
               output / "python-tests.log", env=env)

    manifest = {
        "compiler": args.compiler,
        "config": args.config,
        "configure": config,
        "jobs": args.jobs,
        "validation_requested": not args.skip_validation,
        "smoke": args.smoke,
        "screening": args.screening,
        "plan": plan,
        "binary_sha256": {name: file_hash(path) for name, path in binaries.items()},
    }
    (output / "run.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    publish_history = plan and not (args.smoke or args.screening)
    if publish_history:
        sys.path.insert(0, str(source))
        from presets import VERSION
        from server import info, validate
        machine = info()
        machine["environment_report"] = "environment-before.json"
        metadata = json.loads(args.source_metadata.read_text(encoding="utf-8")) if args.source_metadata else {}

    rows = []
    for item in plan:
        label = item["label"]
        command = [str(binaries[item["target"]]), *item["args"]]
        raw = output / f"{label}.stdout.txt"
        record(command, raw, error=output / f"{label}.log", env=env)
        if item["target"].startswith("lab-"):
            payload = result_from_stream(raw)
        else:
            payload = json.loads(raw.read_text(encoding="utf-8"))
        (output / f"{label}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        if isinstance(payload, dict):
            summary = {key: value for key, value in payload.items() if not isinstance(value, (list, dict))}
            rows.append({"experiment": label, "target": item["target"], **summary})
            if publish_history:
                store_result(args, item, payload, output, validate, machine, VERSION, metadata,
                             manifest["binary_sha256"][item["target"]])
        if args.perf:
            log = output / f"{label}.perf.log"
            if shutil.which("perf"):
                record(["perf", "stat", "-x", ",", "-o", str(output / f"{label}.perf.csv"), "--", *command],
                       log, env=env, check=False)
            else:
                log.write_text("perf not available\n", encoding="utf-8")
    if rows:
        fields = list(dict.fromkeys(key for row in rows for key in row))
        with (output / "summary.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fields)
            writer.writeheader()
            writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--discover", action="store_true")
    parser.add_argument("--toolchain", action="store_true")
    parser.add_argument("--compiler", choices=("gcc", "clang"), default="gcc")
    parser.add_argument("--config", choices=("Release", "Debug", "RelWithDebInfo"), default="Release")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--environment", default="local")
    parser.add_argument("--run-id")
    parser.add_argument("--screening", action="store_true",
                        help="keep CPU-limited trial results out of the standard performance history")
    parser.add_argument("--targets", nargs="+")
    parser.add_argument("--cmake-arg", action="append", default=[])
    parser.add_argument("--skip-validation", action="store_true")
    parser.add_argument("--sanitizers", action="store_true")
    parser.add_argument("--perf", action="store_true")
    plan = parser.add_mutually_exclusive_group()
    plan.add_argument("--smoke", action="store_true")
    plan.add_argument("--plan", type=lambda value: Path(value).resolve())
    plan.add_argument("--matrix", action="store_true")
    plan.add_argument("--itu-archive", type=Path)
    plan.add_argument("--process-topology", action="store_true")
    plan.add_argument("--scheduler", action="store_true")
    plan.add_argument("--soa", action="store_true")
    parser.add_argument("--topology-repeats", type=int, default=3)
    parser.add_argument("--scheduler-repeats", type=int, default=3)
    parser.add_argument("--soa-repeats", type=int, default=3)
    parser.add_argument("--family", action="append", default=[])
    parser.add_argument("--variant", action="append", default=[])
    parser.add_argument("--train-seconds", type=int, default=3)
    parser.add_argument("--matrix-benchmark", type=int, default=0, metavar="REPEATS",
                        help="measure validated baseline configurations after compiling the matrix")
    parser.add_argument("--matrix-direction", action="append", choices=("encode", "decode", "both"),
                        help="run the matrix benchmark separately for each selected direction")
    parser.add_argument("--matrix-seconds", type=int, default=2)
    parser.add_argument("--matrix-warmup", type=int, default=1)
    parser.add_argument("--matrix-workers", type=int, action="append", choices=(1, 2),
                        help="measure one physical worker or two SMT siblings in separate series")
    parser.add_argument("--matrix-wav", type=Path, help="voice evaluation WAV for the paired matrix benchmark")
    parser.add_argument("--source-metadata", type=lambda value: Path(value).resolve())
    parser.add_argument("--training-wav", type=lambda value: Path(value).resolve())
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if args.matrix_benchmark and (not args.matrix or args.matrix_benchmark < 0):
        parser.error("--matrix-benchmark requires --matrix and a positive repetition count")
    if not 1 <= args.matrix_seconds <= 3600 or not 0 <= args.matrix_warmup <= 120:
        parser.error("Invalid matrix measurement duration or warm-up")
    if args.matrix_direction and not args.matrix_benchmark:
        parser.error("--matrix-direction requires --matrix-benchmark")
    if args.matrix_wav and not args.matrix_benchmark:
        parser.error("--matrix-wav requires --matrix-benchmark")
    if args.matrix_workers and not args.matrix_benchmark:
        parser.error("--matrix-workers requires --matrix-benchmark")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    discover(output / "environment-before.json")
    if not args.discover:
        try:
            run(args, output)
        finally:
            discover(output / "environment-after.json")


if __name__ == "__main__":
    main()
