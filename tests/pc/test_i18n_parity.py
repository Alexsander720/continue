"""Minimal official Hades/Stardew runtime text has complete locale parity."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LANGUAGES = {'en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'}


@pytest.mark.parametrize('slug,sections', [('hades', ('locations','labels')),
                                          ('stardew_valley', ('seasons','labels'))])
def test_official_subsets_have_seven_languages_and_explicit_fallback(slug, sections):
    data = json.loads((ROOT / 'plugin/py_modules/ddsaves/data' / (slug+'.json')).read_text(encoding='utf-8'))
    assert data['_source']['fallbacks'] == {'uk':'en'}
    for section in sections:
        for values in data[section].values():
            assert set(values) == LANGUAGES
            assert all(isinstance(text,str) and text.strip() for text in values.values())
            assert values['uk'] == values['en']
            for code in LANGUAGES - {'ru','uk'}:
                assert not any('\u0400' <= char <= '\u052f' for char in values[code])
    assert len(data['_source']['files']) == 6
    for row in data['_source']['files']:
        assert row['language'] in LANGUAGES - {'uk'}
        assert len(row['sha256']) == 64
        assert int(row['sha256'],16) >= 0


def test_runs_interface_labels_have_exact_unicode():
    data=json.loads((ROOT/'plugin/py_modules/ddsaves/data/_labels.json').read_text(encoding='utf-8'))
    assert data['labels']['runs']['ru'] == '\u0417\u0430\u0431\u0435\u0433\u0438'
    assert data['labels']['runs']['uk'] == '\u0417\u0430\u0431\u0456\u0433\u0438'
    assert data['labels']['runs']['zh-cn'] == '\u9003\u8131\u5c1d\u8bd5'
    for code in LANGUAGES:
        labels=json.loads((ROOT/'i18n'/(code+'.json')).read_text(encoding='utf-8'))
        assert labels['facts']['hades']['runs']==data['labels']['runs'][code]
        assert '?' not in labels['facts']['hades']['runs']
