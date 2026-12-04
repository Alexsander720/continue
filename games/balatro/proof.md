# Balatro — Sequential Proof Record

- **AppID:** `2379780`
- **Status:** Proven across 3 chronological commits of a single playthrough (`jamesshenry/dotfiles`) + independent owner playthrough cross-check.
- **Format:** Raw DEFLATE (`wbits=-15`) Lua literal table (`return {...}`) written by `engine/string_packer.lua` in `settings.jkr`, `<slot>/profile.jkr`, and `<slot>/meta.jkr`. Parsed strictly without Lua execution (`_LuaParser`).

## Proven Fields

| Field | Fact ID | Stage 1 (`cdebf4da`) | Stage 2 (`d4bf6a7f`) | Stage 3 (`6cf5e280`) | Direction |
|---|---|---:|---:|---:|---|
| `wins` (`career_stats.c_wins`) | `wins` | `3` | `4` | `4` | Monotonic non-decreasing |
| `furthest_ante` (`high_scores.furthest_ante.amt`) | `ante` | `10` | `11` | `11` | Monotonic non-decreasing |
| `rounds` (`career_stats.c_rounds`) | `rounds` | `389` | `414` | `434` | Strictly increasing |
| `discovered` (`meta.jkr:discovered`) | `discovered` | `276` | `283` | `286` | Strictly increasing |

Profile names (`name` in `settings.jkr` / `profile.jkr`) are never exposed.
