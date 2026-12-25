"""Builds plugin/py_modules/ddsaves/data/little_nightmares_2.json: our own words and what the achievements ask for.

    python games/little_nightmares_2/tables.py "<folder of Steam>"

The archive of the game is encrypted, so it stays closed. A save names everything in English: the level (PLVL_PaleCity), a
hat (MASK_SCOUT), a remain (KID_WILDERNESS_CAVE). The words below say the same in seven languages. The nouns are those of
the achievements, which Steam keeps openly in appcache/stats/UserGameStatsSchema_860510.bin; the script stops when one of
them is not there. How many remains a chapter has is the list each of these achievements keeps in the save (proof.md).
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from steam_schema import LANGUAGES, STEAM, achievements  # noqa: E402

OUTPUT = ROOT / "plugin/py_modules/ddsaves/data/little_nightmares_2.json"
SCHEMA = "UserGameStatsSchema_860510.bin"

# level in the save: (achievement whose text has the noun, its form there in five languages and Chinese, the name we write)
CHAPTERS = {
    "PLVL_Wilderness": ("KidsWilderness", ("wilderness", "пустоши", "Wildnis", "bosque", "selva", "荒林"),
                        ("Wilderness", "Пустошь", "Пустка", "Wildnis", "Bosque", "Selva", "荒林")),
    "PLVL_School": ("KidsSchool", ("school", "школе", "Schule", "escuela", "escola", "学校"),
                    ("School", "Школа", "Школа", "Schule", "Escuela", "Escola", "学校")),
    "PLVL_Hospital": ("KidsHospital", ("hospital", "больнице", "Krankenhaus", "hospital", "hospital", "医院"),
                      ("Hospital", "Больница", "Лікарня", "Krankenhaus", "Hospital", "Hospital", "医院")),
    "PLVL_PaleCity": ("KidsPaleCity", ("pale city", "Бледном городе", "fahlen Stadt", "Ciudad Pálida", "cidade sem cor", "黯淡城"),
                      ("Pale City", "Бледный город", "Бліде місто", "Fahle Stadt", "Ciudad Pálida", "Cidade sem Cor", "黯淡城")),
    "PLVL_Transmission": ("CompleteTransmission", ("Signal", "сигнала", "Signal", "Señal", "Sinal", "讯号"),
                          ("Transmission", "Сигнал", "Сигнал", "Signal", "Señal", "Sinal", "讯号")),
}
# what the lists of the four achievements hold in a finished save
REMAINS = {
    "PLVL_Wilderness": ("KID_WILDERNESS_BEACH", "KID_WILDERNESS_CAVE", "KID_WILDERNESS_BEARTRAP", "KID_WILDERNESS_OUTHOUSE"),
    "PLVL_School": ("KID_SCHOOL_STAIRWELL", "KID_SCHOOLYARD_BIKEKID", "KID_SCHOOL_LIBRARY", "KID_SCHOOL_FREEZER",
                    "KID_SCHOOL_BOAT", "KID_SCHOOL_LOCKER"),
    "PLVL_Hospital": ("KID_HOSPITAL_HALLWAY", "KID_HOSPITAL_PROSTHETICS", "KID_HOSPITAL_TOILET", "KID_HOSPITAL_HOLE"),
    "PLVL_PaleCity": ("KID_PALECITY_ELEVATOR", "KID_PALECITY_SEWER", "KID_1", "KID_PALECITY_MAW"),
    "PLVL_Transmission": (),
}
# hats the achievement for all of them counts; the two of the expansions and the paper bag of the start are not in its list
COUNTED = ("MASK_SCOUT", "MASK_RAINCAP", "MASK_FOOTBALL", "MASK_TINCAN", "MASK_STUFFEDTOY", "MASK_MAILMAN", "MASK_NEWSBOY",
           "MASK_THINMAN", "MASK_WRAPPEDGAUZE")
HATS = {
    "MASK_SCOUT": ("Raccoon cap", "Енотовая шапка", "Єнотова шапка", "Waschbärmütze", "Gorro de mapache", "Gorro de guaxinim", "浣熊帽"),
    "MASK_RAINCAP": ("Rain hat", "Дождевая шапка", "Дощова шапка", "Regenhut", "Gorro de lluvia", "Chapéu de chuva", "雨帽"),
    "MASK_FOOTBALL": ("Soccer ball", "Футбольный мяч", "Футбольний м'яч", "Fußball", "Balón de fútbol", "Bola de futebol", "足球"),
    "MASK_TINCAN": ("Tin can", "Консервная банка", "Бляшанка", "Blechdose", "Lata", "Lata", "铁罐"),
    "MASK_STUFFEDTOY": ("Stuffed toy", "Мягкая игрушка", "М'яка іграшка", "Stofftier", "Peluche", "Bicho de pelúcia", "毛绒玩具"),
    "MASK_MAILMAN": ("Postman's cap", "Фуражка почтальона", "Кашкет листоноші", "Postbotenmütze", "Gorra de cartero",
                     "Quepe de carteiro", "邮差帽"),
    "MASK_NEWSBOY": ("Newsboy cap", "Кепка газетчика", "Кепка газетяра", "Zeitungsjungenmütze", "Gorra de repartidor de periódicos",
                     "Boina de jornaleiro", "报童帽"),
    "MASK_THINMAN": ("Thin Man's hat", "Шляпа Тонкого человека", "Капелюх Тонкого чоловіка", "Hut des dünnen Mannes",
                     "Sombrero del hombre delgado", "Chapéu do homem magro", "瘦长男人的帽子"),
    "MASK_WRAPPEDGAUZE": ("Bandages", "Бинты", "Бинти", "Verband", "Vendas", "Ataduras", "绷带"),
    "MASK_NOME": ("Nome's hat", "Колпак нома", "Ковпак нома", "Wichtelmütze", "Gorro de nomo", "Gorro de nomo", "诺姆帽"),
    "MASK_MOKUJIN": ("Mokujin mask", "Маска Мокудзина", "Маска Мокудзіна", "Mokujin-Maske", "Máscara de Mokujin",
                     "Máscara de Mokujin", "木人面具"),
    "MASK_PAPERBAG": ("Paper bag", "Бумажный пакет", "Паперовий пакет", "Papiertüte", "Bolsa de papel", "Saco de papel", "纸袋"),
}
WORDS = {
    "hats": ("Hats", "Шляпы", "Капелюхи", "Hüte", "Sombreros", "Chapéus", "帽子"),
    "remains": ("Remains", "Останки", "Рештки", "Überreste", "Restos", "Restos", "残影"),
    "here_remains": ("Remains here", "Останки в главе", "Рештки в розділі", "Überreste im Kapitel", "Restos aquí", "Restos aqui",
                     "本章残影"),
    "hand_held": ("Hand in hand", "За руку", "За руку", "Hand in Hand", "De la mano", "De mãos dadas", "牵手时间"),
    "broken": ("Things broken", "Сломано вещей", "Зламано речей", "Zerbrochenes", "Objetos rotos", "Objetos quebrados", "打坏的东西"),
}


def build(raw):
    said, spoken = achievements(raw), lambda words: dict(zip(LANGUAGES, words, strict=True))
    chapters = {}
    for level, (key, forms, name) in CHAPTERS.items():
        for language, form in zip(STEAM, forms, strict=True):
            if form not in " ".join(said[key][language]):
                raise ValueError(f"{key} says it in another way in {language}: {said[key][language]}")
        chapters[level] = {"name": spoken(name), "remains": REMAINS[level]}
    return {"chapters": chapters, "counted": COUNTED, "hats": {hat: spoken(names) for hat, names in HATS.items()},
            "words": {word: spoken(texts) for word, texts in WORDS.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("steam", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    raw = (args.steam / "appcache/stats" / SCHEMA).read_bytes()
    table = {"_source": {"own_words": True, "files": {SCHEMA: hashlib.sha256(raw).hexdigest()}}, **build(raw)}
    args.output.write_bytes(json.dumps(table, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    print(f"{len(table['chapters'])} chapters, {sum(map(len, REMAINS.values()))} remains, {len(COUNTED)} of {len(HATS)} hats")


if __name__ == "__main__":
    main()
