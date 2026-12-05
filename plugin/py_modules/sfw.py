"""Opt-in adult-game policy using cached Steam descriptors and manual appids."""
import re


def valid_appid(value):
    return (type(value) in (str, int) and re.fullmatch(r'[1-9][0-9]{0,9}', str(value)) is not None
            and int(value) <= 0xffffffff)


def has_verified_sfw_metadata(appid, about_cache):
    """Return True if appid is non-Steam (>= 0x80000000) or about_cache has verified SFW fields."""
    if not valid_appid(appid):
        return False
    aid = int(appid)
    if aid >= 0x80000000:
        return True
    if not isinstance(about_cache, dict):
        return False
    s_aid = str(aid)
    for key, row in about_cache.items():
        if (key == s_aid or key.startswith(s_aid + ':')) and isinstance(row, dict):
            data = row.get('data')
            rows = [row, data] if isinstance(data, dict) else [row]
            for item in rows:
                if isinstance(item.get('content_descriptors'), dict) or isinstance(item.get('is_adult'), bool):
                    return True
    return False


def is_sfw_hidden_cached(appid, about_cache, settings, *, require_verified=True):
    """Fast synchronous fail-closed SFW check using cached about.json + settings.json."""
    if not isinstance(settings, dict) or settings.get('sfw_mode') is not True:
        return False
    if not valid_appid(appid):
        return False
    aid = int(appid)
    if is_adult_game(aid, {}, settings):
        return True
    cache = about_cache if isinstance(about_cache, dict) else {}
    s_aid = str(aid)
    if any(is_adult_game(aid, row, settings) for key, row in cache.items()
           if key == s_aid or key.startswith(s_aid + ':')):
        return True
    if require_verified and not has_verified_sfw_metadata(aid, cache):
        return True
    return False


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
