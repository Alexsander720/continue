# Sifu evidence ledger

Status: BLOCKED (awaiting 3+ sequential playthrough saves)

## Four files from two unordered states

All four private copies passed the bounded measurement path individually and
together. Entropy is Shannon bits per byte on the first min(size, 204800)
bytes, here the entire file. Repeats count complete aligned 16-byte blocks
minus distinct blocks. The suffix marks a supplied copy. It cannot date a
state or establish a backup policy.

| File | Bytes | Entropy | Blocks | Repeats | Most frequent block occurrences |
| --- | ---: | ---: | ---: | ---: | ---: |
| SifuProfile.sav | 22752 | 7.982471 | 1422 | 414 | 9 |
| SifuProfile-1.sav | 22752 | 7.982295 | 1422 | 415 | 9 |
| SifuSaveGame0.sav | 31584 | 7.975073 | 1974 | 590 | 23 |
| SifuSaveGame0-1.sav | 130080 | 7.985907 | 8130 | 4912 | 167 |

All lengths are divisible by 16. The slot sizes differ by 98496 bytes
(6156 blocks). No framing supports interpreting that difference as progress.
The profiles differ in seven aligned blocks beginning at decimal offsets
0, 16, 4608, 13296, 13344, 18016 and 18320. Of the 1974 slot blocks within
the shorter extent, 900 match at the same offset. The slot interval
[32,14080) is identical. The two slots have 732 distinct aligned blocks in
common. All four end with the same final block. There is no common first
byte between either pair. No header hash is retained because the changing
prefix has no established public, non-identifying boundary.

## Container checks

No clear GVAS marker, SaveGame or Property token was found anywhere.
No gzip header with deflate method, ZIP local header, standard Zstandard
frame, current or legacy LZ4 frame, or Unreal package magic was found.
At offsets 0, 16 and 32 there was no complete zlib, gzip or raw deflate
stream consuming the remainder, and no match for the small set of common
Oodle block prefixes screened. All 91 plausible dictionary-free zlib
headers across the four files failed to yield a complete stream within
4 MiB of output. Header screening cannot exclude custom wrappers, raw
blocks or other codecs. No proprietary decompressor was used.

A standard CRC-32 of the bytes after the first word did not match that word
as a little-endian integer. The corresponding final-word test also failed.
There is no demonstrated CRC layout. The two changing leading blocks are
not enough to identify a header, IV, checksum or size. No positive evidence
for simple XOR encoding, a specific UE serialization, Oodle, AES, mode or
key was found. The repeated blocks and high entropy are compatible with a
deterministic block transform. They cannot identify it. No attempt was made
to defeat a protection layer.

## Evidence still needed

The scaffold accepts only the four observed basenames, at least two blocks,
16-byte alignment and at most 8 MiB. A clear GVAS header would require a
different reader. An arbitrary aligned input or a block-aligned truncation
can satisfy these filters. The diagnostic always reports unverified
serialization. No confidence threshold is inferred from entropy.

An authorized plaintext export or a documented readable format is needed
before any semantic parsing. Retain profile and slot files together at three
or more ordered points with independently observed in-game values. Confirm
which stream changes, identify the corresponding typed fields, and source
display names and totals from official data. No player, age, location,
objective, score, unlock or completion field is established.

## Validation scope

The 35 offline synthetic tests exercise the reader separately from the
private replay. Link metadata is simulated when Windows denies link creation.
The game was never launched. No gameplay facts, official strings for display,
or ordered proof stages are available. The strict gate requires at least
two ordered save stages and fails here. This pack requires at least three.
