# Optimization Opportunities — Luminor Transcoding Lab

**Snapshot:** 2026-12-03  
**Scoring:** preliminary engineering assessment, not measured gains. Scores must be revised after profiling and experiments.

## 1. Ranked opportunities

| Rank | Opportunity | Classification | CPU potential | Call-capacity potential | Novelty to lab | Scientific basis | Feasibility | Quality risk | Development complexity |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Decoder SoA SIMD across independent calls | Adaptation of known technique | 7 | 7 | 6 | 8 | 6 | 1 | 8 |
| 2 | Fixed-G1-RCM N=4/N=3 | Known technique not yet implemented | 9 | 9 | 2 | 9 | 7 | 6 | 7 |
| 3 | Exact branch-and-bound certification of the existing search | New formulation proposed | 7 | 7 | 8 | 7 | 4 | 0* | 9 |
| 4 | Adaptive-codebook/open-loop pitch reduced search | Known technique not yet implemented in this form | 5 | 5 | 3 | 8 | 6 | 3 | 5 |
| 5 | G.711 conversion fusion / branchless companding | Known implementation technique | 2 | 2 | 2 | 6 | 8 | 0 | 3 |
| 6 | AVX-512 fixed-target correlation on Xeon | Adaptation of known SIMD technique | 3 | 3 | 2 | 7 | 5 | 0 | 5 |
| 7 | NUMA-aware worker and state placement | Known systems technique | 4 | 7 | 2 | 8 | 6 | 0 | 6 |
| — | Dense Phi-prefix AVX2 kernel as first tested | Rejected in current form | 2 | 2 | 4 | 5 | 4 | 0 | 5 |

* Quality risk is zero only if the mathematical upper bound and fallback rules are proven correct and the implementation preserves the exact baseline search domain and tie ordering. Until then, this is a high-risk correctness project.

## 2. Opportunity details

### 2.1 Decoder SoA SIMD across independent calls

**Why it matters:** the decoder contains stateful recursive filters. A single channel is sequential in time, but different calls are independent. Eight calls can occupy AVX2 lanes without changing the recurrence order within any call.

**Evidence so far:** EXP-067 implements the LPSynthesisFilter recurrence in SoA and matches the scalar reference over 20,000 randomized eight-channel frames. The local microbenchmark reports a median 4.74x speedup for that filter, including input and output transposition, while retaining decoder history in SoA.

**Unknowns:** full decoder gain, postfilter integration, queue/batch wait, target CPU behavior and partial batches.

**Next:** extend SoA across residual filtering, synthesis, postfilter and postprocessing; benchmark the complete G.729 decoder and full G.711/G.729 path.

### 2.2 Fixed-G1-RCM candidate reduction

**Why it matters:** the lab's fixed-codebook search audit records 320 candidate evaluations in the reference search structure. The 2014 study reports 64 searches for N=4 and 27 for N=3.

**Method:** rank individual pulses by contribution (Q_i=d_i^2/Phi_{ii}), select the globally best pulse, retain the top N candidates in each remaining track, and search the resulting (N^3) combinations.

**Critical mapping:** the G.729A fourth track combines the alternating track-3 and track-4 positions into one 16-position set. The implementation must reproduce that structure.

**Risk:** output bitstreams intentionally differ from the exact baseline. The reported quality results use a non-Portuguese corpus. Patent-adjacent codebook-search claims require legal review.

**Next:** N=4 first; N=3 only after N=4 passes Portuguese corpus and independent-decoder tests.

### 2.3 Exact branch-and-bound certification

**Goal:** reduce the work needed to find the same winner as the existing 320-candidate search, without changing the encoded bitstream.

**Proposed strategy:**

1. Reorder candidate groups using a cheap contribution heuristic to find a strong incumbent early.
2. Compute a conservative upper bound for each remaining candidate group.
3. Prune a group only when the bound proves that no member can beat the incumbent.
4. Preserve original tie-breaking by retaining each candidate's baseline order index.
5. Fall back to the original exact path if an energy is non-positive, arithmetic wrap makes the bound invalid, or any precondition fails.

For a group with exact candidate correlations (C_j) and positive energies (E_j), a simple bound is:

[
U = rac{max_j C_j^2}{min_j E_j}
]

If the incumbent ratio is (B^2/E_B), the group can be pruned when:

[
E_Bmax_j C_j^2 le E_{min}B^2
]

This is safe only when every (E_j>0), the numerator/denominator values are computed with the same fixed-point semantics as the baseline, and the candidate group is exactly the unprocessed portion of the baseline search domain. A loose bound may save nothing; computing the bound may cost more than the candidate checks.

**Next:** prove the bound for the actual `fixedCodebookSearch.c` stage, test all edge cases, then measure the prune rate and cost. Do not replace the current search until the winner is identical over a large corpus.

### 2.4 Adaptive codebook search

Prego and Netto (2009) report approximately 9% less G.729A encoding time and 12% less G.729 encoding time while sustaining quality in their evaluation. The lab's current pitch SIMD experiments do not implement that same candidate-reduction method.

**Next:** obtain the full paper and reproduce the method as a separate algorithmic variant. Keep it independent from the existing AVX2 pitch kernel.

### 2.5 G.711 conversion fusion

G.711 decode and encode are small deterministic mappings. Potential changes include lookup tables, branchless companding and fusing the conversion with adjacent PCM stages.

**Gate:** profile the full path first. Do not spend time on a micro-optimization if G.711 conversion is below a small fraction of total transcoding CPU.

### 2.6 AVX-512 fixed-target correlation

The Xeon supports AVX-512, but the lab's AVX-512 pitch experiment regressed because wider instructions and frequency effects offset the vector width. A separate fixed-target correlation experiment may behave differently because it has more work per frame.

**Gate:** separate AVX-512 from AVX2 by feature flag; record effective frequency, cycles/frame and full-path µs/frame. Do not assume a 2x gain from 2x lane width.

### 2.7 NUMA and worker locality

The lab's multicore results favor physical cores over SMT. For larger dual-socket systems, worker pinning, first-touch allocation and per-worker state placement may reduce remote-memory traffic and cache contention.

**Gate:** only prioritize NUMA after testing on a real multi-socket host. The current Xeon cloud VM is not sufficient to establish NUMA behavior.

## 3. Rejected and low-priority work

### 3.1 Dense Phi-prefix AVX2

An isolated AVX2 multi-lag prefix implementation matched the scalar output exactly over 20,000 randomized matrices and all 32 scaling values. However, it measured approximately 0.77x the scalar throughput (about 22–23% slower) on the EPYC 9V74 host.

The cause is consistent with the memory behavior: the kernel must emit many scattered/symmetric Phi cells and the scalar lane stores outweigh the reduced arithmetic instruction count.

**Decision:** do not integrate this dense version. The compact-indexed path has not been independently tested with a different storage strategy, but no further work is justified until a better store layout is demonstrated.

### 3.2 LPC-only SoA

The existing EXP-056 LPC-only SoA experiment regressed. Do not repeat it. EXP-067 targets a different decoder filter and keeps state SoA across frames.

### 3.3 AVX-512 pitch

The existing AVX-512 pitch experiment regressed on the tested Xeon setup. Do not reuse that implementation as a default.

## 4. Preliminary decision

The next development sequence should be:

1. Finish the decoder SoA pipeline and measure the complete decoder.
2. Build the PESQ/P.863 quality gate and legal review path.
3. Prototype Fixed-G1-RCM N=4 behind an experimental flag.
4. In parallel, prove or reject the exact branch-and-bound upper bound.
5. Only then decide whether N=3 or more aggressive approximate search is justified.
