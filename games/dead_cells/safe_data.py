"""Bounded immutable snapshots and XML; no xml.etree dependency or source writes."""
import json
import os
from pathlib import Path
import stat
from ddsaves._engines import bounded_read_bytes, SaveFormatError

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

LIMIT = 64 * 1024 * 1024
LANGUAGES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")


def checked_directory(path):
    path = Path(path)
    if ".." in path.parts:
        raise SaveFormatError("parent traversal")
    path = Path(os.path.abspath(path))
    for part in [*reversed(path.parents), path]:
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or _is_reparse_link(info):
            raise SaveFormatError("linked directory")
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise SaveFormatError("expected directory")
    return path


def snapshot(path):
    return bounded_read_bytes(path, max_bytes=LIMIT)


def empty(progress=None):
    progress = {} if progress is None else progress
    return {"place": None, "chapter": None, "objective": None,
            "progress": progress, "facts": [], "proven": [],
            "unproven": sorted(progress), "fact_sources": {}}


def xml_tree(raw, root_name):
    """Expat with depth/node caps; no DTD, entities, external I/O, or recovery."""
    if not isinstance(raw, bytes) or len(raw) > LIMIT:
        raise SaveFormatError("XML size limit")
    import pyexpat  # Public read() catches ImportError on constrained Deck builds.
    parser = pyexpat.ParserCreate()
    stack, roots = [], []
    nodes = 0

    def reject(*args):
        raise SaveFormatError("XML declarations forbidden")

    def start(tag, attrs):
        nonlocal nodes
        nodes += 1
        if nodes > 100_000 or len(stack) >= 64 or len(attrs) > 128:
            raise SaveFormatError("XML complexity limit")
        node = [tag, dict(attrs), [], []]
        if stack:
            stack[-1][3].append(node)
        else:
            roots.append(node)
        stack.append(node)

    def text(value):
        if stack:
            stack[-1][2].append(value)

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: stack.pop()
    parser.CharacterDataHandler = text
    parser.StartDoctypeDeclHandler = reject
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    try:
        parser.Parse(raw, True)
    except pyexpat.ExpatError as exc:
        raise SaveFormatError("malformed XML") from exc
    if len(roots) != 1 or roots[0][0] != root_name:
        raise SaveFormatError("unexpected XML root")
    return roots[0]


def child(node, name):
    found = [item for item in node[3] if item[0] == name]
    if len(found) > 1:
        raise SaveFormatError("duplicate scalar")
    return found[0] if found else None


def scalar(node):
    if node[3]:
        raise SaveFormatError("nested scalar")
    return "".join(node[2]).strip()


def integer(node, *, minimum=0, maximum=2**63-1):
    value = scalar(node)
    digits = value.lstrip("-")
    if not value or len(value) > 20 or not digits.isascii() or not digits.isdigit():
        raise SaveFormatError("invalid integer")
    number = int(value)
    if not minimum <= number <= maximum:
        raise SaveFormatError("integer range")
    return number


def localized(table_dir, slug, language, key):
    """Explicit table lookup for future card work; no invented translations."""
    if language not in LANGUAGES or not isinstance(key, str):
        return None
    try:
        path = checked_directory(table_dir) / (slug + "." + language + ".json")
        data = json.loads(snapshot(path))
        if not isinstance(data, dict) or not isinstance(data.get("strings"), dict):
            return None
        value = data["strings"].get(key)
        return value if isinstance(value, str) else None
    except (OSError, ValueError, TypeError, RecursionError):
        return None


def write_table(source_root, output, slug, language, strings, provenance):
    """Write generated content outside the game tree, rejecting linked outputs."""
    import tempfile
    source = Path(source_root).resolve()
    destination = Path(os.path.abspath(output))
    if destination.resolve().is_relative_to(source):
        raise SaveFormatError("output must be outside game files")
    # Inspect existing ancestors before mkdir; never follow a linked output root.
    for parent in [*reversed(destination.parents), destination]:
        if parent.exists() or parent.is_symlink():
            checked_directory(parent)
    destination.mkdir(parents=True, exist_ok=True)
    checked_directory(destination)
    filename = destination / (slug + "." + language + ".json")
    payload = {"language": language, "strings": strings, "sources": provenance}
    handle, temporary = tempfile.mkstemp(prefix=".table-", dir=destination)
    try:
        with os.fdopen(handle, "w", encoding="utf8", newline="\n") as stream:
            json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
        os.replace(temporary, filename)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return filename
