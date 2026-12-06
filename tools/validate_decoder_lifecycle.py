"""Compare a decoder lifecycle trace with an independently built bcg729 reference."""

import argparse
import json
from pathlib import Path
import re
import subprocess

from compiler_matrix import digest, trace_frames


HISTORICAL_TRACE = "3eea34eacf886294f9211503180c95bf5c571fe55bdc1310ea1c4f45292ceff1"
HISTORICAL_STATES = "6551e833d33432bd3f2c716c75f1b1faa006f65599d5139c507c4acca20a227e"
FRAMES = 772
STATE_BYTES_PER_FRAME = 1927


def count(log, label):
    match = re.search(rf"^{re.escape(label)}: (\d+)$", log, re.MULTILINE)
    if match is None:
        raise RuntimeError(f"Missing coverage counter: {label}")
    return int(match[1])


def run(executable, root, name, *, batched, runtime_avx2):
    trace = root / f"{name}.trace"
    states = root / f"{name}.states"
    log_path = root / f"{name}.log"
    with log_path.open("wb") as log:
        subprocess.run([str(executable), "--lifecycle", "baseline", str(trace), str(states)],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
    log = log_path.read_text(encoding="utf-8")
    speech, erased = 0, 0
    data = trace.read_bytes()
    for payload, _ in trace_frames(data):
        if len(payload) == 10:
            speech += 1
        elif not payload:
            erased += 1
        else:
            raise RuntimeError(f"{name}: unexpected SID payload in the lifecycle trace")
    state_data = states.read_bytes()
    if (speech, erased) != (FRAMES - 4, 4) or len(state_data) != FRAMES * STATE_BYTES_PER_FRAME:
        raise RuntimeError(f"{name}: incomplete lifecycle byte or state trace")

    expected = {
        "lifecycle reopened channels": 4,
        "lifecycle reordered batches": 4,
        "lifecycle scalar advances": 4,
        "lifecycle explicit invalidations": 8,
        "lifecycle cached history hits": 84 if batched and runtime_avx2 else 0,
        "lifecycle cached history misses": 12 if batched and runtime_avx2 else 0,
    }
    if batched:
        expected["decoder states checked"] = FRAMES
    coverage = {label: count(log, label) for label in expected}
    if coverage != expected:
        raise RuntimeError(f"{name}: lifecycle coverage differs from protocol: {coverage}")
    summary = {
        "executable": str(executable), "executable_sha256": digest(executable.read_bytes()),
        "trace_sha256": digest(data), "decoder_state_sha256": digest(state_data),
        "speech_frames": speech, "erased_frames": erased, "state_bytes": len(state_data),
        "coverage": coverage,
    }
    return data, state_data, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidates", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--matrix-manifest", type=Path,
                        help="also compare regular trace hashes with historical EXP-081 values")
    args = parser.parse_args()
    try:
        root = args.output.resolve()
        root.mkdir(parents=True, exist_ok=False)
        reference = args.reference.resolve()
        capabilities = subprocess.check_output([str(reference), "--capabilities"], text=True, timeout=15).strip()
        if capabilities not in ("avx2", "portable"):
            raise RuntimeError(f"Unrecognized CPU capabilities: {capabilities}")
        runtime_avx2 = capabilities == "avx2"
        report = {"runtime_avx2": runtime_avx2, "candidates": []}
        if args.matrix_manifest:
            regular = json.loads(args.matrix_manifest.read_text(encoding="utf-8"))["reference"]
            if (regular["sha256"], regular["decoder_state_sha256"]) != (HISTORICAL_TRACE, HISTORICAL_STATES):
                raise RuntimeError(f"Regular trace hashes differ from EXP-081: {regular}")
            report["regular_reference"] = regular
        ref_trace, ref_states, report["reference"] = run(reference, root, "reference",
                                                        batched=False, runtime_avx2=runtime_avx2)
        for index, path in enumerate(args.candidates, start=1):
            candidate = path.resolve()
            trace, states, summary = run(candidate, root, f"candidate-{index}",
                                         batched=True, runtime_avx2=runtime_avx2)
            for kind, trial, expected in (("payload and PCM", trace, ref_trace), ("decoder state", states, ref_states)):
                if trial != expected:
                    mismatch = next((i for i, (a, b) in enumerate(zip(trial, expected)) if a != b),
                                    min(len(trial), len(expected)))
                    raise RuntimeError(f"{candidate.name}: {kind} differs from upstream at byte {mismatch}")
            report["candidates"].append(summary)
        (root / "manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")
    print(f"PASS decoder lifecycle trace ({FRAMES} frames per executable, CPU={capabilities})")


if __name__ == "__main__":
    main()
