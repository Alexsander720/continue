"""Dead Cells blueprint boundary: save schema not established from a real save."""
from safe_data import empty

APPID = 588650


def candidates():
    return iter(())


def read(path_or_dir=None, *, language=None):
    card = empty()
    card['blocked'] = 'save_schema_unverified'
    return card
