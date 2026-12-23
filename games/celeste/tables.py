"""Extract only 11 area names and four UI terms from official Celeste exports.

Read-only, stdlib only. Full dialog archives are never written. Ukrainian game
strings fall back explicitly to English; play time uses Continue? UI labels.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'plugin/py_modules'))
from ddsaves._common import calm
try:
    from .safe_data import checked_directory, snapshot, SaveFormatError
except ImportError:
    from safe_data import checked_directory, snapshot, SaveFormatError

SOURCES = {'en': 'English', 'ru': 'Russian', 'de': 'German', 'es': 'Spanish',
           'pt-br': 'Brazilian Portuguese', 'zh-cn': 'Simplified Chinese'}
LANGUAGES = ('en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn')

def parse_export(raw):
    """Celeste.Language.FromExport, using its exact pre-cleaned strings."""
    import struct
    position = 0

    def take(size):
        nonlocal position
        if size < 0 or position + size > len(raw):
            raise SaveFormatError('truncated language export')
        value = raw[position:position+size]
        position += size
        return value

    def string():
        length = 0
        for shift in range(0, 35, 7):
            byte = take(1)[0]
            length |= (byte & 127) << shift
            if byte < 128:
                if length > 1024 * 1024:
                    raise SaveFormatError('language string size')
                return take(length).decode('utf8')
        raise SaveFormatError('invalid 7-bit length')

    for _ in range(3):
        string()  # Id, Label, IconPath
    take(4)  # Order
    string()  # FontFace
    take(4)  # FontFaceSize
    for _ in range(3):
        string()  # SplitRegex, CommaCharacters, PeriodCharacters
    take(8)  # Lines, Words
    count = struct.unpack('<i', take(4))[0]
    if not 0 <= count <= 100_000:
        raise SaveFormatError('language entry count')
    result = {}
    for _ in range(count):
        key = string()
        string()  # Dialog with rendering markup
        result[key] = string()  # Cleaned, exactly as distributed by the game
    if position != len(raw):
        raise SaveFormatError('trailing language export bytes')
    return result



def select_tables(exports):
    """Select from {language: {strings, sources}}; no inferred game translations."""
    labels = json.loads((Path(__file__).resolve().parents[2] /
        'plugin/py_modules/ddsaves/data/_labels.json').read_text(encoding='utf-8'))['labels']
    def term(key):
        result = {}
        for code in LANGUAGES:
            text = exports['en' if code == 'uk' else code]['strings'][key]
            if not isinstance(text, str) or not text.strip():
                raise SaveFormatError('missing official term')
            result[code] = text
        return result
    return {
        '_source': {'files': [item for code in SOURCES for item in exports[code]['sources']],
                    'fallbacks': {'uk': 'en'},
                    'areas': 'AREA_0..AREA_10',
                    'modes': {'BSide': 'JOURNAL_MODE_BSIDE', 'CSide': 'JOURNAL_MODE_CSIDE'},
                    'labels': {'strawberries': 'STAT_BERRIES', 'deaths': 'STAT_DEATHS',
                               'play_seconds': 'Continue? _labels.json/play_seconds'}},
        'areas': {str(i): term('AREA_' + str(i)) for i in range(11)},
        'modes': {mode: {code: calm(text) for code, text in term('JOURNAL_MODE_' + mode.upper()).items()}
                  for mode in ('BSide', 'CSide')},
        'labels': {'strawberries': term('STAT_BERRIES'), 'deaths': term('STAT_DEATHS'),
                   'play_seconds': labels['play_seconds']},
    }


def generate(game_files):
    source = checked_directory(game_files)
    exports = {}
    for code, name in SOURCES.items():
        relative = 'Content/Dialog/' + name + '.txt.export'
        raw = snapshot(source / relative)
        exports[code] = {'strings': parse_export(raw), 'sources': [
            {'path': relative, 'sha256': hashlib.sha256(raw).hexdigest()}]}
    return select_tables(exports)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game_files', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source = checked_directory(args.game_files)
    output = args.output.absolute()
    if output.resolve().is_relative_to(source):
        parser.error('output must be outside the game install')
    for part in (output, *output.parents):
        if part.exists() and (part.is_symlink() or _is_reparse_link(part.lstat())):
            parser.error('linked output')
    result = generate(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
