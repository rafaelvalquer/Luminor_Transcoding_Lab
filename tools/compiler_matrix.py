"""Build and byte-validate the opt-in compiler matrix on the current host."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import re
import shutil
import struct
import subprocess
import sys
import uuid
import wave


ROOT = Path(__file__).resolve().parents[1]
PULSE_PAIRS_FAMILIES = (
    "pulse-pairs-avx2", "pulse-pairs-fused", "pulse-pairs-direct", "pulse-pairs-sparse",
    "pulse-pairs-first", "pulse-pairs-compact", "pulse-pairs-indexed", "pulse-pairs-target",
    "pulse-pairs-indexed-target", "pulse-pairs-bounded", "pulse-pairs-gram-positive", "pulse-pairs-global-seed",
)
PULSE_FAMILIES = ("pulse-top2", "pulse-rows", "pulse-combined", *PULSE_PAIRS_FAMILIES)
APPROXIMATE_FAMILIES = ("fixed-g1-rcm", "fixed-g1-rcm-n2", "fixed-g1-rcm-n3", "fixed-g1-rcm-n5")
ADAPTIVE_INTERP_FAMILY = "adaptive-interp-avx2"
FIXED_WRAP_FAMILIES = ("fixed-wrap", "phi-fused", ADAPTIVE_INTERP_FAMILY, *PULSE_FAMILIES, *APPROXIMATE_FAMILIES)
PITCH_PARALLEL_FAMILIES = tuple(f"pitch-parallel-{width}" for width in ("avx2", "avx2-madd", "vl128", "vl256", "bw512"))
DECODER_BATCH_FAMILIES = ("decoder-batch-scalar", "decoder-batch-avx2", "decoder-batch-avx2-pairs",
                          "decoder-batch-avx2-persistent")
POSTFILTER_FAMILIES = ("postfilter-residual-avx2", "postfilter-residual-avx2-pairs", "postfilter-residual-avx2-partial",
                       "postfilter-residual-avx2-short-term", "postfilter-residual-avx2-short-term-partial",
                       "postfilter-residual-avx2-short-term-partial-agc")
COMBINED_ENCODERS = ("pulse-pairs-fused", "pulse-pairs-indexed-target")
COMBINED_SUFFIXES = ("decoder-pairs", "residual", "decoder-pairs-residual", "decoder-persistent-residual",
                     "decoder-partial-residual", "decoder-short-term-partial-residual")
COMBINED_FAMILIES = tuple(f"{encoder}-{suffix}" for encoder in COMBINED_ENCODERS for suffix in COMBINED_SUFFIXES)
WRAP_PAIRS_FAMILY = "fixed-wrap-decoder-pairs"
UBSAN_FAMILIES = (*FIXED_WRAP_FAMILIES, *PITCH_PARALLEL_FAMILIES, *POSTFILTER_FAMILIES,
                  WRAP_PAIRS_FAMILY, *COMBINED_FAMILIES)
FAMILIES = {
    "baseline": ("baseline",),
    "candidate": ("scalar", "avx2-pitch", "avx2-combined", "avx2-lpc-fast", "avx2-combined-multi", "avx2-auto", "avx2-soa"),
    "scalar-static": ("scalar",),
    "pitch-static": ("avx2-pitch",),
    "combined-static": ("avx2-combined",),
    "phi-hoist": ("scalar",),
    **{family: ("baseline",) for family in UBSAN_FAMILIES},
    **{family: ("baseline",) for family in DECODER_BATCH_FAMILIES},
}
VARIANTS = ("o2", "o3", "novec", "native", "lto", "native-lto", "pgo-portable", "pgo", "pgo-lto")
SUFFIX = ".exe" if os.name == "nt" else ""
TRACE_FRAMES = 2 * 2 * 128 * (1 + 4 + 8 + 13 + 16)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def trace_frames(data):
    offset = 0
    while offset < len(data):
        length = data[offset]
        if length not in (0, 2, 10):
            raise ValueError(f"Invalid trace frame length {length} at byte {offset}")
        payload_end = offset + 1 + length
        end = payload_end + 160
        if end > len(data):
            raise ValueError(f"Truncated trace frame at byte {offset}")
        yield data[offset + 1:payload_end], data[payload_end:end]
        offset = end


def trace_counts(data):
    counts = {0: 0, 2: 0, 10: 0}
    for payload, _ in trace_frames(data):
        counts[len(payload)] += 1
    if sum(counts.values()) != TRACE_FRAMES or not all(counts.values()):
        raise ValueError(f"Incomplete trace: {counts}")
    return counts


def is_approximate(kind):
    return any(kind.startswith(f"{family}-") for family in APPROXIMATE_FAMILIES)


def is_batched_decoder(kind):
    return kind.startswith(("decoder-batch-", "postfilter-residual-avx2-pairs-", "postfilter-residual-avx2-partial-",
                            "postfilter-residual-avx2-short-term-", f"{WRAP_PAIRS_FAMILY}-",
                            *(f"{name}-decoder-" for name in COMBINED_ENCODERS)))


def training_noise(path):
    random_samples = random.Random(781163)
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        for amplitude in (250, 1800, 6000):
            samples = (random_samples.randint(-amplitude, amplitude) for _ in range(8000))
            wav.writeframes(struct.pack("<8000h", *samples))


class MatrixRun:
    def __init__(self, args):
        self.args = args
        self.host = platform.uname()._asdict()
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = args.work_dir or ROOT / "build" / "compiler-matrix" / f"{timestamp}-{uuid.uuid4().hex[:8]}"
        self.output = out.resolve()
        self.output.mkdir(parents=True)
        self.build = self.output / "build"
        self.profiles = self.output / "profiles"
        self.profiles.mkdir()
        self.manifest = {
            "arguments": vars(args), "host": self.host, "upstream": "faaa895862165acde6df8add722ba4f85a25007d",
            "commands": [], "validation": {}, "profiles": {}, "training_inputs": {},
        }

    def save(self):
        (self.output / "manifest.json").write_text(
            json.dumps(self.manifest, indent=2, default=str) + "\n", encoding="utf-8"
        )

    def run(self, label, *args):
        cmd = [str(arg) for arg in args]
        log = self.output / f"{label}.log"
        if log.exists():
            raise RuntimeError(f"Duplicate stage {label}")
        print(label, flush=True)
        with log.open("wb") as output:
            proc = subprocess.run(cmd, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, check=False)
        self.manifest["commands"].append({"command": cmd, "status": proc.returncode, "log": log.name})
        self.save()
        if proc.returncode:
            tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-12:])
            raise RuntimeError(f"{label} failed with status {proc.returncode}\n{tail}\n{log}")
        return log

    def configure(self, label, *, generate=False, use=False):
        args = self.args
        flags = ["-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
                 "-DLAB_BUILD_MATRIX=OFF", "-DLAB_BUILD_RESEARCH_MATRIX=ON",
                 f"-DLAB_PGO_DIR={self.profiles}", f"-DLAB_PGO_GENERATE={'ON' if generate else 'OFF'}",
                 f"-DLAB_PGO_USE={'ON' if use else 'OFF'}", f"-DLAB_RESEARCH_LTO_JOBS={args.lto_jobs}"]
        if args.fixed_wrap_ubsan:
            flags.append("-DLAB_RESEARCH_FIXED_WRAP_UBSAN=ON")
        if args.tune:
            flags.append(f"-DLAB_RESEARCH_NATIVE_TUNE={args.tune}")
        if args.vector_width:
            flags.append(f"-DLAB_RESEARCH_VECTOR_WIDTH={args.vector_width}")
        for language, compiler in (("C", args.cc), ("CXX", args.cxx)):
            if compiler:
                flags.append(f"-DCMAKE_{language}_COMPILER={compiler}")
        self.run(label, "cmake", "-S", ROOT, "-B", self.build, "-G", "Ninja", *flags)
        shutil.copyfile(self.build / "compile_commands.json", self.output / f"{label}-flags.json")

    def compile(self, label, *targets):
        self.run(label, "cmake", "--build", self.build, "--verbose", "--parallel", self.args.jobs, "--target", *targets)

    def executable(self, name):
        return self.build / "bin" / (name + SUFFIX)

    def train(self, kind, modes):
        self.compile(f"generate-{kind}", f"lab-{kind}")
        noise = self.output / "training-noise.wav"
        if not noise.exists():
            training_noise(noise)
        voice = self.args.training_wav
        self.manifest["training_inputs"][str(noise)] = digest(noise.read_bytes())
        if voice:
            self.manifest["training_inputs"][str(voice)] = digest(voice.read_bytes())
        cases = [
            ("encode", "pcma", "synthetic", None, 1, 4, 450019),
            ("decode", "pcmu", "silence", None, 1, 1, 450023),
            ("both", "pcmu", "wav", noise, 2, 8, 450031),
        ]
        if voice:
            cases.append(("both", "pcma", "wav", voice, 2, 16, 450041))
        prior = set(self.profiles.rglob("*.gcda"))
        for mode in modes:
            for direction, law, audio, wav, workers, batch, seed in cases:
                args = ["--backend", mode, "--mode", "throughput", "--calls", "32", "--warmup", "0",
                        "--seconds", str(self.args.train_seconds), "--direction", direction, "--law", law,
                        "--audio", audio, "--workers", str(workers), "--batch", str(batch), "--seed", str(seed)]
                if wav:
                    args += ["--wav", str(wav)]
                self.run(f"train-{kind}-{mode}-{seed}", self.executable(f"lab-{kind}"), *args)
        profiles = sorted(set(self.profiles.rglob("*.gcda")) - prior)
        if not profiles:
            raise RuntimeError(f"No new GCC profiles generated for {kind}")
        self.manifest["profiles"][kind] = [
            {"path": str(path.relative_to(self.profiles)), "sha256": digest(path.read_bytes())} for path in profiles
        ]
        self.save()

    def validate(self, kind, modes, ref, ref_states=None):
        approximate = is_approximate(kind)
        self.compile(f"build-{kind}", f"lab-{kind}", f"codec-trace-{kind}")
        trace = self.output / "trial.trace"
        runner_sha256 = digest(self.executable(f"lab-{kind}").read_bytes())
        if kind == "fixed-wrap-o3":
            self.compile("build-fixed-wrap-edges", "fixed-wrap-test")
            self.run("test-fixed-wrap-edges", self.executable("fixed-wrap-test"))
            self.run("selftest-fixed-wrap", self.executable(f"lab-{kind}"), "--selftest")
        if kind == "phi-fused-o3":
            self.compile("build-phi-fused-edges", "phi-fused-test")
            self.run("test-phi-fused-edges", self.executable("phi-fused-test"))
            self.run("selftest-phi-fused", self.executable(f"lab-{kind}"), "--selftest")
        if kind in {"fixed-wrap-native-lto", "phi-fused-native-lto"}:
            self.run(f"selftest-{kind}", self.executable(f"lab-{kind}"), "--selftest")
        if kind.startswith("pulse-") or approximate:
            self.run(f"selftest-{kind}", self.executable(f"lab-{kind}"), "--selftest")
        if "avx2-soa" in modes:
            self.run(f"selftest-{kind}-avx2-soa", self.executable(f"lab-{kind}"), "--selftest-mode", "avx2-soa")
        for mode in modes:
            state_args = (self.output / "trial-decoder.states",) if ref_states is not None else ()
            trace_log = self.run(f"trace-{kind}-{mode}", self.executable(f"codec-trace-{kind}"), mode, trace,
                                 *state_args)
            data = trace.read_bytes()
            passed = data == ref
            result = {"passed": passed and not approximate, "sha256": digest(data), "trace_frames": trace_counts(data),
                      "runner_sha256": runner_sha256}
            if state_args:
                states = state_args[0].read_bytes()
                result["decoder_state_sha256"] = digest(states)
                result["decoder_state_bytes"] = len(states)
                if states != ref_states:
                    raise RuntimeError(f"{kind}/{mode} failed decoder state comparison")
                state_args[0].unlink()
            batched = is_batched_decoder(kind)
            if batched:
                output = trace_log.read_text(encoding="utf-8")
                for key, label in (("decoder_full_batches", "full decoder batches"),
                                   ("decoder_avx2_batches", "decoder AVX2 batches"),
                                   ("decoder_partial_avx2_batches", "decoder partial AVX2 batches"),
                                   ("decoder_states_checked", "decoder states checked")):
                    count = re.search(rf"{label}: (\d+)", output)
                    result[key] = int(count[1]) if count else 0
                if not result["decoder_full_batches"]:
                    raise RuntimeError(f"{kind}/{mode} did not exercise a full decoder batch")
                if result["decoder_states_checked"] != sum(result["trace_frames"].values()):
                    raise RuntimeError(f"{kind}/{mode} did not compare decoder state for every frame")
                if not kind.startswith("decoder-batch-scalar-"):
                    result["decoder_simd_executed"] = result["decoder_avx2_batches"] > 0
                partial = "-partial-" in kind
                if partial and self.manifest["runtime_avx2"] and not result["decoder_partial_avx2_batches"]:
                    raise RuntimeError(f"{kind}/{mode} did not exercise partial AVX2 batches")
                if "-short-term-" in kind:
                    coverage = re.search(r"postfilter short-term AVX2 subframe batches: (\d+)", output)
                    partial_coverage = re.search(r"postfilter short-term partial AVX2 subframe batches: (\d+)", output)
                    if coverage is None or partial_coverage is None:
                        raise RuntimeError(f"{kind}/{mode} did not report short-term synthesis coverage")
                    short_term_batches = int(coverage[1])
                    partial_short_term_batches = int(partial_coverage[1])
                    full_avx2_batches = result["decoder_avx2_batches"] - result["decoder_partial_avx2_batches"]
                    full_short_term_batches = short_term_batches - partial_short_term_batches
                    if (not 0 <= full_short_term_batches <= 2 * full_avx2_batches
                            or not 0 <= partial_short_term_batches <= 2 * result["decoder_partial_avx2_batches"]
                            or (not partial and partial_short_term_batches)):
                        raise RuntimeError(f"{kind}/{mode} reported invalid short-term synthesis coverage")
                    if self.manifest["runtime_avx2"]:
                        if not full_short_term_batches:
                            raise RuntimeError(f"{kind}/{mode} did not exercise full AVX2 short-term synthesis")
                        if partial and not partial_short_term_batches:
                            raise RuntimeError(f"{kind}/{mode} did not exercise partial AVX2 short-term synthesis")
                    result["postfilter_short_term_avx2_subframe_batches"] = short_term_batches
                    result["postfilter_short_term_partial_avx2_subframe_batches"] = partial_short_term_batches
                    if "-agc-" in kind:
                        agc_coverage = re.search(r"postfilter AGC AVX2 subframe batches: (\d+)", output)
                        agc_partial = re.search(r"postfilter AGC partial AVX2 subframe batches: (\d+)", output)
                        if (agc_coverage is None or agc_partial is None or int(agc_coverage[1]) != short_term_batches
                                or int(agc_partial[1]) != partial_short_term_batches):
                            raise RuntimeError(f"{kind}/{mode} AGC did not execute after each SIMD short-term batch")
                        result["postfilter_agc_avx2_subframe_batches"] = int(agc_coverage[1])
                        result["postfilter_agc_partial_avx2_subframe_batches"] = int(agc_partial[1])
                if "persistent-" in kind:
                    hits = re.search(r"decoder cached history hits: (\d+)", output)
                    result["decoder_cached_history_hits"] = int(hits[1]) if hits else 0
                    if result["decoder_simd_executed"] and not result["decoder_cached_history_hits"]:
                        raise RuntimeError(f"{kind}/{mode} did not reuse history across frames")
            if kind.startswith("pitch-parallel-"):
                variant = re.fullmatch(r"pitch-parallel-(.+?)-(?:o3|lto|native-lto|pgo-lto)", kind)
                result["pitch_simd_executed"] = variant[1] in self.manifest["pitch_kernels"]
            if not batched and kind.startswith(("postfilter-residual-", *(f"{name}-residual-" for name in COMBINED_ENCODERS))):
                result["decoder_simd_executed"] = self.manifest["runtime_avx2"]
            if approximate:
                payload_changes = pcm_changes = 0
                for (old_payload, old_pcm), (new_payload, new_pcm) in zip(trace_frames(ref), trace_frames(data), strict=True):
                    payload_changes += old_payload != new_payload
                    pcm_changes += old_pcm != new_pcm
                raw_trace = self.output / f"{kind}-{mode}.trace"
                trace.rename(raw_trace)
                result.update(status="approximate-characterized", bit_exact=passed, raw_trace=raw_trace.name,
                              payload_frames_different=payload_changes, pcm_frames_different=pcm_changes)
            elif passed:
                trace.unlink()
            else:
                result["first_mismatch_byte"] = next(
                    (i for i, (a, b) in enumerate(zip(ref, data)) if a != b), min(len(ref), len(data))
                )
            self.manifest["validation"][f"{kind}/{mode}"] = result
            self.save()
            if not passed and not approximate:
                raise RuntimeError(f"{kind}/{mode} failed full byte comparison: {result}")

    def execute(self):
        if self.args.source_metadata:
            source = json.loads(self.args.source_metadata.read_text(encoding="utf-8"))
            if not isinstance(source, dict) or not source.get("git_head") or not source.get("snapshot_sha256"):
                raise ValueError("Source metadata must include git_head and snapshot_sha256")
            self.manifest.update(commit=source["git_head"], dirty=bool(source.get("git_status")), source_metadata=source)
        else:
            git_head = self.run("git-head", "git", "rev-parse", "HEAD").read_text(encoding="utf-8").strip()
            git_diff = self.run("git-diff", "git", "diff", "--binary", "HEAD").read_bytes()
            git_status = self.run("git-status", "git", "status", "--porcelain").read_text(encoding="utf-8")
            self.manifest.update(commit=git_head, tracked_diff_sha256=digest(git_diff), dirty=bool(git_status.strip()))
        self.configure("configure-controls")
        support_lines = (self.build / "research-support.txt").read_text(encoding="utf-8").splitlines()
        support = dict(line.split("=", 1) for line in support_lines)
        self.manifest["build_support"] = support
        self.compile("build-reference", "codec-trace-baseline")
        capabilities = self.run("capabilities", self.executable("codec-trace-baseline"), "--capabilities")
        avx2 = capabilities.read_text(encoding="utf-8").strip() == "avx2"
        self.manifest["runtime_avx2"] = avx2
        requested_modes = set(self.args.backend or FAMILIES["candidate"])
        entries = []
        for family in dict.fromkeys(self.args.family or ["baseline", "candidate"]):
            modes = tuple(mode for mode in FAMILIES[family] if family != "candidate" or mode in requested_modes)
            for variant in dict.fromkeys(self.args.variant or ["o3"]):
                kind = f"{family}-{variant}"
                reason = None
                if family == "phi-hoist" and variant != "o3":
                    reason = "Phi ablation is O3 only"
                elif variant == "pgo-portable" and family != "baseline":
                    reason = "Portable PGO is a baseline control"
                elif (family in FIXED_WRAP_FAMILIES and variant not in ("o3", "native-lto")
                      and not (variant == "lto" and family in ("fixed-wrap", ADAPTIVE_INTERP_FAMILY,
                                                              *PULSE_PAIRS_FAMILIES, *APPROXIMATE_FAMILIES))):
                    reason = "Fixed-width ablations support O3 and Native+LTO"
                elif family in PITCH_PARALLEL_FAMILIES and variant not in ("o3", "lto", "native-lto", "pgo-lto"):
                    reason = "Pitch Candidate Parallel supports O3, LTO, Native+LTO and PGO+LTO"
                elif (family in (*DECODER_BATCH_FAMILIES, *POSTFILTER_FAMILIES, WRAP_PAIRS_FAMILY, *COMBINED_FAMILIES)
                      and variant not in ("o3", "lto", "native-lto")):
                    reason = "Decoder batch experiments support O3, LTO and Native+LTO"
                elif variant.startswith("pgo") and support["compiler"] != "GNU":
                    reason = "PGO matrix requires GCC"
                elif variant.endswith("lto") and support["ipo"] not in ("ON", "TRUE", "YES", "1"):
                    reason = "Compiler/linker IPO unavailable"
                if reason:
                    for mode in modes:
                        self.manifest["validation"][f"{kind}/{mode}"] = {"skipped": reason}
                    continue
                for mode in modes:
                    if mode.startswith("avx2-") and not avx2:
                        self.manifest["validation"][f"{kind}/{mode}"] = {"skipped": "AVX2 unavailable"}
                active = tuple(mode for mode in modes if avx2 or not mode.startswith("avx2-"))
                if active:
                    entries.append((kind, active, variant.startswith("pgo")))

        reference = self.output / "baseline.trace"
        state_families = (*DECODER_BATCH_FAMILIES, *POSTFILTER_FAMILIES, WRAP_PAIRS_FAMILY, *COMBINED_FAMILIES)
        state_prefixes = tuple(f"{family}-" for family in state_families)
        decoder_controls = any(kind.startswith(state_prefixes) for kind, _, _ in entries)
        interpolation = any(kind.startswith(f"{ADAPTIVE_INTERP_FAMILY}-") for kind, _, _ in entries)
        seeded_pairs = any(kind.startswith("pulse-pairs-global-seed-") for kind, _, _ in entries)
        baseline_pgo = any(pgo and kind.startswith("baseline-") for kind, _, pgo in entries)
        capture_states = decoder_controls or interpolation or seeded_pairs or baseline_pgo
        state_args = (self.output / "baseline-decoder.states",) if capture_states else ()
        self.run("trace-reference", self.executable("codec-trace-baseline"), "baseline", reference, *state_args)
        ref = reference.read_bytes()
        self.manifest["reference"] = {"sha256": digest(ref), "trace_frames": trace_counts(ref)}
        ref_states = None
        if capture_states:
            ref_states = state_args[0].read_bytes()
            if not ref_states:
                raise RuntimeError("Reference trace did not write decoder states")
            self.manifest["reference"].update(decoder_state_sha256=digest(ref_states),
                                              decoder_state_bytes=len(ref_states))
            state_args[0].unlink()
        if decoder_controls:
            self.compile("build-postfilter-residual-test", "postfilter-residual-test")
            self.run("test-postfilter-residual", self.executable("postfilter-residual-test"))
        if interpolation:
            self.compile("build-adaptive-interp-test", "adaptive-interp-test")
            self.run("test-adaptive-interp", self.executable("adaptive-interp-test"))
        if any(is_approximate(kind) for kind, _, _ in entries):
            self.compile("build-fixed-g1-rcm-edges", "fixed-g1-rcm-test")
            self.run("test-fixed-g1-rcm-edges", self.executable("fixed-g1-rcm-test"))
        if any(kind.startswith(("pulse-top2-", "pulse-combined-", "pulse-pairs-")) for kind, _, _ in entries):
            self.compile("build-pulse-top2-edges", "pulse-top2-test")
            self.run("test-pulse-top2-edges", self.executable("pulse-top2-test"))
        if any(kind.startswith("pulse-pairs-") for kind, _, _ in entries):
            self.compile("build-pulse-pairs-edges", "pulse-pairs-test")
            self.run("test-pulse-pairs-edges", self.executable("pulse-pairs-test"))
        if any(kind.startswith(("pulse-pairs-direct-", "pulse-pairs-sparse-", "pulse-pairs-compact-", "pulse-pairs-indexed-"))
               for kind, _, _ in entries):
            self.compile("build-direct-phi-edges", "phi-fused-test")
            self.run("test-direct-phi-edges", self.executable("phi-fused-test"))
        if any(kind.startswith("pitch-parallel-") for kind, _, _ in entries):
            self.compile("build-pitch-parallel-edges", "pitch-parallel-test")
            checks = self.run("test-pitch-parallel-edges", self.executable("pitch-parallel-test"))
            self.manifest["pitch_kernels"] = [line.split()[1].rstrip(":") for line in
                                                checks.read_text(encoding="utf-8").splitlines()
                                                if line.startswith("PASS ")]
        state_prefixes = tuple(f"{family}-" for family in ("baseline", "fixed-wrap", ADAPTIVE_INTERP_FAMILY,
                                                           "pulse-pairs-global-seed", *COMBINED_ENCODERS, *state_families))
        for kind, modes, pgo in entries:
            if not pgo:
                states = ref_states if kind.startswith(state_prefixes) else None
                self.validate(kind, modes, ref, states)

        pgo_entries = [(kind, modes) for kind, modes, pgo in entries if pgo]
        if pgo_entries:
            self.configure("configure-generate", generate=True)
            for kind, modes in pgo_entries:
                self.train(kind, modes)
            self.configure("configure-use", use=True)
            for kind, modes in pgo_entries:
                states = ref_states if kind.startswith("baseline-") else None
                self.validate(kind, modes, ref, states)
        self.save()


def positive_int(value):
    result = int(value)
    if result < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=FAMILIES, action="append")
    parser.add_argument("--characterize-approximate", action="store_true",
                        help="allow approximate research families and record trace differences without passing the exact gate")
    parser.add_argument("--variant", choices=VARIANTS, action="append")
    parser.add_argument("--backend", choices=FAMILIES["candidate"], action="append", help="filter dynamic candidate modes")
    parser.add_argument("--jobs", type=positive_int, default=1)
    parser.add_argument("--lto-jobs", type=positive_int, default=1)
    parser.add_argument("--train-seconds", type=positive_int, default=3)
    parser.add_argument("--training-wav", type=lambda value: Path(value).resolve(), help="authorized PCM16 mono 8 kHz voice")
    parser.add_argument("--work-dir", type=Path, help="new directory for build and logs")
    parser.add_argument("--source-metadata", type=Path, help="source.json from an exported lab snapshot")
    parser.add_argument("--cc")
    parser.add_argument("--cxx")
    parser.add_argument("--fixed-wrap-ubsan", action="store_true",
                        help="use non-recovering UBSan for the fixed-wrap binaries")
    parser.add_argument("--tune", help="optional -mtune value for Native and PGO builds")
    parser.add_argument("--vector-width", choices=("128", "256", "512"), help="preferred Native and PGO vector width")
    args = parser.parse_args()
    if set(APPROXIMATE_FAMILIES).intersection(args.family or []) and not args.characterize_approximate:
        parser.error("approximate families require --characterize-approximate")
    if args.train_seconds > 3600:
        parser.error("--train-seconds must be at most 3600")
    if args.fixed_wrap_ubsan and not set(UBSAN_FAMILIES).intersection(args.family or []):
        parser.error("--fixed-wrap-ubsan requires a fixed-wrap-derived family")
    try:
        run = MatrixRun(args)
        print(run.output, flush=True)
        run.execute()
    except (OSError, ValueError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
