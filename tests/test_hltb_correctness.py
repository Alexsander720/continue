"""HLTB schema and title identity regressions; both clients use offline responses only."""
import asyncio
import importlib.util
import json
import sys
import types
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(params=['plugin/py_modules/hltb.py', 'pc/hltb_stdlib.py'])
def client(request, tmp_path, monkeypatch):
    if request.param.startswith('plugin/'):
        monkeypatch.setitem(sys.modules, 'aiohttp', types.SimpleNamespace(ClientSession=None, ClientTimeout=lambda **kw: None))
    spec = importlib.util.spec_from_file_location('offline_hltb', ROOT / request.param)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    calls = []
    if request.param.startswith('pc/'):
        def response(url, *args):
            calls.append(url)
            return {'data': [], 'token': 'fixture'}
        monkeypatch.setattr(mod.HLTB, '_json', staticmethod(response))
    else:
        class Session:
            def __init__(self, **kw):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                pass
        async def search(*args):
            calls.append('search')
            return []
        async def english(*args):
            return None
        monkeypatch.setattr(mod.aiohttp, 'ClientSession', Session)
        monkeypatch.setattr(mod.HLTB, '_search', search)
        monkeypatch.setattr(mod.HLTB, '_english_name', english)
    return mod, tmp_path, calls


BAD_ROWS = ['bad', [], None, {}, {'fetched_at': 'today', 'main': 10}]
BAD_ROWS += [dict(fetched_at=1, main=10, **{key: value})
             for key in ('extra', 'complete') for value in ('10', float('nan'), float('inf'), True)]
BAD_ROWS += [dict(fetched_at=value, main=10) for value in (None, float('nan'), float('inf'), True)]
BAD_ROWS += [dict(fetched_at=1, main=value) for value in ('10', float('nan'), float('inf'), True)]


@pytest.mark.parametrize('root', [[], None, *({'400': row} for row in BAD_ROWS)])
def test_invalid_cache_is_a_miss_on_load_and_lookup(client, root):
    mod, data, calls = client
    (data / 'hltb.json').write_text(json.dumps(root), encoding='utf-8')
    h = mod.HLTB(data)
    assert h.cache == {}
    assert h.cached(400) is None
    assert asyncio.run(h.get(400, 'Portal')) is None
    assert calls


def test_entries_are_revalidated_and_valid_cache_stays_offline(client):
    mod, data, calls = client
    h = mod.HLTB(data)
    row = {'fetched_at': mod.time.time(), 'main': 10, 'extra': 20, 'complete': None}
    h.cache = {'400': row}
    assert h.cached(400) is row
    assert asyncio.run(h.get(400, 'Portal')) is row
    assert calls == []
    h.cache['400'] = 'bad'
    assert h.cached(400) is None
    assert asyncio.run(h.get(400, 'Portal')) is None


@pytest.mark.parametrize('title,candidate,match', [
    ('Portal', 'Portal 2', False), ('Portal 2', 'Portal', False),
    ('Dark Souls II', 'Dark Souls III', False),
    ('Dark Souls III', 'Dark Souls II', False),
    ('Final Fantasy VII', 'Final Fantasy VIII', False),
    ('Final Fantasy VIII', 'Final Fantasy VII', False),
    ('Dark Souls II', 'Dark Souls 2', True),
    ('Final Fantasy VII', 'Final Fantasy 7', True),
    ('NieR:Automata Game of the YoRHa Edition', 'NieR:Automata', True),
    ('Hollow Knight: Silksong', 'Hollow Knight', False),
    ('Hollow Knight', 'Hollow Knight: Silksong', False),
    ('Persona 5 Royal', 'Persona 5', False), ('Persona 5', 'Persona 5 Royal', False),
    ('Cyberpunk 2077', 'Cyberpunk 2077', True),
    ('Cyberpunk 2077: Phantom Liberty', 'Cyberpunk 2077', False),
    ('Cyberpunk 2077', 'Cyberpunk 2077: Phantom Liberty', False),
    ('Silent Hill 2', 'Silent Hill f', False), ('Silent Hill f', 'Silent Hill 2', False),
    ('Little Nightmares', 'Little Nightmares II', False),
    ('Little Nightmares II', 'Little Nightmares', False),
    ('Resident Evil 2', 'Resident Evil 3', False), ('Resident Evil 3', 'Resident Evil 2', False),
    ('God of War Ragnarök', 'God of War: Ragnarok', True),
    ('God of War: Ragnarok', 'God of War Ragnarök', True),
    ('God of War Ragnaro\u0308k', 'God of War: Ragnarok', True),
    ('Ōkami HD', 'Okami HD', True),
    *[(unicodedata.normalize(form, title), candidate, match)
      for form in ('NFC', 'NFD')
      for title, candidate, match in [
          ('God of War Ragnarök', 'God of War: Ragnarok', True),
          ('Pokémon', 'Pokemon', True), ('Ōkami', 'Okami', True),
          ('Café', 'Cafe', True),
          ('Май', 'Маи', False), ('Всё', 'Все', False),
          ('バベル', 'パベル', False), ('한글', '한국', False),
      ]],
    ('Expedition 33', 'Clair Obscur: Expedition 33', True),
    ('Clair Obscur: Expedition 33', 'Expedition 33', True),
    ('Portal 2 Game of the Year Edition', 'Portal 2', True),
    ("Death Stranding Director's Cut", 'Death Stranding', True),
    ('Dark Souls II: Definitive Edition', 'Dark Souls 2', True),
    ('Portal 2 GOTY', 'Portal II', True), ('Portal 2 Remastered', 'Portal', False),
    ('Portal 2 Complete Edition', 'Portal 2', True),
    ('Ōkami™ HD', 'Ōkami HD', True), ('Baldur’s Gate III', "Baldur's Gate 3", True),
    *[(f'Chapter {roman}', f'Chapter {number}', True) for number, roman in enumerate(
        'I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX'.split(), 1)],
])
def test_title_identity(client, title, candidate, match):
    mod, data, calls = client
    game = {'game_name': candidate, 'comp_main': 36000}
    if hasattr(mod.HLTB, '_best'):
        assert (mod.HLTB._best([game], title)[1] is not None) is match
    else:
        h = mod.HLTB(data)
        h._json = lambda *args: {'token': 'fixture', 'data': [game]}
        assert bool(h._lookup(400, title, False)) is match
    assert (mod._score(title, candidate) >= .6) is match


@pytest.mark.parametrize('form', ['NFC', 'NFD'])
@pytest.mark.parametrize('title', ['Май', 'Всё', 'バベル', '한글'])
def test_non_latin_normalization_preserves_letters(client, form, title):
    mod, _, _ = client
    assert mod.norm(unicodedata.normalize(form, title)) == title.lower()


def test_ragnarok_lookup_accepts_diacritics_without_alias(client, monkeypatch):
    mod, data, calls = client
    game = {'game_name': 'God of War: Ragnarok', 'comp_main': 93600}
    if hasattr(mod.HLTB, '_best'):
        async def search(self, session, name):
            calls.append(name)
            return [game]
        async def english(*args):
            return 'God of War Ragnarök'
        monkeypatch.setattr(mod.HLTB, '_search', search)
        monkeypatch.setattr(mod.HLTB, '_english_name', english)
    else:
        def response(url, *args):
            calls.append(url)
            return {'2322010': {'data': {'name': 'God of War Ragnarök'}},
                    'token': 'fixture', 'data': [game]}
        monkeypatch.setattr(mod.HLTB, '_json', staticmethod(response))
    h = mod.HLTB(data)
    entry = asyncio.run(h.get(2322010, 'God of War Ragnarök'))
    assert entry is not None
    assert entry['main'] == 26.0
    assert entry['match'] == 1
    assert h.cached(2322010) == entry
    assert json.loads((data / 'hltb.json').read_text(encoding='utf-8'))['2322010'] == entry
