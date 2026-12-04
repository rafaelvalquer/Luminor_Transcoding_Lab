"""Compare both EXP-081 residual dispatch paths on licensed real speech."""

import argparse
import hashlib
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from prepare import ROOT, add_postfilter_residual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path, help="local mono 8 kHz PCM16 WAV, in complete 80-sample frames")
    parser.add_argument("--upstream", type=Path, default=ROOT / "vendor/bcg729-baseline",
                        help="pinned baseline tree from tools/prepare.py")
    parser.add_argument("--cc", default="gcc", help="GCC-compatible x86 C compiler executable")
    parser.add_argument("--fixture", type=Path,
                        help="optional local output, 120 bytes per subframe without a header: "
                             "50 reconstructed speech samples then 10 LPC taps, all int16 little-endian")
    args = parser.parse_args()
    if args.fixture and args.fixture.exists():
        parser.error("fixture destination already exists")

    baseline = args.upstream.resolve()
    sources = sorted((baseline / "src").glob("*.c"))
    postfilter = baseline / "src/postFilter.c"
    if postfilter not in sources or not (baseline / "include/bcg729/decoder.h").is_file():
        parser.error("prepare the pinned bcg729 baseline or set --upstream to an existing prepared tree")

    try:
        with args.wav.open("rb") as source:
            sha256 = hashlib.file_digest(source, "sha256").hexdigest()
            source.seek(0)
            with wave.open(source, "rb") as wav:
                if (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) != (1, 8000, 2):
                    parser.error("expected mono 8 kHz PCM16 WAV")
                samples = wav.getnframes()
                if not samples or samples % 80:
                    parser.error("WAV must contain a whole number of nonempty 80-sample frames")
                pcm = wav.readframes(samples)
                if len(pcm) != 2 * samples:
                    parser.error("WAV contains truncated PCM")
    except (OSError, EOFError, wave.Error) as error:
        parser.error(f"cannot read WAV: {error}")
    print(f"wav_sha256={sha256} frames={samples // 80}", flush=True)

    with tempfile.TemporaryDirectory(prefix="luminor-residual-real-") as temporary:
        work = Path(temporary)
        patched = work / postfilter.name
        patched.write_text(add_postfilter_residual(postfilter.read_text(encoding="utf-8")), encoding="utf-8")
        sources[sources.index(postfilter)] = patched
        exe = work / "postfilter-residual-real.exe"
        subprocess.run([
            args.cc, "-std=c11", "-O3", "-DBCG729_STATIC", "-DLUM_POSTFILTER_RESIDUAL_AVX2=1",
            "-DLUM_VALIDATE_POSTFILTER_RESIDUAL=1", "-I", baseline / "include", "-I", baseline / "src",
            "-I", ROOT / "native", "-I", ROOT / "tests", ROOT / "tests/postfilter_residual_real.c",
            *sources, "-lm", "-o", exe,
        ], check=True)
        fixture = work / "residual-inputs.bin"
        result = subprocess.run([exe, fixture.name] if args.fixture else [exe], cwd=work, input=pcm)
        if args.fixture and result.returncode in (0, 77):
            expected = 120 * 2 * (samples // 80)
            if fixture.stat().st_size != expected:
                parser.error(f"fixture must contain {expected} bytes")
            with fixture.open("rb") as source, args.fixture.open("xb") as destination:
                shutil.copyfileobj(source, destination)
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
