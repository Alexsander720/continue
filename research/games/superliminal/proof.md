# Superliminal evidence ledger

Status: BLOCKED (awaiting 3+ sequential playthrough saves)

## Measured streams

One five-file set, zero ordered stages. All five passed individual and directory
inspection. Entropy is Shannon bits per byte over each complete file. The
supplied bytewise XOR mask 0x81 permutes the histogram and preserves entropy.

| File | Bytes | Entropy | First word |
| --- | ---: | ---: | ---: |
| Avocado | 59 | 3.605149 | 3 |
| DrPierceARealDr | 362 | 2.940108 | 3 |
| ExitSignPerson | 23 | 3.468577 | 1 |
| LoagieSonic | 58 | 3.542399 | 2 |
| SaturdayBeans | 100 | 4.721594 | 1 |

All offsets are decimal, zero-based and unchanged by the mask. Ranges use
exclusive ends. Each first word occupies [0,4). The reader calls it a version
for dispatch only. All four-byte integer fields below use little-endian
unsigned reads. Signedness is unresolved. Strings consist of one byte giving
the following ASCII byte count, without a terminator. All observed counts
are below 128. There is no evidence to choose between a fixed byte and a
multibyte length scheme for longer strings. The supported subset accepts
1..127 printable ASCII bytes without outer spaces. Each stream ends exactly
at the last field. There is no separate magic or leftover checksum word.

## Avocado and ExitSignPerson

| File | Range | Interpretation |
| --- | --- | --- |
| Avocado | [4,5), [5,18) | Length and identifier |
| Avocado | [18,19) | Binary-valued byte |
| Avocado | [19,31), [31,47), [47,59) | Ten little-endian binary32 candidates at offsets 19, 23, 27, 31, 35, 39, 43, 47, 51, 55 |
| ExitSignPerson | [4,8) | Additional word of unknown meaning |
| ExitSignPerson | [8,9), [9,22) | Length and identifier |
| ExitSignPerson | [22,23) | Binary-valued byte |

Both 13-byte ASCII identifiers are equal in the inspected snapshot. The reader treats each independently.
The float alignment gives three finite nonintegral values followed by
zero/unit components. Starting a byte earlier yields mostly tiny magnitudes.
A transform split 3+4+3 is plausible. Position, rotation, scale, checkpoint,
scene, chapter, completion and the meaning of either byte remain unverified.
The reader retains one finite tuple and computes its start from the string.

## DrPierceARealDr

[4,8) counts seven entries. Each length byte precedes the key, then a
four-byte element count, then exactly one binary byte per element.

| Protocol key | Length offset | Key span | Count offset | Elements | Array span |
| --- | ---: | --- | ---: | ---: | --- |
| PullFireAlarm | 8 | [9,22) | 22 | 67 | [26,93) |
| ClickFireExtinguisher | 93 | [94,115) | 115 | 94 | [119,213) |
| SeeConstellation | 213 | [214,230) | 230 | 7 | [234,241) |
| CollectChessPieces | 241 | [242,260) | 260 | 15 | [264,279) |
| ClickBlueprint | 279 | [280,294) | 294 | 15 | [298,313) |
| SodaTypes | 313 | [314,323) | 323 | 7 | [327,334) |
| ActualEggs | 334 | [335,345) | 345 | 8 | [349,357) |

The apparent trailing C in the first name is the low byte of 67. The same
boundary explains the caret after the second name. [357,361) is zero and
[361,362) is binary-valued. The split of those five residual bytes into a
reserved word and a flag is a conservative parsing convention. No field
meaning or alternate tail layout has been established. The reader checks
order, widths and every element. A sum counts set bytes only. The arrays
could contain unused positions, so their lengths cannot supply game totals.

## LoagieSonic

[4,8) and [8,12) are zero words of unknown purpose. [12,16) counts three
entries. Indices 0, 1, 2 occupy [16,20), [33,37), [47,51). Lengths occur
at 20, 37, 51. Text spans are [21,33), [38,47), [52,58). Spaces are part
of the strings. The decoder requires this index sequence and advances by
the supplied lengths. The strings suggest cosmetics. No slot semantics,
ownership or equipped state is established.

## SaturdayBeans

[4,8) counts seven distinct identifiers in the sample. Length offsets are
8, 25, 37, 53, 66, 78, 88. The corresponding text spans are [9,25),
[26,37), [38,53), [54,66), [67,78), [79,88), [89,100). The entries are
variable ASCII tokens; no unlock, platform achievement or finished-run
claim follows from their presence. The count drives parsing. The 128-entry
limit and duplicate rejection are safety policies, without a claim about
the game's maximum.

## What would prove a field

Collect matching sets from at least three ordered points of a single run.
Record the displayed scene independently and isolate a single interaction
between snapshots. Check the exact changed index against the in-game
counter, repeat for each proposed fact, and verify any denominator and
localized name in official data. Compare the two identifiers across a scene
change. The five files describe one observation, with no proof of monotonicity.

## Validation scope

The 51 offline synthetic tests exercise the reader separately from the
private replay. Link metadata is simulated when Windows denies link creation.
The game was never launched. No gameplay facts, official strings for display,
or ordered proof stages are available. The strict gate requires at least
two ordered save stages and fails here. This pack requires at least three.
