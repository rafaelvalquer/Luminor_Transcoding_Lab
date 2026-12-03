"""Run the same Linux lab in Docker Desktop or a dedicated SSH run directory."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shlex
import subprocess
import tarfile
from uuid import uuid4

if __package__:
    from .linux_lab import file_hash
else:
    from linux_lab import file_hash


ROOT = Path(__file__).resolve().parents[1]
IMAGE = "luminor-transcoding-lab:debian13"
SSH_OPTIONS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes"]
SOURCE_DIRS = {"cmake", "docker", "native", "tests", "tools", "web"}
SOURCE_FILES = {"CMakeLists.txt", "export_results.py", "presets.py", "server.py"}


def command(args, **kwargs):
    print("+", *args, flush=True)
    return subprocess.run(args, cwd=ROOT, **kwargs)


def git_output(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8")


def snapshot(output, plan, dataset, training_dataset, itu_archive=None):
    archive = output / "source.tar.gz"
    dependencies = ROOT / "vendor" / "bcg729.zip"
    if not dependencies.is_file():
        command(["python", "tools/prepare.py"], check=True)
    files = git_output("ls-files", "-c", "-o", "--exclude-standard", "-z").split("\0")
    with tarfile.open(archive, "x:gz") as bundle:
        for name in sorted(set(files) - {""}):
            relative = Path(name)
            if relative.parts[0] not in SOURCE_DIRS and name not in SOURCE_FILES:
                continue
            path = ROOT / relative
            if path.is_file() and not path.is_symlink():
                bundle.add(path, arcname=name, recursive=False)
        bundle.add(dependencies, arcname="vendor/bcg729.zip")
        if plan:
            bundle.add(plan, arcname="research-plan.json")
        if dataset:
            bundle.add(dataset, arcname="datasets/input.wav")
        if training_dataset:
            bundle.add(training_dataset, arcname="datasets/pgo-training.wav")
        if itu_archive:
            bundle.add(itu_archive, arcname="datasets/itu-g729-2012.zip")
    metadata = {
        "git_head": git_output("rev-parse", "HEAD").strip(),
        "git_status": git_output("status", "--porcelain=v1").splitlines(),
        "snapshot_sha256": file_hash(archive),
        "bcg729_archive_sha256": file_hash(dependencies),
        "dataset_sha256": file_hash(dataset) if dataset else None,
        "training_dataset_sha256": file_hash(training_dataset) if training_dataset else None,
        "itu_archive_sha256": file_hash(itu_archive) if itu_archive else None,
    }
    return archive, metadata


def docker_run(args, archive, lab_args):
    image_present = command(["docker", "image", "inspect", "--format", "{{.Id}}", args.image],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if args.rebuild_image or not image_present:
        build_command = ["docker", "build", "--tag", args.image, "--build-arg",
                         f"DEBIAN_BASE={args.base_image}", "docker"]
        with (archive.parent / "docker-image-build.log").open("w", encoding="utf-8") as log:
            command(build_command, stdout=log, stderr=subprocess.STDOUT, check=True)
    result = command(["docker", "image", "inspect", args.image],
                     stdout=subprocess.PIPE, text=True, check=True)
    image = json.loads(result.stdout)[0]
    (archive.parent / "docker-image.json").write_text(
        json.dumps({"id": image["Id"], "repo_digests": image["RepoDigests"]}, indent=2) + "\n",
        encoding="utf-8",
    )
    launch = ("set -eu; mkdir /work/source; tar -xzf /tmp/source.tar.gz -C /work/source; "
              "cd /work/source; exec " +
              shlex.join(["python3", "tools/linux_lab.py", "/work/output",
                          "--source-metadata", "/tmp/source.json", *lab_args]))
    created = command(["docker", "create", "--network", "none", args.image, "/bin/sh", "-c", launch],
                      stdout=subprocess.PIPE, text=True, check=True)
    container = created.stdout.strip()
    try:
        command(["docker", "cp", str(archive), f"{container}:/tmp/source.tar.gz"], check=True)
        command(["docker", "cp", str(archive.parent / "source.json"), f"{container}:/tmp/source.json"], check=True)
        result = command(["docker", "start", "-a", container])
        copied = command(["docker", "cp", f"{container}:/work/output", str(archive.parent)])
        result.check_returncode()
        copied.check_returncode()
    finally:
        command(["docker", "rm", container], check=True)


def aws_discover(args, output):
    inventory = (
        "set -u; hostname; uname -srm; cat /etc/os-release; lscpu; lscpu -e; free -h; "
        "df -h .; uptime; head -n 1 /proc/stat; cat /proc/self/cgroup; "
        "cat /proc/pressure/cpu; d=/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup); "
        "while [ \"$d\" != /sys/fs ]; do for f in cpu.max cpu.stat memory.max cpuset.cpus.effective; do "
        "[ ! -r \"$d/$f\" ] || { printf '%s ' \"$d/$f\"; cat \"$d/$f\"; }; done; "
        "d=$(dirname \"$d\"); done; systemctl --no-pager --type=service --state=running --plain --no-legend; "
        "for tool in gcc g++ clang cmake ninja python3 perf git docker apt-get dpkg-deb; do "
        "command -v \"$tool\" || printf 'missing: %s\\n' \"$tool\"; done; "
        "if command -v gcc >/dev/null; then gcc --version | head -n 1; "
        "gcc -march=native -Q --help=target | grep -E 'march=|mtune=|mavx2|mavx512f|mavx512bw|mavx512vl|mavx512vnni'; fi"
    )
    with (output / "environment-remote.txt").open("w", encoding="utf-8") as log:
        command(["ssh", "-T", *SSH_OPTIONS, args.host, inventory],
                stdout=log, stderr=subprocess.STDOUT, check=True)


def aws_run(args, archive, lab_args):
    remote_dir = f"luminor-transcoding-lab/runs/{archive.parent.name}"
    ssh = ["ssh", "-T", *SSH_OPTIONS, args.host]
    stage_dir = f'$HOME/{remote_dir}'
    stage = (f'umask 077; mkdir -p "$HOME/luminor-transcoding-lab/runs" && '
             f'mkdir "{stage_dir}" && cd "{stage_dir}" && '
             'cat > source.tar.gz && mkdir source && tar -xzf source.tar.gz -C source')
    with archive.open("rb") as stream:
        command([*ssh, stage], stdin=stream, check=True)
    metadata = json.loads((archive.parent / "source.json").read_text(encoding="utf-8"))
    limited_metadata = {key: value for key, value in metadata.items() if key != "git_status"}
    limited_metadata["git_status"] = bool(metadata["git_status"])
    command([*ssh, f'umask 077; cat > "{stage_dir}/source.json"'],
            input=json.dumps(limited_metadata).encode("utf-8"), check=True)
    launch = ["python3", "tools/linux_lab.py", "../output", *lab_args,
              "--jobs", "1", "--source-metadata", "../source.json"]
    limits = []
    if not args.aws_full_cpu:
        limits = ["-p", "CPUQuota=25%"]
        launch.append("--screening")
    if args.provision:
        launch.append("--toolchain")
    launch = ["systemd-run", "--user", "--scope", "--quiet", *limits, "nice", "-n", "15", *launch]
    try:
        command([*ssh, f'cd "{stage_dir}/source" && exec {shlex.join(launch)}'], check=True)
    finally:
        pull = command(["scp", "-B", *SSH_OPTIONS, "-r", f"{args.host}:{remote_dir}/output", str(archive.parent)])
        if pull.returncode:
            print(f"Collection failed. The isolated remote run remains at ~/{remote_dir}.", flush=True)
    pull.check_returncode()


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Linux build options are forwarded to tools/linux_lab.py.")
    parser.add_argument("environment", choices=("docker", "aws"))
    parser.add_argument("--discover", action="store_true")
    parser.add_argument("--host", default="luminor-sbc-lab")
    parser.add_argument("--image", default=IMAGE)
    parser.add_argument("--base-image", default="debian:13-slim")
    parser.add_argument("--rebuild-image", action="store_true")
    parser.add_argument("--provision", action="store_true")
    parser.add_argument("--aws-full-cpu", action="store_true", help="omit the lab CPU quota during an authorized window")
    parser.add_argument("--dataset", type=lambda value: Path(value).resolve())
    parser.add_argument("--training-dataset", type=lambda value: Path(value).resolve())
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--plan", type=lambda value: Path(value).resolve())
    profile.add_argument("--smoke", action="store_true")
    profile.add_argument("--itu-archive", type=lambda value: Path(value).resolve())
    args, lab_args = parser.parse_known_args()
    if args.environment == "docker" and args.provision:
        parser.error("--provision applies to AWS only")
    if args.aws_full_cpu and (args.environment != "aws" or args.discover):
        parser.error("--aws-full-cpu applies to AWS execution only")
    if args.discover:
        lab_args.append("--discover")
    if args.plan:
        lab_args.extend(["--plan", "research-plan.json"])
    if args.smoke:
        lab_args.append("--smoke")
    if args.itu_archive:
        lab_args.extend(["--itu-archive", "datasets/itu-g729-2012.zip"])
    if args.training_dataset:
        lab_args.extend(["--training-wav", "datasets/pgo-training.wav"])
    if args.dataset and "--matrix" in lab_args:
        lab_args.extend(["--matrix-wav", "datasets/input.wav"])
    environment = "aws-intel-8259cl" if args.environment == "aws" else "docker-linux-amd-5950x"
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + f"-{uuid4().hex[:8]}"
    output = ROOT / "results" / environment / f"run-{run_id}"
    output.mkdir(parents=True)
    print(f"Run directory: {output}", flush=True)
    if args.environment == "aws" and args.discover:
        aws_discover(args, output)
        return
    lab_args.extend(["--environment", environment, "--run-id", run_id])
    archive, metadata = snapshot(output, args.plan, args.dataset, args.training_dataset, args.itu_archive)
    if metadata["dataset_sha256"] and metadata["dataset_sha256"] == metadata["training_dataset_sha256"]:
        parser.error("--dataset and --training-dataset must use independent inputs")
    metadata.update({"environment": environment, "run_id": run_id, "linux_args": lab_args,
                     "ssh_host": args.host if args.environment == "aws" else None,
                     "cpu_quota": "25% of one CPU" if args.environment == "aws" and not args.aws_full_cpu else None})
    (output / "source.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    if args.environment == "aws":
        aws_run(args, archive, lab_args)
    else:
        docker_run(args, archive, lab_args)


if __name__ == "__main__":
    main()
