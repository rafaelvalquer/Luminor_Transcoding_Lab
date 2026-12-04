# RND Experiment Plan — Advanced G.729 Transcoding

**Baseline:** V0.4.0, main commit `43ead9581f48`  
**Working branch:** `rnd/exp-067-decoder-synthesis-soa-avx2`  
**Rule:** all experiments remain isolated from the baseline and from production.

## 1. Research gates

No optimization advances to production unless it passes all applicable gates:

1. **Correctness:** exact output/state equality when the hypothesis claims exact equivalence.
2. **Quality:** predeclared PESQ/P.863 non-inferiority margin for any algorithm that changes search decisions.
3. **Interoperability:** independent G.729 decoder accepts and decodes generated bitstreams.
4. **Performance:** repeated paired benchmarks show a statistically credible improvement in full-path µs/frame or calls/worker.
5. **Real time:** P95/P99, jitter, queue delay and deadline misses remain within the agreed budget.
6. **Portability:** scalar fallback and runtime CPU dispatch work on non-AVX2 hardware.
7. **Security/licensing:** no unresolved dependency vulnerability or incompatible distribution license.
8. **Patent review:** patent-adjacent search algorithms receive claim/territory review before commercial incorporation.

## 2. Experiment A — Decoder SoA SIMD pipeline

**Status:** EXP-067 isolated synthesis-filter microkernel passed differential tests.

### Hypothesis

Eight independent decoder channels can execute recursive synthesis/filter operations in AVX2 lanes while preserving each channel's tap order, fixed-point arithmetic and state.

### Mathematical model

For each channel (c):

[
a_{c,n} = (e_{c,n}ll 12) -
sum_{j=0}^{9} A_{c,j} y_{c,n-j-1}
]

[
y_{c,n} = operatorname{SAT16}
left(operatorname{ASR}_{12}(a_{c,n}+2^{11})ight)
]

The vector lane is a channel, not a time sample. No horizontal reduction is used. Each lane executes the same ten taps in the same order as the scalar reference.

### Implementation stages

| Stage | Work | Exit criterion |
|---|---|---|
| A0 | Isolated LPSynthesisFilter kernel | Exact output and state match |
| A1 | Integrate behind feature flag in experimental decoder | Official and lab vectors pass |
| A2 | Keep excitation/LPC/reconstructed state in SoA | Transpose overhead measured |
| A3 | Vectorize postfilter residual and synthesis filters | Full decoder result improves |
| A4 | Vectorize postprocessing and AGC where independent | No quality/state regression |
| A5 | Batch scheduler for 8-channel groups | Bounded wait and no deadline regression |
| A6 | End-to-end G.729→G.711 and bidirectional benchmark | Full-path improvement demonstrated |

### Required test matrix

- Active speech, SID/CNG, silence, frame erasure and packet-loss concealment.
- Randomized full-range arithmetic stress plus valid G.729 Annex A/B payloads.
- 1, 2, 4, 8 and 16 workers where available.
- Batch sizes 1, 2, 4, 8 and partial batches.
- Ryzen 9 5950X and Xeon Platinum 8259CL, Windows and Linux.
- µs/frame, cycles/frame, P95/P99, deadline misses, cache misses and calls/worker.

### Acceptance

- Exact PCM and persistent state match for the exact-filter path.
- Full decoder and full transcoding improve after all transpose/queue costs.
- No statistically significant P95/P99 or deadline-miss regression.
- The isolated 4.74x result is not used as a full-decoder acceptance metric.

## 3. Experiment B — Fixed-G1-RCM candidate search

**Classification:** published algorithm; not a new discovery.  
**Status:** design candidate; implementation not started.  
**Risk:** changes encoder decisions; patent review required.

### Hypothesis

The global best individual pulse has a high probability of appearing in the optimal four-pulse codevector. Fixing that pulse and applying RCM to the remaining tracks can reduce the search count.

For each pulse position (i), compute its individual contribution:

[
Q_i = rac{d_i^2}{Phi_{ii}}
]

Select the globally highest-contribution pulse (G_1). For each of the other three tracks, retain the top (N) candidates and evaluate:

[
N^3
]

combinations.

### Variants

| Variant | N | Combination count | Relative to 320 |
|---|---:|---:|---:|
| Conservative | 4 | 64 | 20.0% |
| Aggressive | 3 | 27 | 8.4% |
| Exploratory only | 2 | 8 | 2.5% |

These counts are search counts from the published method, not measured Luminor CPU reductions.

### Mapping to bcg729

- Tracks 0, 1 and 2 contain eight positions each.
- The fourth logical track must combine the alternating track-3 and track-4 positions into a 16-position set.
- Signs must follow the correlation sign convention used by bcg729.
- The codevector and index packing must remain valid G.729A.
- Do not reuse the existing top-two helper as if it were Fixed-G1-RCM; it does not implement the same global ranking/search.

### Validation

1. Keep exact V0.4 search as the reference.
2. Generate baseline and RCM bitstreams from the same PCM corpus.
3. Decode both with bcg729 and an independent decoder.
4. Compare PESQ/P.863 and MOS-LQO on Portuguese and multilingual speech.
5. Stratify results by speaker, phonetic content, silence, noise and signal level.
6. Record bitstream difference rate, codebook pulse agreement, encoder CPU and full-transcode CPU.
7. Test N=4 first; only test N=3 after N=4 passes.

### Acceptance

A quality non-inferiority margin must be agreed and recorded before testing. A favorable result in the published Chinese corpus is not enough. No commercial incorporation until patent counsel reviews relevant claims and territories.

## 4. Experiment C — Exact branch-and-bound certification

**Classification:** new formulation proposed; mathematical proof required.  
**Goal:** preserve the exact winner of the existing 320-candidate search.

### Candidate ordering

Use pulse contribution or Fixed-G1-RCM ordering only to visit likely winners earlier. Keep the original baseline order index for deterministic tie resolution.

### Safe group bound

For an unprocessed group with candidate scores:

[
Q_j = rac{C_j^2}{E_j}
]

If every (E_j>0), then:

[
Q_j le rac{max_k C_k^2}{min_k E_k} = U
]

Given incumbent (Q_B=B^2/E_B), the group can be skipped if:

[
E_Bmax_k C_k^2 le E_{min}B^2
]

Use at least 128-bit intermediate arithmetic in the proof/reference implementation when cross-products exceed 64-bit range. The optimized implementation must use exact overflow-safe operations.

### Required safeguards

- Bound only the unprocessed candidates from the exact baseline search domain.
- Preserve the baseline's strict-greater-than update and tie order.
- If any candidate energy is non-positive, or wrap/saturation invalidates monotonicity, fall back to the scalar baseline.
- Verify the bound against exhaustive enumeration for randomized synthetic matrices and real captured encoder states.
- Record prune rate, bound cost and total µs/frame.

### Acceptance

The output index, codevector and bitstream must match the baseline exactly for the entire validation corpus. If the bound rarely prunes or costs more than it saves, reject the experiment.

## 5. Experiment D — Adaptive codebook search

Reproduce Prego and Netto (2009) as an independent algorithmic variant. The paper reports approximately 9% less G.729A encoding time and 12% less G.729 encoding time with quality sustained in its evaluation.

- Obtain and review the full paper.
- Map its pitch candidate strategy to the exact bcg729 search.
- Keep it separate from AVX2 pitch vectorization.
- Compare bitstream differences, pitch-lag agreement, quality and µs/frame.
- Reject if quality or interoperability regresses beyond the predeclared margin.

## 6. Experiment E — Complete G.711/G.729 path

Profile each stage independently:

1. PCMA/PCMU to linear PCM.
2. Encoder pre-processing.
3. G.729 encoder.
4. G.729 decoder.
5. Decoder postfilter/postprocessing.
6. Linear PCM to PCMA/PCMU.

Only after profiling, test exact LUT/branchless G.711 conversion and fusion of adjacent stages. Avoid extra PCM buffers only if rounding, saturation and companding results remain exact.

## 7. Benchmark protocol

### Hardware and OS

- AMD Ryzen 9 5950X — Windows x64 and Linux.
- Intel Xeon Platinum 8259CL — Linux.
- Record BIOS, microcode, compiler, flags, kernel, governor, frequency, affinity, SMT and quotas.

### Worker matrix

1, 2, 4, 8 and 16 workers where available. Compare physical cores, SMT and automatic placement. Do not treat logical CPUs as equal to physical cores.

### Workloads

- Encoder only.
- Decoder only.
- G.711→G.729.
- G.729→G.711.
- Bidirectional full path.
- Active speech and SID/CNG profiles.
- 50, 100, 200, 300 and higher concurrent calls, subject to machine capacity.

### Metrics

- µs/frame and cycles/frame.
- CPU/frame and instructions/frame.
- Calls/worker and calls/physical core.
- Total simultaneous calls.
- Throughput.
- P50/P95/P99 processing and queue latency.
- Deadline misses and late frames.
- Cache misses, branch misses and frequency.
- Energy/call when available.

### Statistical rules

- Paired baseline/variant runs with identical input corpus and load.
- Randomized or balanced run order.
- At least five repetitions for triage; longer campaigns for acceptance.
- Report median, spread and 95% confidence interval.
- Separate synthetic microbenchmarks from complete codec and real-time capacity results.

## 8. Quality protocol

- Exact path: bitstream, PCM, state, saturation, rounding, overflow and ITU vector tests.
- Approximate path: PESQ P.862 or P.863 where licensed, MOS-LQO, SNR and subjective review.
- Include Brazilian Portuguese speech, multiple speakers, silence, background noise and packet loss.
- Compare against both the lab's exact baseline and an independent decoder.
- Set quality margins before running the experiment.

## 9. Security and release gate

Before any production release:

- Remediate CVE-2026-71980 with explicit input-length validation and regression tests.
- Decide GPLv3 versus upstream proprietary license for distribution.
- Review patent claims for any approximate search method.
- Keep all experimental flags disabled by default until acceptance.
