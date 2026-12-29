# ENSLAVED evidence ledger

Status: BLOCKED (awaiting 3+ sequential playthrough saves).

Two files from one Steam Cloud snapshot were inspected read-only. The campaign
and DLC are distinct containers. They cannot demonstrate a change over time.

| File | Bytes | Entropy in bits/byte | Payload bytes | Names | Archive bytes | Objects | Tags |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MAINSAVE | 3451 | 2.930804 | 3019 | 25 | 2549 | 9 | 74 |
| DLC1SAVE | 1096 | 2.031927 | 664 | 5 | 571 | 2 | 2 |

Entropy covers each entire file. For both, SHA-1 over bytes from offset 20
through EOF equals the first 20 bytes. This is a checksum observation only.
The next 408 bytes are zero. Neither file contained a complete framed zlib
stream at any candidate offset or the little-endian UE3 package magic.
The tagged data below can be read directly. No decompression is needed.

## Structure reproduced in both copies

Offsets are zero-based. Integers in this description are little-endian int32.

* At 428 the payload length equals file length minus 432. At 432 the name
  count precedes a table of length-prefixed, NUL-terminated ASCII identifiers
  starting at 436. Length includes the terminator.
* The next integer at 898 (main) or 521 (DLC) counts all remaining bytes.
  A 362-byte preamble follows. Its words at relative offsets 0 and 60 were
  14 and 22 in both files. Their meaning and other variants are unknown.
* At 1264 or 887 there is one sized object, then two counted lists of sized
  objects. The list counts are 1 and 7 for main, 1 and 0 for DLC. Each object
  starts with -1 and ends with the name index of `None`. Every size and
  terminator lands on the next expected boundary through EOF.
* Each tag holds a name index, type index, byte length and zero array index.
  Byte properties carry an additional enum type index before the four-byte
  value reference. Booleans use one inline byte with declared size zero.
  Integer and float payloads occupy four bytes. Strings have a length and
  terminator. The observed array sizes fit a count followed by four-byte
  elements. Nested object references remain opaque.
* The implementation caps names at 4096, objects at 1024 and tags at 16384.
  These are inspection limits. Unknown layouts are rejected.

## Evidence boundaries

The main archive contains one byte, 17 string, one array, five boolean,
seven object, 25 integer and 18 float tags. Field identifiers cover difficulty,
mission and checkpoint names, checkpoint state, achievement statistics,
kill trackers, completion counts, ammunition, vials and health. Several
objects repeat the same field names. Neither the active record nor the
meaning of individual array entries has been verified. DLC has only an
achievement array and a mission string in this snapshot.

The reader reports structural counts only. No values, digests, internal
mission strings or player identifiers are retained here. No official name
table or total was verified. The synthetic suite exercises positive examples,
malformed extents, checksums, property boundaries, source safety, account
separation and blocked table generation. It supplies no stage evidence.
