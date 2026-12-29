# BLEACH Rebirth of Souls evidence ledger

Status: BLOCKED (awaiting 3+ sequential playthrough saves)

## Evidence and framing

One private file of 1,800,787 bytes, length modulo 16 equal to 3. Shannon
entropy is 3.713105 bits per byte over the first 204800 bytes and 3.817689
over the whole file. The structural walk consumed it exactly, both as an
explicit file and via directory discovery. It produced 137419 records,
including 1450 containers and 135969 leaves, under a separate root count.
The 33 tag identities are represented only by local aliases in `tables.py`.

All offsets below are decimal and zero-based. The little-endian word at
offset 0 equals 91. Starting at 4, each record has three little-endian
32-bit words at relative offsets 0, 4 and 8. They behave as a type tag, a
field identifier and an index. At relative offset 12 a container has its
immediate child count followed by those child records in order. A leaf
instead has 1, 2, 4 or 8 opaque bytes and no padding. There is no generic
length word on a leaf. The word at absolute offset 16 counts 16 children.
The next top-level record starts at 276, exactly 4 + 16 + 16 * 16.
Thus the opening words fit nested counts without a separate offset table.

Each field run within one parent starts at index zero and increments by
one. Adjacent distinct fields reset the index. Repeated instances of a
parent tag have the same child identifiers, tags, order and run sizes.
The parser binds identifiers on first use and checks all subsequent
occurrences. It rejects tag collisions, repeated field runs, changed
indices, counts and lengths. No tag values, field IDs or leaf payloads
are embedded. A consistent relabeling, a change to a unique identifier or
a changed leaf can pass. This is structural validation only.

## Top-level map

The complete child grammar is in `tables.py`. Each pair there describes one
field run. The index range here refers to top-level ordinal positions,
distinct from the stored index. End offsets are exclusive.

| Ordinals | Start | End | Tag | Immediate children per record or leaf width |
| --- | ---: | ---: | --- | --- |
| 0 | 4 | 276 | A | 16 |
| 1 | 276 | 964 | C | 48 |
| 2 | 964 | 2884 | E | 136 |
| 3 | 2884 | 1723220 | F | 1024 |
| 4 | 1723220 | 1728625 | I | 65 |
| 5-12 | 1728625 | 1742961 | M | 30 |
| 13-14 | 1742961 | 1743025 | O | 1 |
| 15-16 | 1743025 | 1745705 | P | 29 |
| 17 | 1745705 | 1749609 | R | 4 |
| 18 | 1749609 | 1751673 | U | 128 |
| 19 | 1751673 | 1770505 | V | 1344 |
| 20 | 1770505 | 1770745 | W | 14 |
| 21 | 1770745 | 1787145 | Y | 1024 |
| 22 | 1787145 | 1795353 | Z | 512 |
| 23-24 | 1795353 | 1795609 | Pair | 7 |
| 25-84 | 1795609 | 1800409 | Grid | 4 |
| 85 | 1800409 | 1800537 | Tail | 8 |
| 86 | 1800537 | 1800617 | Quad | 4 |
| 87 | 1800617 | 1800745 | Last | 7 |
| 88 | 1800745 | 1800761 | X | 4 bytes |
| 89-90 | 1800761 | 1800787 | Byte | 1 byte |

The dominant F region contains 1024 G records at 2900 + 1680 * i.
Each holds 128 H leaves starting at 2916 + 1680 * i + 13 * j.
Across the tree there are 131619 one-byte, 1540 two-byte, 2806 four-byte
and 4 eight-byte leaves. The check on the whole layout is
4 + 1450 * 16 + 131619 * 13 + 1540 * 14 + 2806 * 16 + 4 * 20 = 1800787.
The first word is outside those records. No trailing bytes remain.

## Alternative explanations and limits

No GVAS, ZIP local header, gzip deflate header, Zstandard frame or current
or legacy LZ4 frame magic was found. None of three candidate dictionary-free
zlib headers yielded a complete stream within 4 MiB of output. At offsets
0, 16 and 32 no complete gzip, zlib or raw deflate stream consumed the
remainder. Raw deflate at 0 happens to stop after three input bytes with a
single output byte, leaving 1800784 bytes. This fails as an outer wrapper.

Neither leading nor trailing little-endian word matches standard CRC-32
over the remainder. The final word spans the end of the last header and
its one-byte payload. No standalone checksum or hash algorithm for
identifiers is established. The whole walk uses the original data directly.
There is no evidence requiring XOR, encryption or decompression to access
this structure. Leaf encodings, signedness and meanings remain unknown.

The schema is inferred from one instance. It admits only this exact shape
and size. Additional versions, missing arrays, optional fields and different
counts need separate evidence. Obtain at least three ordered files with
independent observations and controlled changes. Compare leaf paths and
verify official names and totals before exposing any fields. No story,
character, chapter, achievement or completion semantics are established.

## Validation scope

The 41 offline synthetic tests exercise the reader separately from the
private replay. Link metadata is simulated when Windows denies link creation.
The game was never launched. No gameplay facts, official strings for display,
or ordered proof stages are available. The strict gate requires at least
two ordered save stages and fails here. This pack requires at least three.
