# EXP-068 — Dense Phi-prefix AVX2 triage

**Status:** rejected in current form; retain the result to prevent repeated work  
**Host:** AMD EPYC 9V74 container environment  
**Scope:** isolated dense Phi matrix generation, not the compact-indexed production path

## Hypothesis

The fused Phi builder computes prefix correlations for independent lags. Eight lag accumulators can be updated in AVX2 lanes while preserving the scalar accumulation order within each lag.

For lag ℓ and prefix k:

[
S_ell(k)=S_ell(k-1)+h[k]h[k+ell] pmod{2^{32}}
]

Each lane represents one lag. Every lane advances k in ascending order, then applies the same fixed-point floor shift and sign multiplication as the scalar implementation.

## Correctness

- 20,000 randomized impulse/sign matrices.
- All 32 scaling values.
- Dense matrix output compared byte-for-byte with the scalar implementation.
- No mismatch.

## Performance

| Measurement | Scalar | AVX2 |
|---|---:|---:|
| Time per matrix | 787–792 ns | 1,015–1,025 ns |
| Relative throughput | 1.00x | 0.77x |

The AVX2 implementation was approximately 22–23% slower.

## Why it lost

The matrix builder must write prefix values to many individual cells and mirror the symmetric cells. The prototype reduced arithmetic instructions but added vector extraction, scalar lane processing and scattered/symmetric stores. The dense store pattern dominated the expected SIMD benefit.

## Decision

Do not integrate this implementation.

The result does not rule out a different compact-indexed storage strategy. However, any follow-up must demonstrate a better store layout before additional optimization work is justified. The V0.4 compact-indexed path is not to be replaced by this prototype.
