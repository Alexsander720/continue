"""Authored Continue? interface text shared by the Deck and PC backends.

Game-written titles and objectives are deliberately not translated here.  The
selected language is read on every call because Decky can change it without
reloading the Python process.
"""
from __future__ import annotations

import copy
import re

from ddsaves._common import labels as common_labels, lang, select, ui as common_ui


I18N = {
    "ru": {
        "months": ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"),
        "where_left_off": "Где вы остановились",
        "last_known_place": "Последнее известное место",
        "your_result": "Твой результат",
        "where_stopped": "На чём остановились",
        "has_save": "Есть сохранение",
        "saved_on": "Сохранение от {date}",
        "minutes": "{m} мин",
        "hours_minutes": "{h} ч {m} мин",
        "story_stage": "этап {n} из {total}",
        "gear_level": "ур. {value}",
        "cards": "{n} карт",
        "completed_count": "{n} пройдено",
        "level_value": "Уровень {value}",
        "label_progress": "Прогресс",
        "label_story": "Сюжет",
        "label_active_play": "Чистой игры",
        "label_collectibles": "Находки",
        "label_ravens": "Вороны Одина",
        "label_cleanup": "Зачистка",
        "label_acts_completed": "Актов пройдено",
        "label_act": "Акт",
        "label_chapter": "Глава",
        "label_seals": "Печати Солов",
        "label_moons": "Луны",
        "label_skills": "Навыки",
        "label_level": "Уровень",
        "label_gear": "Снаряжение",
        "label_deck": "Колода",
        "label_silver": "Серебро",
        "label_geo": "Гео",
        "label_studs": "Детали",
        "label_rupees": "Рупии",
        "label_gold": "Золото",
        "label_hearts": "Сердца",
        "label_masks": "Маски",
        "label_lives": "Жизни",
        "label_stamina": "Выносливость",
        "label_shrines": "Святилища",
        "label_beasts": "Чудища",
        "label_koroks": "Короки",
        "label_nail_damage": "Урон гвоздя",
        "label_levels": "Уровней",
        "label_jumps": "Прыжки",
        "label_jades": "Нефриты",
        "label_green_stars": "Зелёные звёзды",
        "label_gems": "Камни",
        "label_crystals": "Кристаллы",
        "label_checkpoint": "Чекпоинт",
        "label_milestones": "Вехи",
        "label_last_achievement": "Последнее достижение",
        "steam_last_played_today": "сегодня",
        "steam_last_played_yesterday": "вчера",
        "steam_last_played_days": "{n} дн. назад",
        "steam_last_played_months": "{n} мес. назад",
        "steam_playtime_hours": "{h} ч",
        "emu_platform_label": "Эмулятор",
        "emu_custom_name": "Свой эмулятор",
        "emu_save_slots_label": "Сохранений",
        "emu_save_detail_label": "Детали сейва",
        "session_recap_prefix": "В прошлый раз: {summary}",
        "session_delta_ach": "+{n} достижений",
        "session_delta_ach_few": "+{n} достижения",
        "session_delta_ach_one": "+{n} достижение",
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_source": "Wavu Wank (рейтинговые повторы)",
        "tekken_wavu_stale": "Данные из кеша; обновление недоступно",
        "sh2_condition_label": "Состояние",
    },
    "en": {
        "months": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
        "where_left_off": "Where you left off",
        "last_known_place": "Last known location",
        "your_result": "Your result",
        "where_stopped": "Where you left off",
        "has_save": "Save found",
        "saved_on": "Saved on {date}",
        "minutes": "{m} min",
        "hours_minutes": "{h} h {m} min",
        "story_stage": "stage {n} of {total}",
        "gear_level": "Lv. {value}",
        "cards": "{n} cards",
        "completed_count": "{n} completed",
        "level_value": "Level {value}",
        "label_progress": "Progress",
        "label_story": "Story",
        "label_active_play": "Active play",
        "label_collectibles": "Collectibles",
        "label_ravens": "Odin's ravens",
        "label_cleanup": "Completion",
        "label_acts_completed": "Acts completed",
        "label_act": "Act",
        "label_chapter": "Chapter",
        "label_seals": "Sol seals",
        "label_moons": "Moons",
        "label_skills": "Skills",
        "label_level": "Level",
        "label_gear": "Gear",
        "label_deck": "Deck",
        "label_silver": "Silver",
        "label_geo": "Geo",
        "label_studs": "Studs",
        "label_rupees": "Rupees",
        "label_gold": "Gold",
        "label_hearts": "Hearts",
        "label_masks": "Masks",
        "label_lives": "Lives",
        "label_stamina": "Stamina",
        "label_shrines": "Shrines",
        "label_beasts": "Divine beasts",
        "label_koroks": "Koroks",
        "label_nail_damage": "Nail damage",
        "label_levels": "Levels",
        "label_jumps": "Jumps",
        "label_jades": "Jades",
        "label_green_stars": "Green stars",
        "label_gems": "Gems",
        "label_crystals": "Crystals",
        "label_checkpoint": "Checkpoint",
        "label_milestones": "Milestones",
        "label_last_achievement": "Latest achievement",
        "steam_last_played_today": "today",
        "steam_last_played_yesterday": "yesterday",
        "steam_last_played_days": "{n} days ago",
        "steam_last_played_months": "{n} months ago",
        "steam_playtime_hours": "{h} h",
        "emu_platform_label": "Emulator",
        "emu_custom_name": "Custom Emulator",
        "emu_save_slots_label": "Saves",
        "emu_save_detail_label": "Save detail",
        "session_recap_prefix": "Last session: {summary}",
        "session_delta_ach": "+{n} achievements",
        "session_delta_ach_few": "+{n} achievements",
        "session_delta_ach_one": "+{n} achievement",
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_source": "Wavu Wank (ranked replays)",
        "tekken_wavu_stale": "Cached data; refresh unavailable",
        "sh2_condition_label": "Condition",
    },
    "uk": {
        "months": ("січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"),
        "where_left_off": "Де ви зупинилися",
        "last_known_place": "Останнє відоме місце",
        "your_result": "Ваш результат",
        "where_stopped": "На чому зупинилися",
        "has_save": "Є збереження",
        "saved_on": "Збереження від {date}",
        "minutes": "{m} хв",
        "hours_minutes": "{h} год {m} хв",
        "story_stage": "етап {n} із {total}",
        "gear_level": "рів. {value}",
        "cards": "{n} карт",
        "completed_count": "{n} пройдено",
        "level_value": "Рівень {value}",
        "label_progress": "Прогрес",
        "label_story": "Сюжет",
        "label_active_play": "Активної гри",
        "label_collectibles": "Знахідки",
        "label_ravens": "Ворони Одіна",
        "label_cleanup": "Проходження",
        "label_acts_completed": "Актів пройдено",
        "label_act": "Акт",
        "label_chapter": "Розділ",
        "label_seals": "Печатки Солів",
        "label_moons": "Місяці",
        "label_skills": "Навички",
        "label_level": "Рівень",
        "label_gear": "Спорядження",
        "label_deck": "Колода",
        "label_silver": "Срібло",
        "label_geo": "Гео",
        "label_studs": "Деталі",
        "label_rupees": "Рупії",
        "label_gold": "Золото",
        "label_hearts": "Серця",
        "label_masks": "Маски",
        "label_lives": "Життя",
        "label_stamina": "Витривалість",
        "label_shrines": "Святилища",
        "label_beasts": "Чудовиська",
        "label_koroks": "Короки",
        "label_nail_damage": "Шкода цвяха",
        "label_levels": "Рівнів",
        "label_jumps": "Стрибки",
        "label_jades": "Нефрити",
        "label_green_stars": "Зелені зірки",
        "label_gems": "Камені",
        "label_crystals": "Кристали",
        "label_checkpoint": "Контрольна точка",
        "label_milestones": "Віхи",
        "label_last_achievement": "Останнє досягнення",
        "steam_last_played_today": "сьогодні",
        "steam_last_played_yesterday": "вчора",
        "steam_last_played_days": "{n} дн. тому",
        "steam_last_played_months": "{n} міс. тому",
        "steam_playtime_hours": "{h} год",
        "emu_platform_label": "Емулятор",
        "emu_custom_name": "Власний емулятор",
        "emu_save_slots_label": "Збережень",
        "emu_save_detail_label": "Деталі сейву",
        "session_recap_prefix": "Минулого разу: {summary}",
        "session_delta_ach": "+{n} досягнень",
        "session_delta_ach_few": "+{n} досягнення",
        "session_delta_ach_one": "+{n} досягнення",
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_source": "Wavu Wank (рейтингові повтори)",
        "tekken_wavu_stale": "Дані з кешу; оновлення недоступне",
        "sh2_condition_label": "Стан",
    },
    "de": {
        "months": ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"),
        "where_left_off": "Wo du aufgehört hast",
        "last_known_place": "Letzter bekannter Ort",
        "your_result": "Dein Ergebnis",
        "where_stopped": "Wo du gestoppt hast",
        "has_save": "Spielstand vorhanden",
        "saved_on": "Gespeichert am {date}",
        "minutes": "{m} Min.",
        "hours_minutes": "{h} Std. {m} Min.",
        "story_stage": "Phase {n} von {total}",
        "gear_level": "St. {value}",
        "cards": "{n} Karten",
        "completed_count": "{n} abgeschlossen",
        "level_value": "Stufe {value}",
        "label_progress": "Fortschritt",
        "label_story": "Story",
        "label_active_play": "Aktive Spielzeit",
        "label_collectibles": "Sammelobjekte",
        "label_ravens": "Odins Raben",
        "label_cleanup": "Abschluss",
        "label_acts_completed": "Abgeschlossene Akte",
        "label_act": "Akt",
        "label_chapter": "Kapitel",
        "label_seals": "Sol-Siegel",
        "label_moons": "Monde",
        "label_skills": "Fähigkeiten",
        "label_level": "Stufe",
        "label_gear": "Ausrüstung",
        "label_deck": "Deck",
        "label_silver": "Hacksilber",
        "label_geo": "Geo",
        "label_studs": "Studs",
        "label_rupees": "Rubine",
        "label_gold": "Gold",
        "label_hearts": "Herzen",
        "label_masks": "Masken",
        "label_lives": "Leben",
        "label_stamina": "Ausdauer",
        "label_shrines": "Schreine",
        "label_beasts": "Titanen",
        "label_koroks": "Krogs",
        "label_nail_damage": "Nagelschaden",
        "label_levels": "Level",
        "label_jumps": "Sprünge",
        "label_jades": "Jades",
        "label_green_stars": "Grüne Sterne",
        "label_gems": "Edelsteine",
        "label_crystals": "Kristalle",
        "label_checkpoint": "Kontrollpunkt",
        "label_milestones": "Meilensteine",
        "label_last_achievement": "Letzte Errungenschaft",
        "steam_last_played_today": "heute",
        "steam_last_played_yesterday": "gestern",
        "steam_last_played_days": "vor {n} Tagen",
        "steam_last_played_months": "vor {n} Monaten",
        "steam_playtime_hours": "{h} Std.",
        "emu_platform_label": "Emulator",
        "emu_custom_name": "Eigener Emulator",
        "emu_save_slots_label": "Spielstände",
        "emu_save_detail_label": "Speicherdetails",
        "session_recap_prefix": "Letzte Sitzung: {summary}",
        "session_delta_ach": "+{n} Erfolge",
        "session_delta_ach_few": "+{n} Erfolge",
        "session_delta_ach_one": "+{n} Erfolg",
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_source": "Wavu Wank (Ranglisten-Replays)",
        "tekken_wavu_stale": "Gespeicherte Daten; Aktualisierung nicht verfügbar",
        "sh2_condition_label": "Zustand",
    },
    "es": {
        "months": ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"),
        "where_left_off": "Donde lo dejaste",
        "last_known_place": "Último lugar conocido",
        "your_result": "Tu resultado",
        "where_stopped": "Donde te detuviste",
        "has_save": "Partida guardada",
        "saved_on": "Guardado el {date}",
        "minutes": "{m} min",
        "hours_minutes": "{h} h {m} min",
        "story_stage": "etapa {n} de {total}",
        "gear_level": "nv. {value}",
        "cards": "{n} cartas",
        "completed_count": "{n} completados",
        "level_value": "Nivel {value}",
        "label_progress": "Progreso",
        "label_story": "Historia",
        "label_active_play": "Juego activo",
        "label_collectibles": "Coleccionables",
        "label_ravens": "Cuervos de Odín",
        "label_cleanup": "Completado",
        "label_acts_completed": "Actos completados",
        "label_act": "Acto",
        "label_chapter": "Capítulo",
        "label_seals": "Sellos de Sol",
        "label_moons": "Lunas",
        "label_skills": "Habilidades",
        "label_level": "Nivel",
        "label_gear": "Equipo",
        "label_deck": "Mazo",
        "label_silver": "Plata",
        "label_geo": "Geo",
        "label_studs": "Piezas",
        "label_rupees": "Rupias",
        "label_gold": "Oro",
        "label_hearts": "Corazones",
        "label_masks": "Máscaras",
        "label_lives": "Vidas",
        "label_stamina": "Resistencia",
        "label_shrines": "Santuarios",
        "label_beasts": "Bestias divinas",
        "label_koroks": "Kologs",
        "label_nail_damage": "Daño del aguijón",
        "label_levels": "Niveles",
        "label_jumps": "Saltos",
        "label_jades": "Jades",
        "label_green_stars": "Estrellas verdes",
        "label_gems": "Gemas",
        "label_crystals": "Cristales",
        "label_checkpoint": "Punto de control",
        "label_milestones": "Hitos",
        "label_last_achievement": "Último logro",
        "steam_last_played_today": "hoy",
        "steam_last_played_yesterday": "ayer",
        "steam_last_played_days": "hace {n} días",
        "steam_last_played_months": "hace {n} meses",
        "steam_playtime_hours": "{h} h",
        "emu_platform_label": "Emulador",
        "emu_custom_name": "Emulador personalizado",
        "emu_save_slots_label": "Partidas",
        "emu_save_detail_label": "Detalle",
        "session_recap_prefix": "Última sesión: {summary}",
        "session_delta_ach": "+{n} logros",
        "session_delta_ach_few": "+{n} logros",
        "session_delta_ach_one": "+{n} logro",
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_source": "Wavu Wank (repeticiones clasificatorias)",
        "tekken_wavu_stale": "Datos en caché; actualización no disponible",
        "sh2_condition_label": "Estado",
    },
    "pt-br": {
        "months": ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"),
        "where_left_off": "Onde você parou",
        "last_known_place": "Último local conhecido",
        "your_result": "Seu resultado",
        "where_stopped": "Onde você parou",
        "has_save": "Save encontrado",
        "saved_on": "Salvo em {date}",
        "minutes": "{m} min",
        "hours_minutes": "{h} h {m} min",
        "story_stage": "etapa {n} de {total}",
        "gear_level": "nv. {value}",
        "cards": "{n} cartas",
        "completed_count": "{n} concluídos",
        "level_value": "Nível {value}",
        "label_progress": "Progresso",
        "label_story": "História",
        "label_active_play": "Jogo ativo",
        "label_collectibles": "Colecionáveis",
        "label_ravens": "Corvos de Odin",
        "label_cleanup": "Conclusão",
        "label_acts_completed": "Atos concluídos",
        "label_act": "Ato",
        "label_chapter": "Capítulo",
        "label_seals": "Selos de Sol",
        "label_moons": "Luas",
        "label_skills": "Habilidades",
        "label_level": "Nível",
        "label_gear": "Equipamento",
        "label_deck": "Baralho",
        "label_silver": "Prata",
        "label_geo": "Geo",
        "label_studs": "Peças",
        "label_rupees": "Rúpias",
        "label_gold": "Ouro",
        "label_hearts": "Corações",
        "label_masks": "Máscaras",
        "label_lives": "Vidas",
        "label_stamina": "Vigor",
        "label_shrines": "Santuários",
        "label_beasts": "Feras Divinas",
        "label_koroks": "Koroks",
        "label_nail_damage": "Dano do ferrão",
        "label_levels": "Fases",
        "label_jumps": "Saltos",
        "label_jades": "Jades",
        "label_green_stars": "Estrelas verdes",
        "label_gems": "Gemas",
        "label_crystals": "Cristais",
        "label_checkpoint": "Ponto de controle",
        "label_milestones": "Marcos",
        "label_last_achievement": "Última conquista",
        "steam_last_played_today": "hoje",
        "steam_last_played_yesterday": "ontem",
        "steam_last_played_days": "há {n} dias",
        "steam_last_played_months": "há {n} meses",
        "steam_playtime_hours": "{h} h",
        "emu_platform_label": "Emulador",
        "emu_custom_name": "Emulador personalizado",
        "emu_save_slots_label": "Saves",
        "emu_save_detail_label": "Detalhes do save",
        "session_recap_prefix": "Última sessão: {summary}",
        "session_delta_ach": "+{n} conquistas",
        "session_delta_ach_few": "+{n} conquistas",
        "session_delta_ach_one": "+{n} conquista",
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_source": "Wavu Wank (replays ranqueados)",
        "tekken_wavu_stale": "Dados em cache; atualização indisponível",
        "sh2_condition_label": "Estado",
    },
    "zh-cn": {
        "months": ("1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"),
        "where_left_off": "上次游玩位置",
        "last_known_place": "上次已知位置",
        "your_result": "你的成绩",
        "where_stopped": "上次停止位置",
        "has_save": "已有存档",
        "saved_on": "存档于 {date}",
        "minutes": "{m} 分钟",
        "hours_minutes": "{h} 小时 {m} 分钟",
        "story_stage": "第 {n}/{total} 阶段",
        "gear_level": "等级 {value}",
        "cards": "{n} 张牌",
        "completed_count": "已完成 {n} 项",
        "level_value": "等级 {value}",
        "label_progress": "进度",
        "label_story": "主线",
        "label_active_play": "实际游玩",
        "label_collectibles": "收集品",
        "label_ravens": "奥丁的渡鸦",
        "label_cleanup": "完成度",
        "label_acts_completed": "已完成幕数",
        "label_act": "幕",
        "label_chapter": "章节",
        "label_seals": "太阳印章",
        "label_moons": "力量之月",
        "label_skills": "技能",
        "label_level": "等级",
        "label_gear": "装备",
        "label_deck": "牌组",
        "label_silver": "银片",
        "label_geo": "吉欧",
        "label_studs": "乐高钉",
        "label_rupees": "卢比",
        "label_gold": "金币",
        "label_hearts": "心之容器",
        "label_masks": "面具",
        "label_lives": "生命",
        "label_stamina": "精力",
        "label_shrines": "神庙",
        "label_beasts": "神兽",
        "label_koroks": "呀哈哈",
        "label_nail_damage": "骨钉伤害",
        "label_levels": "关卡",
        "label_jumps": "跳跃",
        "label_jades": "玉石",
        "label_green_stars": "绿星",
        "label_gems": "宝石",
        "label_crystals": "水晶",
        "label_checkpoint": "检查点",
        "label_milestones": "里程碑",
        "label_last_achievement": "最新成就",
        "steam_last_played_today": "今天",
        "steam_last_played_yesterday": "昨天",
        "steam_last_played_days": "{n} 天前",
        "steam_last_played_months": "{n} 个月前",
        "steam_playtime_hours": "{h} 小时",
        "emu_platform_label": "模拟器",
        "emu_custom_name": "自定义模拟器",
        "emu_save_slots_label": "存档数",
        "emu_save_detail_label": "存档详情",
        "session_recap_prefix": "上次游玩：{summary}",
        "session_delta_ach": "+{n} 成就",
        "session_delta_ach_few": "+{n} 成就",
        "session_delta_ach_one": "+{n} 成就",
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_source": "Wavu Wank（排名赛回放）",
        "tekken_wavu_stale": "缓存数据；暂时无法刷新",
        "sh2_condition_label": "状态",
    },
}


def t(key: str, **values) -> str:
    table = I18N.get(lang(), I18N["ru"])
    return table[key].format(**values)


def plural(n: int) -> str:
    """The ending of the key for a counted word: "_one", "_few" (Slavic 2-4, 22-24…) or "" for the rest."""
    if lang() not in ("ru", "uk"):
        return "_one" if n == 1 else ""
    m10, m100 = n % 10, n % 100
    return "_one" if m10 == 1 and m100 != 11 else "_few" if 2 <= m10 <= 4 and not 12 <= m100 <= 14 else ""


def date_text(ts) -> str:
    import time
    value = time.localtime(ts)
    return f"{value.tm_mday} {I18N[lang()]['months'][value.tm_mon - 1]} {value.tm_year}"


_KICKERS = {
    "Где вы остановились": "where_left_off",
    "Последнее известное место": "last_known_place",
    "Твой результат": "your_result",
    "На чём остановились": "where_stopped",
    "Есть сохранение": "has_save",
}

_LABELS = {
    value: key
    for key, value in I18N["ru"].items()
    if key.startswith("label_")
}


def authored_label(value: str) -> str:
    """Translate only exact labels authored by Continue?, never game text."""
    key = _LABELS.get(value)
    if key:
        return t(key)
    data = common_labels()
    label_key = data["legacy"].get(value)
    return select(data["labels"].get(label_key)) or value if label_key else value


def stamina_value(value) -> str:
    code = lang()
    if code == "ru":
        return f"{value} круг{'а' if value != 1 else ''}"
    if code == "en":
        return f"{value} wheel{'s' if value != 1 else ''}"
    if code == "de":
        return f"{value} {'Rad' if value == 1 else 'Räder'}"
    if code == "es":
        return f"{value} rueda{'s' if value != 1 else ''}"
    if code == "pt-br":
        return f"{value} roda{'s' if value != 1 else ''}"
    if code == "zh-cn":
        return f"{value} 圈精力"
    return f"{value} " + {"_one": "коло", "_few": "кола", "": "кіл"}[plural(int(value))]


def _translated_date(value: str) -> str:
    months = I18N["ru"]["months"]
    match = re.fullmatch(r"(\d{1,2}) (" + "|".join(months) + r")( \d{4})?", value)
    if not match or lang() == "ru":
        return value
    month = I18N[lang()]["months"][months.index(match.group(2))]
    return f"{match.group(1)} {month}{match.group(3) or ''}"


def authored_value(value):
    if not isinstance(value, str) or lang() == "ru":
        return value
    if value.startswith("Сохранение от "):
        return t("saved_on", date=_translated_date(value[len("Сохранение от "):]))
    if value == "Сюжет пройден":
        return common_ui("story_completed")
    substitutions = (
        (r"^Уровень (.+)$", "level_value", "value"),
        (r"^ур\. (.+)$", "gear_level", "value"),
        (r"^(\d[\d ]*) карт$", "cards", "n"),
        (r"^(\d[\d ]*) пройдено$", "completed_count", "n"),
    )
    for pattern, key, name in substitutions:
        match = re.fullmatch(pattern, value)
        if match:
            return t(key, **{name: match.group(1)})
    match = re.fullmatch(r"этап (.+) из (.+)", value)
    if match:
        return t("story_stage", n=match.group(1), total=match.group(2))
    match = re.fullmatch(r"(?:(\d+) ч )?(\d+) мин", value)
    if match:
        return t("hours_minutes", h=match.group(1), m=match.group(2)) if match.group(1) else t("minutes", m=match.group(2))
    return value


def translate_card(card):
    """Return a localized copy of cached hub data without touching game text."""
    result = copy.deepcopy(card)
    block = result.get("block") or {}
    if block.get("kicker") in _KICKERS:
        block["kicker"] = t(_KICKERS[block["kicker"]])
    if block.get("detail"):
        block["detail"] = authored_value(block["detail"])
    for fact in result.get("facts") or []:
        fact["label"] = authored_label(fact.get("label"))
        fact["value"] = authored_value(fact.get("value"))
    return result
