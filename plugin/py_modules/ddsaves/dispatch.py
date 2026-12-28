"""Bounded read-only Dispatch (AdHoc Studio, appid 2592160) UE4 GVAS save reader.

Reads unencrypted Index.sav and SaveSlot0..3.sav (UAdHocSaveGameV1 / UAdHocSaveGameV2).
Sequential 4-stage playthrough proof and SHA-256 provenance: games/dispatch/proof.md.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import re
import stat
import struct

from ddsaves import gvas
from ddsaves._common import (
    empty, finish, is_unsafe_path, labels, lang, LANGUAGES, num, proton_user, read_candidates,
    save_candidates,
)

from ddsaves._engines import SaveFormatError, bounded_read_bytes

APPID = 2592160
MAX_BYTES = 16 * 1024 * 1024
MAX_INDEX_BYTES = 512 * 1024
MAX_DIR_ENTRIES = 512
MAX_SNAPSHOTS = 4096
MAX_KV_PAIRS = 16384

# Proven totals from unencrypted Master.strings.bank (Ep101..Ep108) and
# Dispatch-Win64-Shipping.exe reflection enum EShiftName::Shift_1..Shift_8c.
TOTAL_EPISODES = 8
TOTAL_SHIFTS = 13

_SLOT_RE = re.compile(r"SaveSlot([0-9]+)\.sav\Z", re.IGNORECASE)
_SHIFT_RE = re.compile(r"EShiftName::Shift_(?:[1267]|[345][ab]|8[abc])")

_SGP_FIELDS = frozenset({"BranchRating", "CurrentCareerRank", "FinishedHackingLevels", "SavedShiftStats"})
_HERO_FIELDS = {"Level": None, "ScenarioData": {"ScenariosSent", "ScenariosPassed"}}

_HERO_LITERAL_JOIN_KEYS = frozenset({
    "PHD_95aKZaF6Zkane31zuLSOTQ",
    "PHD_-p-VsXbF0kSrSTXW_cJ1Rw",
    "PHD_CRofULXuZkueK4hQ7Vz4NA",
    "PHD_sd6HA5viZkCLq3YPEQdV_w",
    "PHD_Xmiej1vzMU-bIQA7xYOsCg",
    "PHD_k2kbWhRTZEqBAd6MBzgBoA",
    "PHD_wbkOkc6I9UGmWHgYxmdjqA",
    "PHD_z11IY9uhfUaDx4AnKWxggw",
    "PHD_dwHWpzXf7kGt2J_fIUHuGQ",
})


def _unsafe(path: Path) -> bool:
    return is_unsafe_path(path)


def _default_dirs() -> list[Path]:
    roots: list[Path] = []
    explicit = os.environ.get("CONTINUE_DISPATCH_SAVE_DIR")
    if explicit:
        roots.append(Path(explicit))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(Path(local) / "Dispatch/Saved/SaveGames")
    profile = os.environ.get("USERPROFILE")
    if profile:
        roots.append(Path(profile) / "AppData/Local/Dispatch/Saved/SaveGames")
        roots.append(Path(profile) / "Saved Games/Dispatch/Saved/SaveGames")
    for user in proton_user(APPID):
        roots.append(user / "AppData/Local/Dispatch/Saved/SaveGames")
        roots.append(user / "Saved Games/Dispatch/Saved/SaveGames")
    out: list[Path] = []
    seen: set[str] = set()
    for folder in roots:
        key = str(folder)
        if key not in seen and not _unsafe(folder) and folder.is_dir():
            seen.add(key)
            out.append(folder)
    return out


def _read_index_meta(folder: Path) -> tuple[str | None, dict[str, int]]:
    idx = folder / "Index.sav"
    if _unsafe(idx) or not idx.is_file():
        return None, {}
    try:
        raw = bounded_read_bytes(idx, max_bytes=MAX_INDEX_BYTES)
        parsed = gvas.read(raw)
    except Exception:
        return None, {}
    cls = str(parsed.get("class") or "")
    if "AdHocSaveIndex" not in cls:
        return None, {}
    props = parsed.get("props")
    if not isinstance(props, dict):
        return None, {}
    active_slot = None
    slot_enum = props.get("SaveSlot")
    if isinstance(slot_enum, str) and "Slot" in slot_enum:
        suffix = slot_enum.split("::")[-1]
        if suffix.startswith("Slot") and suffix[4:].isdigit():
            active_slot = f"saveslot{suffix[4:]}.sav"
    slot_times: dict[str, int] = {}
    meta_list = props.get("SaveMetadata")
    if isinstance(meta_list, list):
        for item in meta_list[:32]:
            if isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[1], dict):
                skey = str(item[0]).split("::")[-1]
                if skey.startswith("Slot") and skey[4:].isdigit():
                    ticks = item[1].get("SaveTimeUTC")
                    if type(ticks) is int and ticks >= 0:
                        slot_times[f"saveslot{skey[4:]}.sav"] = ticks
    return active_slot, slot_times


def _folder_slots(folder: Path) -> list[tuple[tuple[int, int, int], Path]]:
    if _unsafe(folder) or not folder.is_dir():
        return []
    subfolders = [folder]
    local_only = folder / "LocalOnly"
    if not _unsafe(local_only) and local_only.is_dir():
        subfolders.append(local_only)
    ranked: list[tuple[tuple[int, int, int], Path]] = []
    seen_entries = 0
    for cur in subfolders:
        active_name, slot_times = _read_index_meta(cur)
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    seen_entries += 1
                    if seen_entries > MAX_DIR_ENTRIES:
                        raise SaveFormatError("directory entry bound")
                    if not _SLOT_RE.fullmatch(entry.name):
                        continue
                    cand = Path(entry.path)
                    if _unsafe(cand):
                        continue
                    try:
                        st = cand.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES or st.st_size < 32:
                        continue
                    low = entry.name.lower()
                    is_active = 1 if (active_name and low == active_name) else 0
                    ticks = slot_times.get(low, 0)
                    ranked.append(((is_active, ticks, st.st_mtime_ns), cand))
        except OSError:
            continue
    ranked.sort(key=lambda item: item[0], reverse=True)
    return ranked


def _candidates(path_or_dir=None):
    if path_or_dir is not None:
        raw = Path(path_or_dir)
        if _unsafe(raw):
            return None
        resolved = Path(os.path.abspath(raw))
        if resolved.is_file():
            if resolved.name.lower() == "index.sav" or resolved.suffix.lower() != ".sav":
                return None
            return resolved
        if resolved.is_dir():
            sub_sg = resolved / "Saved/SaveGames"
            target_dir = sub_sg if (not _unsafe(sub_sg) and sub_sg.is_dir()) else resolved
            ranked = _folder_slots(target_dir)
            return [path for _, path in ranked]
        return None

    all_ranked: list[tuple[tuple[int, int, int], Path]] = []
    for folder in _default_dirs():
        all_ranked.extend(_folder_slots(folder))
    if not all_ranked:
        return None
    all_ranked.sort(key=lambda item: item[0], reverse=True)
    return [path for _, path in all_ranked]


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


class _StatsReader(gvas.Reader):
    """Validate the UE4 tags before the generic decoder discards their types."""

    _NONE_TERMINATORS = (
        b"\x05\x00\x00\x00None\x00",
        b"\xfb\xff\xff\xffN\x00o\x00n\x00e\x00\x00\x00",
    )

    def tag(self):
        start = self.p
        tag = super().tag()
        if tag is None and self.b[start:self.p] in self._NONE_TERMINATORS:
            self._struct_end = self.p
        return tag

    def props(self, end=None, only=None):
        self._struct_end = None
        result = super().props(end, only)
        # Each struct needs its own None tag. Neither the enclosing byte
        # limit nor the final nested struct's terminator can stand in for it.
        if self._struct_end != self.p:
            raise ValueError("unterminated stats struct")
        self._struct_end = None
        return result

    def value(self, tree, size, t=None, in_container=False, only=None):
        if t is None:
            # Only the shift keys matter. Walk the tagged struct boundaries.
            return super().value(tree, size, t, in_container, only=())

        name = t["name"]
        if name == "BranchRating":
            valid = (t["type"], size) in (("FloatProperty", 4), ("DoubleProperty", 8))
        elif name in ("CurrentCareerRank", "Level", "ScenariosSent", "ScenariosPassed"):
            valid = tree == ["IntProperty"] and size == 4
        elif name == "ScenarioData":
            valid = tree == ["StructProperty", ["PersistentHeroScenarioData"]]
        elif name in ("SavedShiftStats", "FinishedHackingLevels"):
            expected = (["MapProperty", ["EnumProperty"], ["StructProperty"]]
                        if name == "SavedShiftStats" else ["SetProperty", ["StrProperty"]])
            if tree != expected or size < 8:
                return None
            # These are full snapshots. A delta with removed keys would need
            # a base collection and has a different layout.
            removed, count = struct.unpack_from("<ii", self.b, self.p)
            valid = removed == 0 and 0 <= count <= MAX_KV_PAIRS
        else:
            return None
        if not valid or t["index"] != 0:
            return None
        end = self.p + size
        value = super().value(tree, size, t, in_container, only)
        return value if self.p == end else None


def _stats(data, fields, limit):
    if not isinstance(data, (bytes, bytearray, list)) or not 4 <= len(data) <= limit:
        return {}
    try:
        reader = _StatsReader(bytes(data))
        props = reader.props(only=fields)
        return props if reader.p == len(data) else {}
    except (ValueError, TypeError, struct.error):
        return {}


def _scenario_totals(heroes):
    passed_total = sent_total = 0
    for hero in heroes:
        stats = hero.get("ScenarioData")
        if not isinstance(stats, dict):
            return None, None
        passed, sent = stats.get("ScenariosPassed"), stats.get("ScenariosSent")
        if type(passed) is not int or type(sent) is not int or not 0 <= passed <= sent <= 100_000:
            return None, None
        passed_total += passed
        sent_total += sent
    return (passed_total, sent_total) if sent_total else (None, None)


class _SlotReader(gvas.Reader):
    """Reject KeyDataPairs maps whose declared size leaves unread trailing bytes."""

    def value(self, tree, size, t=None, in_container=False, only=None):
        if t is not None and t.get("name") == "KeyDataPairs" and size is not None:
            if tree[:1] != ["MapProperty"] or size < 8:
                raise SaveFormatError("malformed KeyDataPairs map")
            removed = struct.unpack_from("<i", self.b, self.p)[0]
            if removed != 0:
                raise SaveFormatError("unexpected KeyDataPairs delta map")
            end = self.p + size
            val = super().value(tree, size, t, in_container, only)
            if self.p != end:
                raise SaveFormatError("malformed KeyDataPairs map length")
            return val
        return super().value(tree, size, t, in_container, only)


def _parse_slot(raw: bytes) -> dict:
    if len(raw) < 32 or len(raw) > MAX_BYTES or raw[:4] != b"GVAS":
        raise SaveFormatError("not a GVAS Dispatch slot")
    try:
        parsed = gvas.read(raw, reader_cls=_SlotReader)
    except SaveFormatError:
        raise
    except Exception as exc:
        raise SaveFormatError("invalid GVAS stream") from exc
    cls = str(parsed.get("class") or "")
    if not (cls.endswith("AdHocSaveGameV2") or cls.endswith("AdHocSaveGameV1")):
        raise SaveFormatError("unexpected SaveGame class")
    props = parsed.get("props")
    if not isinstance(props, dict):
        raise SaveFormatError("missing SaveGame props")
    snapshots = props.get("SceneSnapshots")
    gdata_raw = props.get("GlobalDataSection")
    if not isinstance(snapshots, list) or len(snapshots) > MAX_SNAPSHOTS or not snapshots:
        raise SaveFormatError("missing SceneSnapshots")
    if isinstance(gdata_raw, list):
        gdata_keys = [str(item[0]) for item in gdata_raw[:MAX_KV_PAIRS] if isinstance(item, (list, tuple)) and item]
    elif isinstance(gdata_raw, dict):
        gdata_keys = [str(k) for k in list(gdata_raw.keys())[:MAX_KV_PAIRS]]
    else:
        raise SaveFormatError("missing GlobalDataSection")

    unlocked_eps: set[int] = set()
    artbook_chapters = 0
    comics_count = 0
    for key in gdata_keys:
        if "PlayerChoices.Episode" in key:
            tail = key.rsplit("Episode", 1)[-1]
            if tail.isdigit():
                ep = int(tail)
                if 1 <= ep <= TOTAL_EPISODES:
                    unlocked_eps.add(ep)
        elif "Artbook.Chapter" in key:
            tail = key.rsplit("Chapter", 1)[-1]
            if tail.isdigit():
                ch = int(tail)
                if 1 <= ch <= 32:
                    artbook_chapters = max(artbook_chapters, ch)
        elif "Comics.Comic" in key:
            tail = key.rsplit("Comic", 1)[-1]
            if tail.isdigit():
                cm = int(tail)
                if 1 <= cm <= 32:
                    comics_count = max(comics_count, cm)

    choices_set: set[str] = set()
    played_set: set[str] = set()
    bool_vars: dict[str, bool] = {}
    named_vars: dict[str, float] = {}
    sgp_data = None
    hero_data = {}
    ec_seen: set[str] = set()

    for snap in snapshots:
        pairs = snap.get("KeyDataPairs") if isinstance(snap, dict) else None
        if not isinstance(pairs, list) or len(pairs) > MAX_KV_PAIRS:
            raise SaveFormatError("invalid snapshot pairs")
        for item in pairs:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                raise SaveFormatError("invalid snapshot entry")
            k, v = item
            if not isinstance(k, str) or not isinstance(v, dict):
                raise SaveFormatError("invalid snapshot key or value")
            if k.startswith("EC_"):
                ec_seen.add(k)
            elif k.startswith("CHOICE_"):
                choices_set.add(k)
            elif k.startswith("PLAYED_"):
                played_set.add(k)
            elif k.startswith("BV_"):
                db = v.get("Data")
                if isinstance(db, (bytes, bytearray, list)) and len(db) >= 1:
                    bool_vars[k[3:]] = bool(db[0])
            elif k.startswith("NV_"):
                db = v.get("Data")
                if isinstance(db, (bytes, bytearray, list)) and len(db) >= 4:
                    fval = struct.unpack("<f", bytes(db[:4]))[0]
                    if math.isfinite(fval):
                        named_vars[k[3:]] = round(fval, 2)
            elif k.startswith("SGP_"):
                sgp_data = v.get("Data")
            elif k in _HERO_LITERAL_JOIN_KEYS:
                hero_data[k] = v.get("Data")

    # Only the last SGP_ snapshot describes current progress. Skip unrelated
    # SavedEpisodeStats by tag size: its binary map keys are not tagged structs.
    sgp_props = _stats(sgp_data, _SGP_FIELDS, MAX_BYTES)
    heroes_props = [_stats(data, _HERO_FIELDS, 512 * 1024) for data in hero_data.values()]

    raw_rating = sgp_props.get("BranchRating")
    branch_rating = raw_rating if type(raw_rating) is float and 0 <= raw_rating <= 5 else None

    raw_rank = sgp_props.get("CurrentCareerRank")
    career_rank = raw_rank if type(raw_rank) is int and 0 <= raw_rank <= 100 else None

    raw_hacks = sgp_props.get("FinishedHackingLevels")
    hacks_completed = None
    if isinstance(raw_hacks, list) and all(isinstance(key, str) and key.strip() for key in raw_hacks):
        hacks_completed = len(set(raw_hacks))

    raw_shifts = sgp_props.get("SavedShiftStats")
    last_shift = None
    shifts_completed = None
    if isinstance(raw_shifts, list):
        shift_ids = set()
        for key, stats in raw_shifts:
            if not isinstance(key, str) or not _SHIFT_RE.fullmatch(key) or not isinstance(stats, dict):
                break
            shift_ids.add(key)
        else:
            if len(shift_ids) <= TOTAL_SHIFTS:
                shifts_completed = len(shift_ids)
                last_shift = raw_shifts[-1][0].split("::")[-1] if raw_shifts else None

    # Effective episode count: unlocked episodes in GlobalDataSection, bounded by [1..8]
    # Note: on post-finale slots that reset Episode choice replay menu to 1 while retaining all 8 EC_ snapshots,
    # max(len(unlocked_eps), min(TOTAL_EPISODES, len(ec_seen))) reflects reached episode progress monotonically.
    episodes_reached = max(len(unlocked_eps), min(TOTAL_EPISODES, len(ec_seen)))
    if episodes_reached == 0 and not shifts_completed and not choices_set:
        raise SaveFormatError("empty Dispatch progression")

    scenarios_passed, scenarios_sent = _scenario_totals(heroes_props)
    hero_levels_sum = 0
    for h in heroes_props:
        lvl = h.get("Level")
        if type(lvl) is not int or not 0 <= lvl <= 100:
            hero_levels_sum = None
            break
        hero_levels_sum += lvl

    return {
        "episodes_reached": episodes_reached,
        "shifts_completed": shifts_completed,
        "last_shift": last_shift,
        "branch_rating": branch_rating,
        "career_rank": career_rank,
        "scenarios_passed": scenarios_passed,
        "scenarios_sent": scenarios_sent,
        "hacks_completed": hacks_completed,
        "hero_levels_sum": hero_levels_sum,
        "heroes_count": len(heroes_props),
        "decisions_count": len(bool_vars),
        "choices_count": len(choices_set),
        "played_lines_count": len(played_set),
        "artbook_chapters": artbook_chapters,
        "comics_count": comics_count,
        "robert_hero_score": named_vars.get("Robert Hero", 0.0),
        "robert_antihero_score": named_vars.get("Robert Antihero", 0.0),
        "robert_mentor_counter": named_vars.get("RobertMentorCounter", 0.0),
    }


def _empty(reason: str) -> dict:
    out = empty(reason)
    out.update(proven=[], fact_sources={}, field_sources={})
    return out


def _read_one(path_or_dir=None, *, language=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("dispatch: save slot not found")
        parsed = _parse_slot(bounded_read_bytes(path, max_bytes=MAX_BYTES))
        fields = (
            "episodes_reached", "shifts_completed", "branch_rating", "career_rank",
            "scenarios_passed", "scenarios_sent", "hacks_completed", "hero_levels_sum",
            "heroes_count", "decisions_count", "choices_count", "played_lines_count",
            "artbook_chapters", "comics_count",
        )
        progress = {key: parsed[key] for key in fields if parsed[key] is not None}
        requested = language.strip().lower() if isinstance(language, str) else ""
        code = lang() if language is None else (requested if requested in LANGUAGES else "en")
        names, own = labels()["labels"], labels()["ui"]
        facts = []
        fact_sources = {}

        def add_fact(key, source, value):
            facts.append({"id": key, "icon": key, "label": names[key][code], "value": value})
            fact_sources[key] = source

        if "shifts_completed" in progress:
            add_fact("shifts", "shifts_completed", f"{progress['shifts_completed']} / {TOTAL_SHIFTS}")
        if "branch_rating" in progress:
            rating = progress["branch_rating"]
            shown = 5.0 if rating == 5.0 else min(round(rating, 2), 4.99)
            add_fact("branch_rating", "branch_rating", num(shown, code, 2) + " / 5")
        if "scenarios_passed" in progress and "scenarios_sent" in progress:
            add_fact("dispatches", "scenarios_passed", f"{progress['scenarios_passed']} / {progress['scenarios_sent']}")
        if "hacks_completed" in progress:
            add_fact("hacks", "hacks_completed", str(progress["hacks_completed"]))
        # The names of the episodes sit in the encrypted part of the game, so the card counts them in our own words.
        chapter = own["episode_of"][code].format(n=parsed["episodes_reached"], total=TOTAL_EPISODES) if parsed["episodes_reached"] else None
        proven = [*progress, "chapter"] if chapter else list(progress)
        card = finish(
            {
                "place": None,
                "chapter": chapter,
                "objective": None,
                "progress": progress,
                "facts": facts,
                "unproven": ["place", "objective"] if chapter else ["place", "chapter", "objective"],
            },
            path,
        )
        card["proven"] = proven
        card["fact_sources"] = fact_sources
        card["field_sources"] = {k: "SaveSlot GVAS" for k in proven}
        return card
    except (OSError, ValueError, TypeError, KeyError, struct.error, SaveFormatError) as exc:
        return _empty(f"dispatch: {type(exc).__name__}")


def read(path_or_dir=None, *, language=None):
    return read_candidates(_candidates, _read_one, path_or_dir, language=language)
