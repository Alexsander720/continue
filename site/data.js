// Тексты EN/UK/RU, проверенные снимки сохранений для демо, донаты.
// Имя проекта и автор меняются в одном месте — BRAND / AUTHOR.
const BRAND = "Continue?";
const AUTHOR = { name: "Doctor_Nerd", steam: "https://steamcommunity.com/profiles/76561198038135489", github: "https://github.com/Alexsander720" };   // подпись — ник Steam (решение автора 08.10)

const DONATE = {
  mono: "https://send.monobank.ua/jar/3zsHTXdRbt",
  mono_card: "4874 1000 3320 3608",
  paypal: "apogulay@gmail.com",
  usdt_trc20: "TKhmtVEnuU5w73YMPT8adh7t3VZKJUUxmC",
  usdt_bep20: "0xDC0c682922bF3194693774743fBB3fd20E7754c3",
  discord: "",
  repo: "https://github.com/Alexsander720/continue",
};
const RELEASE = {
  version: "0.3.0",
  date: "2026-12-07",
  tag: "https://github.com/Alexsander720/continue/releases/tag/v0.3.0",
  deck_zip: "https://github.com/Alexsander720/continue/releases/download/v0.3.0/continue-deck-0.3.0.zip",
  deck_sha: "https://github.com/Alexsander720/continue/releases/download/v0.3.0/continue-deck-0.3.0.zip.sha256",
  pc_zip: "https://github.com/Alexsander720/continue/releases/download/v0.3.0/continue-pc-0.3.0.zip",
  pc_sha: "https://github.com/Alexsander720/continue/releases/download/v0.3.0/continue-pc-0.3.0.zip.sha256",
};
const THEME_MUSIC_BUNDLED = false;  // public checkout ships no copyrighted theme.m4a files


const LANGS = ["en", "uk", "ru"];

// Демо: проверенные снимки сохранений автора и сообщества. Источник подписан у каждой новой игры. Значения — из разборов (ddsaves / gowsave), названия — из файлов самих игр.
// Если проверенного названия на языке сайта нет, сохраняем язык источника и подписываем его.
const GAMES = [
  {
    id: "2322010", name: "God of War Ragnarök", accent: "#e0a07a", bg: "rec",
    en: { kicker: "Where you left off", title: "Vanaheim — The Jungle", sub: "Go to Muspelheim",
          detail: "The animal from Freyr’s Camp, Helka, is tracking a scent. She seems to want us to follow." },
    ru: { kicker: "Где остановился", title: "Ванахейм — Джунгли", sub: "Отправиться в Муспельхейм",
          detail: "Хелька, зверюга из лагеря Фрейра, взяла какой-то след. Она хочет, чтобы мы по нему пошли." },
    uk: { kicker: "Де зупинився" },
    facts: [
      { icon: "ravens.png", l: { en: "Odin’s Ravens", uk: "Ворони Одіна", ru: "Вороны Одина" }, value: "28 / 48" },
      { glyph: "coins", l: { en: "Hacksilver", uk: "Срібло", ru: "Серебро" }, value: { en: "95,919", uk: "95 919", ru: "95 919" } },
      { icon: "progress.png", l: { en: "Progress", uk: "Прогрес", ru: "Прогресс" }, value: { en: "Level 6", uk: "Рівень 6", ru: "Уровень 6" } },
    ],
  },
  {
    id: "2172010", name: "Until Dawn", accent: "#d9b77a", bg: "trailer",
    en: { kicker: "Where you left off", title: "MEMENTO MORI" },
    ru: { kicker: "Где остановился", title: "ПОМНИ О СМЕРТИ" },
    uk: { kicker: "Де зупинився" },
    facts: [
      { icon: "totems.png", l: { en: "Totems", uk: "Тотеми", ru: "Тотемы" }, value: "1 / 36" },
      { icon: "clues.png", l: { en: "Clues", uk: "Докази", ru: "Улики" }, value: "0 / 79" },
      { icon: "butterfly.png", l: { en: "Butterfly effects", uk: "Ефекти метелика", ru: "Эффекты бабочки" }, value: "2 / 22" },
      { icon: "achievements.png", l: { en: "Achievements", uk: "Досягнення", ru: "Достижения" }, value: "1 / 29" },
    ],
    people: { l: { en: "Alive now", uk: "Живі зараз", ru: "Живы сейчас" }, value: "8 / 8", list: [
      ["chris", "Chris", "Крис", "Кріс"], ["ashley", "Ashley", "Эшли", "Ешлі"], ["emily", "Emily", "Эмили", "Емілі"], ["matt", "Matt", "Мэтт", "Метт"],
      ["mike", "Mike", "Майк", "Майк"], ["jessica", "Jessica", "Джессика", "Джессіка"], ["sam", "Sam", "Сэм", "Сем"], ["josh", "Josh", "Джош", "Джош"],
    ] },
  },
  {
    id: "367520", name: "Hollow Knight", accent: "#7adfe0", bg: "trailer",
    en: { kicker: "Where you left off", title: "Dirtmouth" },
    ru: { kicker: "Где остановился", title: "Грязьмут" },
    uk: { kicker: "Де зупинився" },
    facts: [
      { icon: "masks.png", l: { en: "Masks", uk: "Маски", ru: "Маски" }, value: "5" },
      { icon: "nail.png", l: { en: "Nail", uk: "Цвях", ru: "Гвоздь" }, value: { en: "Old Nail (5)", ru: "Старый гвоздь (5)" } },
      { icon: "geo.png", l: { en: "Geo", uk: "Гео", ru: "Гео" }, value: "46" },
      { icon: "time.png", l: { en: "In this save", uk: "У цьому збереженні", ru: "В этом сейве" }, value: { en: "9 min", uk: "9 хв", ru: "9 мин" } },
    ],
  },
  {
    id: "1092790", name: "Inscryption", accent: "#e0a25a", bg: "trailer",
    en: { kicker: "Has a save" }, uk: { kicker: "Є збереження" }, ru: { kicker: "Есть сохранение" },
    facts: [
      { icon: "achievements.png", l: { en: "Achievements", uk: "Досягнення", ru: "Достижения" }, value: "29 / 40 · 73%" },
      { icon: "deck.png", l: { en: "Deck", uk: "Колода", ru: "Колода" }, value: { en: "14 cards", uk: "14 карт", ru: "14 карт" } },
      { icon: "teeth.png", l: { en: "Teeth", uk: "Зуби", ru: "Зубы" }, value: "22" },
      { icon: "lives.png", l: { en: "Lives", uk: "Життя", ru: "Жизни" }, value: "2 / 2" },
      { icon: "maxdamage.png", l: { en: "Max damage in 1 turn", uk: "Макс. шкода за 1 хід", ru: "Макс. урон за 1 ход" }, value: "12" },
    ],
  },
  {
    id: "1809540", name: "Nine Sols", accent: "#e09a8c", bg: "trailer",
    en: { kicker: "Where you left off", title: "Peach Blossom Village" },
    uk: { kicker: "Де зупинився", title: "Персиковий Цвіт" },
    ru: { kicker: "Где остановился", title: "Персиковая Деревня" },
    facts: [
      { icon: "seals.png", l: { en: "Sol Seals", uk: "Печатки Солів", ru: "Печати Солов" }, value: "0 / 8" },
      { icon: "level.png", l: { en: "Level", uk: "Рівень", ru: "Уровень" }, value: "1" },
      { icon: "skills.png", l: { en: "Skills", uk: "Навички", ru: "Навыки" }, value: "6" },
      { icon: "encyclopedia.png", l: { en: "Encyclopedia", uk: "Енциклопедія", ru: "Энциклопедия" }, value: "5 / 104" },
      { icon: "time.png", l: { en: "In this save", uk: "У цьому збереженні", ru: "В этом сейве" }, value: { en: "2 min", uk: "2 хв", ru: "2 мин" } },
    ],
  },
  {
    id: "2129530", name: "REANIMAL", accent: "#88b9d2", bg: "trailer",
    en: { kicker: "Where you left off", title: "Dead in the Water" },
    ru: { kicker: "Где остановился", title: "Мертвый штиль" },
    uk: { kicker: "Де зупинився" },
    facts: [
      { icon: "chapter.png", l: { en: "Chapter", uk: "Розділ", ru: "Глава" }, value: "1 / 9" },
      { icon: "finds.png", l: { en: "Finds", uk: "Знахідки", ru: "Находки" }, value: "3 / 41" },
      { icon: "masks.png", l: { en: "Masks", uk: "Маски", ru: "Маски" }, value: "3 / 21" },
      { icon: "posters.png", l: { en: "Posters", uk: "Плакати", ru: "Плакаты" }, value: "0 / 20" },
      { icon: "time.png", l: { en: "In this save", uk: "У цьому збереженні", ru: "В этом сейве" }, value: { en: "12 min", uk: "12 хв", ru: "12 мин" } },
    ],
  },
  {
    id: "532210", name: "Life is Strange 2", accent: "#e0a088", bg: "trailer",
    en: { kicker: "Where you left off", title: "Wolves" },
    ru: { kicker: "Где остановился", title: "Волки" },
    uk: { kicker: "Де зупинився" },
    facts: [
      { icon: "episode.png", l: { en: "Episode", uk: "Епізод", ru: "Эпизод" }, value: "5 / 5" },
      { icon: "souvenirs.png", l: { en: "Souvenirs", uk: "Сувеніри", ru: "Сувениры" }, value: "10 / 30" },
      { icon: "journal.png", l: { en: "Journal pages", uk: "Сторінки щоденника", ru: "Страницы дневника" }, value: "98" },
      { icon: "brotherhood.png", l: { en: "Brotherhood", uk: "Братерство", ru: "Отношения братьев" }, value: "+31" },
      { icon: "morality.png", l: { en: "Daniel’s morality", uk: "Мораль Деніела", ru: "Мораль Даниэля" }, value: "−14" },
    ],
  },
  {
    "id": "2531310",
    "name": "The Last of Us Part II Remastered",
    "accent": "#a9b890",
    "bg": "publisher",
    "facts": [
      {
        "glyph": "finds",
        "l": {
          "en": "Collectibles",
          "uk": "Знахідки",
          "ru": "Находки"
        },
        "value": "80"
      },
      {
        "glyph": "time",
        "l": {
          "en": "In this save",
          "uk": "У цьому збереженні",
          "ru": "В этом сейве"
        },
        "value": "11:22"
      }
    ],
    "snapshot": {
      "kind": "owner",
      "date": "2026-09-22"
    },
    "en": {
      "kicker": "Where you left off"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился",
      "title": "Сиэтл, день 2 - Найденные струны"
    },
    "sourceLanguage": "ru"
  },
  {
    "id": "990080",
    "name": "Hogwarts Legacy",
    "accent": "#c7ad72",
    "bg": "publisher",
    "facts": [
      {
        "glyph": "level",
        "l": {
          "en": "Level",
          "uk": "Рівень",
          "ru": "Уровень"
        },
        "value": "5"
      },
      {
        "glyph": "finds",
        "l": {
          "en": "Merlin Trials",
          "uk": "Випробування Мерліна",
          "ru": "Испытания Мерлина"
        },
        "value": "0 / 95"
      },
      {
        "glyph": "book",
        "l": {
          "en": "Collections",
          "uk": "Колекції",
          "ru": "Коллекции"
        },
        "value": "45"
      },
      {
        "glyph": "coins",
        "l": {
          "en": "Gold",
          "uk": "Золото",
          "ru": "Золото"
        },
        "value": "548"
      }
    ],
    "snapshot": {
      "kind": "owner",
      "date": "2026-10-04"
    },
    "en": {
      "kicker": "Where you left off",
      "title": "Transfiguration Courtyard",
      "sub": "Gryffindor"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился",
      "title": "Двор трансфигурации",
      "sub": "Гриффиндор"
    }
  },
  {
    "id": "646570",
    "name": "Slay the Spire",
    "accent": "#c08e71",
    "bg": "trailer",
    "facts": [
      {
        "glyph": "level",
        "l": {
          "en": "Floor",
          "uk": "Поверх",
          "ru": "Этаж"
        },
        "value": "11"
      },
      {
        "glyph": "heart",
        "l": {
          "en": "HP",
          "uk": "HP",
          "ru": "HP"
        },
        "value": "36 / 80"
      },
      {
        "glyph": "cards",
        "l": {
          "en": "Deck",
          "uk": "Колода",
          "ru": "Колода"
        },
        "value": "15"
      },
      {
        "glyph": "relic",
        "l": {
          "en": "Relics",
          "uk": "Реліквії",
          "ru": "Реликвии"
        },
        "value": "3"
      },
      {
        "glyph": "coins",
        "l": {
          "en": "Gold",
          "uk": "Золото",
          "ru": "Золото"
        },
        "value": "120"
      }
    ],
    "snapshot": {
      "kind": "owner",
      "date": "2026-10-04"
    },
    "en": {
      "kicker": "Where you left off",
      "title": "Exordium",
      "sub": "The Ironclad"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился",
      "title": "Преддверие",
      "sub": "Латоносец"
    }
  },
  {
    "id": "2420110",
    "name": "Horizon Forbidden West",
    "accent": "#b19c83",
    "bg": "art",
    "facts": [
      {
        "glyph": "level",
        "l": {
          "en": "Level",
          "uk": "Рівень",
          "ru": "Уровень"
        },
        "value": "1"
      },
      {
        "glyph": "time",
        "l": {
          "en": "In this save",
          "uk": "У цьому збереженні",
          "ru": "В этом сейве"
        },
        "value": "00:15:18"
      }
    ],
    "snapshot": {
      "kind": "owner",
      "date": "2026-10-04"
    },
    "en": {
      "kicker": "Where you left off"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился",
      "title": "Дотянуться до звёзд"
    },
    "sourceLanguage": "ru"
  },
  {
    "id": "524220",
    "name": "NieR:Automata",
    "accent": "#c4beaa",
    "bg": "art",
    "facts": [],
    "snapshot": {
      "kind": "owner",
      "date": "2026-10-04"
    },
    "en": {
      "kicker": "Where you left off",
      "title": "Prologue"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился"
    }
  },
  {
    "id": "1874000",
    "name": "Life is Strange: Double Exposure",
    "accent": "#ceaa94",
    "bg": "art",
    "facts": [
      {
        "glyph": "book",
        "l": {
          "en": "Episode",
          "uk": "Епізод",
          "ru": "Эпизод"
        },
        "value": "1 / 5"
      },
      {
        "glyph": "camera",
        "l": {
          "en": "Album photos",
          "uk": "Фото в альбомі",
          "ru": "Фото в альбоме"
        },
        "value": "0"
      }
    ],
    "snapshot": {
      "kind": "owner",
      "date": "2026-10-04"
    },
    "en": {
      "kicker": "Where you left off",
      "title": "Still Life",
      "sub": "Out of the Gutter"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился",
      "title": "Натюрморт",
      "sub": "Нарушать — так вместе"
    }
  },
  {
    "id": "391540",
    "name": "UNDERTALE",
    "accent": "#b2b9c3",
    "bg": "trailer",
    "facts": [
      {
        "glyph": "level",
        "l": {
          "en": "LV",
          "uk": "LV",
          "ru": "LV"
        },
        "value": "1"
      },
      {
        "glyph": "heart",
        "l": {
          "en": "Max HP",
          "uk": "Макс. HP",
          "ru": "Макс. HP"
        },
        "value": "20"
      },
      {
        "glyph": "coins",
        "l": {
          "en": "G",
          "uk": "G",
          "ru": "G"
        },
        "value": "0"
      },
      {
        "glyph": "time",
        "l": {
          "en": "In this save",
          "uk": "У цьому збереженні",
          "ru": "В этом сейве"
        },
        "value": { "en": "2 min 44 sec", "uk": "2 хв 44 с", "ru": "2 мин 44 с" }
      }
    ],
    "snapshot": {
      "kind": "owner",
      "date": "2026-10-03"
    },
    "en": {
      "kicker": "Where you left off",
      "title": "Ruins - Entrance"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился"
    }
  },
  {
    "id": "2651280",
    "name": "Marvel's Spider-Man 2",
    "accent": "#d68070",
    "bg": "publisher",
    "facts": [
      {
        "glyph": "level",
        "l": {
          "en": "Level",
          "uk": "Рівень",
          "ru": "Уровень"
        },
        "value": "54"
      },
      {
        "glyph": "book",
        "l": {
          "en": "Story missions",
          "uk": "Сюжетні місії",
          "ru": "Сюжетные миссии"
        },
        "value": "27 / 36"
      },
      {
        "glyph": "finds",
        "l": {
          "en": "Spider-Bots",
          "uk": "Павукоботи",
          "ru": "Паукоботы"
        },
        "value": "42 / 42"
      }
    ],
    "snapshot": {
      "kind": "community",
      "date": "2026-10-03",
      "author": "MessyCelia",
      "url": "https://www.playground.ru/marvels_spiderman_2/cheat/marvels_spider_man_2_sohranenie_pered_missiej_s_venomom-1766985"
    },
    "en": {
      "kicker": "Where you left off"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился",
      "title": "Не пугайся"
    },
    "sourceLanguage": "ru"
  },
  {
    "id": "2124490",
    "name": "SILENT HILL 2",
    "accent": "#8f9e96",
    "bg": "publisher",
    "ecg": true,
    "hp_pct": 65,
    "facts": [
      {
        "glyph": "book",
        "l": {
          "en": "Memos",
          "uk": "Записки",
          "ru": "Записки"
        },
        "value": "12"
      },
      {
        "glyph": "map",
        "l": {
          "en": "Maps",
          "uk": "Мапи",
          "ru": "Карты"
        },
        "value": "6"
      },
      {
        "glyph": "ammo",
        "l": {
          "en": "Handgun ammo · reserve",
          "uk": "Патрони пістолета · запас",
          "ru": "Патроны пистолета · запас"
        },
        "value": "6"
      }
    ],
    "snapshot": {
      "kind": "community",
      "date": "2026-10-02",
      "author": "FallenGhost",
      "url": "https://www.playground.ru/silent_hill_2/cheat/silent_hill_2_remake_poetapnye_sohraneniya_bez_smertej_tri_kontsovki-1728316"
    },
    "en": {
      "kicker": "Has a save"
    },
    "uk": {
      "kicker": "Є збереження"
    },
    "ru": {
      "kicker": "Есть сохранение"
    }
  },
  {
    "id": "1903340",
    "name": "Clair Obscur: Expedition 33",
    "accent": "#c8a582",
    "bg": "publisher",
    "facts": [
      {
        "glyph": "book",
        "l": {
          "en": "Story stage",
          "uk": "Етап сюжету",
          "ru": "Этап сюжета"
        },
        "value": "7 / 17"
      },
      {
        "glyph": "time",
        "l": {
          "en": "In this save",
          "uk": "У цьому збереженні",
          "ru": "В этом сейве"
        },
        "value": "09:36"
      }
    ],
    "snapshot": {
      "kind": "community",
      "date": "2026-10-03",
      "author": "platapoop",
      "url": "https://steamcommunity.com/app/1903340/discussions/0/592895838866379576/#c592895838866380326"
    },
    "en": {
      "kicker": "Where you left off"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился",
      "title": "Скрытая жестральская арена"
    },
    "sourceLanguage": "ru"
  },
  {
    "id": "424840",
    "name": "Little Nightmares",
    "accent": "#baaa79",
    "bg": "trailer",
    "facts": [
      {
        "glyph": "finds",
        "l": {
          "en": "Nomes",
          "uk": "Номи",
          "ru": "Номы"
        },
        "value": "13 / 13"
      },
      {
        "glyph": "relic",
        "l": {
          "en": "Statues",
          "uk": "Статуетки",
          "ru": "Статуэтки"
        },
        "value": "10 / 10"
      },
      {
        "glyph": "finds",
        "l": {
          "en": "DLC collectibles",
          "uk": "Предмети DLC",
          "ru": "Предметы DLC"
        },
        "value": "5 / 15"
      }
    ],
    "snapshot": {
      "kind": "community",
      "date": "2026-10-03",
      "author": "FANIS WEST",
      "url": "https://www.playground.ru/little_nightmares/cheat/little_nightmares_secrets_of_the_maw_chapter_1_sohranenie_savegame_sobrany_vse_kollektsionnye_predmety-825334"
    },
    "en": {
      "kicker": "Where you left off",
      "title": "The Depths"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился",
      "title": "Глубины"
    }
  },
  {
    "id": "860510",
    "name": "Little Nightmares II",
    "accent": "#9bafc1",
    "bg": "publisher",
    "facts": [
      {
        "glyph": "time",
        "l": {
          "en": "In this save",
          "uk": "У цьому збереженні",
          "ru": "В этом сейве"
        },
        "value": "11:10"
      }
    ],
    "snapshot": {
      "kind": "community",
      "date": "2026-10-03",
      "author": "Вячеслав Рачков",
      "url": "https://www.playground.ru/little_nightmares_2/cheat/little_nightmares_ii_poshagovye_sohraneniya_bez_dopolnenij-1876715"
    },
    "en": {
      "kicker": "Where you left off",
      "title": "School"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился",
      "title": "Школа"
    }
  },
  {
    "id": "1426210",
    "name": "It Takes Two",
    "accent": "#c5a978",
    "bg": "publisher",
    "facts": [
      {
        "glyph": "book",
        "l": {
          "en": "Chapter",
          "uk": "Розділ",
          "ru": "Глава"
        },
        "value": "3 / 7"
      },
      {
        "glyph": "cards",
        "l": {
          "en": "Minigames unlocked",
          "uk": "Відкриті мініігри",
          "ru": "Открытые мини-игры"
        },
        "value": "5 / 25"
      }
    ],
    "snapshot": {
      "kind": "community",
      "date": "2026-10-03",
      "author": "shurik-777_94",
      "url": "https://www.playground.ru/it_takes_two/cheat/it_takes_two_sohranenie_savegame_projdeno_3_glavy-1102742"
    },
    "en": {
      "kicker": "Where you left off",
      "title": "Spaced Out",
      "sub": "Rose's Room"
    },
    "uk": {
      "kicker": "Де зупинився"
    },
    "ru": {
      "kicker": "Где остановился",
      "title": "На млечном пути",
      "sub": "Комната Роуз"
    }
  },
  {
    "id": "541570",
    "name": "Sally Face",
    "accent": "#a9c9da",
    "bg": "art",
    "facts": [
      {
        "glyph": "book",
        "l": { "en": "Episode", "uk": "Епізод", "ru": "Эпизод" },
        "value": "5 / 5"
      },
      {
        "icon": "achievements.png",
        "l": { "en": "Achievements", "uk": "Досягнення", "ru": "Достижения" },
        "value": "27 / 35 · 77%"
      },
      {
        "glyph": "finds",
        "l": { "en": "Left this episode", "uk": "Залишилось в епізоді", "ru": "Осталось в эпизоде" },
        "value": "1"
      }
    ],
    "snapshot": { "kind": "owner", "date": "2026-11-06" },
    "en": { "kicker": "Where you left off", "title": "Episode 5 · Memories and Dreams", "sub": "stop the cult" },
    "uk": { "kicker": "Де зупинився" },
    "ru": { "kicker": "Где остановился", "title": "Эпизод 5 · Воспоминания и сны", "sub": "остановить культ" }
  },
  {
    "id": "2947440",
    "name": "SILENT HILL f",
    "accent": "#c93b4b",
    "bg": "none",
    "cover": false,
    "logo": false,
    "facts": [
      { "icon": "story_chapter.png", "l": { "en": "Chapter", "uk": "Розділ", "ru": "Глава" }, "value": "6" },
      { "icon": "documents.png", "l": { "en": "Documents", "uk": "Документи", "ru": "Документы" }, "value": "98 / 229" },
      { "icon": "journal.png", "l": { "en": "Journal", "uk": "Щоденник", "ru": "Дневник" }, "value": "174 / 279" },
      { "icon": "omamori.png", "l": { "en": "Omamori", "uk": "Омаморі", "ru": "Омамори" }, "value": "11 / 41" },
      { "icon": "endings.png", "l": { "en": "Endings", "uk": "Кінцівки", "ru": "Концовки" }, "value": "1 / 5" }
    ],
    "snapshot": { "kind": "community", "date": "2026-10-10", "author": "kelsh", "url": "https://www.playground.ru/silent_hill_f/cheat/silent_hill_f_sohranenie_poetapnoe_prohozhdenie-1794435" },
    "en": { "kicker": "Where you left off", "title": "Worship Hall", "sub": "Investigate the device in front of the cage" },
    "uk": { "kicker": "Де зупинився" },
    "ru": { "kicker": "Где остановился", "title": "Зал поклонения", "sub": "Осмотрите устройство перед клеткой" }
  },
  {
    "id": "731490",
    "name": "Crash Bandicoot™ N. Sane Trilogy",
    "accent": "#f0aa55",
    "bg": "none",
    "cover": false,
    "logo": false,
    "facts": [
      { "icon": "completion.png", "l": { "en": "Completion", "uk": "Прогрес", "ru": "Прогресс" }, "value": "19%" },
      { "icon": "crystals.png", "l": { "en": "Crystals", "uk": "Кристали", "ru": "Кристаллы" }, "value": "10" },
      { "icon": "gems.png", "l": { "en": "Gems", "uk": "Самоцвіти", "ru": "Самоцветы" }, "value": "6" },
      { "icon": "relics.png", "l": { "en": "Relics", "uk": "Реліквії", "ru": "Реликвии" }, "value": "1" },
      { "icon": "lives.png", "l": { "en": "Lives", "uk": "Життя", "ru": "Жизни" }, "value": "6" }
    ],
    "snapshot": { "kind": "community", "date": "2026-10-11", "author": "Blubster" },
    "en": { "kicker": "Has a save" },
    "uk": { "kicker": "Є збереження" },
    "ru": { "kicker": "Есть сохранение" }
  },
  {
    "id": "2592160",
    "name": "Dispatch",
    "accent": "#88d2c6",
    "bg": "none",
    "cover": false,
    "logo": false,
    "facts": [
      { "icon": "episodes.png", "l": { "en": "Episodes", "uk": "Епізоди", "ru": "Эпизоды" }, "value": "6 / 8" },
      { "icon": "shifts.png", "l": { "en": "Shifts", "uk": "Зміни", "ru": "Смены" }, "value": "9 / 13" },
      { "icon": "branch_rating.png", "l": { "en": "Branch Rating", "uk": "Рейтинг філії", "ru": "Рейтинг филиала" }, "value": "4.22 / 5" },
      { "icon": "dispatches.png", "l": { "en": "Dispatches", "uk": "Виклики", "ru": "Вызовы" }, "value": "128 / 165" },
      { "icon": "hacks.png", "l": { "en": "Hacks", "uk": "Злами", "ru": "Взломы" }, "value": "8" }
    ],
    "snapshot": { "kind": "community", "date": "2025-11-08", "author": "FANIS WEST" },
    "en": { "kicker": "Has a save" },
    "uk": { "kicker": "Є збереження" },
    "ru": { "kicker": "Есть сохранение" }
  },
  {
    "id": "1313140",
    "name": "Cult of the Lamb",
    "accent": "#c48fb0",
    "bg": "none",
    "cover": false,
    "logo": false,
    "facts": [
      { "icon": "day.png", "l": { "en": "Day", "uk": "День", "ru": "День" }, "value": "42" },
      { "icon": "followers.png", "l": { "en": "Followers", "uk": "Послідовники", "ru": "Последователи" }, "value": "17" }
    ],
    "snapshot": { "kind": "owner", "date": "2026-12-02" },
    "en": { "kicker": "Where you left off", "title": "The Lamb's Lands", "sub": "Build the Temple" },
    "uk": { "kicker": "Де зупинився", "title": "Землі Ягняти", "sub": "Побудуй Храм" },
    "ru": { "kicker": "Где остановился", "title": "Земли Ягнёнка", "sub": "Построй Храм" }
  },
  {
    "id": "customizer_demo",
    "name": { "en": "Card Layout Customizer", "uk": "Конструктор карток", "ru": "Конструктор карточек" },
    "accent": "#7ab8d9",
    "bg": "none",
    "cover": false,
    "logo": false,
    "customizer": true,
    "en": { "kicker": "v0.3.0 · try it live", "title": "Per-Game Card Layout" },
    "uk": { "kicker": "v0.3.0 · спробуй зараз", "title": "Конструктор карток" },
    "ru": { "kicker": "v0.3.0 · попробуй сейчас", "title": "Конструктор карточек" },
    "facts": [
      { "glyph": "heart", "l": { "en": "HP", "uk": "HP", "ru": "HP" }, "value": "65%" },
      { "glyph": "book", "l": { "en": "Chapter", "uk": "Розділ", "ru": "Глава" }, "value": "3 / 7" },
      { "glyph": "coins", "l": { "en": "Gold", "uk": "Золото", "ru": "Золото" }, "value": "1 340" },
      { "glyph": "relic", "l": { "en": "Boss attempts", "uk": "Спроби на боса", "ru": "Попытки на босса" }, "value": 0, "counter": true }
    ],
    "snapshot": null
  },
  {
    "id": "universal_demo",
    "name": { "en": "Any Steam Game (Universal Card)", "uk": "Будь-яка гра Steam (Унів. картка)", "ru": "Любая игра Steam (Унив. карточка)" },
    "accent": "#7ab8d9",
    "bg": "none",
    "cover": false,
    "logo": false,
    "universal_demo": true,
    "en": { "kicker": "Where you left off", "title": "Any game, zero setup",
            "sub": "last played · playtime · offline achievements · Steam clip",
            "note": "Reached the final boss on 2nd attempt — keep spamming dodge",
            "controls": "LT — aim · RT — shoot · Y — dodge" },
    "ru": { "kicker": "Где остановился", "title": "Любая игра без настройки",
            "sub": "последний запуск · наиграно · офлайн-достижения · клип Steam",
            "note": "Дошёл до финального босса со 2-й попытки — не жадничать с уклонением",
            "controls": "LT — прицел · RT — выстрел · Y — перекат" },
    "uk": { "kicker": "Де зупинився", "title": "Будь-яка гра без налаштувань",
            "sub": "останній запуск · зіграно · офлайн-досягнення · кліп Steam",
            "note": "Дійшов до фінального боса з 2-ї спроби — вчасно тиснути ухилення",
            "controls": "LT — приціл · RT — постріл · Y — перекат" },
    "facts": [
      { "glyph": "relic", "l": { "en": "Achievements (offline)", "uk": "Досягнення (офлайн)", "ru": "Достижения (офлайн)" }, "value": "24 / 45 · 53%" },
      { "glyph": "camera", "l": { "en": "Game Recording", "uk": "Запис гри", "ru": "Запись игры" }, "value": { "en": "3 markers · 1 clip", "uk": "3 мітки · 1 кліп", "ru": "3 метки · 1 клип" } }
    ],
    "snapshot": null
  }
];

// Название локации Nine Sols на 13 языках — прямо из I2 Localization игры (MinimapTitle/A0_S1_intro_morning)
const LOCALES = [
  ["EN", "Peach Blossom Village"], ["UK", "Персиковий Цвіт"], ["RU", "Персиковая Деревня"], ["DE", "Pfirsichblütendorf"],
  ["FR", "Village des Pêchers en Fleurs"], ["ES", "Flor de Melocotón"], ["IT", "Villaggio dei Fiori di pesco"],
  ["PL", "Wioska Kwiatu Brzoskwini"], ["PT-BR", "Vila Flor de Pêssego"], ["JA", "桃花村"], ["KO", "도화촌"], ["ZH", "桃花村"],
];

// Каталог публичной альфы. Поля соответствуют committed golden-эталонам.
const CATALOG = [
  { id: "1850570", name: "DEATH STRANDING DIRECTOR'S CUT", accent: "#d9b46c", status: "proven", cover: false, f: ["place", "objective", "facts", "icons"] },
  { id: "2947440", name: "SILENT HILL f", accent: "#c93b4b", status: "proven", cover: false, f: ["place", "objective", "facts", "icons"] },
  { id: "731490", name: "Crash Bandicoot™ N. Sane Trilogy", accent: "#f0aa55", status: "proven", cover: false, f: ["facts", "icons"] },
  { id: "2592160", name: "Dispatch", accent: "#88d2c6", status: "proven", cover: false, f: ["facts", "icons"] },
  { id: "2379780", name: "Balatro", accent: "#e85d4a", status: "proven", cover: false, f: ["facts", "icons"] },
  { id: "2215430", name: "Ghost of Tsushima DIRECTOR'S CUT", accent: "#d4553d", status: "proven", cover: false, f: ["facts", "icons"] },
  { id: "1145350", name: "Hades II", accent: "#78d2a6", status: "proven", cover: false, f: ["place", "facts", "icons"] },
  { id: "1145360", name: "Hades", accent: "#e0623c", status: "proven", cover: false, f: ["facts", "icons"] },
  { id: "413150", name: "Stardew Valley", accent: "#e8b84b", status: "proven", cover: false, f: ["place", "facts", "icons"] },
  { id: "588650", name: "Dead Cells", accent: "#dc4c68", status: "proven", cover: false, f: ["facts", "icons"] },
  { id: "504230", name: "Celeste", accent: "#78a8ec", status: "proven", cover: false, f: ["place", "facts", "icons"] },
  { id: "1091500", name: "Cyberpunk 2077", accent: "#f2dc38", status: "proven", cover: false, f: ["facts", "icons"] },
  { id: "108710", name: "Alan Wake", accent: "#8faec4", status: "proven", cover: false, f: ["place", "chapter", "facts"] },
  { id: "1903340", name: "Clair Obscur: Expedition 33", status: "proven", f: ["place", "chapter", "objective", "facts"] },
  { id: "1313140", name: "Cult of the Lamb", accent: "#c48fb0", status: "proven", cover: false, f: ["facts", "icons"] },
  { id: "362680", name: "Fran Bow", accent: "#c8505f", status: "proven", cover: false, f: ["chapter", "facts", "icons"] },
  { id: "2322010", name: "God of War Ragnarök", status: "proven", f: ["place", "objective", "facts", "icons", "rec"] },
  { id: "4358690", name: "Graveyard Keeper 2", accent: "#9c82bf", status: "check", cover: false, author: "@Guacam-Ole", f: ["facts"], facts: ["gk2.day", "gk2.grave", "gk2.church", "gk2.happy"] },
  { id: "990080", name: "Hogwarts Legacy", status: "pc", reason: "PC only: Oodle saves require native ooz, absent from Decky Python", f: ["deck_unavailable"] },
  { id: "367520", name: "Hollow Knight", status: "proven", f: ["place", "facts", "icons"] },
  { id: "2420110", name: "Horizon Forbidden West", status: "proven", f: ["place", "chapter", "facts"] },
  { id: "1092790", name: "Inscryption", status: "proven", f: ["facts", "icons"] },
  { id: "1426210", name: "It Takes Two", status: "proven", f: ["place", "chapter", "facts"] },
  { id: "532210", name: "Life is Strange 2", status: "proven", f: ["place", "facts", "icons"] },
  { id: "1874000", name: "Life is Strange: Double Exposure", status: "proven", f: ["place", "chapter", "facts"] },
  { id: "424840", name: "Little Nightmares", status: "proven", f: ["place", "chapter", "facts"] },
  { id: "860510", name: "Little Nightmares II", status: "proven", f: ["place", "chapter", "facts"] },
  { id: "2651280", name: "Marvel's Spider-Man 2", status: "proven", f: ["place", "chapter", "objective", "facts"] },
  { id: "524220", name: "NieR:Automata", status: "proven", f: ["place", "chapter", "facts"] },
  { id: "1809540", name: "Nine Sols", status: "proven", f: ["place", "facts", "icons", "uk"] },
  { id: "2129530", name: "REANIMAL", status: "proven", f: ["place", "chapter", "facts", "icons"] },
  { id: "541570", name: "Sally Face", status: "proven", f: ["place", "objective", "facts", "icons"] },
  { id: "2124490", name: "SILENT HILL 2", status: "proven", f: ["place", "facts", "icons"] },
  { id: "646570", name: "Slay the Spire", status: "proven", f: ["place", "facts", "icons"] },
  { id: "2531310", name: "The Last of Us Part II Remastered", status: "proven", f: ["facts"] },
  { id: "391540", name: "UNDERTALE", status: "proven", f: ["place", "facts"] },
  { id: "1659420", name: "Uncharted: Legacy of Thieves Collection", accent: "#c89a54", status: "proven", cover: false, f: ["chapter", "facts"] },
  { id: "2172010", name: "Until Dawn", status: "proven", f: ["place", "chapter", "facts", "icons", "people"] },
];

const PRESETS = {
  lite:     { video: "720p · CRF 25", disk: "1 / 2 / 4 / 8 GB", scope: { en: "per-game source", uk: "джерело для гри", ru: "источник для игры" }, power: { en: "game page on AC; Home off", uk: "сторінка від мережі; головна вимкнена", ru: "страница от сети; главная выключена" } },
  balanced: { video: "720p · CRF 23", disk: "1 / 2 / 4 / 8 GB", scope: { en: "per-game source", uk: "джерело для гри", ru: "источник для игры" }, power: { en: "on AC; still on battery", uk: "від мережі; кадр від батареї", ru: "от сети; кадр от батареи" } },
  max:      { video: "1080p · CRF 21", disk: "1 / 2 / 4 / 8 GB", scope: { en: "per-game source", uk: "джерело для гри", ru: "источник для игры" }, power: { en: "video everywhere", uk: "відео всюди", ru: "видео везде" } },
};

// Замер 06.10.2026 на Steam Deck OLED (release/deck_power_auto.py): вся Дека от батареи (ток × напряжение),
// среднее за 45 с после 8 с успокоения, яркость 13 %, Wi-Fi вкл. Часы — сколько продержится батарея 50 Вт·ч на этом экране.
const POWER = [
  { k: "pw.r1", w: 4.93 },
  { k: "pw.r2", w: 6.46, d: "+1.5" , bad: true },
  { k: "pw.r3", w: 7.69 },
  { k: "pw.r4", w: 8.07, d: "+0.4" },
];

const AGENTS = {
  claude: '$ claude "Read AGENTS.md and add Nine Sols to Continue?"',
  codex:  '$ codex "Follow AGENTS.md: add Nine Sols to Continue?"',
  gemini: '$ gemini -p "Use AGENTS.md to add Nine Sols to Continue?"',
};
const TERM = {
  en: [
    ["dim", "● Looking for the save…"], ["ok", "  found  steamapps/compatdata/1809540/…/Saves/save_1"],
    ["dim", "● Comparing 5 save stages…"], ["ok", "  level, seals, jades grow · deaths 0 → 201"],
    ["warn", "  fields that never change → unproven, not shown"],
    ["dim", "● Building name tables from the game's own files…"], ["ok", "  113 scenes · 48 teleport nodes · 30 jades · 8 seals"],
    ["dim", "● Running the gate…"], ["pass", "  PASS  every fact proven · 0 invented names"],
    ["done", "✓ games/nine_sols is ready — open a pull request"],
  ],
  uk: [
    ["dim", "● Шукаю збереження…"], ["ok", "  знайшов  steamapps/compatdata/1809540/…/Saves/save_1"],
    ["dim", "● Порівнюю 5 етапів сейву…"], ["ok", "  рівень, печатки, нефрити ростуть · смерті 0 → 201"],
    ["warn", "  поля, що не змінюються → не доведено, не показуємо"],
    ["dim", "● Будую таблиці назв із файлів самої гри…"], ["ok", "  113 сцен · 48 вузлів телепорту · 30 нефритів · 8 печаток"],
    ["dim", "● Запускаю перевірку (gate)…"], ["pass", "  PASS  кожен факт доведено · 0 вигаданих назв"],
    ["done", "✓ games/nine_sols готова — відкривай pull request"],
  ],
  ru: [
    ["dim", "● Ищу сохранение…"], ["ok", "  нашёл  steamapps/compatdata/1809540/…/Saves/save_1"],
    ["dim", "● Сравниваю 5 этапов сейва…"], ["ok", "  уровень, печати, нефриты растут · смерти 0 → 201"],
    ["warn", "  поля, которые не меняются → не доказано, не показываем"],
    ["dim", "● Строю таблицы названий из файлов самой игры…"], ["ok", "  113 сцен · 48 узлов телепорта · 30 нефритов · 8 печатей"],
    ["dim", "● Запускаю проверку (gate)…"], ["pass", "  PASS  каждый факт доказан · 0 выдуманных названий"],
    ["done", "✓ games/nine_sols готова — открывай pull request"],
  ],
};

const V020_JSON = `{
  "version": 1,
  "format": "json",
  "root": "documents",
  "path": "MyGame/save.json",
  "place": { "path": "player.area", "map": { "forest": "Forest" } },
  "facts": [
    { "id": "level", "label": "Level", "path": "player.level" },
    { "id": "gold",  "label": "Gold",  "path": "inventory.gold" }
  ]
}`;

const STR = {
  en: {
    "demo.source.owner": "Author’s save · demo snapshot",
    "demo.source.community": "Community save · demo snapshot",
    "demo.sourceLanguage": "Names remain in the verified source language ({lang}).",
    "demo.bg.publisher": "Background: a publisher trailer",
    "demo.bg.art": "Background: game artwork",
    "ft.chapter": "saved chapter / quest",
    "nav.open": "Open navigation",
    "nav.close": "Close navigation",
    "cat.search": "Find your game",
    "cat.clear": "Clear search",
    "cat.filter": "Filter games by proof status",
    "cat.all": "All games",
    "cat.results": "Showing {n} of {total} games",
    "cat.demo": "Explore demo",
    "cat.empty": "No matching games.",
    "cat.empty.p": "Try a shorter name or another filter. You can also ask for it in GitHub Discussions below.",
    "ag.example": "Example of the contribution workflow described in AGENTS.md.",
    "in.preview": "Public release 0.3.0 is available for Steam Deck (Decky ZIP) and Windows Steam Big Picture. Choose your platform below:",
    "hero.preview": "Release 0.3.0 for Steam Deck & Windows", "hero.download": "Download v0.3.0",
    "demo.device": "Choose a device", "demo.previous": "Previous game", "demo.next": "Next game",
    "demo.expand": "Enlarge screen", "demo.dialog": "Explore the demo", "demo.close": "Close demo",
    "demo.pause": "Pause background", "demo.resume": "Play background",
    "demo.pan": "Swipe across the screen to see the details.",
    "hero.tour": "Watch the 40-second tour",
    "in.guide": "Deck quick install & recovery guide (install-deck.md) →", "in.guide2": "PC quick install guide: setup, what changes, and uninstall (install-pc.md) →",
    "in.c1": "One empty file turns on Steam's own local debugging switch — nothing inside Steam is modified.",
    "in.c2": "A lightweight background service starts at sign-in, without a window, and injects the UI safely in memory.",
    "in.c3": "Saves are only read. Games and their processes are never touched.",
    "pw.hours": "h",
    "nav.games": "Games",
    "cat.kicker": "Supported games", "cat.h2": "Games that already know where you stopped.",
    "cat.p": "38 built-in save readers, including DEATH STRANDING DIRECTOR'S CUT, SILENT HILL f, Crash Bandicoot, Dispatch, Balatro, Ghost of Tsushima, Hades II and Cyberpunk 2077; opt-in TEKKEN 8 (Wavu); 6 starter Community JSON templates; per-game field customizer, Universal Card (offline Steam achievements & Game Recording clips), Resume Notes & PC↔Deck file/Wi-Fi LAN PIN sync.",
    "cat.pc": "PC only · unavailable on Deck", "ft.deck_unavailable": "Oodle saves require native ooz; Decky Python has no decoder", "cat.proven": "golden-checked", "cat.check": "fixture unavailable",
    "ft.place": "where you left off", "ft.objective": "current objective", "ft.facts": "facts", "ft.icons": "icons",
    "ft.people": "who is alive", "ft.rec": "your gameplay", "ft.uk": "Ukrainian names",
    "cat.more": "Your game isn't here? Drop 2 or 3 saves from different points of one playthrough in GitHub Discussions. That's how new readers get made.", "cat.req": "Drop your saves / Request a game", "cat.add": "Add it with your AI agent",
    "nav.demo": "Demo", "nav.features": "Features", "nav.battery": "Battery", "nav.agents": "Add your game", "nav.install": "Install", "nav.support": "Support",
    "hero.tag": "release 0.3.0 · Steam Deck & Windows Big Picture",
    "hero.h1": "Your games remember<br>where you left off.",
    "hero.lead": "Your chapter, current objective and collected items, read from your real save and shown right inside Steam. With your own gameplay playing behind the logo.",
    "hero.cta1": "Try the demo", "hero.cta2": "Release details →", "hero.cta3": "Support",
    "hero.meta": "Free · open source (GPL-3.0) · reads your saves offline · v0.3.0",
    "hero.press": "PRESS START",
    "demo.h2": "These are real saves.",
    "demo.p": "{n} games with real save snapshots from the author and the community. Only verified fields are shown; names come from game files or the save itself.",
    "demo.keys": "← → · covers · gamepad",
    "demo.music.on": "Music on", "demo.music.off": "Music off",
    "demo.toast": "On your Deck this button launches the game.",
    "demo.proven": "Verified fields", "demo.proven.t": "The fields shown were checked against real save stages and game data. This is a demo snapshot, not live progress.",
    "demo.bg.none": "Universal Card — no background",
    "demo.bg.rec": "Background: the author's own gameplay, recorded by Steam",
    "demo.bg.trailer": "Background: a gameplay cut from the store trailer",
    "udemo.note.label": "Resume Note",
    "udemo.note.placeholder": "Your story context, last chapter, anything that helps…",
    "udemo.ctrl.label": "Controls",
    "udemo.ctrl.placeholder": "LT — aim · RT — shoot · any binding you want to remember",
    "demo.nolang": "This game has no Ukrainian, so names stay in English — exactly like in the game.",
    "s.play": "Play", "s.last": "Last played", "s.played": "Played", "s.story": "Story", "s.full": "100%", "s.h": "h",
    "rec.kicker": "Your gameplay", "rec.h2": "The background can be you.",
    "rec.p": "Steam already records your play in the background. Continue? cuts a clean piece of <b>your own</b> gameplay — no menus, no loading screens, no pause screen — and loops it behind the logo. God of War and TEKKEN here are the author's real sessions.",
    "rec.n1": "Picks moments with action, skips menus and loading screens automatically.",
    "rec.n2": "No recording yet? The best gameplay cut of the store trailer is used instead.",
    "rec.n3": "Per game you choose: a Steam trailer, a local recording, a consent-gated YouTube trailer, or artwork.",
    "rec.note": "Continue? never launches games in the background: progress comes from your local save, read-only, and the animated background comes from your Steam Game Recording or the game's Steam trailer.",
    "rec.you": "your gameplay",
    "feat.h2": "Made to make you want to play.",
    "feat.p": "Remember the title screens of childhood — music, motion, a promise of adventure? That feeling, for every game in your library.",
    "f1.t": "Where you left off", "f1.p": "Decoded straight from the save file, offline, on the Deck itself: chapter, location — and, when the game keeps it, the text of your current objective.",
    "f2.t": "Facts that matter", "f2.p": "Totems found, charms equipped, who's still alive. Every fact gets its own quiet white icon.",
    "f3.t": "A living home screen", "f3.p": "The selected game breathes on the Steam home screen too: its gameplay, its logo, its music.",
    "f4.t": "Steam Deck & Windows Big Picture", "f4.p": "Both platforms ship together in v0.3.0: an installable Decky plugin for Steam Deck and a clean, lightweight Windows service for Steam Big Picture.",
    "f5.t": "Three real presets", "f5.p": "Light and Balanced cap video at 720p; Maximum uses up to 1080p. Choose a separate cache budget from 1 to 64 GB.",
    "f6.t": "In your language", "f6.p": "Names come from the game's own files, in the language your Steam speaks. This is a real Nine Sols string — it starts in your language:",
    "chips.h": "And the small things",
    "c1": "Story & 100% time (HowLongToBeat) in the Play row", "c2": "ProtonDB rating on covers and the game page",
    "c3": "Per-game background source", "c4": "Sanitized developer-report preview and ZIP",
    "c5": "Achievements X / Y read locally — no web API, no public profile", "c6": "Installed games first on the home screen",
    "c7": "SteamGridDB logos and 4K artwork", "c8": "Non-Steam shortcuts get trailers and art too",
    "c9": "Game description from the Steam store, in your language", "c10": "1 to 64 GB bounded cache",
    "c11": "Consent-gated theme music", "c12": "Everything switches on and off in the ⋯ menu", "c13": "Release ZIP updates require a matching SHA-256",
    "dev.deck": "Steam Deck (v0.3.0)", "dev.pc": "Windows Big Picture (v0.3.0)",
    "p.lite": "Lite", "p.balanced": "Balanced", "p.max": "Max",
    "p.video": "Live background", "p.disk": "Selectable cache", "p.scope": "Background choice", "p.power": "Playback policy",
    "pw.kicker": "Battery", "pw.h2": "Measured, not guessed.",
    "pw.p": "A handheld lives on its battery, so we measure. A real Steam Deck OLED on battery: the whole device (screen, Wi-Fi, sound), averaged over 45 seconds, brightness 13%. Hours = how long a full 50 Wh battery lasts on that screen.",
    "pw.r1": "Game page, still picture", "pw.r2": "Game page, live background 1080p + music",
    "pw.r3": "Steam home, without our video", "pw.r4": "Steam home, live background + music",
    "pw.why": "The measured difference is about 1.5 W on the game page — about two hours of a full battery when staying on that screen. The home video adds 0.4 W in this test, and music made no measurable difference. Release 0.3.0 therefore defaults to Light: still on battery and no Home video.",
    "pw.m.h": "Battery behavior in 0.3.0",
    "pw.m1": "<b>Light</b> — up to 720p, game-page video only on AC, no Home video, still frame on battery.",
    "pw.m2": "<b>Balanced</b> — up to 720p, game page and Home animate on AC, still frame on battery.",
    "pw.m3": "<b>Maximum</b> — up to 1080p and video everywhere, including on battery.",
    "pw.honest": "Measured on the author’s Steam Deck OLED on 6 Oct 2026 using an automatic test. The time estimates apply to the displayed screen under these test conditions.",
    "pw.unit": "W",
    "ag.kicker": "Community", "ag.h2": "Bring your favourite game — with your AI agent.",
    "ag.p": "Every game in Continue? is decoded by someone who loves it. Point Claude Code, Codex or Gemini at <code>AGENTS.md</code>: it finds the save, compares save stages, pulls names from the game files and runs the gate. You review, open a pull request — and everyone gets your game.",
    "ag.r1": "<b>Only proven facts.</b> A field counts only if it changes between save stages.",
    "ag.r2": "<b>Names only from the game's files.</b> Never from memory or a wiki.",
    "ag.r3": "<b>Golden regression tests exist now.</b> Baselines change only through an explicit update command.",
    "ag.r4": "<b>Icons by prompt.</b> Ready-made prompts for ChatGPT or Gemini — white, flat, by reference.",
    "ag.cta1": "Read the guide", "ag.cta2": "Discord — soon",
    "pr.h": "Proven or it doesn't ship.",
    "pr.p": "Even the author's own early readers had fields that looked right and never moved. The gate now rejects them automatically. Real cases:",
    "pr.ok": "Nine Sols — deaths 0 → 201; level, seals and jades grow across 5 saves", "pr.okv": "proven",
    "pr.no1": "A counter that read 0 in every save", "pr.nov1": "rejected: never changes",
    "pr.no2": "Chapter names typed from memory", "pr.nov2": "rejected: not in the game files",
    "pr.no3": "“Grubs x / 46” with the total from a wiki", "pr.nov3": "rejected: totals come from game data",
    "in.kicker": "Install & Downloads", "in.h2": "Try Continue? v0.3.0.", "in.soon": "v0.3.0", "in.d.dl": "Download Deck ZIP (v0.3.0)", "in.p.dl": "Download PC ZIP (v0.3.0)", "in.release": "Release v0.3.0 notes",
    "in.deck": "Steam Deck", "in.d1": "Install <b>Decky Loader</b> in Gaming Mode.", "in.d2": "In Decky's settings turn on <b>General → Developer mode</b>, then open <b>Developer → Install Plugin from ZIP File</b> and pick <code>continue-deck-0.3.0.zip</code> (or paste its direct link into <b>Install Plugin from URL</b>).", "in.d3": "Confirm Continue in Decky's plugin list, restart Steam if needed, then open a game.",
    "in.dopt": "Tested on Steam Deck OLED with SteamOS Stable. Reads saves offline.",
    "in.pc": "Windows Big Picture", "in.p1": "Download <code>continue-pc-0.3.0.zip</code> and unpack to any local folder (no admin rights needed).", "in.p2": "Run <code>setup.cmd</code>. If Python 3.10+ is missing, setup safely installs an official embeddable Python in your user profile.", "in.p3": "Agree to the local Steam debugging flag, restart Steam, and enter Big Picture mode.",
    "in.popt": "How it works under the hood:",
    "up.t": "Checksum-gated Deck and PC updates.", "up.p": "Continue? checks daily for release ZIPs plus matching SHA-256. A failed check leaves the installed version working.",
    "cl.kicker": "What's new", "cl.preview": "release 0.3.0", "cl.020v": "0.3.0", "cl.020": "<li><b>38 built-in save readers</b> (+14 new: Death Stranding DC, SILENT HILL f, Crash Bandicoot, Dispatch, Balatro, Ghost of Tsushima, Hades I/II, Cyberpunk 2077, Cult of the Lamb, Stardew Valley, Dead Cells, Celeste, Fran Bow)</li><li><b>Adaptive Auto-Theming &amp; Universal Cards</b>: WCAG-verified palette matched to each game's hero art, offline achievements, next achievement progress, screenshots, clips &amp; live HLTB Story Pace (<code>11.4 / 18 h · 63%</code>)</li><li><b>Non-Steam PC stores, emulators &amp; live in-game trophies</b> (RPCS3/shadPS4/Trophy Packs/opt-in RetroAchievements) + encrypted 2048-bit DH Wi-Fi LAN sync</li><li><b>Opt-in Seamless Launch Curtain (Windows PC)</b>: PS5-style click-through crossfade from your game card straight into the launching game window</li><li><b>Deck + PC release packages, Windows OneDrive support &amp; 25×–64× faster GVAS</b>: bit-identical ZIPs with SHA-256, 1-command Steam Deck installer, and full stability hardening</li>", "cl.015v": "0.1.5 · 24 November 2026", "cl.015": "<li><b>Sally Face</b> added (23rd public reader): episode, current objective, pocket items with icons, and remaining episode achievements</li><li><b>SILENT HILL 2</b> expanded: vitals row (health, drinks, syringes), arsenal &amp; ammo, pocket items with icons, Strange Photos and Glimpses of the Past</li><li><b>God of War Ragnarök</b> expanded: exact journal Odin's Ravens counter, Nine Realms favors row, and Nornir Chests row with custom icons</li><li>Themed card visuals across Deck &amp; PC: decorative game rails, accent Play button, and vector flashlight beam for Alan Wake</li><li>Kenney CC0 controller button glyphs and local Steam Game Recording backgrounds (HEVC → AVC) on Windows Big Picture</li>", "cl.014v": "0.1.4 · 16 October 2026", "cl.014": "<li>Theme music plays as exactly one track — no overlapping or doubled audio</li><li>Music pauses when a game launches or device sleeps, and resumes on return</li><li>Volume and “No music” in Quick Access apply immediately to the playing track</li><li>Restored fact icon badges and portraits for supported games</li><li>Background cache budget expanded up to 64 GB</li><li>Controller button glyph style selection for Big Picture</li><li>First public Windows Big Picture test package (<code>continue-pc-0.1.4-r19.zip</code>) alongside Steam Deck</li>",
    "cl.1v": "0.1.0 · October 2026", "cl.1": "<li>Installable self-contained Decky ZIP</li><li>22 public save readers with golden regression coverage</li><li>Live background on the game page and Steam Home</li>",
    "cl.2v": "Tester diagnostics", "cl.2": "<li>Review sanitized JSON before saving</li><li>Attach the generated ZIP to the alpha issue template</li>",
    "cl.3v": "Safe release flow", "cl.3": "<li>Updates require the release ZIP and matching SHA-256</li><li>Decky performs installation; the current build survives a failed check</li>",
    "faq.kicker": "Good to know", "faq.h2": "Notes and nuances.",
    "q1": "Where did Steam's button hints go?",
    "a1": "Continue? can hide Steam's bottom hint bar to give the game page more room. The buttons still do exactly what they did — only the reminders are gone. New to the Deck? Keep the hints on (one switch in the ⋯ menu) until the buttons are second nature.",
    "q2": "Can it break my saves?",
    "a2": "No. Saves are only ever read — copied, parsed, never written. Continue? doesn't touch game files or game processes either.",
    "q3": "Steam updated and something looks off.",
    "a3": "Continue? lives inside Steam's interface, and Valve changes it sometimes. The plugin re-attaches itself after an update; if a piece still goes missing, an update of Continue? follows. Every release lists the Steam version it was checked on.",
    "q4": "My game isn't supported. What do I get?",
    "a4": "Still a lot: live background, theme music, play time, achievements, HowLongToBeat and ProtonDB. “Where you left off” and the facts need a save reader. Drop 2 or 3 saves in <a href=\"https://github.com/Alexsander720/continue/discussions\" target=\"_blank\" rel=\"noopener\">GitHub Discussions</a>, or add a reader with your AI agent.",
    "q5": "Does it need the internet?",
    "a5": "Reading saves is fully offline. Descriptions, trailers, HowLongToBeat and ProtonDB are fetched once and cached.",
    "q6": "Why isn't my language there?",
    "a6": "Game names come from the game itself: if a game ships your language, Continue? uses it; if not, it shows the game's English. The interface is translated by the community.",
    "sup.kicker": "Support", "sup.h2": "Free. Forever.",
    "sup.p": "Continue? costs nothing and never will. If it made you want to play again, you can help keep it going — every donation goes into development and the AI subscription that helps build it.",
    "sup.mono": "monobank jar", "sup.mono.p": "Cards from any country, Apple Pay, Google Pay.", "sup.mono.b": "Open the jar", "sup.card": "Jar card",
    "sup.pp": "PayPal", "sup.pp.p": "Send to this address — tap to copy.",
    "sup.cr": "Crypto · USDT", "sup.cr.p": "TRC20 (Tron) or BEP20 (BNB Smart Chain). Tap to copy, or scan.",
    "sup.soon": "coming soon", "sup.copied": "Copied", "sup.qr": "QR",
    "sup.deck": "Testing the alpha? Use Continue? → Collect a developer report, review it, then attach the ZIP to the alpha issue template.",
    "foot.made": "Made in Ukraine by", "foot.lic": "Code: GPL-3.0",
    "foot.security": "Security policy",
    "foot.legal": "Game names, logos, music and footage belong to their owners. Not affiliated with Valve.",
    // v0.1.6 first-impression pass: Discussions CTA, Before/After toggle, Graveyard Keeper 2, FAQ q7
    "hero.discuss": "Drop your saves / Request a game",
    "view.group": "Compare with stock Steam",
    "view.stock": "Stock Steam",
    "view.note.stock": "<b>Stock Steam:</b> a still header and a Play button. Nothing about where you stopped.",
    "view.note.continue": "<b>With Continue?:</b> gameplay behind the logo, and where you stopped, read from your save.",
    "st.t1": "Activity",
    "st.t2": "Your stuff",
    "st.t3": "Community",
    "st.t4": "Game info",
    "st.c1": "News",
    "st.c2": "Friends",
    "st.c3": "Achievements",
    "cat.community": "community reader",
    "cat.demo_filter": "Live demo",
    "gk2.day": "Day",
    "gk2.grave": "Graveyard quality",
    "gk2.church": "Church quality",
    "gk2.happy": "Happiness",
    "cl.017v": "0.1.7",
    "cl.017": "<li>Four more interface languages: German, Spanish, Brazilian Portuguese and Simplified Chinese (7 in total, picked from your Steam language)</li><li><b>Hogwarts Legacy</b> now shows where you are and the quest you are tracking; <b>Inscryption</b> shows the current Kaycee's Mod region</li><li><b>Slay the Spire</b> names are translated into all 7 languages (they were Russian-only before)</li><li>A supported game without a save shows a short hint instead of an empty card, and a slow save can no longer hold up the game page</li><li>All 24 save readers hardened against broken and truncated saves; Windows gets a read-only <code>diagnose.ps1</code> for bug reports</li>",
    "cl.016v": "0.1.6",
    "cl.016": "<li>Blank cards on Decky 3.3.1 fixed: Decky's bundled Python has no xml module, and one import broke every card</li><li>Save readers run in a bubblewrap sandbox on the Deck: read-only access to that game's save folders, no network, 10-second timeout</li><li><b>Graveyard Keeper 2</b> added (24th public reader), the first reader written by the community, by @Guacam-Ole: day, graveyard quality, church quality, happiness</li><li>Desktop Linux fix, also from @Guacam-Ole</li>",
    "q7": "Is the demo showing live progress?",
    "a7": "No. Each demo card is a fixed snapshot of one real save, the author's or a community upload, and the source is credited under the screen. The Stock Steam view is a drawn illustration of the plain game page, not a screenshot. Reader fields are locked by EN/UK/RU golden tests when a research save is available. Games marked 'fixture unavailable' have no public test save in the repository yet.",
    // v0.3.0 showcase
    "nav.v020": "v0.3.0",
    "nav.desktop": "Desktop Steam",
    "desktop.kicker": "New in v0.3.0",
    "desktop.h2": "Desktop Steam",
    "desktop.p": "The regular desktop Steam game page shows the save location and visible card facts, HowLongToBeat estimates and disk size by Play, plus a drive filter for the library.",
    "desktop.caption.page": "Game page example · Steam in Russian",
    "desktop.caption.drives": "Drive filters in the desktop Steam library",
    "desktop.alt.page": "Desktop Steam game page with a resume location, card facts and play bar",
    "desktop.alt.drives": "Desktop Steam library with All, C: and E: drive filters",
    "desktop.card.h": "Settings",
    "desktop.card.p": "The desktop page, muted hero video and drive filter have separate controls in PC Settings. The page and filters are on by default; the video follows the live-background, preset and power settings.",
    "v020.kicker": "Release v0.3.0",
    "v020.h2": "v0.3.0 Highlights",
    "v020.p": "38 built-in save readers, Adaptive Cards & HLTB Story Pace, Seamless Launch Curtain, Non-Steam & emulator saves, live in-game trophy alerts, encrypted Wi-Fi LAN sync, and card customizer — try them below.",
    "v020.f1.t": "Per-Game Card Customizer",
    "v020.f1.p": "Toggle individual facts on or off, reorder with ↑ / ↓, add custom +1 / −1 counters (e.g., boss attempts) — all saved to <code>card_layout.py</code> per game. Try it in the demo card above.",
    "v020.f1.chapter": "Chapter",
    "v020.f1.gold": "Gold",
    "v020.f1.boss": "Boss attempts",
    "v020.f2.t": "Community JSON Readers",
    "v020.f2.p": "Drop a safe declarative JSON file — no Python execution. The runtime resolves JSONPath fields against the save and renders the card. Zero attack surface for community contributors.",
    "v020.f3.t": "Opt-in SFW Mode (18+)",
    "v020.f3.p": "Games tagged 18+ on Steam show a static banner from the Store instead of a live gameplay background, keeping the experience clean on shared screens.",
    "v020.f4.t": "TEKKEN 8 Ranked Card",
    "v020.f4.p": "Off by default, zero network activity until you opt in. Fetches your rank via Wavu Wank API when enabled — a clear toggle in the ⋯ menu.",
    "v020.f4.viz": "off by default",
    "v020.f5.t": "Video Source Note",
    "v020.f5.p": "Continue? never launches games in the background. The animated background is always your Steam Game Recording or the game's store trailer — always declared, always your choice.",
    "v020.f5.rec": "REC",
    "v020.f5.or": "or",
    "v020.f5.trailer": "store trailer",
    "v020.f6.t": "Live In-Game Trophy Alerts & Modal",
    "v020.f6.p": "Reads RPCS3 (TROPUSR.DAT), shadPS4 (TROP.XML), local Trophy Packs, and opt-in RetroAchievements. Pops live non-focus-stealing alerts on Steam Deck Gamescope and Windows PC with Steam's native chime.",
    "v020.f6.btn": "Unlock trophy",
    "v020.f6.hdr": "TROPHY UNLOCKED",
    "v020.f6.sample": "Relic Hunter",
    "v020.f6.grade.gold": "GOLD",
    "v020.f6.grade.silver": "SILVER",
    "v020.f6.grade.plat": "PLATINUM",
    "v020.f7.t": "Non-Steam PC Stores & Emulators",
    "v020.f7.p": "Auto-routes Epic, GOG, Heroic, and Lutris shortcuts to all 38 built-in save readers, parses Sony PARAM.SFO for RPCS3/shadPS4/PPSSPP, and adds an in-app Linker plus a universal Custom save-folder slot.",
    "v020.f7.readers": "38 readers",
    "v020.f7.custom": "Custom",
    "v020.f8.t": "Encrypted Wi-Fi Sync & Return Memory",
    "v020.f8.p": "1-click LAN discovery + encrypted DH/PBKDF2 PIN sync between PC and Deck, plus Session Delta recaps, offline Steam Input .vdf controls cheat sheets, and next locked achievement progress.",
    "v020.f8.delta": "Last session: +1 h 25 min · +2 achievements",
    "v020.f8.ctl": "Steam Input: A Jump · LB Parry · RB Dodge",
    "v020.f8.scan": "Scan LAN",
    "v020.f9.t": "Adaptive Cards & Seamless Launch Curtain",
    "v020.f9.p": "Every game gets a WCAG-verified palette refined from its hero art, iconic offline achievement & clip tiles, live HLTB Story Pace, and an opt-in PS5-style Seamless Launch Curtain on Windows Big Picture.",
    "v020.f9.radar": "Hero palette: WCAG ≥ 5.0:1 · live accent",
    "v020.f9.pace": "Story ~11.4 / 18 h (63%)",
    "v020.f9.auto": "Adaptive UI",
    "v020.f9.backup": "HLTB Pace",
    "v020.f9.curtain": "Launch Curtain",
    "cust.toggle": "Show / hide",
    "cust.up": "Move up",
    "cust.down": "Move down",
    "cust.counter.dec": "−1",
    "cust.counter.inc": "+1",
    "json.copy": "Copy",
    "json.copied": "Copied!",
    "sfw.label": "SFW Mode",
  },

  uk: {
    "demo.source.owner": "Сейв автора · знімок для демо",
    "demo.source.community": "Сейв спільноти · знімок для демо",
    "demo.sourceLanguage": "Назви залишаються мовою перевіреного джерела ({lang}).",
    "demo.bg.publisher": "Фон: трейлер видавця",
    "demo.bg.art": "Фон: ілюстрація гри",
    "ft.chapter": "розділ / завдання в сейві",
    "nav.open": "Відкрити меню",
    "nav.close": "Закрити меню",
    "cat.search": "Знайди свою гру",
    "cat.clear": "Очистити пошук",
    "cat.filter": "Фільтр ігор за статусом перевірки",
    "cat.all": "Усі ігри",
    "cat.demo_filter": "Живе демо",
    "cat.results": "Показано {n} з {total} ігор",
    "cat.demo": "Роздивитися демо",
    "cat.empty": "Немає відповідних ігор.",
    "cat.empty.p": "Спробуй коротшу назву або інший фільтр. Свою гру можна попросити в GitHub Discussions нижче.",
    "ag.example": "Приклад процесу додавання гри, описаного в AGENTS.md.",
    "in.preview": "Публічний реліз 0.3.0 доступний для Steam Deck (Decky ZIP) та Windows Steam Big Picture. Обери свою платформу нижче:",
    "hero.preview": "Реліз 0.3.0 для Steam Deck і Windows", "hero.download": "Завантажити v0.3.0",
    "demo.device": "Обери пристрій", "demo.previous": "Попередня гра", "demo.next": "Наступна гра",
    "demo.expand": "Збільшити екран", "demo.dialog": "Роздивись демо", "demo.close": "Закрити демо",
    "demo.pause": "Зупинити фон", "demo.resume": "Увімкнути фон",
    "demo.pan": "Проведи по екрану, щоб роздивитися деталі.",
    "hero.tour": "Дивитися тур на 40 секунд",
    "in.guide": "Інструкція швидкого встановлення та відновлення для Deck (install-deck.uk.md) →", "in.guide2": "Інструкція для ПК: встановлення, що змінюється та як видалити (install-pc.uk.md) →",
    "in.c1": "Один порожній файл вмикає власний локальний відлагоджувальний перемикач Steam — файли Steam не змінюються.",
    "in.c2": "Легка фонова служба стартує при вході без вікна й безпечно додає інтерфейс у пам'ять.",
    "in.c3": "Сейви лише читаються. Ігор і їхніх процесів не торкаємося.",
    "pw.hours": "год",
    "nav.games": "Ігри",
    "cat.kicker": "Підтримувані ігри", "cat.h2": "Ігри, які вже знають, де ти зупинився.",
    "cat.p": "38 вбудованих читачів, зокрема DEATH STRANDING DIRECTOR'S CUT, SILENT HILL f, Crash Bandicoot, Dispatch, Balatro, Ghost of Tsushima, Hades II та Cyberpunk 2077; необов’язкова TEKKEN 8 (Wavu); 6 стартових шаблонів Community JSON; конструктор полів, універсальна картка (офлайн-досягнення та кліпи Steam) і синхронізація профілю ПК↔Deck файлом або Wi-Fi LAN PIN.",
    "cat.pc": "Лише ПК · недоступно на Deck", "ft.deck_unavailable": "Збереження Oodle потребують нативного ooz; у Python Decky немає декодера", "cat.proven": "перевірено golden", "cat.check": "немає фікстури",
    "ft.place": "де зупинився", "ft.objective": "поточна ціль", "ft.facts": "факти", "ft.icons": "значки",
    "ft.people": "хто живий", "ft.rec": "твій геймплей", "ft.uk": "назви українською",
    "cat.more": "Твоєї гри немає? Надішли 2 або 3 сейви з різних моментів одного проходження в GitHub Discussions. Саме так з'являються нові читачі.", "cat.req": "Надіслати сейви / попросити гру", "cat.add": "Додати зі ШІ-агентом",
    "nav.demo": "Демо", "nav.features": "Можливості", "nav.battery": "Батарея", "nav.agents": "Своя гра", "nav.install": "Встановлення", "nav.support": "Підтримати",
    "hero.tag": "реліз 0.3.0 · Steam Deck і Windows Big Picture",
    "hero.h1": "Твої ігри пам'ятають,<br>де ти зупинився.",
    "hero.lead": "Розділ, поточне завдання й зібрані речі з твого справжнього сейву, просто у Steam. А за логотипом може йти твій власний геймплей.",
    "hero.cta1": "Спробувати демо", "hero.cta2": "Про реліз →", "hero.cta3": "Підтримати",
    "hero.meta": "Безкоштовно · відкритий код (GPL-3.0) · читає сейви офлайн · v0.3.0",
    "hero.press": "PRESS START",
    "demo.h2": "Це справжні сейви.",
    "demo.p": "{n} ігор зі справжніми знімками сейвів автора та спільноти. Показані лише перевірені поля; назви — з файлів гри або самого сейву.",
    "demo.keys": "← → · обкладинки · геймпад",
    "demo.music.on": "Музика увімк.", "demo.music.off": "Музика вимк.",
    "demo.toast": "На Деці ця кнопка запускає гру.",
    "demo.proven": "Поля перевірені", "demo.proven.t": "Показані поля перевірено на справжніх етапах сейвів і даних гри. Це знімок для демо, а не поточний прогрес.",
    "demo.bg.none": "Універсальна картка — без фону",
    "demo.bg.rec": "Фон: власний геймплей автора, записаний Steam",
    "demo.bg.trailer": "Фон: геймплейний фрагмент трейлера з магазину",
    "udemo.note.label": "Нотатка Resume",
    "udemo.note.placeholder": "Контекст сюжету, останній розділ, будь-що корисне…",
    "udemo.ctrl.label": "Керування",
    "udemo.ctrl.placeholder": "LT — приціл · RT — постріл · будь-який прив'язок",
    "demo.nolang": "У цієї гри немає української, тому назви англійською — так само, як у самій грі.",
    "s.play": "Грати", "s.last": "Запуск", "s.played": "Зіграно", "s.story": "Сюжет", "s.full": "На 100%", "s.h": "год",
    "rec.kicker": "Твій геймплей", "rec.h2": "На фоні можеш бути ти.",
    "rec.p": "Steam і так записує твою гру у фоні. Continue? вирізає чистий шматок <b>твого</b> геймплею — без меню, завантажень і паузи — і крутить його за логотипом. God of War і TEKKEN тут — справжні сесії автора.",
    "rec.n1": "Сам обирає моменти з дією, пропускає меню й екрани завантаження.",
    "rec.n2": "Запису ще немає? Береться найкращий геймплейний фрагмент трейлера.",
    "rec.n3": "Для кожної гри можна обрати трейлер Steam, локальний запис, трейлер YouTube зі згодою або зображення.",
    "rec.note": "Continue? ніколи не запускає ігри у фоні: прогрес береться з вашого локального збереження лише для читання, а анімоване тло — з вашого запису Steam Game Recording або трейлера гри у Steam.",
    "rec.you": "твій геймплей",
    "feat.h2": "Щоб хотілося грати.",
    "feat.p": "Пам'ятаєш титульні екрани з дитинства — музика, рух, обіцянка пригоди? Це відчуття — для кожної гри в бібліотеці.",
    "f1.t": "Де зупинився", "f1.p": "Просто з файлу збереження, без інтернету, на самій Деці: розділ, локація — а якщо гра це зберігає, то й текст поточного завдання.",
    "f2.t": "Факти, які важливі", "f2.p": "Знайдені тотеми, вдягнені амулети, хто ще живий. У кожного факту свій тихий білий значок.",
    "f3.t": "Жива головна", "f3.p": "Обрана гра оживає й на головній Steam: її геймплей, логотип, музика.",
    "f4.t": "Steam Deck і Windows Big Picture", "f4.p": "Обидві платформи виходять разом у v0.3.0: плагін Decky для Steam Deck і чиста легка служба Windows для Steam Big Picture.",
    "f5.t": "Три справжні пресети", "f5.p": "Легкий і Збалансований обмежують відео 720p; Максимум — 1080p. Кеш 1, 2, 4 або 8 ГБ обирається окремо.",
    "f6.t": "Твоєю мовою", "f6.p": "Назви беруться з файлів самої гри — мовою твого Steam. Це справжній рядок з Nine Sols — спершу твоєю мовою:",
    "chips.h": "І дрібниці",
    "c1": "Час сюжету і на 100% (HowLongToBeat) у рядку «Грати»", "c2": "Оцінка ProtonDB на обкладинках і сторінці гри",
    "c3": "Окреме джерело тла для гри", "c4": "Знеособлений попередній перегляд звіту та ZIP",
    "c5": "Досягнення X / Y читаються локально — без веб-API і публічного профілю", "c6": "Встановлені ігри першими на головній",
    "c7": "Логотипи SteamGridDB і 4K-арт", "c8": "Ярлики не зі Steam теж отримують трейлери й арт",
    "c9": "Опис гри з магазину Steam — твоєю мовою", "c10": "Обмежений кеш 1 / 2 / 4 / 8 ГБ",
    "c11": "Музика теми лише після згоди", "c12": "Усе вмикається й вимикається в меню ⋯", "c13": "Оновлення ZIP релізу потребує відповідного SHA-256",
    "dev.deck": "Steam Deck (v0.3.0)", "dev.pc": "Windows Big Picture (v0.3.0)",
    "p.lite": "Легкий", "p.balanced": "Баланс", "p.max": "Максимум",
    "p.video": "Живе тло", "p.disk": "Ліміт кешу", "p.scope": "Вибір тла", "p.power": "Правило відтворення",
    "pw.kicker": "Батарея", "pw.h2": "Виміряно, а не вгадано.",
    "pw.p": "Портативка живе від батареї, тож ми міряємо. Справжній Steam Deck OLED від батареї: увесь пристрій (екран, Wi-Fi, звук), середнє за 45 секунд, яскравість 13 %. Години — скільки протримається повна батарея 50 Вт·год на цьому екрані.",
    "pw.r1": "Сторінка гри, нерухома картинка", "pw.r2": "Сторінка гри, живий фон 1080p + музика",
    "pw.r3": "Головна Steam без нашого відео", "pw.r4": "Головна Steam, живий фон + музика",
    "pw.why": "Різниця в замірі — близько 1,5 Вт на сторінці гри: приблизно дві години повної батареї, якщо залишатися на цьому екрані. Відео на головній додало 0,4 Вт, музика не дала помітної різниці. Тому реліз 0.3.0 типово використовує Легкий режим: кадр від батареї й без відео на головній.",
    "pw.m.h": "Поведінка батареї в 0.3.0",
    "pw.m1": "<b>Легкий</b> — до 720p, відео сторінки лише від мережі, без відео на головній, кадр від батареї.",
    "pw.m2": "<b>Збалансований</b> — до 720p, сторінка і головна рухаються від мережі, кадр від батареї.",
    "pw.m3": "<b>Максимум</b> — до 1080p і відео всюди, зокрема від батареї.",
    "pw.honest": "Виміряно на Steam Deck OLED автора 6 жовтня 2026 автоматичним сценарієм. Розрахунок часу стосується показаного екрана й умов цього заміру.",
    "pw.unit": "Вт",
    "ag.kicker": "Спільнота", "ag.h2": "Додай улюблену гру — разом зі своїм ШІ-агентом.",
    "ag.p": "Кожну гру в Continue? розбирає той, хто її любить. Спрямуй Claude Code, Codex або Gemini на <code>AGENTS.md</code>: він знайде сейв, порівняє етапи, візьме назви з файлів гри й запустить перевірку. Ти переглядаєш результат, відкриваєш pull request — і твоя гра з'являється в усіх.",
    "ag.r1": "<b>Лише доведене.</b> Поле вважається фактом, тільки якщо змінюється між етапами сейву.",
    "ag.r2": "<b>Назви — лише з файлів гри.</b> Не з пам'яті й не з вікі.",
    "ag.r3": "<b>Golden-регресійні тести вже є.</b> Еталони змінюються лише явною командою оновлення.",
    "ag.r4": "<b>Значки за промптами.</b> Готові промпти для ChatGPT чи Gemini — білі, пласкі, за референсом.",
    "ag.cta1": "Читати гайд", "ag.cta2": "Discord — скоро",
    "pr.h": "Доведено — або не потрапляє.",
    "pr.p": "Навіть у ранніх розборах самого автора траплялися поля, що виглядали правильно, але ніколи не змінювалися. Тепер перевірка відсіює їх сама. Справжні випадки:",
    "pr.ok": "Nine Sols — смерті 0 → 201; рівень, печатки й нефрити ростуть на 5 сейвах", "pr.okv": "доведено",
    "pr.no1": "Лічильник, що в кожному сейві дорівнював 0", "pr.nov1": "відхилено: не змінюється",
    "pr.no2": "Назви розділів, написані з пам'яті", "pr.nov2": "відхилено: немає у файлах гри",
    "pr.no3": "«Личинки x / 46» з підсумком із вікі", "pr.nov3": "відхилено: підсумки — з даних гри",
    "in.kicker": "Встановлення та завантаження", "in.h2": "Спробуй Continue? v0.3.0.", "in.soon": "v0.3.0", "in.d.dl": "Завантажити Deck ZIP (v0.3.0)", "in.p.dl": "Завантажити PC ZIP (v0.3.0)", "in.release": "Нотатки релізу v0.3.0",
    "in.deck": "Steam Deck", "in.d1": "Встанови <b>Decky Loader</b> у Gaming Mode.", "in.d2": "У налаштуваннях Decky увімкни <b>Загальне → Розробницький режим</b>, потім відкрий <b>Розробник → Встановити плагін з ZIP-файлу</b> й обери <code>continue-deck-0.3.0.zip</code> (або встав пряме посилання в <b>Встановити плагін з URL</b>).", "in.d3": "Перевір Continue у списку плагінів Decky, за потреби перезапусти Steam та відкрий гру.",
    "in.dopt": "Перевірено на Steam Deck OLED зі SteamOS Stable. Читає сейви офлайн.",
    "in.pc": "Windows Big Picture", "in.p1": "Завантаж <code>continue-pc-0.3.0.zip</code> і розпакуй у будь-яку теку (права адміністратора не потрібні).", "in.p2": "Запусти <code>setup.cmd</code>. Якщо Python 3.10+ немає, скрипт безпечно завантажить офіційний embeddable Python у профіль користувача.", "in.p3": "Підтвердь локальний порт налагодження Steam, перезапусти Steam і перейди в режим Big Picture.",
    "in.popt": "Як це влаштовано під капотом:",
    "up.t": "Оновлення Дека та ПК із контрольною сумою.", "up.p": "Continue? щодня шукає ZIP релізу з відповідним SHA-256. Помилка перевірки не ламає встановлену версію.",
    "cl.kicker": "Що нового", "cl.preview": "реліз 0.3.0", "cl.020v": "0.3.0", "cl.020": "<li><b>38 вбудованих читачів сейвів</b> (+14 нових: Death Stranding DC, SILENT HILL f, Crash Bandicoot, Dispatch, Balatro, Ghost of Tsushima, Hades I/II, Cyberpunk 2077, Cult of the Lamb, Stardew Valley, Dead Cells, Celeste, Fran Bow)</li><li><b>Адаптивні теми й універсальні картки</b>: палітра під арт кожної гри (WCAG ≥ 5.0:1), офлайн-досягнення, скріншоти, кліпи й живий темп HLTB (<code>11.4 / 18 год · 63%</code>)</li><li><b>Non-Steam магазини, емулятори та живі трофеї під час гри</b> (RPCS3/shadPS4/Trophy Packs/RetroAchievements) + шифрований 2048-біт DH Wi-Fi LAN sync</li><li><b>Плавний запуск у стилі PS5 (Windows ПК, опційно)</b>: безшовний перехід з живого фону картки прямо у вікно гри</li><li><b>Пакети Deck + ПК, підтримка Windows OneDrive і GVAS у 25×–64× швидше</b>: відтворювані ZIP із SHA-256 та інсталятор Steam Deck в 1 команду</li>", "cl.015v": "0.1.5 · 24 листопада 2026", "cl.015": "<li>Додано <b>Sally Face</b> (23-й публічний читач): епізод, поточна мета, предмети в кишені зі значками та досягнення епізоду</li><li>Оновлено <b>SILENT HILL 2</b>: стан (здоров'я, напої, шприци), арсенал і набої, предмети в кишені зі значками, дивні фото й відлуння минулого</li><li>Оновлено <b>God of War Ragnarök</b>: точний лічильник Воронів Одіна з журналу, ряд «Прохання Дев'яти світів» і «Скрині Норн» зі значками</li><li>Тематичне оформлення карток для Deck і ПК: декоративні смуги ігор, акцентна кнопка «Грати» та векторний промінь ліхтарика для Alan Wake</li><li>Значки кнопок контролера Kenney (CC0) та локальні записи геймплею Steam (HEVC → AVC) у Windows Big Picture</li>", "cl.014v": "0.1.4 · 16 жовтня 2026", "cl.014": "<li>Музика теми грає рівно однією доріжкою — без накладання й подвоєння</li><li>Музика стає на паузу під час запуску гри чи сну й продовжується при поверненні</li><li>Гучність і «Без музики» у швидких налаштуваннях діють одразу на трек, що вже грає</li><li>Повернуто значки й портрети фактів для ігор</li><li>Вибір ліміту кешу фонів розширено до 64 ГБ</li><li>Вибір стилю значків кнопок контролера для Big Picture</li><li>Перший тестовий пакет для Windows Big Picture (<code>continue-pc-0.1.4-r19.zip</code>) поруч із версією для Steam Deck</li>",
    "cl.1v": "0.1.0 · жовтень 2026", "cl.1": "<li>Самодостатній Decky ZIP для встановлення</li><li>22 публічні читачі з golden-регресією</li><li>Живе тло на сторінці гри й головній Steam</li>",
    "cl.2v": "Діагностика тестувальника", "cl.2": "<li>Перегляд знеособленого JSON до збереження</li><li>ZIP додається до шаблону Issue для альфи</li>",
    "cl.3v": "Безпечний реліз", "cl.3": "<li>Для оновлення потрібні ZIP релізу й відповідний SHA-256</li><li>Встановлює Decky; помилка перевірки не ламає поточну версію</li>",
    "faq.kicker": "Варто знати", "faq.h2": "Примітки й нюанси.",
    "q1": "Куди зникли підказки кнопок Steam?",
    "a1": "Continue? вміє ховати нижню смугу підказок Steam, щоб сторінці гри було більше місця. Кнопки роблять те саме, що й раніше, — зникають лише нагадування. Вперше з Декою? Залиш підказки увімкненими (один перемикач у меню ⋯), доки не звикнеш до кнопок.",
    "q2": "Чи може він зламати мої сейви?",
    "a2": "Ні. Сейви лише читаються — копіюються й розбираються, ніколи не записуються. Файлів і процесів ігор Continue? теж не торкається.",
    "q3": "Steam оновився, і щось виглядає не так.",
    "a3": "Continue? живе всередині інтерфейсу Steam, а Valve іноді його змінює. Після оновлення плагін сам підключається знову; якщо щось усе ж зникло — вийде оновлення Continue?. У кожному релізі вказано версію Steam, на якій перевірено.",
    "q4": "Моєї гри немає. Що я отримаю?",
    "a4": "Усе одно багато: живий фон, музику теми, час у грі, досягнення, HowLongToBeat і ProtonDB. «Де зупинився» і факти потребують розбору сейву. Надішли 2 або 3 сейви в <a href=\"https://github.com/Alexsander720/continue/discussions\" target=\"_blank\" rel=\"noopener\">GitHub Discussions</a> або додай читач разом зі своїм ШІ-агентом.",
    "q5": "Чи потрібен інтернет?",
    "a5": "Читання сейвів — повністю офлайн. Описи, трейлери, HowLongToBeat і ProtonDB завантажуються один раз і кешуються.",
    "q6": "Чому немає моєї мови?",
    "a6": "Назви беруться з самої гри: якщо гра має твою мову — Continue? її використає; якщо ні — покаже англійську гри. Інтерфейс перекладає спільнота.",
    "sup.kicker": "Підтримати", "sup.h2": "Безкоштовно. Назавжди.",
    "sup.p": "Continue? нічого не коштує і не коштуватиме. Якщо він повернув тобі бажання пограти — можна допомогти проєкту жити: кожен донат іде в розробку й у підписку на ШІ, з яким він будується.",
    "sup.mono": "Банка monobank", "sup.mono.p": "Картки будь-якої країни, Apple Pay, Google Pay.", "sup.mono.b": "Відкрити банку", "sup.card": "Картка банки",
    "sup.pp": "PayPal", "sup.pp.p": "Надсилай на цю адресу — натисни, щоб скопіювати.",
    "sup.cr": "Крипта · USDT", "sup.cr.p": "TRC20 (Tron) або BEP20 (BNB Smart Chain). Натисни, щоб скопіювати, або скануй.",
    "sup.soon": "скоро", "sup.copied": "Скопійовано", "sup.qr": "QR",
    "sup.deck": "Тестуєш альфу? Відкрий Continue? → «Зібрати звіт для розробника», перевір дані й додай ZIP до шаблону Issue.",
    "foot.made": "Зроблено в Україні, автор —", "foot.lic": "Код: GPL-3.0",
    "foot.security": "Політика безпеки",
    "foot.legal": "Назви, логотипи, музика й відео ігор належать їхнім власникам. Проєкт не пов'язаний з Valve.",
    // v0.1.6 first-impression pass: Discussions CTA, Before/After toggle, Graveyard Keeper 2, FAQ q7
    "hero.discuss": "Надіслати сейви / попросити гру",
    "view.group": "Порівняти зі звичайним Steam",
    "view.stock": "Звичайний Steam",
    "view.note.stock": "<b>Звичайний Steam:</b> нерухома шапка і кнопка «Грати». Де ти зупинився, не видно.",
    "view.note.continue": "<b>З Continue?:</b> геймплей за логотипом і місце, де ти зупинився, прочитане із сейву.",
    "st.t1": "Активність",
    "st.t2": "Твої речі",
    "st.t3": "Спільнота",
    "st.t4": "Про гру",
    "st.c1": "Новини",
    "st.c2": "Друзі",
    "st.c3": "Досягнення",
    "cat.community": "читач від спільноти",
    "gk2.day": "День",
    "gk2.grave": "Якість кладовища",
    "gk2.church": "Якість церкви",
    "gk2.happy": "Щастя",
    "cl.017v": "0.1.7",
    "cl.017": "<li>Ще чотири мови інтерфейсу: німецька, іспанська, бразильська португальська та спрощена китайська (усього 7, береться з мови Steam)</li><li><b>Hogwarts Legacy</b> тепер показує, де ти і яке завдання відстежуєш; <b>Inscryption</b> показує поточний регіон Kaycee's Mod</li><li>Назви в <b>Slay the Spire</b> перекладено всіма 7 мовами (раніше були лише російською)</li><li>Підтримувана гра без сейву показує коротку підказку замість порожньої картки, а повільний сейв більше не гальмує сторінку гри</li><li>Усі 24 читачі сейвів захищено від битих і обрізаних файлів; для Windows додано <code>diagnose.ps1</code> лише для читання для звітів про баги</li>",
    "cl.016v": "0.1.6",
    "cl.016": "<li>Виправлено порожні картки в Decky 3.3.1: у вбудованому Python Decky немає модуля xml, і один імпорт ламав усі картки</li><li>Читачі сейвів на Deck працюють у пісочниці bubblewrap: лише читання тек із сейвами цієї гри, без мережі, тайм-аут 10 секунд</li><li>Додано <b>Graveyard Keeper 2</b> (24-й публічний читач), перший читач від спільноти, автор @Guacam-Ole: день, якість кладовища, якість церкви, щастя</li><li>Виправлення для десктопного Linux, теж від @Guacam-Ole</li>",
    "q7": "Демо показує живий прогрес?",
    "a7": "Ні. Кожна картка демо це фіксований знімок одного справжнього сейву, автора або зі спільноти, а джерело підписане під екраном. Вигляд «Звичайний Steam» це намальована ілюстрація звичайної сторінки гри, а не скриншот. Поля читачів закріплено EN/UK/RU golden-тестами, коли є дослідницький сейв. В ігор з позначкою «немає фікстури» поки немає публічного тестового сейву в репозиторії.",
    // v0.3.0 showcase
    "nav.v020": "v0.3.0",
    "nav.desktop": "Звичайний Steam",
    "desktop.kicker": "Нове у версії 0.3.0",
    "desktop.h2": "Звичайний Steam",
    "desktop.p": "На сторінці гри у звичайному Steam з’являються місце збереження та видимі факти картки, оцінки HowLongToBeat і розмір диска біля запуску, а в бібліотеці — фільтр дисків.",
    "desktop.caption.page": "Приклад сторінки гри · Steam російською мовою",
    "desktop.caption.drives": "Фільтри дисків у бібліотеці звичайного Steam",
    "desktop.alt.page": "Сторінка гри у Steam з місцем зупинки, фактами картки та панеллю запуску",
    "desktop.alt.drives": "Бібліотека Steam з фільтрами дисків Усі, C: та E:",
    "desktop.card.h": "Налаштування",
    "desktop.card.p": "Сторінка ПК, беззвучне відео та фільтр дисків мають окремі перемикачі в налаштуваннях ПК. Сторінка й фільтр типово ввімкнені; відео залежить від живого тла, пресета та живлення.",
    "v020.kicker": "Реліз v0.3.0",
    "v020.h2": "Що нового в v0.3.0",
    "v020.p": "38 вбудованих рідерів, адаптивні картки й темп сюжету HLTB, Плавний запуск, Non-Steam і емулятори, живі трофеї під час гри, шифрований Wi-Fi LAN Sync та конструктор карток — спробуй нижче.",
    "v020.f1.t": "Конструктор карток",
    "v020.f1.p": "Вмикай і вимикай факти, переміщуй ↑ / ↓, додавай лічильники +1 / −1 (спроби на боса) — все зберігається в <code>card_layout.py</code>. Спробуй у картці демо вище.",
    "v020.f1.chapter": "Розділ",
    "v020.f1.gold": "Золото",
    "v020.f1.boss": "Спроби на боса",
    "v020.f2.t": "Читачі Community JSON",
    "v020.f2.p": "Поклади безпечний декларативний JSON-файл — Python не запускається. Рантайм сам розв'язує JSONPath і будує картку. Нульова поверхня атаки для контриб'юторів.",
    "v020.f3.t": "Режим SFW (18+)",
    "v020.f3.p": "Ігри з позначкою 18+ у Steam показують статичний банер із магазину замість живого відео, зберігаючи охайний вигляд на спільних екранах.",
    "v020.f4.t": "Рейтингова картка TEKKEN 8",
    "v020.f4.p": "Вимкнено за замовчуванням — ні мережевих запитів, доки не ввімкнеш. Після увімкнення бере ранг через Wavu Wank API.",
    "v020.f4.viz": "вимкнено за замовч.",
    "v020.f5.t": "Джерело відео",
    "v020.f5.p": "Continue? ніколи не запускає ігри у фоні. Анімований фон — це твій запис Steam Game Recording або трейлер гри зі Steam.",
    "v020.f5.rec": "ЗАПИС",
    "v020.f5.or": "або",
    "v020.f5.trailer": "трейлер із магазину",
    "v020.f6.t": "Живі трофеї під час гри та модалка",
    "v020.f6.p": "Читає RPCS3 (TROPUSR.DAT), shadPS4 (TROP.XML), локальні Trophy Packs та opt-in RetroAchievements. Показує живі тости поверх гри на Steam Deck і Windows PC із рідним звуком Steam.",
    "v020.f6.btn": "Отримати трофей",
    "v020.f6.hdr": "ТРОФЕЙ ОТРИМАНО",
    "v020.f6.sample": "Мисливець за реліквіями",
    "v020.f6.grade.gold": "ЗОЛОТО",
    "v020.f6.grade.silver": "СРІБЛО",
    "v020.f6.grade.plat": "ПЛАТИНА",
    "v020.f7.t": "Non-Steam магазини та емулятори",
    "v020.f7.p": "Автоматично підхоплює Epic, GOG, Heroic і Lutris для всіх 38 вбудованих рідерів, розбирає Sony PARAM.SFO (RPCS3/shadPS4/PPSSPP) та дає вбудований лінкер і слот власної теки.",
    "v020.f7.readers": "38 рідерів",
    "v020.f7.custom": "Власний",
    "v020.f8.t": "Шифрований Wi-Fi Sync і пам'ять сесії",
    "v020.f8.p": "Пошук у Wi-Fi в 1 клік + шифрована DH/PBKDF2 PIN-синхронізація між ПК і Deck, підсумок останньої сесії, офлайн-підказки керування зі Steam Input .vdf і прогрес наступного досягнення.",
    "v020.f8.delta": "Минула сесія: +1 год 25 хв · +2 досягнення",
    "v020.f8.ctl": "Steam Input: A Стрибок · LB Парирування · RB Ухиляння",
    "v020.f8.scan": "Пошук у Wi-Fi",
    "v020.f9.t": "Адаптивні картки та плавний запуск",
    "v020.f9.p": "Кожна гра отримує палітру під свій арт (WCAG ≥ 5.0:1), іконні плитки офлайн-досягнень і кліпів, живий темп HLTB та опційний плавний запуск у стилі PS5 на Windows Big Picture.",
    "v020.f9.radar": "Палітра арта: WCAG ≥ 5.0:1 · живий акцент",
    "v020.f9.pace": "Сюжет ~11.4 / 18 год (63%)",
    "v020.f9.auto": "Адаптивний UI",
    "v020.f9.backup": "Темп HLTB",
    "v020.f9.curtain": "Плавний запуск",
    "cust.toggle": "Показати / приховати",
    "cust.up": "Вгору",
    "cust.down": "Вниз",
    "cust.counter.dec": "−1",
    "cust.counter.inc": "+1",
    "json.copy": "Копіювати",
    "json.copied": "Скопійовано!",
    "sfw.label": "Режим SFW",
  },

  ru: {
    "demo.source.owner": "Сейв автора · снимок для демо",
    "demo.source.community": "Сейв сообщества · снимок для демо",
    "demo.sourceLanguage": "Названия остаются на языке проверенного источника ({lang}).",
    "demo.bg.publisher": "Фон: трейлер издателя",
    "demo.bg.art": "Фон: иллюстрация игры",
    "ft.chapter": "глава / задание в сейве",
    "nav.open": "Открыть меню",
    "nav.close": "Закрыть меню",
    "cat.search": "Найди свою игру",
    "cat.clear": "Очистить поиск",
    "cat.filter": "Фильтр игр по статусу проверки",
    "cat.all": "Все игры",
    "cat.demo_filter": "Живое демо",
    "cat.results": "Показано {n} из {total} игр",
    "cat.demo": "Рассмотреть демо",
    "cat.empty": "Подходящих игр нет.",
    "cat.empty.p": "Попробуй более короткое название или другой фильтр. Свою игру можно попросить в GitHub Discussions ниже.",
    "ag.example": "Пример процесса добавления игры, описанного в AGENTS.md.",
    "in.preview": "Публичный релиз 0.3.0 доступен для Steam Deck (Decky ZIP) и Windows Steam Big Picture. Выбери свою платформу ниже:",
    "hero.preview": "Релиз 0.3.0 для Steam Deck и Windows", "hero.download": "Скачать v0.3.0",
    "demo.device": "Выбери устройство", "demo.previous": "Предыдущая игра", "demo.next": "Следующая игра",
    "demo.expand": "Увеличить экран", "demo.dialog": "Рассмотри демо", "demo.close": "Закрыть демо",
    "demo.pause": "Остановить фон", "demo.resume": "Включить фон",
    "demo.pan": "Проведи по экрану, чтобы рассмотреть детали.",
    "hero.tour": "Смотреть тур на 40 секунд",
    "in.guide": "Инструкция быстрой установки и восстановления для Deck (install-deck.ru.md) →", "in.guide2": "Инструкция для ПК: установка, что меняется и как удалить (install-pc.ru.md) →",
    "in.c1": "Один пустой файл включает собственный локальный отладочный переключатель Steam — файлы Steam не меняются.",
    "in.c2": "Лёгкая фоновая служба стартует при входе без окна и безопасно добавляет интерфейс в память.",
    "in.c3": "Сейвы только читаются. Игры и их процессы не трогаются.",
    "pw.hours": "ч",
    "nav.games": "Игры",
    "cat.kicker": "Поддерживаемые игры", "cat.h2": "Игры, которые уже знают, где ты остановился.",
    "cat.p": "38 встроенных читателей, включая DEATH STRANDING DIRECTOR'S CUT, SILENT HILL f, Crash Bandicoot, Dispatch, Balatro, Ghost of Tsushima, Hades II и Cyberpunk 2077; опциональная TEKKEN 8 (Wavu); 6 стартовых шаблонов Community JSON; конструктор полей, универсальная карточка (офлайн-достижения и клипы Steam) и синхронизация профиля ПК↔Deck файлом или Wi-Fi LAN PIN.",
    "cat.pc": "Только ПК · недоступно на Deck", "ft.deck_unavailable": "Сейвы Oodle требуют нативного ooz; в Python Decky нет декодера", "cat.proven": "проверено golden", "cat.check": "нет фикстуры",
    "ft.place": "где остановился", "ft.objective": "текущая цель", "ft.facts": "факты", "ft.icons": "значки",
    "ft.people": "кто жив", "ft.rec": "твой геймплей", "ft.uk": "названия по-украински",
    "cat.more": "Твоей игры нет? Скинь 2 или 3 сейва из разных моментов одного прохождения в GitHub Discussions. Так и появляются новые читатели.", "cat.req": "Скинуть сейвы / попросить игру", "cat.add": "Добавить с ИИ-агентом",
    "nav.demo": "Демо", "nav.features": "Возможности", "nav.battery": "Батарея", "nav.agents": "Своя игра", "nav.install": "Установка", "nav.support": "Поддержать",
    "hero.tag": "релиз 0.3.0 · Steam Deck и Windows Big Picture",
    "hero.h1": "Твои игры помнят,<br>где ты остановился.",
    "hero.lead": "Глава, текущая цель и собранные вещи из твоего настоящего сейва, прямо в Steam. А за логотипом может идти твой собственный геймплей.",
    "hero.cta1": "Попробовать демо", "hero.cta2": "О релизе →", "hero.cta3": "Поддержать",
    "hero.meta": "Бесплатно · открытый исходный код (GPL-3.0) · читает сейвы офлайн · v0.3.0",
    "hero.press": "PRESS START",
    "demo.h2": "Это настоящие сейвы.",
    "demo.p": "{n} игр с настоящими снимками сейвов автора и сообщества. Показаны только проверенные поля; названия — из файлов игры или самого сейва.",
    "demo.keys": "← → · обложки · геймпад",
    "demo.music.on": "Музыка вкл", "demo.music.off": "Музыка выкл",
    "demo.toast": "На Деке эта кнопка запускает игру.",
    "demo.proven": "Поля проверены", "demo.proven.t": "Показанные поля проверены на настоящих этапах сейвов и данных игры. Это снимок для демо, а не текущий прогресс.",
    "demo.bg.none": "Универсальная карточка — без фона",
    "demo.bg.rec": "Фон: собственный геймплей автора, записанный Steam",
    "demo.bg.trailer": "Фон: геймплейный кусок трейлера из магазина",
    "udemo.note.label": "Заметка Resume",
    "udemo.note.placeholder": "Контекст сюжета, последняя глава, что угодно полезное…",
    "udemo.ctrl.label": "Управление",
    "udemo.ctrl.placeholder": "LT — прицел · RT — выстрел · любое назначение",
    "demo.nolang": "У этой игры нет украинского, поэтому названия на английском — как в самой игре.",
    "s.play": "Играть", "s.last": "Запуск", "s.played": "Наиграно", "s.story": "Сюжет", "s.full": "На 100%", "s.h": "ч",
    "rec.kicker": "Твой геймплей", "rec.h2": "На фоне можешь быть ты.",
    "rec.p": "Steam и так записывает твою игру в фоне. Continue? вырезает чистый кусок <b>твоего</b> геймплея — без меню, загрузок и паузы — и крутит его за логотипом. God of War и TEKKEN здесь — настоящие сессии автора.",
    "rec.n1": "Сам выбирает моменты с действием, пропускает меню и экраны загрузки.",
    "rec.n2": "Записи ещё нет? Берётся лучший геймплейный кусок трейлера.",
    "rec.n3": "Для каждой игры можно выбрать трейлер Steam, локальную запись, трейлер YouTube с согласием или картинку.",
    "rec.note": "Continue? никогда не запускает игры в фоне: прогресс берётся из вашего локального сохранения только для чтения, а анимированный фон — из вашей записи Steam Game Recording или трейлера игры в Steam.",
    "rec.you": "твой геймплей",
    "feat.h2": "Чтобы хотелось играть.",
    "feat.p": "Помнишь титульные экраны из детства — музыка, движение, обещание приключения? Это чувство — для каждой игры в библиотеке.",
    "f1.t": "Где остановился", "f1.p": "Прямо из файла сохранения, без интернета, на самой Деке: глава, локация — а если игра это хранит, то и текст текущего задания.",
    "f2.t": "Факты, которые важны", "f2.p": "Найденные тотемы, надетые амулеты, кто ещё жив. У каждого факта свой тихий белый значок.",
    "f3.t": "Живая главная", "f3.p": "Выбранная игра оживает и на главной Steam: её геймплей, логотип, музыка.",
    "f4.t": "Steam Deck и Windows Big Picture", "f4.p": "Обе платформы выходят вместе в v0.3.0: плагин Decky для Steam Deck и чистая лёгкая служба Windows для Steam Big Picture.",
    "f5.t": "Три настоящих пресета", "f5.p": "Лёгкий и Сбалансированный ограничивают видео 720p; Максимум — 1080p. Кэш от 1 до 64 ГБ выбирается отдельно.",
    "f6.t": "На твоём языке", "f6.p": "Названия берутся из файлов самой игры — на языке твоего Steam. Это настоящая строка из Nine Sols — сначала на твоём языке:",
    "chips.h": "И мелочи",
    "c1": "Время сюжета и на 100% (HowLongToBeat) в строке «Играть»", "c2": "Оценка ProtonDB на обложках и странице игры",
    "c3": "Отдельный источник фона для игры", "c4": "Обезличенный предпросмотр отчёта и ZIP",
    "c5": "Достижения X / Y читаются локально — без веб-API и публичного профиля", "c6": "Установленные игры первыми на главной",
    "c7": "Логотипы SteamGridDB и 4K-арт", "c8": "Ярлыки не из Steam тоже получают трейлеры и арт",
    "c9": "Описание игры из магазина Steam — на твоём языке", "c10": "Ограниченный кэш от 1 до 64 ГБ",
    "c11": "Музыка темы только после согласия", "c12": "Всё включается и выключается в меню ⋯", "c13": "Обновление ZIP релиза требует совпадающий SHA-256",
    "dev.deck": "Steam Deck (v0.3.0)", "dev.pc": "Windows Big Picture (v0.3.0)",
    "p.lite": "Лёгкий", "p.balanced": "Баланс", "p.max": "Максимум",
    "p.video": "Живой фон", "p.disk": "Лимит кэша", "p.scope": "Выбор фона", "p.power": "Правило воспроизведения",
    "pw.kicker": "Батарея", "pw.h2": "Измерено, а не угадано.",
    "pw.p": "Портативка живёт от батареи, поэтому мы меряем. Настоящий Steam Deck OLED от батареи: всё устройство (экран, Wi-Fi, звук), среднее за 45 секунд, яркость 13 %. Часы — сколько продержится полная батарея 50 Вт·ч на этом экране.",
    "pw.r1": "Страница игры, неподвижная картинка", "pw.r2": "Страница игры, живой фон 1080p + музыка",
    "pw.r3": "Главная Steam без нашего видео", "pw.r4": "Главная Steam, живой фон + музыка",
    "pw.why": "Разница в замере — около 1,5 Вт на странице игры: примерно два часа полной батареи, если оставаться на этом экране. Видео на главной добавило 0,4 Вт, музыка не дала заметной разницы. Поэтому релиз 0.3.0 по умолчанию использует Лёгкий режим: кадр от батареи и без видео на главной.",
    "pw.m.h": "Поведение батареи в 0.3.0",
    "pw.m1": "<b>Лёгкий</b> — до 720p, видео страницы только от сети, без видео на главной, кадр от батареи.",
    "pw.m2": "<b>Сбалансированный</b> — до 720p, страница и главная двигаются от сети, кадр от батареи.",
    "pw.m3": "<b>Максимум</b> — до 1080p и видео везде, включая работу от батареи.",
    "pw.honest": "Измерено на Steam Deck OLED автора 6 октября 2026 автоматическим сценарием. Расчёт времени относится к показанному экрану и условиям этого замера.",
    "pw.unit": "Вт",
    "ag.kicker": "Сообщество", "ag.h2": "Добавь любимую игру — вместе со своим ИИ-агентом.",
    "ag.p": "Каждую игру в Continue? разбирает тот, кто её любит. Направь Claude Code, Codex или Gemini на <code>AGENTS.md</code>: он найдёт сейв, сравнит этапы, возьмёт названия из файлов игры и прогонит проверку. Ты смотришь результат, открываешь pull request — и твоя игра появляется у всех.",
    "ag.r1": "<b>Только доказанное.</b> Поле считается фактом, только если меняется между этапами сейва.",
    "ag.r2": "<b>Названия — только из файлов игры.</b> Не по памяти и не с вики.",
    "ag.r3": "<b>Golden-регрессионные тесты уже есть.</b> Эталоны меняются только явной командой обновления.",
    "ag.r4": "<b>Значки по промптам.</b> Готовые промпты для ChatGPT или Gemini — белые, плоские, по референсу.",
    "ag.cta1": "Читать гайд", "ag.cta2": "Discord — скоро",
    "pr.h": "Доказано — или не попадает.",
    "pr.p": "Даже в ранних разборах самого автора бывали поля, которые выглядели правильно, но никогда не менялись. Теперь проверка отсеивает их сама. Настоящие случаи:",
    "pr.ok": "Nine Sols — смерти 0 → 201; уровень, печати и нефриты растут на 5 сейвах", "pr.okv": "доказано",
    "pr.no1": "Счётчик, который в каждом сейве был 0", "pr.nov1": "отклонено: не меняется",
    "pr.no2": "Названия глав, написанные по памяти", "pr.nov2": "отклонено: нет в файлах игры",
    "pr.no3": "«Гусенички x / 46» с итогом из вики", "pr.nov3": "отклонено: итоги — из данных игры",
    "in.kicker": "Установка и загрузка", "in.h2": "Попробуй Continue? v0.3.0.", "in.soon": "v0.3.0", "in.d.dl": "Скачать Deck ZIP (v0.3.0)", "in.p.dl": "Скачать PC ZIP (v0.3.0)", "in.release": "Заметки релиза v0.3.0",
    "in.deck": "Steam Deck", "in.d1": "Установи <b>Decky Loader</b> в Gaming Mode.", "in.d2": "В настройках Decky включи <b>Общее → Режим разработчика</b>, затем открой <b>Разработчик → Установить плагин из ZIP файла</b> и выбери <code>continue-deck-0.3.0.zip</code> (или вставь прямую ссылку в <b>Установить плагин из URL</b>).", "in.d3": "Проверь Continue в списке плагинов Decky, при необходимости перезапусти Steam и открой игру.",
    "in.dopt": "Проверено на Steam Deck OLED со SteamOS Stable. Читает сейвы офлайн.",
    "in.pc": "Windows Big Picture", "in.p1": "Скачай <code>continue-pc-0.3.0.zip</code> и распакуй в любую папку (права администратора не требуются).", "in.p2": "Запусти <code>setup.cmd</code>. Если Python 3.10+ нет, установщик безопасно скачает официальный embeddable Python в профиль пользователя.", "in.p3": "Подтверди локальный порт отладки Steam, перезапусти Steam и перейди в режим Big Picture.",
    "in.popt": "Как это устроено под капотом:",
    "up.t": "Обновления Деки и ПК с контрольной суммой.", "up.p": "Continue? ежедневно ищет ZIP релиза с совпадающим SHA-256. Ошибка проверки не ломает установленную версию.",
    "cl.kicker": "Что нового", "cl.preview": "релиз 0.3.0", "cl.020v": "0.3.0", "cl.020": "<li><b>38 встроенных читателей сейвов</b> (+14 новых: Death Stranding DC, SILENT HILL f, Crash Bandicoot, Dispatch, Balatro, Ghost of Tsushima, Hades I/II, Cyberpunk 2077, Cult of the Lamb, Stardew Valley, Dead Cells, Celeste, Fran Bow)</li><li><b>Адаптивные темы и универсальные карточки</b>: палитра под арт каждой игры (WCAG ≥ 5.0:1), офлайн-достижения, скриншоты, клипы и живой темп HLTB (<code>11.4 / 18 ч · 63%</code>)</li><li><b>Non-Steam магазины, эмуляторы и живые трофеи во время игры</b> (RPCS3/shadPS4/Trophy Packs/RetroAchievements) + шифрованный 2048-бит DH Wi-Fi LAN sync</li><li><b>Плавный запуск в стиле PS5 (Windows ПК, опционально)</b>: бесшовный переход из живого фона карточки прямо в окно игры</li><li><b>Пакеты Deck + ПК, поддержка Windows OneDrive и GVAS в 25×–64× быстрее</b>: воспроизводимые ZIP с SHA-256 и установщик Steam Deck в 1 команду</li>", "cl.015v": "0.1.5 · 24 ноября 2026", "cl.015": "<li>Добавлена <b>Sally Face</b> (23-й публичный читатель): эпизод, текущая цель, предметы в кармане со значками и оставшиеся достижения эпизода</li><li>Обновлён <b>SILENT HILL 2</b>: состояние (здоровье, напитки, шприцы), арсенал и патроны, предметы в кармане со значками, странные фото и отголоски прошлого</li><li>Обновлён <b>God of War Ragnarök</b>: точный счётчик Воронов Одина из журнала, ряд «Просьбы Девяти миров» и «Сундуки Норн» со значками</li><li>Тематическое оформление карточек для Deck и ПК: декоративные полосы игр, акцентная кнопка «Играть» и векторный луч фонарика для Alan Wake</li><li>Глифы кнопок контроллера Kenney (CC0) и локальные записи геймплея Steam (HEVC → AVC) в Windows Big Picture</li>", "cl.014v": "0.1.4 · 16 октября 2026", "cl.014": "<li>Музыка темы играет ровно одной дорожкой — без наложения и двоения</li><li>Музыка ставится на паузу при запуске игры или сне и продолжается при возврате</li><li>Громкость и «Без музыки» в быстрых настройках сразу применяются к уже играющему треку</li><li>Возвращены значки и портреты фактов для игр</li><li>Выбор лимита кэша фонов расширен до 64 ГБ</li><li>Выбор стиля значков кнопок контроллера для Big Picture</li><li>Первый тестовый пакет для Windows Big Picture (<code>continue-pc-0.1.4-r19.zip</code>) рядом с версией для Steam Deck</li>",
    "cl.1v": "0.1.0 · октябрь 2026", "cl.1": "<li>Самодостаточный Decky ZIP для установки</li><li>22 публичных читателя с golden-регрессией</li><li>Живой фон на странице игры и главной Steam</li>",
    "cl.2v": "Диагностика тестера", "cl.2": "<li>Просмотр обезличенного JSON до сохранения</li><li>ZIP прикладывается к шаблону Issue для альфы</li>",
    "cl.3v": "Безопасный релиз", "cl.3": "<li>Для обновления нужны ZIP релиза и совпадающий SHA-256</li><li>Устанавливает Decky; ошибка проверки не ломает текущую версию</li>",
    "faq.kicker": "Полезно знать", "faq.h2": "Примечания и нюансы.",
    "q1": "Куда пропали подсказки кнопок Steam?",
    "a1": "Continue? умеет прятать нижнюю полосу подсказок Steam, чтобы странице игры было больше места. Кнопки делают то же, что и раньше, — пропадают только напоминания. Впервые с Декой? Оставь подсказки включёнными (один переключатель в меню ⋯), пока не привыкнешь к кнопкам.",
    "q2": "Может ли он сломать мои сейвы?",
    "a2": "Нет. Сейвы только читаются — копируются и разбираются, никогда не записываются. Файлов и процессов игр Continue? тоже не касается.",
    "q3": "Steam обновился, и что-то выглядит не так.",
    "a3": "Continue? живёт внутри интерфейса Steam, а Valve иногда его меняет. После обновления плагин сам подключается заново; если что-то всё же пропало — выйдет обновление Continue?. В каждом релизе указана версия Steam, на которой проверено.",
    "q4": "Моей игры нет. Что я получу?",
    "a4": "Всё равно много: живой фон, музыку темы, время в игре, достижения, HowLongToBeat и ProtonDB. «Где остановился» и факты требуют разбора сейва. Скинь 2 или 3 сейва в <a href=\"https://github.com/Alexsander720/continue/discussions\" target=\"_blank\" rel=\"noopener\">GitHub Discussions</a> или добавь читатель со своим ИИ-агентом.",
    "q5": "Нужен ли интернет?",
    "a5": "Чтение сейвов — полностью офлайн. Описания, трейлеры, HowLongToBeat и ProtonDB загружаются один раз и кэшируются.",
    "q6": "Почему нет моего языка?",
    "a6": "Названия берутся из самой игры: если в игре есть твой язык — Continue? его использует; если нет — покажет английский игры. Интерфейс переводит сообщество.",
    "sup.kicker": "Поддержать", "sup.h2": "Бесплатно. Навсегда.",
    "sup.p": "Continue? ничего не стоит и не будет. Если он вернул тебе желание поиграть — можно помочь проекту жить: каждый донат идёт в разработку и в подписку на ИИ, с которым он строится.",
    "sup.mono": "Банка monobank", "sup.mono.p": "Карты любой страны, Apple Pay, Google Pay.", "sup.mono.b": "Открыть банку", "sup.card": "Карта банки",
    "sup.pp": "PayPal", "sup.pp.p": "Отправляй на этот адрес — нажми, чтобы скопировать.",
    "sup.cr": "Крипта · USDT", "sup.cr.p": "TRC20 (Tron) или BEP20 (BNB Smart Chain). Нажми, чтобы скопировать, или сканируй.",
    "sup.soon": "скоро", "sup.copied": "Скопировано", "sup.qr": "QR",
    "sup.deck": "Тестируешь альфу? Открой Continue? → «Собрать отчёт для разработчика», проверь данные и приложи ZIP к шаблону Issue.",
    "foot.made": "Сделано в Украине, автор —", "foot.lic": "Код: GPL-3.0",
    "foot.security": "Политика безопасности",
    "foot.legal": "Названия, логотипы, музыка и видео игр принадлежат их владельцам. Проект не связан с Valve.",
    // v0.1.6 first-impression pass: Discussions CTA, Before/After toggle, Graveyard Keeper 2, FAQ q7
    "hero.discuss": "Скинуть сейвы / попросить игру",
    "view.group": "Сравнить с обычным Steam",
    "view.stock": "Обычный Steam",
    "view.note.stock": "<b>Обычный Steam:</b> неподвижная шапка и кнопка «Играть». Где ты остановился, не видно.",
    "view.note.continue": "<b>С Continue?:</b> геймплей за логотипом и место, где ты остановился, прочитанное из сейва.",
    "st.t1": "Активность",
    "st.t2": "Твои вещи",
    "st.t3": "Сообщество",
    "st.t4": "Об игре",
    "st.c1": "Новости",
    "st.c2": "Друзья",
    "st.c3": "Достижения",
    "cat.community": "читатель от сообщества",
    "gk2.day": "День",
    "gk2.grave": "Качество кладбища",
    "gk2.church": "Качество церкви",
    "gk2.happy": "Счастье",
    "cl.017v": "0.1.7",
    "cl.017": "<li>Ещё четыре языка интерфейса: немецкий, испанский, бразильский португальский и упрощённый китайский (всего 7, берётся из языка Steam)</li><li><b>Hogwarts Legacy</b> теперь показывает, где ты и какое задание отслеживаешь; <b>Inscryption</b> показывает текущий регион Kaycee's Mod</li><li>Названия в <b>Slay the Spire</b> переведены на все 7 языков (раньше были только на русском)</li><li>Поддерживаемая игра без сейва показывает короткую подсказку вместо пустой карточки, а медленный сейв больше не тормозит страницу игры</li><li>Все 24 читателя сейвов защищены от битых и обрезанных файлов; для Windows добавлен <code>diagnose.ps1</code> только для чтения для отчётов о багах</li>",
    "cl.016v": "0.1.6",
    "cl.016": "<li>Исправлены пустые карточки в Decky 3.3.1: во встроенном Python у Decky нет модуля xml, и один импорт ломал все карточки</li><li>Читатели сейвов на Деке работают в песочнице bubblewrap: только чтение папок с сейвами этой игры, без сети, тайм-аут 10 секунд</li><li>Добавлена <b>Graveyard Keeper 2</b> (24-й публичный читатель), первый читатель от сообщества, автор @Guacam-Ole: день, качество кладбища, качество церкви, счастье</li><li>Исправление для десктопного Linux, тоже от @Guacam-Ole</li>",
    "q7": "Демо показывает живой прогресс?",
    "a7": "Нет. Каждая карточка демо это фиксированный снимок одного настоящего сейва, автора или из сообщества, а источник подписан под экраном. Вид «Обычный Steam» это нарисованная иллюстрация обычной страницы игры, а не скриншот. Поля читателей закреплены EN/UK/RU golden-тестами, когда есть исследовательский сейв. У игр с пометкой «нет фикстуры» пока нет публичного тестового сейва в репозитории.",
    // v0.3.0 showcase
    "nav.v020": "v0.3.0",
    "nav.desktop": "Обычный Steam",
    "desktop.kicker": "Новое в версии 0.3.0",
    "desktop.h2": "Обычный Steam",
    "desktop.p": "На странице игры в обычном Steam показаны место сохранения и видимые факты карточки, оценки HowLongToBeat и размер диска рядом с запуском, а в библиотеке — фильтр дисков.",
    "desktop.caption.page": "Пример страницы игры · Steam на русском языке",
    "desktop.caption.drives": "Фильтры дисков в библиотеке обычного Steam",
    "desktop.alt.page": "Страница игры в Steam с местом остановки, фактами карточки и панелью запуска",
    "desktop.alt.drives": "Библиотека Steam с фильтрами Все, C: и E:",
    "desktop.card.h": "Настройки",
    "desktop.card.p": "Для страницы ПК, видео без звука и фильтра дисков предусмотрены отдельные переключатели в настройках ПК. Страница и фильтр включены по умолчанию; видео зависит от живых фонов, пресета и питания.",
    "v020.kicker": "Релиз v0.3.0",
    "v020.h2": "Что нового в v0.3.0",
    "v020.p": "38 встроенных ридеров, адаптивные карточки и темп сюжета HLTB, Плавный запуск, Non-Steam и эмуляторы, живые трофеи во время игры, шифрованный Wi-Fi LAN Sync и конструктор карточек — попробуй ниже.",
    "v020.f1.t": "Конструктор карточек",
    "v020.f1.p": "Включай и выключай факты, переставляй ↑ / ↓, добавляй счётчики +1 / −1 (попытки на босса) — всё сохраняется в <code>card_layout.py</code>. Попробуй в карточке демо выше.",
    "v020.f1.chapter": "Глава",
    "v020.f1.gold": "Золото",
    "v020.f1.boss": "Попытки на босса",
    "v020.f2.t": "Читатели Community JSON",
    "v020.f2.p": "Положи безопасный декларативный JSON-файл — Python не запускается. Рантайм сам разрешает JSONPath и строит карточку. Нулевая поверхность атаки для контрибьюторов.",
    "v020.f3.t": "Режим SFW (18+)",
    "v020.f3.p": "Игры с пометкой 18+ в Steam показывают статичный баннер из магазина вместо живого видео, сохраняя чистый вид на общих экранах.",
    "v020.f4.t": "Рейтинговая карточка TEKKEN 8",
    "v020.f4.p": "Выключена по умолчанию — никаких сетевых запросов, пока не включишь. После включения берёт ранг через Wavu Wank API.",
    "v020.f4.viz": "выключена по умолч.",
    "v020.f5.t": "Источник видео",
    "v020.f5.p": "Continue? никогда не запускает игры в фоне. Анимированный фон — это твоя запись Steam Game Recording или трейлер игры из Steam.",
    "v020.f5.rec": "ЗАПИСЬ",
    "v020.f5.or": "или",
    "v020.f5.trailer": "трейлер из магазина",
    "v020.f6.t": "Живые трофеи во время игры и модалка",
    "v020.f6.p": "Читает RPCS3 (TROPUSR.DAT), shadPS4 (TROP.XML), локальные Trophy Packs и opt-in RetroAchievements. Показывает живые тосты поверх игры на Steam Deck и Windows PC с родным звуком Steam.",
    "v020.f6.btn": "Получить трофей",
    "v020.f6.hdr": "ТРОФЕЙ ПОЛУЧЕН",
    "v020.f6.sample": "Охотник за реликвиями",
    "v020.f6.grade.gold": "ЗОЛОТО",
    "v020.f6.grade.silver": "СЕРЕБРО",
    "v020.f6.grade.plat": "ПЛАТИНА",
    "v020.f7.t": "Non-Steam магазины и эмуляторы",
    "v020.f7.p": "Автоматически подхватывает Epic, GOG, Heroic и Lutris для всех 38 встроенных ридеров, парсит Sony PARAM.SFO (RPCS3/shadPS4/PPSSPP) и даёт встроенный линкер плюс слот своей папки.",
    "v020.f7.readers": "38 ридеров",
    "v020.f7.custom": "Свой",
    "v020.f8.t": "Шифрованный Wi-Fi Sync и память сессии",
    "v020.f8.p": "Поиск в Wi-Fi в 1 клик + шифрованная DH/PBKDF2 PIN-синхронизация между ПК и Deck, сводка прошлой сессии, офлайн-шпаргалка управления из Steam Input .vdf и прогресс следующей ачивки.",
    "v020.f8.delta": "Прошлая сессия: +1 ч 25 мин · +2 достижения",
    "v020.f8.ctl": "Steam Input: A Прыжок · LB Парирование · RB Уклонение",
    "v020.f8.scan": "Поиск в Wi-Fi",
    "v020.f9.t": "Адаптивные карточки и плавный запуск",
    "v020.f9.p": "Каждая игра получает палитру под свой арт (WCAG ≥ 5.0:1), иконные плитки офлайн-достижений и клипов, живой темп HLTB и опциональный плавный запуск в стиле PS5 на Windows Big Picture.",
    "v020.f9.radar": "Палитра арта: WCAG ≥ 5.0:1 · живой акцент",
    "v020.f9.pace": "Сюжет ~11.4 / 18 ч (63%)",
    "v020.f9.auto": "Адаптивный UI",
    "v020.f9.backup": "Темп HLTB",
    "v020.f9.curtain": "Плавный запуск",
    "cust.toggle": "Показать / скрыть",
    "cust.up": "Вверх",
    "cust.down": "Вниз",
    "cust.counter.dec": "−1",
    "cust.counter.inc": "+1",
    "json.copy": "Копировать",
    "json.copied": "Скопировано!",
    "sfw.label": "Режим SFW",
  },
};

// Ролик-тур (index.html?reel=1&lang=en): подписи сцен
const REEL_TXT = {
  en: {
    tag: "Your games remember where you left off.",
    k1: "Where you left off", t1: "Read straight from your save — offline, on the Deck itself.",
    k2: "Proven facts", t2: "Only what really changes between saves. Even who is still alive.",
    k3: "In your language", t3: "Names come from the game's own files.",
    k4: "Your gameplay", t4: "Your own play, recorded by Steam, becomes the background.",
    k5: "Alpha diagnostics", t5: "Review the sanitized report before saving its ZIP.",
    end: "Free · open source · v0.3.0",
  },
  uk: {
    tag: "Твої ігри пам'ятають, де ти зупинився.",
    k1: "Де зупинився", t1: "Просто з файлу збереження — без інтернету, на самій Деці.",
    k2: "Доведені факти", t2: "Лише те, що справді змінюється між сейвами. Навіть хто ще живий.",
    k3: "Твоєю мовою", t3: "Назви — з файлів самої гри.",
    k4: "Твій геймплей", t4: "Твоя власна гра, записана Steam, стає фоном.",
    k5: "Діагностика альфи", t5: "Перевір знеособлений звіт перед збереженням ZIP.",
    end: "Безкоштовно · відкритий код · v0.3.0",
  },
  ru: {
    tag: "Твои игры помнят, где ты остановился.",
    k1: "Где остановился", t1: "Прямо из файла сохранения — без интернета, на самой Деке.",
    k2: "Доказанные факты", t2: "Только то, что правда меняется между сейвами. Даже кто ещё жив.",
    k3: "На твоём языке", t3: "Названия — из файлов самой игры.",
    k4: "Твой геймплей", t4: "Твоя собственная игра, записанная Steam, становится фоном.",
    k5: "Диагностика альфы", t5: "Проверь обезличенный отчёт перед сохранением ZIP.",
    end: "Бесплатно · открытый код · v0.3.0",
  },
};
