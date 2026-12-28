#!/usr/bin/env python3
"""Validate a Continue? Community JSON save reader definition and optionally test it on a save copy."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
if str(PY_MODULES) not in sys.path:
    sys.path.insert(0, str(PY_MODULES))

import community_readers
import deck_saves


def validate_definition(
    spec_path: Path,
    *,
    appid_override: str | None = None,
    save_sample: Path | None = None,
    lang: str = "en",
) -> dict:
    raw = spec_path.read_bytes()
    if len(raw) > community_readers.MAX_SPEC:
        raise ValueError(f"Definition exceeds {community_readers.MAX_SPEC} bytes")
    spec = json.loads(raw.decode("utf-8-sig"))
    parts = community_readers._schema(spec)

    warnings: list[str] = []
    appid_str = appid_override or spec_path.stem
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

    card = None
    if save_sample is not None:
        sample_bytes = save_sample.read_bytes()
        if len(sample_bytes) > community_readers.MAX_SAVE:
            raise ValueError(f"Save sample exceeds {community_readers.MAX_SAVE} bytes")
        # Run through the real community_readers.read() pipeline in an isolated temporary root
        with tempfile.TemporaryDirectory(prefix="cr_validate_") as td:
            td_path = Path(td)
            data_dir = td_path / "data"
            cr_dir = data_dir / "community_readers"
            cr_dir.mkdir(parents=True)
            test_appid = appid_str if appid_str.isdigit() else "999999"
            (cr_dir / f"{test_appid}.json").write_bytes(raw)
            fake_root = td_path / "root"
            if spec.get("account_dir_wildcard"):   # only a numeric folder counts as an account, as on a real PC
                parts = ["1" if part == "YOUR_STEAM_ID" else part for part in parts]
            target_save = fake_root.joinpath(*parts)
            target_save.parent.mkdir(parents=True, exist_ok=True)
            target_save.write_bytes(sample_bytes)

            orig_roots = community_readers._roots
            orig_lang = os.environ.get("CONTINUE_LANG")
            community_readers._roots = lambda _aid, _kind: [fake_root]
            os.environ["CONTINUE_LANG"] = lang
            try:
                card = community_readers.read(test_appid, data_dir)
            finally:
                community_readers._roots = orig_roots
                if orig_lang is None:
                    os.environ.pop("CONTINUE_LANG", None)
                else:
                    os.environ["CONTINUE_LANG"] = orig_lang

    if card:
        card.pop("source_path", None)  # Preview output must not expose the temporary/local root.
    requested = [key for key in ("place", "objective") if key in spec]
    requested += ["facts." + fact["id"] for fact in spec.get("facts", [])]
    present = {key for key in ("place", "objective") if card and card.get(key)}
    present.update("facts." + fact["id"] for fact in (card or {}).get("facts", []) if fact.get("id"))
    preview_ok = card is not None if save_sample is not None else None
    if preview_ok is False:
        warnings.append("no_card_from_sample")
    return {
        "ok": preview_ok is not False,
        "schema_ok": True,
        "preview_ok": preview_ok,
        "matched_fields": [key for key in requested if key in present] if save_sample is not None else [],
        "missing_fields": [key for key in requested if key not in present] if save_sample is not None else [],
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
    except (OSError, ValueError, TypeError) as exc:
        msg = type(exc).__name__ if isinstance(exc, OSError) else str(exc)
        print(json.dumps({"ok": False, "schema_ok": False, "preview_ok": None, "error": msg}, indent=2, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
