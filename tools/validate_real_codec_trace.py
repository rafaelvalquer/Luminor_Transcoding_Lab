"""Compare real-input codec traces and decoder state on one host."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def compare(reference, candidate, description):
    offset = 0
    with reference.open("rb") as expected, candidate.open("rb") as actual:
        while True:
            left, right = expected.read(65536), actual.read(65536)
            if left != right:
                difference = next((i for i, (a, b) in enumerate(zip(left, right)) if a != b),
                                  min(len(left), len(right)))
                raise ValueError(f"{description} differs at byte {offset + difference}")
            if not left:
                return offset
            offset += len(left)


def frame_count(path):
    count = 0
    with path.open("rb") as source:
        while header := source.read(1):
            length = header[0]
            if length not in (0, 2, 10) or len(source.read(length + 160)) != length + 160:
                raise ValueError(f"Invalid canonical trace record {count}")
            count += 1
    return count


def run_trace(executable, mode, input_args, trace, states):
    result = subprocess.run([executable, *input_args, mode, trace, states], capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"{executable.name} exited {result.returncode}: {result.stderr.strip()}")
    return dict(line.split(": ", 1) for line in result.stdout.splitlines() if ": " in line)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--reference-mode", default="baseline")
    parser.add_argument("--candidate-mode", default="baseline")
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--pcm16le", type=Path, help="mono, signed little-endian PCM at 8 kHz")
    inputs.add_argument("--g729-trace", type=Path, help="frozen codec-trace file generated with the same channel count")
    parser.add_argument("--channels", type=int, default=8)
    parser.add_argument("--vad", action="store_true", help="enable VAD when encoding PCM")
    parser.add_argument("--require-decoder-avx2", action="store_true", help="require grouped decoder AVX2 coverage in the candidate")
    args = parser.parse_args(argv)
    if not 1 <= args.channels <= 16 or (args.vad and args.g729_trace):
        parser.error("select 1–16 channels and use --vad only with --pcm16le")

    source = args.pcm16le or args.g729_trace
    option = "--pcm16le" if args.pcm16le else "--g729-trace"
    input_args = [option, source.resolve(), str(args.channels)]
    if args.pcm16le:
        input_args.append("vad" if args.vad else "active")
    try:
        with tempfile.TemporaryDirectory(prefix="luminor-real-trace-") as temporary:
            work = Path(temporary)
            ref_trace, ref_states = work / "reference.trace", work / "reference.states"
            new_trace, new_states = work / "candidate.trace", work / "candidate.states"
            reference = run_trace(args.reference.resolve(), args.reference_mode, input_args, ref_trace, ref_states)
            candidate = run_trace(args.candidate.resolve(), args.candidate_mode, input_args, new_trace, new_states)
            compare(ref_trace, new_trace, "PCM/bitstream trace")
            state_bytes = compare(ref_states, new_states, "Decoder state")
            frames = frame_count(ref_trace)
            for data in (reference, candidate):
                if not frames or frames != int(data.get("corpus frames per channel", 0)) * args.channels:
                    raise ValueError("Trace frame count differs from corpus accounting")
            if not state_bytes or state_bytes % frames:
                raise ValueError("Decoder state trace is empty or has incomplete records")
            if args.require_decoder_avx2 and int(candidate.get("decoder AVX2 batches", 0)) == 0:
                raise ValueError("Candidate did not exercise grouped decoder AVX2")
            print(f"PASS frames={frames} state_bytes={state_bytes} channels={args.channels}")
            print(f"input_sha256={sha256(source)}")
            print(f"trace_sha256={sha256(ref_trace)}")
            print(f"decoder_state_sha256={sha256(ref_states)}")
            for key, value in candidate.items():
                if key.startswith(("corpus ", "decoder ", "postfilter ")):
                    print(f"{key}: {value}")
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
