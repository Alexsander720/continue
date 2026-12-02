"""Разборы сохранений после приёмки deep_dig (02.10.2026): одна копия для хаба и Деки.

Таблицы названий — только из данных игр (ddsaves/data/*.json, генераторы в steamdeck/research/deep_dig/tools/).
Модули без внешних пакетов: на Деке их копирует deck_sync.py в py_modules/ddsaves.
"""

# Public contribution export; Python imports the submodule lazily.
__all__ = ["cult_of_the_lamb", "celeste", "cyberpunk2077"]
