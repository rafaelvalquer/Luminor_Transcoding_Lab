# RND Executive Summary — Advanced Transcoding

**Date:** 2026-12-03  
**Baseline:** Luminor_Transcoding_Lab V0.4.0  
**Research branch:** `rnd/exp-067-decoder-synthesis-soa-avx2`

## What we found

- V0.4 already records 4.92% lower encoder CPU on Xeon, 6.94% on Ryzen Linux, 5.71% on the Ryzen bidirectional path and 7.21% on the Ryzen Windows PCMA encoder campaign.
- The next promising area not covered by the existing encoder work is the G.729 decoder.
- An isolated AVX2 SoA implementation of the decoder's 10th-order LPSynthesisFilter matched the scalar reference exactly across 20,000 randomized eight-channel frames. It measured a median 4.74x speedup for that kernel on the available EPYC 9V74 host, including input/output transposition.
- The dense Phi-prefix AVX2 experiment was exact but 22–23% slower than scalar. It has been rejected in its current form.
- Published Fixed-G1-RCM research reports large reductions in candidate-search count with similar PESQ/MOS-LQO on its own corpus. It is a known algorithm, not a new Luminor discovery, and changes encoder decisions.
- An exact branch-and-bound method that uses heuristic ordering but certifies the original winner is a promising mathematical research direction; its upper bound and overflow rules are not yet proven against the actual bcg729 search.

## What is new relative to this lab

1. EXP-067 introduces a decoder-side SoA SIMD microkernel; the lab's earlier SoA experiment targeted LPC autocorrelation and regressed.
2. The Fixed-G1-RCM method is newly identified for this lab, but already published externally.
3. Exact branch-and-bound certification is a proposed new formulation, not yet implemented or proven.

## What worked

- Decoder synthesis filter: exact microkernel output/state match and a promising isolated speedup.
- Existing V0.4 encoder improvements remain the best measured end-to-end results.

## What did not work

- Dense Phi-prefix AVX2: exact but slower.
- Existing LPC-only SoA and AVX-512 pitch experiments remain rejected based on their recorded results.

## What has not been proven

- No new full-decoder or full-transcoding CPU reduction has been measured yet.
- No new calls/worker or simultaneous-call capacity gain has been established.
- EXP-067 has not yet been run on Ryzen 5950X or Xeon 8259CL.
- The RCM search has not been implemented in bcg729 and has no Portuguese quality result.
- The exact branch-and-bound idea has no completed proof or prototype.
- A complete PESQ/P.863 non-inferiority gate is not yet present in the lab.

## Mandatory issues before production

1. Remediate CVE-2026-71980 with explicit RTP/CN/SID payload-length validation and regression tests.
2. Resolve the bcg729 GPLv3 versus proprietary-license path for commercial distribution.
3. Review patent claims and territorial coverage before incorporating RCM/GPR/IFPR-like search methods.
4. Add a reproducible perceptual-quality gate and complete real-time capacity tests.

## Recommended next sequence

1. Integrate EXP-067 behind a feature flag in the experimental decoder.
2. Keep decoder state SoA across as many adjacent filters as practical.
3. Validate exactness against official vectors and an independent decoder.
4. Measure full decoder and full transcoding on Ryzen and Xeon, Windows and Linux.
5. Add the PESQ/P.863 quality harness.
6. Prototype Fixed-G1-RCM N=4 only in a research branch after patent review; test N=3 only if N=4 passes.
7. Prove or reject the exact branch-and-bound bound.

**Conclusion:** the first promising new direction is decoder-wide SoA SIMD, not another encoder AVX2 variation. EXP-067 justifies continuing, but the project has not yet demonstrated a new end-to-end gain beyond V0.4.
