"""Extract official Dead Cells level, item and difficulty names from CDB + gettext.

Source names stay relative; SHA-256 covers the whole container and each member.
pt/zh are retained as source codes in provenance. Continue mappings pt-br
and zh-cn are compatibility aliases, not a claim of verified regional variants.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'plugin/py_modules'))
from pak_data import mo_strings, selected_members
from safe_data import checked_directory, write_table, SaveFormatError

SOURCES = {'en': 'en', 'ru': 'ru', 'de': 'de', 'es': 'es-es',
           'pt-br': 'pt', 'zh-cn': 'zh'}



def cdb_names(raw):
    # The installed legacy-monofile CDB is 2.4 MiB; use a tighter asset bound.
    if len(raw) > 4 * 1024 * 1024:
        raise SaveFormatError('CDB asset size limit')
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise SaveFormatError('duplicate CDB key')
            result[key] = value
        return result
    data = json.loads(raw, object_pairs_hook=pairs)
    if not isinstance(data, dict) or not isinstance(data.get('sheets'), list):
        raise SaveFormatError('invalid CDB sheets')
    names = {}
    for sheet in data['sheets']:
        if not isinstance(sheet, dict):
            raise SaveFormatError('invalid CDB sheet')
        category = sheet.get('name')
        if category not in ('level', 'item', 'difficulty'):
            continue
        rows = sheet.get('lines')
        if not isinstance(rows, list) or len(rows) > 100_000:
            raise SaveFormatError('invalid CDB rows')
        for row in rows:
            if not isinstance(row, dict):
                raise SaveFormatError('invalid CDB row')
            identifier, name = row.get('id'), row.get('name')
            if isinstance(identifier, str) and isinstance(name, str):
                key = category + '.' + identifier + '.name'
                if key in names:
                    raise SaveFormatError('duplicate CDB name')
                names[key] = name
    return names


def generate(game_files, output=None):
    source = checked_directory(game_files)
    output = Path(output) if output is not None else Path(__file__).parent / 'data'
    requested = ['data.cdb'] + ['lang/main.' + code + '.mo' for code in SOURCES.values()]
    digest, copied = selected_members(source / 'res.pak', requested)
    generated = {}
    if 'data.cdb' not in copied:
        raise SaveFormatError('missing CDB name source')
    names = cdb_names(copied['data.cdb'])
    for language, code in SOURCES.items():
        member = 'lang/main.' + code + '.mo'
        if member not in copied:
            continue
        raw = copied[member]
        translations = mo_strings(raw)
        strings = {key: translations[name] for key, name in names.items() if name in translations}
        provenance = [{'path': 'res.pak', 'sha256': digest},
                      {'path': member, 'sha256': hashlib.sha256(raw).hexdigest()},
                      {'path': 'data.cdb', 'sha256': hashlib.sha256(copied['data.cdb']).hexdigest()}]
        generated[language] = write_table(source, output, 'dead_cells', language, strings, provenance)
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
        parser.exit(1, 'blocked: unsupported or invalid local PAK/MO data\n')


if __name__ == '__main__':
    main()
