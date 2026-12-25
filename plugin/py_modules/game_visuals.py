"""Offline, optional decorative metadata shared by public Windows and Deck cards."""
import base64
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import struct

from ddsaves._engines import SaveFormatError
from ddsaves._xml import parse   # over pyexpat: the Python of Decky has no xml.*


def _static_svg(data):
    """Small authored rail vocabulary only: no code, raster, filters or references out."""
    if len(data) > 16384 or b'<!' in data or b'<?' in data:
        return False
    try:
        root = parse(data, 'svg', max_nodes=128)
    except (SaveFormatError, ValueError):
        return False
    size = {'xmlns': 'http://www.w3.org/2000/svg', 'width': '48', 'height': '768',
            'viewBox': '0 0 48 768', 'preserveAspectRatio': 'xMidYMid meet'}
    if any(root.attributes.get(key) != value for key, value in size.items()):
        return False
    tags = {'svg', 'defs', 'linearGradient', 'radialGradient', 'stop', 'path', 'rect', 'circle', 'ellipse'}
    attrs = {'width', 'height', 'viewBox', 'preserveAspectRatio', 'id', 'x', 'y', 'x1', 'x2',
             'y1', 'y2', 'cx', 'cy', 'r', 'rx', 'ry', 'd', 'fill', 'stroke', 'stroke-width',
             'opacity', 'fill-opacity', 'offset', 'stop-color', 'stop-opacity', 'gradientUnits',
             'gradientTransform'}
    nodes = [root]
    for node in nodes:   # the list grows as it is walked
        nodes.extend(node.children)
        if node.tag not in tags or node.text.strip():
            return False
        for key, value in node.attributes.items():
            if key == 'xmlns' and node is root:
                continue
            if key not in attrs or len(value) > 1024:
                return False
            if key in ('fill', 'stroke', 'stop-color') and not re.fullmatch(
                    r'#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?|none|url\(#[A-Za-z][\w-]*\)', value):
                return False
    return True


@lru_cache(maxsize=4)
def _manifest(path, modified, size):
    if size > 262144:
        return {}
    value = json.loads(Path(path).read_text(encoding='utf-8'))
    return value if isinstance(value, dict) else {}


@lru_cache(maxsize=64)
def _rail(path, modified, size):
    if not 33 <= size <= 30720:
        return {}
    data = Path(path).read_bytes()
    if Path(path).suffix == '.svg':
        if len(data) != size or not _static_svg(data):
            return {}
        return {'rail': 'data:image/svg+xml;base64,' + base64.b64encode(data).decode('ascii'),
                'rail_sha256': hashlib.sha256(data).hexdigest(), 'rail_width': 48}
    if len(data) != size or data[:8] != b'\x89PNG\r\n\x1a\n' or data[12:16] != b'IHDR':
        return {}
    width, height = struct.unpack('>II', data[16:24])
    if not 1 <= width <= 48 or not 64 <= height <= 4096 or data[25] not in (4, 6):
        return {}
    return {'rail': 'data:image/png;base64,' + base64.b64encode(data).decode('ascii'),
            'rail_sha256': hashlib.sha256(data).hexdigest(), 'rail_width': width}


def game_visual(assets, appid, ornaments=os.name != 'nt'):
    """A missing/malformed asset keeps legacy CSS; never prevents a save card.

    ``ornaments``: a few games have their line in the CSS of the PC's big screen; the Deck draws a picture of it.
    """
    result = {}
    try:
        if isinstance(appid, bool) or not re.fullmatch(r'[1-9][0-9]{0,9}', str(appid)):
            return result
        root = Path(assets)
        manifest = root / 'game_styles.json'
        if root.is_symlink() or manifest.is_symlink():
            return result
        stat = manifest.stat()
        rows = _manifest(str(manifest), stat.st_mtime_ns, stat.st_size)
        if str(appid) not in rows:
            return result
        row = rows[str(appid)]
        if not isinstance(row, dict):
            return result
        accent = row.get('accent')
        if isinstance(accent, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', accent):
            result['accent'] = accent
        if row.get('palette') in ('courier-blue', 'courier-black'):
            result['palette'] = row['palette']
        result['fallback'] = 'legacy'
        rail = row.get('rail') or (row.get('ornament') if ornaments else None)
        if rail not in (f'rails/{appid}.png', f'rails/{appid}.svg'):
            return result
        path = root / rail
        if path.is_symlink() or path.parent.is_symlink():
            return result
        stat = path.stat()
        result.update(_rail(str(path), stat.st_mtime_ns, stat.st_size))
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return result


# Curated editorial dark-cinema palettes (every accent >= 7:1 WCAG contrast on #0b1016).
_ADAPTIVE_PALETTES = (
    ("horror",  "#e68484", "12,4,6",  ("horror", "zombie", "gore", "psychological", "vampire", "gothic", "nightmare", "ужас", "хоррор", "жахи", "恐怖")),
    ("scifi",   "#7cd4e8", "4,10,16", ("sci-fi", "cyberpunk", "space", "futuristic", "mecha", "robot", "alien", "научная фантастика", "киберпанк", "наукова фантастика", "科幻", "赛博")),
    ("arcane",  "#c6aef0", "8,6,14",  ("roguelike", "roguelite", "metroidvania", "occult", "supernatural", "anime", "jrpg", "рогалик", "аниме", "аніме", "肉鸽", "动漫")),
    ("noir",    "#dcd5c4", "7,7,9",   ("detective", "noir", "visual novel", "narrative", "mystery", "point & click", "детектив", "новелл", "剧情", "悬疑")),
    ("nature",  "#98d4b2", "5,11,8",  ("survival", "open world", "crafting", "farming", "hunting", "exploration", "выживание", "виживання", "生存", "开放世界")),
    ("tactical","#8fc2e8", "5,9,14",  ("strategy", "tactical", "simulation", "management", "city builder", "turn-based", "rts", "стратег", "симулятор", "策略", "模拟")),
    ("fantasy", "#e5c37a", "11,8,4",  ("rpg", "role-playing", "fantasy", "medieval", "souls", "mythology", "magic", "ролевые", "рольові", "фэнтези", "角色扮演")),
    ("cozy",    "#84d4cf", "5,11,12", ("cozy", "casual", "puzzle", "platformer", "relaxing", "rhythm", "indie", "головолом", "платформер", "казуальн", "инди", "休闲", "解谜")),
    ("action",  "#f0aa6e", "12,7,4",  ("action", "shooter", "fps", "fighting", "racing", "sports", "combat", "экшен", "гонки", "бойовик", "шутер", "动作", "竞速")),
    ("ember",   "#e8b288", "11,7,5",  ()),
)


def adaptive_game_visual(appid, *, name="", about=None):
    """Offline, deterministic editorial theme for ANY game without a bespoke game_styles.json entry.

    Uses cached Steam Store genres/description keywords when available, or a deterministic
    curated cinema palette keyed by AppID. Zero network calls, pure stdlib, strictly bounded.
    """
    if isinstance(appid, bool) or not re.fullmatch(r"[1-9][0-9]{0,9}", str(appid)):
        return {}
    aid = int(appid)
    if aid > 0xFFFFFFFF:
        return {}

    haystack_parts = []
    if isinstance(about, dict):
        genres = about.get("genres")
        if isinstance(genres, list):
            haystack_parts.extend(str(g) for g in genres[:6] if isinstance(g, str))
        short = about.get("short")
        if isinstance(short, str) and short:
            haystack_parts.append(short[:240])
    if isinstance(name, str) and name:
        haystack_parts.append(name[:120])
    haystack = " ".join(haystack_parts).lower()

    def _kw_match(kw, text):
        if kw.isascii():
            return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", text))
        return kw in text

    chosen = None
    if haystack:
        for mood, accent, shade_rgb, keywords in _ADAPTIVE_PALETTES:
            if keywords and any(_kw_match(kw, haystack) for kw in keywords):
                chosen = (mood, accent, shade_rgb)
                break
    if chosen is None:
        idx = ((aid * 2654435761) >> 16) % len(_ADAPTIVE_PALETTES)
        mood, accent, shade_rgb, _ = _ADAPTIVE_PALETTES[idx]
        chosen = (mood, accent, shade_rgb)

    mood, accent, shade_rgb = chosen
    return {
        "accent": accent,
        "shade_rgb": shade_rgb,
        "mood": mood,
        "adaptive": True,
        "fallback": "legacy",
    }
