"""Generate official Stardew strings from four XNB dictionary families per language.

The installed XNBs are LZX compressed, not JSON. Both compressed and expanded
sizes are capped. No native library or package dependency is needed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'plugin/py_modules'))
from safe_data import checked_directory, snapshot, write_table
from xnb import string_dictionary

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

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


def runtime_subset(extracted):
    def localized(key):
        values = {code: extracted[code]['strings'][key] for code in SOURCES}
        if any(not isinstance(v, str) or not v.strip() for v in values.values()):
            raise ValueError('missing official text')
        return {**values, 'uk': values['en']}
    provenance = [{'language': code, **row} for code in SOURCES
                  for row in extracted[code]['sources'] if 'StringsFromCSFiles' in row['path']]
    return {'seasons': {str(i): localized('StringsFromCSFiles.Utility.cs.' + str(5680+i)) for i in range(4)},
            'labels': {'gold': localized('StringsFromCSFiles.Debris.cs.624')},
            '_source': {'files': provenance, 'fallbacks': {'uk': 'en'}}}


def write_runtime(extracted, destination, game_files=None):
    # Reuse the contribution's safe output checks without shipping full archives.
    destination = Path(destination)
    if game_files and destination.resolve().is_relative_to(Path(game_files).resolve()):
        raise ValueError('output must be outside game files')
    for part in (destination, *destination.parents):
        if part.exists() or part.is_symlink():
            if part.is_symlink() or _is_reparse_link(part.lstat()):
                raise ValueError('linked output')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(runtime_subset(extracted), ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game_files', type=Path, nargs='?')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--from-extracted', type=Path)
    parser.add_argument('--runtime-output', type=Path)
    args = parser.parse_args()
    try:
        if args.from_extracted:
            extracted = {code: json.loads(snapshot(args.from_extracted / ('stardew_valley.'+code+'.json'))) for code in SOURCES}
        elif args.game_files:
            generated = generate(args.game_files, args.output)
            extracted = {code: json.loads(snapshot(path)) for code,path in generated.items()}
        else:
            parser.error('provide game_files or --from-extracted')
        if args.runtime_output:
            write_runtime(extracted, args.runtime_output, args.game_files)
        for language in extracted:
            print(language)
    except (OSError, ValueError, TypeError, ImportError, OverflowError, RecursionError):
        parser.exit(1, 'blocked: unsupported or invalid local XNB data\n')


if __name__ == '__main__':
    main()
