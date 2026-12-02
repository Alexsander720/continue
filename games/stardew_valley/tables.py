"""Generate official Stardew strings from four XNB dictionary families per language.

The installed XNBs are LZX compressed, not JSON. Both compressed and expanded
sizes are capped. No native library or package dependency is needed.
"""
import argparse
import hashlib
from pathlib import Path
import sys
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'plugin/py_modules'))
from safe_data import checked_directory, snapshot, write_table
from xnb import string_dictionary

SOURCES = {'en': '', 'ru': 'ru-RU', 'de': 'de-DE', 'es': 'es-ES',
           'pt-br': 'pt-BR', 'zh-cn': 'zh-CN'}
FAMILIES = ('UI', 'Locations', 'StringsFromCSFiles', '1_6_Strings')


def generate(game_files, output=None):
    source = checked_directory(game_files)
    output = Path(output) if output is not None else Path(__file__).parent / 'data'
    generated = {}
    for language, code in SOURCES.items():
        strings, provenance = {}, []
        for family in FAMILIES:
            relative = 'Content/Strings/' + family + ('.' + code if code else '') + '.xnb'
            path = source / relative
            if not path.exists():
                continue
            raw = snapshot(path)
            for key, value in string_dictionary(raw).items():
                strings[family + '.' + key] = value
            provenance.append({'path': relative, 'sha256': hashlib.sha256(raw).hexdigest()})
        if provenance:
            generated[language] = write_table(source, output, 'stardew_valley', language, strings, provenance)
    return generated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game_files', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        for language in generate(args.game_files, args.output):
            print(language)
    except (OSError, ValueError, TypeError, ImportError, OverflowError, RecursionError):
        parser.exit(1, 'blocked: unsupported or invalid local XNB data\n')


if __name__ == '__main__':
    main()
