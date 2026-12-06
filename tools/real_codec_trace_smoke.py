"""Exercise recorded-input and frozen-payload codec traces in native CI."""

import argparse
from pathlib import Path
import struct
import subprocess
import tempfile

from validate_real_codec_trace import ENCODER_STATE_BYTES, compare, frame_count, run_trace


CHANNELS = 13
FRAMES = 160
FRAME_SAMPLES = 80
TOTAL_FRAMES = FRAMES * CHANNELS
ERASURES = sum((frame + 3 * channel) % 47 == 31
               for frame in range(FRAMES) for channel in range(CHANNELS))


def write_fixture(path):
    samples = []
    for frame in range(FRAMES):
        period = 73 + frame % 13
        for sample in range(FRAME_SAMPLES):
            phase = (frame * FRAME_SAMPLES + sample) % period
            triangle = 2 * min(phase, period - phase) - period // 2
            samples.append(triangle * (160 + frame % 11) if frame >= 96 else 0)
    path.write_bytes(struct.pack(f"<{len(samples)}h", *samples))


def check_counts(stats, trace, vad):
    if int(stats["corpus frames per channel"]) != FRAMES or frame_count(trace) != TOTAL_FRAMES:
        raise ValueError("Unexpected native trace frame count")
    erasures = int(stats["corpus erased frames"])
    if not erasures or erasures != ERASURES:
        raise ValueError(f"Expected {ERASURES} scheduled erasures, got {erasures}")
    active = int(stats["corpus active payloads"])
    sid = int(stats["corpus SID payloads"])
    no_data = int(stats["corpus no-data frames"])
    if active + sid + no_data != TOTAL_FRAMES:
        raise ValueError("Payload classes do not account for all frames")
    if (vad and no_data == 0) or (not vad and active != TOTAL_FRAMES):
        raise ValueError("Unexpected payload coverage for the selected VAD mode")
    return active, sid, no_data


def run(executable, arguments, directory, name, vad, *, require_avx2=False, capture_encoder=False):
    trace = directory / f"{name}.trace"
    states = directory / f"{name}.states"
    encoder = directory / f"{name}.encoder" if capture_encoder else None
    stats = run_trace(executable.resolve(), "baseline", arguments, trace, states, encoder)
    counts = check_counts(stats, trace, vad)
    if require_avx2 and int(stats.get("decoder AVX2 batches", 0)) <= 0:
        raise ValueError(f"{name} did not exercise grouped decoder AVX2")
    state_bytes = states.stat().st_size
    if not state_bytes or state_bytes % TOTAL_FRAMES:
        raise ValueError("Missing or incomplete native decoder state records")
    if capture_encoder and encoder.stat().st_size != TOTAL_FRAMES * ENCODER_STATE_BYTES[vad]:
        raise ValueError("Missing or incomplete native encoder state records")
    return trace, states, counts, encoder


def check_dangling_outputs(executable, fixture, directory):
    for linked_output in ("trace", "states"):
        trial = directory / f"dangling-{linked_output}"
        trial.mkdir()
        trace, states = trial / "out.trace", trial / "out.states"
        link, target = (trace, states) if linked_output == "trace" else (states, trace)
        try:
            link.symlink_to(target.name)
        except (NotImplementedError, OSError) as error:
            print(f"Skipping dangling symlink check ({type(error).__name__})")
            return
        result = subprocess.run([executable.resolve(), "--pcm16le", fixture, str(CHANNELS), "active",
                                 "baseline", trace, states], text=True, capture_output=True)
        if result.returncode == 0 or "Input, trace and state paths must be distinct" not in result.stderr:
            raise ValueError(f"Aliased {linked_output} output was not rejected: {result.stderr.strip()}")
        if target.exists() and target.stat().st_size:
            raise ValueError(f"Aliased {linked_output} output contains trace or state data")
    print("Dangling symlinks for trace and decoder state outputs were rejected")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("adaptive", type=Path)
    parser.add_argument("batched_decoder", type=Path)
    args = parser.parse_args()
    capabilities = subprocess.run([args.batched_decoder.resolve(), "--capabilities"],
                                  text=True, capture_output=True, check=True).stdout.strip()
    if capabilities not in ("avx2", "portable"):
        raise ValueError(f"Unexpected decoder capabilities: {capabilities}")

    with tempfile.TemporaryDirectory(prefix="luminor-codec-smoke-") as temporary:
        directory = Path(temporary)
        fixture = directory / "fixture.pcm"
        write_fixture(fixture)
        check_dangling_outputs(args.reference, fixture, directory)
        for mode in ("active", "vad"):
            vad = mode == "vad"
            pcm = ["--pcm16le", fixture, str(CHANNELS), mode]
            frozen, states, reference_counts, encoder = run(args.reference, pcm, directory, f"{mode}-reference", vad,
                                                            capture_encoder=True)
            adaptive, adaptive_states, _, adaptive_encoder = run(args.adaptive, pcm, directory, f"{mode}-adaptive", vad,
                                                                  capture_encoder=True)
            compare(frozen, adaptive, f"{mode} interpolation PCM and bitstream")
            compare(states, adaptive_states, f"{mode} interpolation decoder state")
            compare(encoder, adaptive_encoder, f"{mode} interpolation encoder state")

            replay_args = ["--g729-trace", frozen, str(CHANNELS)]
            # The active trace guarantees enough speech frames for a decoder batch.
            replay, replay_states, counts, _ = run(args.batched_decoder, replay_args, directory, f"{mode}-replay", vad,
                                                  require_avx2=capabilities == "avx2" and not vad)
            if counts != reference_counts:
                raise ValueError(f"{mode} frozen replay changed payload counts")
            compare(frozen, replay, f"{mode} frozen replay PCM and bitstream")
            compare(states, replay_states, f"{mode} frozen replay decoder state")
            print(f"{mode} passed for {TOTAL_FRAMES} frames and {ERASURES} erasures across {CHANNELS} channels")


if __name__ == "__main__":
    main()
