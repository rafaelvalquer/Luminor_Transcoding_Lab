# Advanced Benchmark Results — Luminor Transcoding

**Snapshot:** 2026-12-03  
**Baseline:** V0.4.0 on `main`  
**Experimental branch:** `rnd/exp-067-decoder-synthesis-soa-avx2`

## 1. Existing V0.4 measurements

The repository's [V04_RESULTS.md](../V04_RESULTS.md) records the following campaign results:

| Hardware / scenario | Result | Interpretation |
|---|---:|---|
| Xeon Platinum 8259CL — encoder | 4.92% less CPU | Measured V0.4 campaign |
| Ryzen 9 5950X — encoder, combined variant | 6.94% less CPU | Measured V0.4 campaign |
| Ryzen 9 5950X — bidirectional full path | 5.71% less CPU | Measured V0.4 campaign |
| Ryzen 9 5950X — Windows, PCMA encoder | 7.21% less CPU | Measured V0.4 campaign |

These are not forecasts and must not be generalized to every CPU, worker count or real-time load. The V0.4 result is not a production certification.

The combination uses existing Phi Indexed and AVX2 target-correlation work. These are not new algorithms discovered in this research phase.

## 2. EXP-067 — Decoder LPSynthesisFilter SoA

**Status:** isolated microkernel passed exact differential test.

| Metric | Result |
|---|---:|
| Channels per batch | 8 |
| Randomized differential frames | 20,000 |
| PCM equality | Exact |
| Persistent history equality | Exact |
| Sanitizer run | ASan + UBSan, no diagnostics |
| Host | AMD EPYC 9V74 |
| Scalar median | ~2,081 ns / eight-channel frame |
| AVX2 median | ~438 ns / eight-channel frame |
| Median per-round speedup | ~4.74x |
| Observed speedup range | 3.73x–5.15x |

The timed AVX2 path includes excitation/LPC input transposition and output transposition. Decoder history remains SoA between frames.

**Not measured:** full bcg729 decoder, complete transcoding, calls/worker, target Ryzen/Xeon performance, batch scheduling latency or deadline misses.

See [EXP-067](../experiments/EXP-067-decoder-synthesis-soa-avx2.md) and the standalone [prototype source](../research/prototypes/decoder_synthesis_soa_avx2.c).

### Correction to preliminary triage

An earlier, less complete harness measured 4.8x–5.3x. The final recorded harness uses full-range int16 LPC stress inputs and includes both input and output transposition; its result is the 3.73x–5.15x range above. Use only the final measurement.

## 3. EXP-068 — Dense Phi-prefix AVX2 triage

**Status:** rejected in current form.

| Metric | Result |
|---|---:|
| Randomized matrices | 20,000 |
| Scaling values | All 32 |
| Output comparison | Exact byte-for-byte |
| Scalar time | ~787–792 ns / matrix |
| AVX2 time | ~1,015–1,025 ns / matrix |
| AVX2 relative throughput | ~0.77x scalar |
| Outcome | 22–23% slower |

The prototype vectorized eight independent lag-prefix accumulators but retained per-cell/symmetric matrix writes. The stores, lane extraction and loop overhead outweighed the arithmetic reduction.

This was a dense-matrix microbenchmark on the EPYC 9V74 host. It was not the repository's compact-indexed path. It does not prove that every compact-layout vectorization is slower, but it is sufficient to reject this version.

## 4. Existing rejected experiments to retain

- EXP-056: LPC-only SoA batching regressed; do not repeat without a different workload/architecture.
- EXP-057: AVX-512 pitch variants regressed on the tested Xeon setup; wider vectors did not translate into lower total cost.
- EXP-061: sparse Phi regressed against the fused path.
- EXP-063: compact Phi regressed against the fused path.
- EXP-064: indexed Phi produced a small measured improvement.
- EXP-065: AVX2 target-correlation path.
- EXP-066: combined V0.4 variant.

Use the original experiment files for exact configurations and raw results.

## 5. Real-time and quality status

- Existing high-load real-time tests include queue-delay outliers up to approximately 1.1 seconds under saturation. This is a saturation diagnostic, not a production capacity acceptance.
- The current repository does not yet provide a complete PESQ/P.863 non-inferiority report for the experimental variants.
- The V0.4 CPU improvements are not equivalent to a proven increase in calls/worker under RTP deadlines.

## 6. Next benchmark requirements

For EXP-067 and any future candidate:

1. Test on Ryzen 5950X and Xeon 8259CL, Windows and Linux.
2. Run 1, 2, 4, 8 and 16 workers where available.
3. Measure encoder, decoder, G.711→G.729, G.729→G.711 and bidirectional paths.
4. Include 50–300+ call loads and sweep toward saturation.
5. Record µs/frame, cycles/frame, calls/worker, P95/P99, late frames and deadline misses.
6. Run exact ITU/interoperability tests and a perceptual quality gate.
7. Report paired-run medians and 95% confidence intervals.

No system-level call-capacity gain is claimed for EXP-067 yet.
