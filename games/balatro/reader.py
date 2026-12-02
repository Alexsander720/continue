"""Balatro raw-DEFLATE/Lua blueprint; no Lua execution and no proven facts."""
import math
import os
from pathlib import Path
from ddsaves import _common
from lua_data import decode_jkr
from safe_data import SaveFormatError, checked_directory, empty, snapshot

APPID = 2379780
CAREER_FIELDS = ('c_round_interest_cap_streak', 'c_dollars_earned',
    'c_shop_dollars_spent', 'c_tarots_bought', 'c_planets_bought',
    'c_playing_cards_bought', 'c_vouchers_bought', 'c_tarot_reading_used',
    'c_planetarium_used', 'c_shop_rerolls', 'c_cards_played', 'c_cards_discarded',
    'c_losses', 'c_wins', 'c_rounds', 'c_hands_played', 'c_face_cards_played',
    'c_jokers_sold', 'c_cards_sold', 'c_single_hand_round_streak')
HIGH_SCORES = ('hand', 'furthest_round', 'furthest_ante', 'most_money',
               'boss_streak', 'collection', 'win_streak', 'current_streak', 'poker_hand')


def numeric(value):
    if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
        raise SaveFormatError('invalid statistic')
    return value


def mapping(value):
    if not isinstance(value, dict):
        raise SaveFormatError('expected table')
    return value


def profile_progress(data):
    data = mapping(data)
    progress = {}
    career = mapping(data.get('career_stats', {}))
    for key in CAREER_FIELDS:
        if key in career:
            value = career[key]
            if type(value) is not int:
                raise SaveFormatError('career count must be integer')
            progress['career_stats.' + key] = numeric(value)
    scores = mapping(data.get('high_scores', {}))
    for key in HIGH_SCORES:
        if key in scores:
            score = mapping(scores[key])
            if 'amt' in score:
                progress['high_scores.' + key + '.amt'] = numeric(score['amt'])
    challenge = mapping(data.get('challenge_progress', {}))
    if 'completed' in challenge:
        completed = mapping(challenge['completed'])
        if any(type(value) is not bool for value in completed.values()):
            raise SaveFormatError('invalid completion flag')
        progress['challenge_progress.completed_count'] = sum(v is True for v in completed.values())
    return progress


def meta_progress(data):
    data = mapping(data)
    progress = {}
    for key in ('unlocked', 'discovered', 'alerted'):
        if key in data:
            values = mapping(data[key])
            if any(type(v) is not bool for v in values.values()):
                raise SaveFormatError('invalid collection flag')
            progress['meta.' + key + '_count'] = sum(v is True for v in values.values())
    return progress


def select_profile(folder):
    folder = checked_directory(folder)
    if (folder / 'profile.jkr').is_file():
        return folder / 'profile.jkr'
    settings = folder / 'settings.jkr'
    if settings.exists():
        data = decode_jkr(snapshot(settings))
        slot = data.get('profile')
        if type(slot) is not int or not 1 <= slot <= 3:
            raise SaveFormatError('invalid selected profile')
        return checked_directory(folder / str(slot)) / 'profile.jkr'
    profiles = [folder / str(i) / 'profile.jkr' for i in range(1, 4)
                if (folder / str(i) / 'profile.jkr').is_file()]
    if len(profiles) != 1:
        raise SaveFormatError('ambiguous or absent profile')
    return profiles[0]


def candidates():
    roots = []
    if os.environ.get('APPDATA'):
        roots.append(Path(os.environ['APPDATA']) / 'Balatro')
    roots.extend(p / 'AppData/Roaming/Balatro' for p in _common.proton_user(APPID))
    for folder in roots:
        try:
            yield select_profile(folder)
        except (OSError, ValueError, TypeError, RecursionError):
            continue


def read(path_or_dir=None, *, language=None):
    try:
        if path_or_dir is None:
            path = _common.newest(candidates())
            if path is None:
                return empty()
        else:
            path = Path(path_or_dir)
            if path.is_dir():
                path = select_profile(path)
        data = decode_jkr(snapshot(path))
        if path.name == 'meta.jkr':
            return empty(meta_progress(data))
        if path.name != 'profile.jkr':
            return empty()
        progress = profile_progress(data)
        meta = path.with_name('meta.jkr')
        if meta.exists():
            progress.update(meta_progress(decode_jkr(snapshot(meta))))
        return empty(progress)
    except (OSError, ValueError, TypeError, ImportError, OverflowError, RecursionError):
        return empty()
