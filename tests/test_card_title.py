"""The card title: a proven place with its chapter below, or the chapter itself when a game proves no place."""
import json
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin' / 'py_modules'))

import deck_saves  # noqa: E402
import hubcard  # noqa: E402


def title(**save):
    block = hubcard.block_from_save(save)
    return block and (block['title'], block['sub'], block['detail'])


@pytest.mark.parametrize('save, expected', [
    # A mission without a district, a prologue without a save point: the chapter is the place in the story.
    (dict(place=None, chapter='Не пугайся', progress={'objective_desc': 'Пройти в "Озкорп"'}),
     ('Не пугайся', '', 'Пройти в "Озкорп"')),
    (dict(place=None, chapter='Prologue', unproven=['place']), ('Prologue', '', '')),
    # Both are proven: neither is lost, and the place is not cut at its own dash.
    (dict(place='Нарушать\u00a0— так вместе', chapter='Эпизод 1: Натюрморт'),
     ('Нарушать\u00a0— так вместе', 'Эпизод 1: Натюрморт', '')),
    (dict(place='Frozen Heart – Entrance', chapter='Act II'), ('Frozen Heart – Entrance', 'Act II', '')),
    # The same line is not written twice.
    (dict(place='Мёртвый штиль', chapter='мёртвый  штиль'), ('Мёртвый штиль', '', '')),
    (dict(place='Episode 5 · Memories and Dreams', chapter='Memories and Dreams'), ('Episode 5', 'Memories and Dreams', '')),
    # The game's own "realm - area - quest" line is still split at the last dash.
    (dict(place='Альвхейм - Запретные пески - После Рагнарёка'), ('Альвхейм – Запретные пески', 'После Рагнарёка', '')),
    (dict(place='ROAD TO SILENT HILL — Trail', chapter=None), ('ROAD TO SILENT HILL', 'Trail', '')),
])
def test_title(save, expected):
    assert title(**save) == expected


@pytest.mark.parametrize('save', [
    {}, dict(place=None, chapter=None), dict(place='', chapter=''),
    dict(place='Alfheim', chapter='Act I', unproven=['place', 'chapter']),
    dict(place='saveslot_3'), dict(place=None, chapter='Слот сохранения 2'),
])
def test_nothing_proven_means_no_title(save):
    assert title(**save) is None


@pytest.mark.parametrize('language, dash', [('en', '–'), ('de', '–'), ('ru', '—'), ('uk', '—')])
def test_a_hyphen_between_names_is_printed_as_a_dash(monkeypatch, language, dash):
    monkeypatch.setattr(hubcard, 'lang', lambda: language)
    assert title(place='Realm - Half-Light', chapter='The Silent - Floor 7') == (
        f'Realm {dash} Half-Light', f'The Silent {dash} Floor 7', '')


def test_an_unproven_field_never_reaches_the_title():
    assert title(place='Guess', chapter='Act I', unproven=['place']) == ('Act I', '', '')
    assert title(place='Alfheim', chapter='Guess', unproven=['chapter']) == ('Alfheim', '', '')


def test_reader_chapter_reaches_the_card():
    sample = {'place': None, 'chapter': 'Не пугайся', 'objective': 'Пройти в "Озкорп"', 'progress': {}, 'facts': [],
              'proven': ['chapter', 'objective'], 'unproven': [], 'observed_at': 1700000000.0, 'source_path': 'slot0.save'}
    with mock.patch('reader_sandbox.read_card', return_value=sample):
        card = deck_saves.read(2651280, '.')
    assert title(**card['save']) == ('Не пугайся', '', 'Пройти в "Озкорп"')


@pytest.mark.parametrize('name, ident, expected', [
    ('E5_Subcontext_99Z_New', 'E5_Subcontext', None),  # a dozen chapters share this id: naming one would be a guess
    ('E3_10A_New', 'E3_10A', 'Что посеешь…'),          # exactly one chapter has it
    ('E5_Subcontext_7A_PoliceStation', 'E5_Subcontext', 'Клетки'),
    (None, None, None),
])
def test_life_is_strange_2_names_a_chapter_only_when_the_save_does(tmp_path, monkeypatch, name, ident, expected):
    from ddsaves import _life_is_strange_2_reader as reader
    monkeypatch.setenv('CONTINUE_LANG', 'ru')
    save = tmp_path / 'GameSave_Slot0.sav'
    save.write_bytes(b'GEVASEND' + b'\0' * 0x60)
    monkeypatch.setattr(reader, '_decompress_save', lambda raw: b'\0' * 64)
    monkeypatch.setattr(reader, '_parse_header', lambda raw: {
        'EpisodeNumber': 5, 'SubContextName': name, 'SubContextId': ident})
    result = reader.dump(save)
    assert result['has_save'] is True
    chapter = result['story_chapter']
    assert (chapter.get('ru') if isinstance(chapter, dict) else chapter) == expected


def test_shipped_tables_have_no_other_title_cut_at_its_own_dash():
    """Titles with a typographic dash (no-break space before it) stay whole in every language."""
    cut = []

    def walk(node):
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        elif isinstance(node, str) and '\u00a0—' in node and len(node) < 110 and hubcard.split_place(node)[1]:
            cut.append(node)
    for table in (ROOT / 'plugin/py_modules/ddsaves/data').rglob('*.json'):
        walk(json.loads(table.read_text(encoding='utf-8')))
    assert cut == []
