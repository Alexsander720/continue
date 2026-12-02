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
        "stamina_wheels": "{n} круг{suffix}",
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
        "resume_note_label": "Моя заметка",
        "resume_note_placeholder": "На чём остановился…",
        "resume_note_save": "Сохранить",
        "resume_note_clear": "Удалить",
        "controls_label": "Управление / подсказки",
        "controls_placeholder": "LT/RT — прицел/выстрел…",
        "universal_screenshot_label": "Скриншоты Steam",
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
        "stamina_wheels": "{n} wheel{suffix}",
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
        "resume_note_label": "My note",
        "resume_note_placeholder": "Where I left off…",
        "resume_note_save": "Save",
        "resume_note_clear": "Clear",
        "controls_label": "Controls / keybinds",
        "controls_placeholder": "LT/RT — aim/fire…",
        "universal_screenshot_label": "Steam screenshots",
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
        "stamina_wheels": "{n} кол{suffix}",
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
        "resume_note_label": "Мій нотаток",
        "resume_note_placeholder": "На чому зупинився…",
        "resume_note_save": "Зберегти",
        "resume_note_clear": "Видалити",
        "controls_label": "Управління / підказки",
        "controls_placeholder": "LT/RT — приціл/стріл…",
        "universal_screenshot_label": "Скриншоти Steam",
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
        "stamina_wheels": "{n} Rad{suffix}",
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
        "resume_note_label": "Meine Notiz",
        "resume_note_placeholder": "Wo ich aufgehört habe…",
        "resume_note_save": "Speichern",
        "resume_note_clear": "Löschen",
        "controls_label": "Steuerung / Tasten",
        "controls_placeholder": "LT/RT — Zielen/Schießen…",
        "universal_screenshot_label": "Steam-Screenshots",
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
        "stamina_wheels": "{n} rueda{suffix}",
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
        "resume_note_label": "Mi nota",
        "resume_note_placeholder": "Donde lo dejé…",
        "resume_note_save": "Guardar",
        "resume_note_clear": "Borrar",
        "controls_label": "Controles / teclas",
        "controls_placeholder": "LT/RT — apuntar/disparar…",
        "universal_screenshot_label": "Capturas de Steam",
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
        "stamina_wheels": "{n} roda{suffix}",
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
        "resume_note_label": "Minha nota",
        "resume_note_placeholder": "Onde eu parei…",
        "resume_note_save": "Salvar",
        "resume_note_clear": "Limpar",
        "controls_label": "Controles / teclas",
        "controls_placeholder": "LT/RT — mirar/atirar…",
        "universal_screenshot_label": "Capturas do Steam",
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
        "stamina_wheels": "{n} 圈精力",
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
        "resume_note_label": "我的备注",
        "resume_note_placeholder": "上次停在哪里…",
        "resume_note_save": "保存",
        "resume_note_clear": "清除",
        "controls_label": "操控 / 按键",
        "controls_placeholder": "LT/RT — 瞄准/射击…",
        "universal_screenshot_label": "Steam 截图",
    },
}


# Authored opt-in integration text; parity across all supported languages.
for _language, _text in {
    "en": {
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_enabled": "TEKKEN 8 ranked card (Wavu Wank)",
        "tekken_wavu_id": "Tekken ID",
        "tekken_wavu_privacy": "Opt-in: queries public wank.wavu.wiki using your Tekken ID (cached 30 min)",
        "tekken_wavu_refresh": "Refresh ranked card",
        "tekken_wavu_source": "Wavu Wank (ranked replays)",
        "tekken_wavu_stale": "Cached data; refresh unavailable",
        "tekken_wavu_unavailable": "Ranked replay data is unavailable"
    },
    "ru": {
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_enabled": "Рейтинговая карточка TEKKEN 8 (Wavu Wank)",
        "tekken_wavu_id": "Tekken ID",
        "tekken_wavu_privacy": "По желанию: запрос к публичному wank.wavu.wiki по вашему Tekken ID (кеш 30 мин)",
        "tekken_wavu_refresh": "Обновить рейтинговую карточку",
        "tekken_wavu_source": "Wavu Wank (рейтинговые повторы)",
        "tekken_wavu_stale": "Данные из кеша; обновление недоступно",
        "tekken_wavu_unavailable": "Данные рейтинговых повторов недоступны"
    },
    "uk": {
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_enabled": "Рейтингова картка TEKKEN 8 (Wavu Wank)",
        "tekken_wavu_id": "Tekken ID",
        "tekken_wavu_privacy": "За бажанням: запит до публічного wank.wavu.wiki за вашим Tekken ID (кеш 30 хв)",
        "tekken_wavu_refresh": "Оновити рейтингову картку",
        "tekken_wavu_source": "Wavu Wank (рейтингові повтори)",
        "tekken_wavu_stale": "Дані з кешу; оновлення недоступне",
        "tekken_wavu_unavailable": "Дані рейтингових повторів недоступні"
    },
    "de": {
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_enabled": "TEKKEN 8 Ranglistenkarte (Wavu Wank)",
        "tekken_wavu_id": "Tekken-ID",
        "tekken_wavu_privacy": "Optional: fragt öffentliches wank.wavu.wiki mit deiner Tekken-ID ab (30 Min. Cache)",
        "tekken_wavu_refresh": "Ranglistenkarte aktualisieren",
        "tekken_wavu_source": "Wavu Wank (Ranglisten-Replays)",
        "tekken_wavu_stale": "Gespeicherte Daten; Aktualisierung nicht verfügbar",
        "tekken_wavu_unavailable": "Ranglisten-Replaydaten sind nicht verfügbar"
    },
    "es": {
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_enabled": "Tarjeta clasificatoria de TEKKEN 8 (Wavu Wank)",
        "tekken_wavu_id": "ID de Tekken",
        "tekken_wavu_privacy": "Opcional: consulta el sitio público wank.wavu.wiki con tu ID de Tekken (caché de 30 min)",
        "tekken_wavu_refresh": "Actualizar tarjeta clasificatoria",
        "tekken_wavu_source": "Wavu Wank (repeticiones clasificatorias)",
        "tekken_wavu_stale": "Datos en caché; actualización no disponible",
        "tekken_wavu_unavailable": "Datos de repeticiones clasificatorias no disponibles"
    },
    "pt-br": {
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_enabled": "Cartão ranqueado de TEKKEN 8 (Wavu Wank)",
        "tekken_wavu_id": "ID de Tekken",
        "tekken_wavu_privacy": "Opcional: consulta o site público wank.wavu.wiki com seu ID de Tekken (cache de 30 min)",
        "tekken_wavu_refresh": "Atualizar cartão ranqueado",
        "tekken_wavu_source": "Wavu Wank (replays ranqueados)",
        "tekken_wavu_stale": "Dados em cache; atualização indisponível",
        "tekken_wavu_unavailable": "Dados de replays ranqueados indisponíveis"
    },
    "zh-cn": {
        "tekken_wavu_title": "TEKKEN 8 (Wavu)",
        "tekken_wavu_enabled": "TEKKEN 8 排名卡片（Wavu Wank）",
        "tekken_wavu_id": "Tekken ID",
        "tekken_wavu_privacy": "自愿启用：使用你的 Tekken ID 查询公开的 wank.wavu.wiki（缓存 30 分钟）",
        "tekken_wavu_refresh": "刷新排名卡片",
        "tekken_wavu_source": "Wavu Wank（排名赛回放）",
        "tekken_wavu_stale": "缓存数据；暂时无法刷新",
        "tekken_wavu_unavailable": "排名赛回放数据不可用"
    }
}.items():
    I18N[_language].update(_text)


def t(key: str, **values) -> str:
    table = I18N.get(lang(), I18N["ru"])
    return table[key].format(**values)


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
    n = int(value)
    m10, m100 = n % 10, n % 100
    word = "коло" if m10 == 1 and m100 != 11 else ("кола" if 2 <= m10 <= 4 and not 12 <= m100 <= 14 else "кіл")
    return f"{value} {word}"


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

# Card field editor labels (authored UI text).
I18N['en'].update({'card_layout_title': 'Customize card fields', 'card_layout_reset': 'Reset card fields', 'card_layout_show': 'Show', 'card_layout_up': 'Move up', 'card_layout_down': 'Move down', 'card_layout_label': 'Label', 'card_layout_value': 'Value', 'card_layout_add': 'Add custom chip', 'card_layout_remove': 'Remove', 'card_layout_save': 'Save', 'card_layout_error': 'Could not save card fields. Try again.', 'card_layout_place': 'Where you left off', 'card_layout_objective': 'Objective', 'card_layout_achievements': 'Achievements', 'card_layout_note': 'Resume note & controls', 'card_layout_screenshot': 'Last screenshot', 'hide_duplicate_playtime': 'Hide duplicate save playtime', 'max_visible_facts': 'Max visible facts', 'card_layout_all': 'All'})
I18N['ru'].update({'card_layout_title': 'Поля на карточке', 'card_layout_reset': 'Сбросить поля карточки', 'card_layout_show': 'Показывать', 'card_layout_up': 'Вверх', 'card_layout_down': 'Вниз', 'card_layout_label': 'Название', 'card_layout_value': 'Значение', 'card_layout_add': 'Добавить своё поле', 'card_layout_remove': 'Удалить', 'card_layout_save': 'Сохранить', 'card_layout_error': 'Не удалось сохранить поля. Повторите попытку.', 'card_layout_place': 'Где вы остановились', 'card_layout_objective': 'Цель', 'card_layout_achievements': 'Достижения', 'card_layout_note': 'Заметка и управление', 'card_layout_screenshot': 'Последний скриншот', 'hide_duplicate_playtime': 'Скрыть повтор времени из сохранения', 'max_visible_facts': 'Максимум полей', 'card_layout_all': 'Все'})
I18N['uk'].update({'card_layout_title': 'Поля на картці', 'card_layout_reset': 'Скинути поля картки', 'card_layout_show': 'Показувати', 'card_layout_up': 'Вгору', 'card_layout_down': 'Вниз', 'card_layout_label': 'Назва', 'card_layout_value': 'Значення', 'card_layout_add': 'Додати власне поле', 'card_layout_remove': 'Видалити', 'card_layout_save': 'Зберегти', 'card_layout_error': 'Не вдалося зберегти поля. Спробуйте ще раз.', 'card_layout_place': 'Де ви зупинилися', 'card_layout_objective': 'Мета', 'card_layout_achievements': 'Досягнення', 'card_layout_note': 'Нотатка та керування', 'card_layout_screenshot': 'Останній знімок екрана', 'hide_duplicate_playtime': 'Приховати повтор часу зі збереження', 'max_visible_facts': 'Максимум полів', 'card_layout_all': 'Усі'})
I18N['de'].update({'card_layout_title': 'Kartenfelder anpassen', 'card_layout_reset': 'Kartenfelder zurücksetzen', 'card_layout_show': 'Anzeigen', 'card_layout_up': 'Nach oben', 'card_layout_down': 'Nach unten', 'card_layout_label': 'Bezeichnung', 'card_layout_value': 'Wert', 'card_layout_add': 'Eigenes Feld hinzufügen', 'card_layout_remove': 'Entfernen', 'card_layout_save': 'Speichern', 'card_layout_error': 'Kartenfelder konnten nicht gespeichert werden. Erneut versuchen.', 'card_layout_place': 'Letzter Spielstand', 'card_layout_objective': 'Ziel', 'card_layout_achievements': 'Erfolge', 'card_layout_note': 'Notiz und Steuerung', 'card_layout_screenshot': 'Letzter Screenshot', 'hide_duplicate_playtime': 'Doppelte Spielzeit aus Spielstand ausblenden', 'max_visible_facts': 'Maximale Feldanzahl', 'card_layout_all': 'Alle'})
I18N['es'].update({'card_layout_title': 'Personalizar campos de tarjeta', 'card_layout_reset': 'Restablecer campos', 'card_layout_show': 'Mostrar', 'card_layout_up': 'Subir', 'card_layout_down': 'Bajar', 'card_layout_label': 'Etiqueta', 'card_layout_value': 'Valor', 'card_layout_add': 'Añadir campo propio', 'card_layout_remove': 'Eliminar', 'card_layout_save': 'Guardar', 'card_layout_error': 'No se pudieron guardar los campos. Inténtalo de nuevo.', 'card_layout_place': 'Donde lo dejaste', 'card_layout_objective': 'Objetivo', 'card_layout_achievements': 'Logros', 'card_layout_note': 'Nota y controles', 'card_layout_screenshot': 'Última captura', 'hide_duplicate_playtime': 'Ocultar tiempo duplicado del guardado', 'max_visible_facts': 'Máximo de campos visibles', 'card_layout_all': 'Todos'})
I18N['pt-br'].update({'card_layout_title': 'Personalizar campos do cartão', 'card_layout_reset': 'Redefinir campos', 'card_layout_show': 'Mostrar', 'card_layout_up': 'Mover para cima', 'card_layout_down': 'Mover para baixo', 'card_layout_label': 'Rótulo', 'card_layout_value': 'Valor', 'card_layout_add': 'Adicionar campo próprio', 'card_layout_remove': 'Remover', 'card_layout_save': 'Salvar', 'card_layout_error': 'Não foi possível salvar os campos. Tente novamente.', 'card_layout_place': 'Onde você parou', 'card_layout_objective': 'Objetivo', 'card_layout_achievements': 'Conquistas', 'card_layout_note': 'Nota e controles', 'card_layout_screenshot': 'Última captura', 'hide_duplicate_playtime': 'Ocultar tempo duplicado do save', 'max_visible_facts': 'Máximo de campos visíveis', 'card_layout_all': 'Todos'})
I18N['zh-cn'].update({'card_layout_title': '自定义卡片字段', 'card_layout_reset': '重置卡片字段', 'card_layout_show': '显示', 'card_layout_up': '上移', 'card_layout_down': '下移', 'card_layout_label': '标签', 'card_layout_value': '数值', 'card_layout_add': '添加自定义字段', 'card_layout_remove': '移除', 'card_layout_save': '保存', 'card_layout_error': '无法保存字段，请重试。', 'card_layout_place': '上次游玩位置', 'card_layout_objective': '目标', 'card_layout_achievements': '成就', 'card_layout_note': '继续游戏备注与操作', 'card_layout_screenshot': '最新截图', 'hide_duplicate_playtime': '隐藏存档中重复的游玩时间', 'max_visible_facts': '最多显示字段数', 'card_layout_all': '全部'})
