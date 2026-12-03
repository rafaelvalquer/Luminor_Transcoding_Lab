# Security Review — CVE-2026-71980 in bcg729

**Date:** 2026-12-03  
**Affected lab dependency:** bcg729 commit `faaa895862165acde6df8add722ba4f85a25007d` (1.1.1-era source)  
**Status:** confirmed exposure in pinned source; remediation not yet implemented

## Finding

The lab's `tools/prepare.py` pins an upstream bcg729 revision whose `src/cng.c` contains the SID/comfort-noise decoding path associated with CVE-2026-71980.

The vulnerability record describes an out-of-bounds read in SID/comfort-noise processing when an RFC 3389 comfort-noise payload has zero length. The upstream issue is [bcg729 issue #23](https://github.com/BelledonneCommunications/bcg729/issues/23). The CVE record reports affected versions through 1.1.2.

The current upstream 1.1.2 release is therefore not, by itself, a complete remediation for this CVE.

## Required mitigation

Validate the RTP payload length and frame class before calling the decoder. Do not pass malformed or truncated data into the upstream bitstream parser.

At minimum, define and enforce the correct minimum length for:

- Active G.729 speech frames.
- G.729 Annex B SID frames.
- RFC 3389 comfort-noise payloads.

The exact acceptance rules must follow the applicable payload format and the decoder API contract. Reject invalid lengths at the SBC/RTP boundary; do not silently pad malformed payloads and pass them to the codec.

## Regression test matrix

| Input class | Cases | Expected behavior |
|---|---|---|
| RFC 3389 CN | Zero-length payload | Reject safely before decoder call |
| RFC 3389 CN | Minimum valid and maximum supported length | Decode without out-of-bounds access |
| G.729B SID | Truncated payload | Reject safely |
| G.729B SID | Valid payload | Decode normally |
| Active G.729 | Lengths below required frame size | Reject safely |
| Active G.729 | Valid frame | Decode normally |
| All classes | Null pointer / inconsistent length | Reject safely |
| All classes | Random payloads and lengths | No crash, OOB read or sanitizer finding |

Run the tests with AddressSanitizer and UndefinedBehaviorSanitizer, and add a fuzz target that varies frame flags, payload class and lengths.

## Release gate

- The fix must be in the SBC boundary or a maintained local bcg729 patch.
- The fix must be independent of performance feature flags.
- The regression tests must run on every supported build.
- Confirm the upstream issue and CVE status again before production release.
- Keep the unmodified baseline available for performance comparison, but do not expose the vulnerable path to untrusted RTP traffic.

## References

- [CVE-2026-71980](https://access.redhat.com/security/cve/CVE-2026-71980)
- [Upstream bcg729 issue #23](https://github.com/BelledonneCommunications/bcg729/issues/23)
- [bcg729 1.1.2 release](https://github.com/BelledonneCommunications/bcg729/releases)
