"""Extract Balatro's official Lua localization from the installed executable ZIP.

Data-only parsing: never execute Lua or the executable. Generated JSON is ignored.
SHA-256 provenance covers the entire container AND each exact ZIP member.
"""
import argparse
import hashlib
import io
from pathlib import Path
import sys
import zipfile

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'plugin/py_modules'))
from lua_data import parse_lua
from safe_data import LIMIT, checked_directory, snapshot, write_table, SaveFormatError

SOURCES = {'en': 'en-us', 'ru': 'ru', 'de': 'de', 'es': 'es_ES',
           'pt-br': 'pt_BR', 'zh-cn': 'zh_CN'}


def selected_strings(data):
    """Official object names and short UI strings; omit full dialog/descriptions."""
    result = {}
    descriptions = data.get('descriptions', {})
    if not isinstance(descriptions, dict):
        raise SaveFormatError('invalid descriptions')
    for category, entries in descriptions.items():
        if not isinstance(entries, dict):
            continue
        for key, item in entries.items():
            if isinstance(item, dict) and isinstance(item.get('name'), str):
                result['descriptions.' + str(category) + '.' + str(key) + '.name'] = item['name']
    misc = data.get('misc', {})
    if not isinstance(misc, dict):
        raise SaveFormatError('invalid misc')
    for category, entries in misc.items():
        if isinstance(entries, dict):
            for key, item in entries.items():
                if isinstance(item, str):
                    result['misc.' + str(category) + '.' + str(key)] = item
    return result


def generate(game_files, output=None):
    source = checked_directory(game_files)
    output = Path(output) if output is not None else Path(__file__).parent / 'data'
    container = snapshot(source / 'Balatro.exe')
    digest = hashlib.sha256(container).hexdigest()
    generated = {}
    with zipfile.ZipFile(io.BytesIO(container)) as archive:
        names = archive.namelist()
        for language, code in SOURCES.items():
            member = 'localization/' + code + '.lua'
            if member not in names:
                continue
            if names.count(member) != 1:
                raise SaveFormatError('ambiguous ZIP member')
            info = archive.getinfo(member)
            if info.file_size > LIMIT or info.flag_bits & 1:
                raise SaveFormatError('oversized or encrypted ZIP member')
            with archive.open(info) as stream:
                raw = stream.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise SaveFormatError('ZIP expansion size limit')
            strings = selected_strings(parse_lua(raw))
            if not strings:
                raise SaveFormatError('empty localization')
            provenance = [{'path': 'Balatro.exe', 'sha256': digest},
                          {'path': member, 'sha256': hashlib.sha256(raw).hexdigest()}]
            generated[language] = write_table(source, output, 'balatro', language, strings, provenance)
    return generated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game_files', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        for language in generate(args.game_files, args.output):
            print(language)
    except (OSError, ValueError, TypeError, ImportError, RecursionError, zipfile.BadZipFile, RuntimeError):
        parser.exit(1, 'blocked: invalid or unsupported local game files\n')


if __name__ == '__main__':
    main()
