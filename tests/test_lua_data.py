"""The maintainer tools that take tables out of the scripts and texts of a game."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import lua_data  # noqa: E402
from supergiant_tables import Game, calm, sentence, words  # noqa: E402


class Lua(unittest.TestCase):
    def read(self, source):
        return lua_data.parse(source)

    def test_values(self):
        self.assertEqual(self.read('''
            Name = { "a", 'b\\'c', [[ long ]], 5, 0x10, -2.5, true, false, nil, key = 3; ["Other Key"] = {}, [7] = 1 + 2 * 3, }
        '''), {"Name": {1: "a", 2: "b'c", 3: " long ", 4: 5, 5: 16, 6: -2.5, 7: True, 8: False, 9: None, "key": 3, "Other Key": {}, 7: 9}})

    def test_what_is_not_data_keeps_its_source(self):
        table = self.read('A = { x = Color.Red, y = Make( 1, { 2 } ), z = B .. "s", n = not C }\nlocal D = A.x')
        self.assertEqual(table["A"], {"x": "Color.Red", "y": "Make( 1, { 2 } )", "z": 'B .. "s"', "n": "not C"})
        self.assertTrue(all(isinstance(value, lua_data.Code) for value in table["A"].values()))
        self.assertIsInstance(table["D"], lua_data.Code)

    def test_functions_and_comments_are_skipped(self):
        self.assertEqual(self.read('''
            --[[ Old = 1
            ]]
            function Do( a )
                if a then Inner = 1 end
                for i = 1, 2 do while true do repeat Inner = 2 until a end end
                return function() Inner = 3 end
            end
            -- Skipped = 1
            Table = { Act = function() Inner = 4 end, Last = 5 }
            if Debug then Inner = 6 end
            After = 7
        ''').keys(), {"Table", "After"})

    def test_tables_that_are_put_together(self):
        table = self.read('''
            Set.Good = { a = { 1 }, b = 2 }
            Set.Bad = {}
            All = All or {}
            OverwriteTableKeys( All, Set.Good )
            OverwriteTableKeys( All, { b = 3 } )
            All = All or { lost = true }
        ''')
        self.assertEqual(table["All"], {"a": {1: 1}, "b": 3})
        with self.assertRaises(ValueError):
            self.read("OverwriteTableKeys( All, Unknown )")

    def test_a_table_that_refuses_the_same_key_twice(self):
        table = self.read("Set = {} Set.F = { a = 1 } All = {} AddTableKeysCheckDupes( All, Set.F ) AddTableKeysCheckDupes( All, { b = 2 } )")
        self.assertEqual(table["All"], {"a": 1, "b": 2})
        with self.assertRaises(ValueError):
            self.read("All = { a = 1 } AddTableKeysCheckDupes( All, { a = 2 } )")

    def test_a_broken_script_is_not_read_in_part(self):
        for source in ("A = { 1, ", "A = {} }{ @", "function f() ", "A = )"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.read(source)

    def test_listed(self):
        self.assertEqual(lua_data.listed({1: "a", 3: "c", "x": 1, 2: "b"}), ["a", "b", "c"])


class Texts(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.game = Path(folder.name)
        self.write("Scripts/Rooms.lua", '''Rooms = { Base = { Text = "Region" }, A = { InheritFrom = { "Base" } }, B = { InheritFrom = { "A" }, Text = "Own" },
            E = { InheritFrom = { "B" } } }
            Rooms.C = { Name = "Region" }''')
        self.text("en", 'Region" DisplayName = "{!Icons.X} {#Bold}THE OLD TOWER{#Prev}', 'Lost" DisplayName = "Lost in [towers]{$Rooms.C.Name}, by the KNIGHTS of X',
                  'Linked" DisplayName = "near {$Keywords.Region}\\nand {$Rooms.C.Name}', 'Number" DisplayName = "room {$Run.Depth}',
                  'Child" InheritFrom = "Region', 'Broken" DisplayName = "{$Rooms.Base.Text')
        self.text("ru", 'Region" DisplayName = "СТАРАЯ БАШНЯ', 'Lost" DisplayName = "Погиб в{#Bold}БАШНЕ', 'Number" DisplayName = "зал {$Run.Depth}')

    def write(self, name, text):
        path = self.game / "Content" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8-sig"))

    def text(self, language, *rows):
        entries = []
        for row in rows:
            ident, rest = row.split('" ', 1)
            entries.append('  {\n    Id = "%s"\n    %s"\n  }\n' % (ident, rest))
        self.write(f"Game/Text/{language}/HelpText.{language}.sjson", "{\n  Texts = [\n" + "".join(entries) + "  ]\n}\n")

    def test_names_without_the_markup(self):
        game = Game(self.game, ["Rooms.lua"], ["HelpText"])
        self.assertEqual({key: game.name("Region")[key] for key in ("en", "ru", "uk", "de")},
                         {"en": "The Old Tower", "ru": "Старая Башня", "uk": "The Old Tower", "de": "The Old Tower"})
        self.assertEqual(game.name("Lost")["en"], "Lost in towers, by the Knights of X")
        self.assertEqual(game.name("Lost")["ru"], "Погиб в Башне")
        self.assertEqual(game.name("Linked")["ru"], "Near Старая Башня and Старая Башня")
        self.assertEqual(game.name("Child")["ru"], "The Old Tower")
        self.assertEqual(game.name("Number", number="Run.Depth")["ru"], "зал {n}")
        for ident in ("Broken", "Nothing", "Number"):
            with self.subTest(ident=ident), self.assertRaises((KeyError, ValueError)):
                game.name(ident)

    def test_a_name_inside_of_a_line(self):
        said = words("Slain!", "Убит!", "Поразка", "Sieg!", "¡Victoria!", "Vitória!", "胜利！")
        self.assertEqual(list(sentence(said).values()), ["slain", "убит", "поразка", "sieg", "victoria", "vitória", "胜利"])
        self.assertEqual(sentence(said, noun=True)["de"], "Sieg")

    def test_capitals(self):
        self.assertEqual([calm(text) for text in ("RANK III", "Aspect of ZAGREUS", "DIE WIEGE DES LEBENS", "A B")],
                         ["Rank III", "Aspect of Zagreus", "Die Wiege Des Lebens", "A B"])

    def test_a_field_that_a_room_has_from_its_parents(self):
        game = Game(self.game, ["Rooms.lua"], ["HelpText"])
        self.assertEqual([game.field("Rooms." + path) for path in ("C.Name", "E.Text", "A.Text", "A.Name", "A.Other")],
                         ["Region", "Own", "Region", "A", None])

    def test_inheritance_and_sources(self):
        game = Game(self.game, ["Rooms.lua"], ["HelpText"])
        rooms = game.table("Rooms")
        self.assertEqual([game.inherited(rooms, room, "Text") for room in ("A", "B", "D")], ["Region", "Own", None])
        with self.assertRaises(KeyError):
            game.table("Rooms.Z")
        source = game.source()
        self.assertEqual(set(source["files"]), {"Content/Scripts/Rooms.lua", "Content/Game/Text/en/HelpText.en.sjson", "Content/Game/Text/ru/HelpText.ru.sjson"})
        self.assertTrue(all(len(digest) == 64 for digest in source["files"].values()))
        self.assertEqual(set(source["fallbacks"]), {"uk", "de", "es", "pt-br", "zh-cn"})


if __name__ == "__main__":
    unittest.main()
