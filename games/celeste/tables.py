"""Extract official Celeste pre-cleaned dialog entries; generated content stays gitignored.

Every output includes relative source names and SHA-256 of the exact input bytes.
No source files are changed; unavailable languages are omitted, never translated.
Usage: python games/celeste/tables.py GAME_FILES [--output OUTPUT]
"""
import argparse
import hashlib
from pathlib import Path
import sys

# Allow direct CLI use without installing the runtime package.
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'plugin/py_modules'))
from safe_data import checked_directory, snapshot, write_table, SaveFormatError

SOURCES = {'en': 'English', 'ru': 'Russian', 'de': 'German', 'es': 'Spanish',
           'pt-br': 'Brazilian Portuguese', 'zh-cn': 'Simplified Chinese'}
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


def generate(game_files, output=None):
    source = checked_directory(game_files)
    output = Path(output) if output is not None else Path(__file__).parent / 'data'
    generated = {}
    for language, name in SOURCES.items():
        relative = 'Content/Dialog/' + name + '.txt.export'
        path = source / relative
        if not path.exists():
            continue
        raw = snapshot(path)
        strings = parse_export(raw)
        if not strings:
            raise SaveFormatError('empty dialog table')
        generated[language] = write_table(source, output, 'celeste', language, strings,
            [{'path': relative, 'sha256': hashlib.sha256(raw).hexdigest()}])
    return generated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game_files', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        for language in generate(args.game_files, args.output):
            print(language)
    except (OSError, ValueError, TypeError, ImportError, RecursionError):
        parser.exit(1, 'blocked: invalid or unsupported local game files\n')


if __name__ == '__main__':
    main()
