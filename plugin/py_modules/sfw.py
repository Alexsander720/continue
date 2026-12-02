"""Opt-in adult-game policy using cached Steam descriptors and manual appids."""
import re


def valid_appid(value):
    return (type(value) in (str, int) and re.fullmatch(r'[1-9][0-9]{0,9}', str(value)) is not None
            and int(value) <= 0xffffffff)


def is_adult_game(appid, metadata, settings):
    if not valid_appid(appid):
        return False
    settings = settings if isinstance(settings, dict) else {}
    hidden = settings.get('sfw_hidden_appids')
    if isinstance(hidden, list) and any(valid_appid(x) and str(x) == str(appid) for x in hidden):
        return True
    metadata = metadata if isinstance(metadata, dict) else {}
    data = metadata.get('data')
    rows = [metadata, data] if isinstance(data, dict) else [metadata]
    for row in rows:
        if any(row.get(key) is True for key in ('is_adult', 'adult_only', 'is_adult_only', 'adult', 'adult_game')):
            return True
        descriptors = row.get('content_descriptors')
        ids = descriptors.get('ids', []) if isinstance(descriptors, dict) else []
        if isinstance(ids, list) and any(type(x) in (int, str) and str(x) in ('3', '4') for x in ids):
            return True
    return False
