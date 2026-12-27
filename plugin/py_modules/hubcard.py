"""The first lines of the card, "Where you left off", made of what a reader found in the save."""
import re

from ui_i18n import lang, t

SAVE_SLOT_PLACE = re.compile(r"^\s*(?:слот сохранения|saveslot_)", re.I)


def clean(v):
    return re.sub(r"\s+", " ", str(v)).strip() if v not in (None, "") else ""


def split_place(text):
    """"Vanaheim - The Jungle - Travel to Muspelheim" -> ("Vanaheim - The Jungle", "Travel to Muspelheim").

    The last dash divides, the way games sign their saves. A dash after a no-break space belongs to the name itself:
    there the line is not cut.
    """
    m = re.match(r"^(.*\S) +[-—–·]\s+(\S.*)$", str(text or ""))
    return (m.group(1), m.group(2)) if m else (text, "")


def _dashed(text):
    """Games join a realm and an area with a hyphen between spaces; in print that is a dash."""
    return re.sub(r" -(?= )", " —" if lang() in ("ru", "uk") else " –", text or "")


def _proven(save, field):
    """A field that is not proven makes no title; neither does the inner name of a slot."""
    value = save.get(field)
    if not value or field in (save.get("unproven") or ()) or SAVE_SLOT_PLACE.match(str(value)):
        return None
    return value


def _same_line(a, b):
    """A chapter that the line of the place already names, or the other way round, is not written twice."""
    a, b = clean(a).casefold(), clean(b).casefold()
    return a in b or b in a


def block_from_save(save):
    """The proven place is the title and the proven chapter stands under it. Without a place (a mission outside the
    map, a prologue before the first save point) the chapter itself becomes the title."""
    save = save or {}
    place, chapter = _proven(save, "place"), _proven(save, "chapter")
    detail = "" if "objective" in (save.get("unproven") or ()) else clean((save.get("progress") or {}).get("objective_desc"))
    if not place and not chapter and not detail:
        return None
    if place and chapter and not _same_line(place, chapter):
        title, sub = place, chapter
    else:
        title, sub = split_place(place) if place else (chapter or t("where_left_off"), "")
    detail = detail[:1].upper() + detail[1:]   # some games keep it as a piece of a sentence: "остановить культ"
    return {"kicker": t("where_left_off"), "title": _dashed(title), "sub": _dashed(sub), "detail": detail,
            "observed_at": float(save.get("observed_at") or 0) or None, "source": "save"}
