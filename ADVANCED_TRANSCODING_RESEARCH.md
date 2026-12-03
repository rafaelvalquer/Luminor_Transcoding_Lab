# Luminor Advanced Transcoding Research

**Snapshot:** 2026-12-03  
**Repository baseline:** `main` at `43ead9581f48` (V0.4.0)  
**Research branch:** `rnd/exp-067-decoder-synthesis-soa-avx2`  
**Status:** repository audit completed; literature and patent landscape reviewed at initial depth; one isolated decoder kernel prototype measured; full-codec prototypes and target-hardware validation remain open.

## 1. Executive findings

1. V0.4 already contains meaningful, measured encoder/full-path improvements. The next work must not repeat AVX2 target correlations, Phi Indexed, Pulse Pairs, or the existing LPC SoA experiment.
2. The strongest new direction measured so far is **decoder-side SIMD across independent calls**. An isolated AVX2 SoA implementation of the 10th-order synthesis filter matched the scalar reference exactly and measured a median 4.74x speedup for that kernel on the available AMD EPYC 9V74 host. This is not a full-decoder or call-capacity result. See [EXP-067](../experiments/EXP-067-decoder-synthesis-soa-avx2.md).
3. The strongest algorithmic search opportunity found in literature is **Fixed-G1-RCM**. A 2014 G.729A study reports 64 candidate searches at N=4 versus 320 for its reference search, with PESQ/MOS-LQO slightly above the baseline in its Chinese speech corpus. N=3 reduces the count to 27 with nearly unchanged reported quality. This is a known published method, not a Luminor invention, and it changes encoder decisions. It requires Portuguese-corpus validation and patent review before commercial use.
4. A new AVX2 multi-lag Phi-prefix kernel was tested as a triage experiment. It was bit-exact but 22–23% slower than the scalar kernel in a dense-matrix microbenchmark. It is not a candidate for integration in its current form.
5. The lab has two non-performance blockers: the pinned bcg729 revision is affected by CVE-2026-71980, and the local license note does not document the upstream proprietary-license option. The CVE needs a defensive length-validation patch; the proprietary product path needs a licensing decision.
6. The lab currently lacks a reproducible PESQ/P.863 quality gate and a complete end-to-end real-time capacity matrix for the new variants.

## 2. Repository audit

### 2.1 Current baseline

The latest V0.4.0 results are recorded in [V04_RESULTS.md](../V04_RESULTS.md). Reported results include:

| Scenario | Recorded result |
|---|---:|
| Xeon 8259CL — encoding | 4.92% less CPU |
| Ryzen 5950X — encoding, combined variant | 6.94% less CPU |
| Ryzen 5950X — bidirectional full path | 5.71% less CPU |
| Ryzen 5950X — Windows, PCMA encoding | 7.21% less CPU |

These are campaign measurements, not projections. They do not establish production capacity or a universal gain on every CPU.

### 2.2 Existing work to preserve

The repository already contains work on:

- AVX2 target/impulse correlations and pitch candidate correlations.
- Phi Fused, Sparse, Compact and Indexed layouts.
- Pulse Pairs and first-contender search.
- SoA LPC batching.
- PGO/LTO and compiler-specialization trials.
- CPU topology, worker affinity, physical-core versus SMT comparisons.
- Fixed-point wrap behavior, bitstream comparison and decoder-output validation.

The experiment history includes regressions. In particular, the LPC-only SoA batch, AVX-512 pitch variants, sparse Phi, and compact Phi should not be repeated without a different hypothesis and an explicit reason.

Relevant audit documents:

- [V04 fixed-codebook audit](../V04_FIXED_CODEBOOK_AUDIT.md)
- [Scientific literature review already in the lab](../SCIENTIFIC_LITERATURE_REVIEW.md)
- [Multicore scalability report](../MULTICORE_SCALABILITY_REPORT.md)
- [CPU topology research](../CPU_TOPOLOGY_RESEARCH.md)
- [Audio quality validation](../AUDIO_QUALITY_VALIDATION.md)
- [Benchmark integrity audit](../BENCHMARK_INTEGRITY_AUDIT.md)

### 2.3 Current gaps

- The latest V0.4 combined result is not yet a complete production acceptance across Ryzen and Xeon.
- The benchmark suite needs a systematic 1/2/4/8/16-worker matrix for each candidate.
- Real-time P95/P99 and deadline-miss behavior must be evaluated separately from throughput.
- The current `voice_interop.py` path checks bitstream/PCM interoperability; it does not provide a complete PESQ/P.863 non-inferiority gate.
- The repository has no GitHub Actions workflow files. New experimental code therefore needs a reproducible local build/test command and recorded logs.
- A historical profile in the lab shows the decoder is cheaper than the encoder, so decoder-kernel speedups must be measured in the complete decode and transcode paths before being assigned a system-level value.

## 3. Scientific prior art

### 3.1 Adaptive codebook / open-loop pitch search

Prego and Netto, *Efficient Search in the Adaptive Codebook for ITU-T G.729 Codec*, IEEE Signal Processing Letters, 2009, DOI [10.1109/LSP.2009.2026204](https://doi.org/10.1109/LSP.2009.2026204).

The paper focuses on the open-loop pitch estimation stage and reports approximately 12% less encoding time for G.729 and 9% for G.729A while sustaining the original signal quality in its objective and subjective evaluations.

**Classification:** known technique, not yet implemented in this lab in the same algorithmic form. The lab's AVX2 pitch-correlation experiment is vectorization of the existing candidate calculation; it is not the same as reducing the pitch candidate set.

**Action:** retrieve the full paper, map its candidate-selection method to the exact bcg729 Annex A search, and test it separately from the current AVX2 pitch path.

### 3.2 Combined G.729A complexity reduction

Yeh and Zhuo, *An efficient complexity reduction algorithm for G.729 speech codec*, Computers & Mathematics with Applications, 2012, DOI [10.1016/j.camwa.2012.01.048](https://doi.org/10.1016/j.camwa.2012.01.048).

The paper combines three changes:

1. Combined local-optimal-pulse search for the algebraic codebook.
2. Discontinuous open-loop pitch estimation.
3. Hybrid two-stage vector quantization for LSF coefficients.

It reports 80.94% total computational-load reduction while maintaining satisfactory speech quality on its evaluation setup.

**Important:** 80.94% is the combined result of three algorithmic changes on the paper's implementation and hardware. It must not be attributed to one optimization or treated as a prediction for this repository.

**Classification:** known combination of techniques, not implemented as a complete package in this lab.

### 3.3 Fixed-G1-RCM and reduced candidate mechanisms

Ku et al., *An efficient algebraic codebook search for ACELP speech coder*, EURASIP Journal on Audio, Speech, and Music Processing, 2014, DOI [10.1186/s13636-014-0030-9](https://doi.org/10.1186/s13636-014-0030-9).

The paper describes global pulse contribution ranking and a Reduced Candidate Mechanism (RCM). For G.729A it reports:

| Method | Search count | Reduction versus 320 | PESQ | MOS-LQO |
|---|---:|---:|---:|---:|
| G.729A reference in the study | 320 | — | 3.8126 | 3.9502 |
| Fixed-G1-RCM, N=4 | 64 | 80.0% | 3.8312 | 3.9717 |
| Fixed-G1-RCM, N=3 | 27 | 91.6% | 3.8143 | 3.9518 |
| Fixed-G1-RCM, N=2 | 8 | 97.5% | 3.7937 | 3.9279 |

The paper's corpus is not a Brazilian Portuguese corpus. The reported PESQ/MOS-LQO values are evidence for a promising experiment, not a guarantee of equivalent quality in this lab.

The study treats the fourth pulse track as a 16-position track combining the two alternating G.729A tracks. Any implementation must preserve this structure. It must not simply apply top-N independently to the two tracks.

**Classification:** known technique, not yet implemented in this lab. Combining it with the lab's Phi Indexed representation and AVX2 evaluation would be a new project-specific combination, not a new underlying algorithm.

### 3.4 Multichannel processing and SIMD

Processing independent voice channels in parallel is established DSP practice. The potential Luminor contribution is not the general idea of multichannel parallelism; it is a carefully measured x86 AVX2/AVX-512 SoA implementation across the stateful decoder pipeline, preserving per-channel fixed-point semantics and real-time deadlines.

The previous EXP-056 LPC-only SoA result regressed. EXP-067 is a different target: a higher-workload recursive decoder filter with persistent SoA state.

### 3.5 Other implementations

- **bcg729:** the lab's full encoder/decoder reference and current baseline. The upstream project states that it is dual-licensed under GPLv3 or a proprietary license for a fee.
- **FFmpeg:** its G.729 implementation is a decoder, not a drop-in G.729 encoder/decoder replacement for this lab.
- **Intel IPP:** G.729 speech-codec functions were removed from IPP 9.0; older IPP references are not a current supported route for a new engine.
- **PJPROJECT / RTPEngine:** useful integration references, but they do not remove the need to benchmark and license the codec implementation used underneath.

## 4. Research fronts

### A — Mathematical formulations

- Re-express fixed-codebook scoring and candidate selection.
- Investigate exact bounds for the existing 320-candidate search domain.
- Study whether the best candidate can be found earlier without changing the baseline winner.
- Keep all accumulator wrap, saturation, sign and tie-order semantics explicit.

### B — Processing architecture

- SIMD across independent decoder channels.
- Persistent SoA state across consecutive recursive filters.
- Compare AVX2 8-channel and AVX-512 16-channel batches.
- Measure AVX-512 frequency effects rather than assuming wider vectors are faster.

### C — Complete transcoding path

- Profile PCMA/PCMU decode, encoder pre-processing, G.729 encode, G.729 decode, postfilter, postprocessing and final G.711 companding.
- Fuse G.711 conversion with adjacent stages only if the conversion is a measurable part of full-path CPU.
- Avoid PCM materialization only where the exact numerical behavior is preserved.

### D — Low-complexity search

- Prototype Fixed-G1-RCM N=4 first, N=3 as an aggressive variant.
- Investigate the 2009 adaptive-codebook search method.
- Explore exact branch-and-bound ordering and certification.
- Keep approximate candidate search behind an explicit experimental flag.

### E — Decoder

- Extend EXP-067 from LPSynthesisFilter to postfilter residual/synthesis stages and postprocessing.
- Preserve per-channel operation order and fixed-point state.
- Test active speech, SID/CNG, packet loss and frame-erasure paths independently.

### F — Multicore and deadlines

- Prefer physical cores as the initial worker mapping; the lab's Ryzen measurements show weaker SMT scaling than physical-core scaling.
- Evaluate work distribution, partial batches and per-worker queues.
- Batch only when the maximum wait is bounded and P95/P99/deadline misses remain acceptable.

### G — Memory and microarchitecture

- Keep channel state local to a worker.
- Measure cache misses, load/store pressure, register spills and false sharing.
- Compare persistent SoA state with AoS-to-SoA transposition at every stage.
- Inspect generated assembly and hardware counters on the actual Ryzen and Xeon targets.

### H — Exploratory methods

- Exact candidate-search certification using a mathematically safe upper bound.
- Adaptive search depth based on a measurable confidence criterion.
- Decoder-specific batch scheduling with deadline-aware flush.
- G.711 conversion lookup/branchless kernels, but only after profiling shows a meaningful share of full-path CPU.

## 5. Patent and prior-art landscape

The initial search identified patent families relevant to fast algebraic codebook search and pulse replacement, including:

- [US8566106B2 — fast algebraic codebook search](https://patents.google.com/patent/US8566106B2/en).
- [US7739108B2 — global pulse replacement for fixed-codebook search](https://patents.google.com/patent/US7739108B2/en).
- [US8249864B2 — iteration-free pulse replacement](https://patents.google.com/patent/US8249864B2/en).
- [US8352254B2 — fixed-codebook preselection/search](https://patents.google.com/patent/US8352254B2/en).

Some US records show active status; others show fee-related expiration. This does not establish whether a specific implementation infringes, nor does US status determine Brazilian rights. No complete INPI/WIPO family and claim-by-claim freedom-to-operate review has been performed.

**Commercial gate:** do not incorporate RCM, GPR, IFPR or other patent-adjacent search algorithms into a distributed commercial SBC until the relevant claims and territories have been reviewed by counsel.

## 6. Security and licensing findings

### 6.1 CVE-2026-71980

The lab's `tools/prepare.py` pins bcg729 commit `faaa895862165acde6df8add722ba4f85a25007d`, corresponding to the 1.1.1-era source. The upstream issue and vulnerability record describe an out-of-bounds read in SID/comfort-noise processing when an RFC 3389 payload has zero length. The CVE record says versions through 1.1.2 are affected.

The pinned `src/cng.c` contains the vulnerable length-derived filter-order path. Upgrading to 1.1.2 alone is therefore not a sufficient remediation.

**Required action:** validate payload lengths before calling the decoder; add tests for zero-length RFC 3389 CN, truncated SID, truncated active frames and valid boundary lengths; run ASan/UBSan. Keep this separate from performance changes.

References: [upstream issue #23](https://github.com/BelledonneCommunications/bcg729/issues/23), [CVE record](https://access.redhat.com/security/cve/CVE-2026-71980).

### 6.2 Licensing

The lab's [LICENSE_COMPLIANCE.md](../LICENSE_COMPLIANCE.md) describes the upstream code as GPLv3. The upstream bcg729 project also advertises a proprietary license for a fee. The local note should be corrected to document both paths.

If the final SBC is distributed as a closed-source product, obtain and retain the appropriate proprietary license or have counsel assess GPLv3 compliance before distribution.

The expiration of the original G.729 patent pool does not eliminate software copyright obligations or later patents on particular optimization methods.

## 7. Quality and conformance gate

Before approximate search or any numerical change is considered for production:

1. Preserve the exact scalar baseline and bitstream comparison.
2. Run official ITU test vectors and record encoder and decoder divergences separately.
3. Add a licensed PESQ P.862 or P.863 evaluation path where available.
4. Use Portuguese speech, multiple speakers, silence, noise, music/background noise and packet-loss scenarios.
5. Set a non-inferiority margin before measuring; do not select the margin after seeing results.
6. Compare P95/P99 processing time and deadline misses, not only mean µs/frame.
7. Test interoperability with an independent decoder and independent encoder.

The current repository's exact PCM/bitstream comparisons are useful but are not a substitute for a perceptual non-inferiority test.

## 8. Current decisions

- **Continue:** EXP-067 decoder SoA pipeline.
- **Prototype behind a flag:** Fixed-G1-RCM N=4, then N=3, after the quality harness and patent review.
- **Investigate mathematically:** exact branch-and-bound certification of the existing search domain.
- **Do not integrate as-is:** dense-matrix AVX2 Phi-prefix prototype; exact but slower in initial microbenchmark.
- **Do not repeat without a new hypothesis:** LPC-only SoA, AVX-512 pitch, sparse/compact Phi regressions.
- **Block production approval:** CVE remediation, license decision, end-to-end real-time validation and quality gate.
