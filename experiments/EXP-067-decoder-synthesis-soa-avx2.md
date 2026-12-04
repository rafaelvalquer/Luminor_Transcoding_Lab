# EXP-067 — Decoder LPSynthesisFilter AVX2 SoA

**Status:** isolated microkernel prototype; not integrated into bcg729 and not approved for production  
**Branch:** `rnd/exp-067-decoder-synthesis-soa-avx2`  
**Baseline:** bcg729 revision pinned by the lab's `tools/prepare.py`  
**Prototype:** `research/prototypes/decoder_synthesis_soa_avx2.c`

## Hypothesis

The decoder's `LPSynthesisFilter` is recursive in time for each channel, but independent across calls. Eight independent calls can therefore occupy the eight 32-bit lanes of AVX2 while preserving the scalar recurrence and per-channel operation order.

The state and coefficients are arranged as Structure of Arrays (SoA):

- `excitation[sample][channel]`
- `lpc[tap][channel]`
- `reconstructed[sample][channel]`

Each lane represents one independent call. No horizontal reduction or cross-channel arithmetic is performed.

## Mathematical equivalence

For channel (c), sample (n), and LPC order (p=10), the reference recurrence is:

[
a_{c,n} = (e_{c,n} ll 12) -
sum_{j=0}^{9} A_{c,j},y_{c,n-j-1}
]

[
y_{c,n} = operatorname{SAT16}left(
operatorname{ASR}_{12}(a_{c,n}+2^{11})
ight)
]

The prototype preserves:

1. The same tap order (j=0,ldots,9) independently in every channel.
2. The same modulo-(2^{32}) accumulator behavior.
3. The same (2^{11}) rounding bias.
4. The same arithmetic right shift by 12.
5. The same signed 16-bit saturation.
6. The same final ten reconstructed samples as persistent state.

AVX2 `mullo_epi32`, `sub_epi32`, `add_epi32`, and arithmetic shift operate independently in each lane. The vector implementation does not reorder the ten MACs within a channel. This is why exact output equality is attainable without approximating the codec.

## Implementation

The prototype is deliberately standalone. It contains:

- A scalar AoS reference implementation.
- An AVX2 SoA implementation for eight channels.
- Input and output transposition.
- Persistent SoA decoder history.
- Randomized differential testing.
- A microbenchmark with varied input frames.

It does not modify `main`, `tools/prepare.py`, or the pinned bcg729 source.

## Correctness validation

<badge color="success">PASS — isolated differential test</badge>

- 20,000 randomized frames.
- Eight channels per frame.
- Full-range int16 excitation, LPC coefficients, and initial state.
- PCM compared sample by sample.
- Persistent ten-sample history compared after each frame.
- No mismatches.

The same test was run with AddressSanitizer and UndefinedBehaviorSanitizer enabled; no sanitizer diagnostic was reported.

**Scope limitation:** this compares the AVX2 kernel with a scalar implementation of the same `LPSynthesisFilter` recurrence. It has not yet been compared against the actual bcg729 decoder across official ITU vectors or valid speech payloads.

## Microbenchmark

Environment: AMD EPYC 9V74 container host, Debian GCC 14.2.0, AVX2 available. The process was not pinned to an isolated CPU core; run-to-run spread is therefore retained in the report.

The timed AVX2 path includes:

- Transposing excitation from AoS to SoA.
- Transposing LPC coefficients from AoS to SoA.
- Running the AVX2 filter.
- Transposing the 40 output samples back to AoS.

The ten-sample decoder history remains in SoA between frames. The scalar path processes eight AoS channels sequentially.

| Round | Scalar AoS (ns / 8-channel frame) | AVX2 SoA + transposes (ns / 8-channel frame) | Speedup |
|---:|---:|---:|---:|
| 1 | 2,105.5 | 444.0 | 4.74x |
| 2 | 2,081.3 | 410.8 | 5.07x |
| 3 | 1,755.8 | 400.7 | 4.38x |
| 4 | 1,800.7 | 439.1 | 4.10x |
| 5 | 2,226.9 | 432.4 | 5.15x |
| 6 | 2,143.1 | 437.5 | 4.90x |
| 7 | 1,907.0 | 511.9 | 3.73x |

- Median scalar: approximately 2,081 ns per eight-channel frame.
- Median AVX2: approximately 438 ns per eight-channel frame.
- Median per-round speedup: approximately 4.74x.

These are isolated-kernel measurements on the container host. They are not a decoder-throughput result, not a calls-per-worker result, and not a Ryzen 5950X or Xeon 8259CL measurement.

## Interpretation

The result justifies further investigation because the decoder filter has a longer per-channel recurrence than the LPC autocorrelation-only SoA experiment previously tested in EXP-056.

It does **not** establish a 4.74x decoder speedup. The complete decoder also includes LSP decoding, adaptive and fixed codebook reconstruction, postfiltering, postprocessing, and state handling. The actual gain depends on how much of that pipeline can remain in SoA and how much conversion is required at interfaces.

## Next experiments

1. Integrate the kernel behind an experimental feature flag in a separate branch, without changing the baseline.
2. Compare the kernel directly against the pinned bcg729 `LPSynthesisFilter` on valid G.729 Annex A and Annex B vectors.
3. Vectorize adjacent decoder stages so reconstructed speech and filter state remain SoA across stage boundaries.
4. Measure pack/unpack cost when only one stage is vectorized versus a multi-stage decoder pipeline.
5. Benchmark 1, 2, 4, 8, and 16 workers; include partial batches and batch flush deadlines.
6. Run on Ryzen 9 5950X and Xeon Platinum 8259CL, Windows and Linux.
7. Measure full G.729 → G.711 and bidirectional transcoding: µs/frame, P95/P99, deadline misses, and calls/worker.
8. Reject the optimization if the full decoder does not improve or if batching increases real-time latency beyond the agreed budget.

## Decision

**Keep as a promising research prototype. Do not merge into the production path.** The next gate is integration with the actual decoder and end-to-end measurement on the target CPUs.
