#!/usr/bin/env python3
"""Validate a Continue? Community JSON save reader definition and optionally test it on a save copy."""
from __future__ import annotations

import argparse
import configparser
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
if str(PY_MODULES) not in sys.path:
    sys.path.insert(0, str(PY_MODULES))

import community_readers
import deck_saves


def _locale_warnings(spec):
    for name, field in _fields(spec):
        texts = [(key, field.get(key)) for key in ("label", "prefix", "suffix")]
        texts.extend(("map", text) for text in field.get("map", {}).values())
        missing = {}
        for key, text in texts:
            if isinstance(text, dict) and set(text) != community_readers.LANGS:
                missing.setdefault(key, set()).update(community_readers.LANGS - set(text))
        for key, locales in missing.items():
            yield f"{name}.{key} uses English fallback for missing locales {', '.join(sorted(locales))}."
        if field.get("label") == {"en": "Review label"}:
            yield f"Replace the placeholder label in {name} before sharing."


def _fields(spec):
    for name in ("place", "objective"):
        if spec.get(name) is not None:
            yield name, spec[name]
    for fact in spec.get("facts", []):
        yield "facts." + fact["id"], fact


def _preview(spec, sample, lang, warnings):
    limit = community_readers.MAX_REGEX_TEXT if spec["format"] == "regex" else community_readers.MAX_SAVE
    try:
        data, observed = community_readers._read_file(sample.absolute(), limit)
    except (OSError, ValueError):
        return None, f"Use an ordinary readable save copy of at most {limit} bytes."
    if not data:
        return None, "The sample is empty. Choose a completed save copy."
    # Use the runtime extractor with the actual sample's WAL, without installing a
    # definition, redirecting the global roots or writing a path chosen by the spec.
    try:
        card = community_readers._card(spec, data, sample, observed, language=lang, warnings=warnings)
    except community_readers._WorkLimit as exc:
        return None, f"Reader limit reached ({exc}). Try a smaller sample or a simpler pattern."
    except (OSError, ValueError, TypeError, RecursionError, configparser.Error):
        return None, f"Could not parse the sample as {spec['format']}. Check encoding, compression and file integrity."
    if card:
        card.pop("source_path", None)
    return card, None


def validate_definition(
    spec_path: Path,
    *,
    appid_override: str | None = None,
    save_sample: Path | None = None,
    lang: str = "en",
) -> dict:
    try:
        raw, _ = community_readers._read_file(spec_path.absolute(), community_readers.MAX_SPEC)
    except ValueError as exc:
        raise ValueError(f"Use an ordinary definition file of at most {community_readers.MAX_SPEC} bytes") from exc
    spec = community_readers._json_loads(raw.decode("utf-8-sig"))
    community_readers._schema(spec)
    if lang not in community_readers.LANGS:
        raise ValueError("Unsupported preview language")
    warnings = list(_locale_warnings(spec))
    appid_str = community_readers.app_id(appid_override) if appid_override is not None else spec_path.stem
    if appid_str.isdigit():
        valid_id = community_readers.app_id(appid_str)
        if int(valid_id) in deck_saves.READERS:
            warnings.append(
                f"AppID {valid_id} already has a built-in Continue? reader (built-in readers always take precedence)."
            )
    else:
        warnings.append(
            f"Filename stem '{spec_path.stem}' is not a numeric Steam AppID; rename to '<appid>.json' when installing."
        )

    card, problem = _preview(spec, save_sample, lang, warnings) if save_sample is not None else (None, None)
    requested = dict(_fields(spec))
    present = {key for key in ("place", "objective") if card and card.get(key)}
    present.update("facts." + fact["id"] for fact in (card or {}).get("facts", []) if fact.get("id"))
    preview_ok = card is not None if save_sample is not None else None
    if preview_ok is False:
        warnings.append("no_card_from_sample")
    missing = [key for key in requested if key not in present] if save_sample is not None else []
    if problem:
        warnings.append(problem)
    for name in missing:
        field = requested[name]
        ref = "regex capture" if "pattern" in field else "path " + field["path"]
        hint = " Check the map keys." if "map" in field else ""
        if "count" in field:
            hint += " Count needs a list or an object."
        warnings.append(f"{name} did not match {ref}.{hint}")
    return {
        "ok": preview_ok is not False,
        "schema_ok": True,
        "preview_ok": preview_ok,
        "matched_fields": [key for key in requested if key in present] if save_sample is not None else [],
        "missing_fields": missing,
        "message": ("No card from this sample. Check the format, extraction paths and map values; "
                    "compare another local save copy. Schema validity alone does not prove a reader works.")
                   if preview_ok is False else None,
        "format": spec["format"],
        "root": spec["root"],
        "path": spec["path"],
        "facts_defined": len(spec.get("facts") or []),
        "warnings": warnings,
        "card": card,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("definition", type=Path, help="Path to <appid>.json community reader definition")
    parser.add_argument("--appid", help="Optional numeric Steam AppID override (when validating templates)")
    parser.add_argument("--save", type=Path, help="Optional copy of a save file to test extraction against")
    parser.add_argument("--lang", default="en", choices=sorted(community_readers.LANGS), help="Language for preview")
    args = parser.parse_args(argv)

    try:
        res = validate_definition(args.definition, appid_override=args.appid, save_sample=args.save, lang=args.lang)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        msg = type(exc).__name__ if isinstance(exc, OSError) else str(exc)
        print(json.dumps({"ok": False, "schema_ok": False, "preview_ok": None, "error": msg}, indent=2, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(res, indent=2, allow_nan=False))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
