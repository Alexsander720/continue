"""Names, quests and totals of Stardew Valley, read from the files of the game without running it.

    python games/stardew_valley/tables.py "<Steam library>/steamapps/common/Stardew Valley"

writes plugin/py_modules/ddsaves/data/stardew_valley.json from Content/Data (objects, recipes, villagers, quests) and
Content/Strings (six languages; there is no Ukrainian: names stay English, common words are ours). Which objects belong to a
collection is the rule of the game itself: CollectionsPage, Utility.getFarmerItemsShippedPercent and its neighbours.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import xnb  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LANGUAGES = {"en": "", "ru": ".ru-RU", "de": ".de-DE", "es": ".es-ES", "pt-br": ".pt-BR", "zh-cn": ".zh-CN"}

# The data classes of StardewValley.GameData.dll with their fields in the order they are written. A field without a type is
# text, a list or another class.
CLASSES = """
ObjectData: Name DisplayName Description Type Category:int Price:int Texture SpriteIndex:int ColorOverlayFromNextIndex:bool Edibility:int IsDrink:bool Buffs GeodeDropsDefaultItems:bool GeodeDrops ArtifactSpotChances CanBeGivenAsGift:bool CanBeTrashed:bool ExcludeFromFishingCollection:bool ExcludeFromShippingCollection:bool ExcludeFromRandomSale:bool ContextTags CustomFields
ObjectBuffData: Id BuffId IconTexture IconSpriteIndex:int Duration:int IsDebuff:bool GlowColor CustomAttributes CustomFields
BuffAttributesData: CombatLevel:float FarmingLevel:float FishingLevel:float MiningLevel:float LuckLevel:float ForagingLevel:float MaxStamina:float MagneticRadius:float Speed:float Defense:float Attack:float AttackMultiplier:float Immunity:float KnockbackMultiplier:float WeaponSpeedMultiplier:float CriticalChanceMultiplier:float CriticalPowerMultiplier:float WeaponPrecisionMultiplier:float
ObjectGeodeDropData < GenericSpawnItemDataWithCondition: Chance:double SetFlagOnPickup Precedence:int
GenericSpawnItemDataWithCondition < GenericSpawnItemData: Condition
GenericSpawnItemData: Id ItemId RandomItemId MaxItems:int? MinStack:int MaxStack:int Quality:int ObjectInternalName ObjectDisplayName ObjectColor ToolUpgradeLevel:int IsRecipe:bool StackModifiers StackModifierMode:enum QualityModifiers QualityModifierMode:enum ModData PerItemCondition
QuantityModifier: Id Condition Modification:enum Amount:float RandomAmount
CharacterData: DisplayName BirthSeason:enum? BirthDay:int HomeRegion Language:enum Gender:enum Age:enum Manner:enum SocialAnxiety:enum Optimism:enum IsDarkSkinned:bool CanBeRomanced:bool LoveInterest Calendar:enum SocialTab:enum CanSocialize CanReceiveGifts:bool CanGreetNearbyCharacters:bool CanCommentOnPurchasedShopItems:bool? CanVisitIsland IntroductionsQuest:bool? ItemDeliveryQuests PerfectionScore:bool EndSlideShow:enum SpouseAdopts SpouseWantsChildren SpouseGiftJealousy SpouseGiftJealousyFriendshipChange:int SpouseRoom SpousePatio SpouseFloors SpouseWallpapers DumpsterDiveFriendshipEffect:int DumpsterDiveEmote:int? FriendsAndFamily FlowerDanceCanDance:bool? WinterStarGifts WinterStarParticipant UnlockConditions SpawnIfMissing:bool Home TextureName Appearance MugShotSourceRect:Rectangle? Size:Point Breather:bool BreathChestRect:Rectangle? BreathChestPosition:Point? Shadow EmoteOffset:Point ShakePortraits KissSpriteIndex:int KissSpriteFacingRight:bool HiddenProfileEmoteSound HiddenProfileEmoteDuration:int HiddenProfileEmoteStartFrame:int HiddenProfileEmoteFrameCount:int HiddenProfileEmoteFrameDuration:float FormerCharacterNames FestivalVanillaActorIndex:int CustomFields
CharacterHomeData: Id Condition Location Tile:Point Direction
CharacterShadowData: Visible:bool Offset:Point Scale:float
CharacterSpousePatioData: MapAsset MapSourceRect:Rectangle SpriteAnimationFrames SpriteAnimationPixelOffset:Point
CharacterSpouseRoomData: MapAsset MapSourceRect:Rectangle
CharacterAppearanceData: Id Condition Season:enum? Indoors:bool Outdoors:bool Portrait Sprite IsIslandAttire:bool Precedence:int Weight:int
"""

CODE = "Strings/StringsFromCSFiles"
SEASONS = ("Utility.cs.5680", "Utility.cs.5681", "Utility.cs.5682", "Utility.cs.5683")
# our word -> where the game has it, and the same in Ukrainian
WORDS = {
    "date": (CODE, "Utility.cs.5678", "День {0}, {1}, рік {2}"),
    "first_night": (CODE, "Utility.cs.5677", "Перша ніч"),
    "mines": ("Strings/Locations", "MineCart_Destination_Mines", "Шахта"),
    "community_center": (CODE, "MapPage.cs.11117", "Громадський центр"),
    "skills": ("Strings/UI", "GameMenu_Skills", "Навички"),
    "farming": (CODE, "SkillsPage.cs.11604", "Землеробство"),
    "mining": (CODE, "SkillsPage.cs.11605", "Гірнича справа"),
    "foraging": (CODE, "SkillsPage.cs.11606", "Збиральництво"),
    "fishing": (CODE, "SkillsPage.cs.11607", "Риболовля"),
    "combat": (CODE, "SkillsPage.cs.11608", "Бойові навички"),
    "collections": ("Strings/UI", "GameMenu_Collections", "Колекції"),
    "shipped": ("Strings/UI", "Collections_Shipped", "Відправлені товари"),
    "fish": ("Strings/UI", "Collections_Fish", "Риба"),
    "artifacts": ("Strings/UI", "Collections_Artifacts", "Артефакти"),
    "minerals": ("Strings/UI", "Collections_Minerals", "Мінерали"),
    "cooking": ("Strings/UI", "Collections_Cooking", "Кулінарія"),
    "crafting": ("Strings/UI", "GameMenu_Crafting", "Виготовлення"),
    "friends": ("Strings/UI", "PT_GreatFriends", "Найкращі друзі"),
    "stardrops": ("Strings/Objects", "Stardrop_Name", None),
    "greeted": (CODE, "SocializeQuest.cs.13802", None),
    "slain": (CODE, "SlayMonsterQuest.cs.13770", None),
    "return_to": ("Strings/Quests", "ObjectiveReturnToNPC", None),
}
UKRAINIAN_SEASONS = ("весна", "літо", "осінь", "зима")
# The game has this name only inside sentences ("Reach level 100 in the Skull Cavern"), in Russian in another case.
SKULL_CAVERN = {"en": "Skull Cavern", "ru": "Пещера Черепа", "uk": "Skull Cavern", "de": "Schädelhöhle", "es": "Caverna Calavera",
                "pt-br": "Caverna da Caveira", "zh-cn": "骷髅洞穴"}

# Object.isPotentialBasicShipped: categories that never go to the shipping collection.
NOT_SHIPPED = {-999, -103, -102, -96, -74, -29, -24, -22, -21, -20, -19, -14, -12, -8, -7, -2, 0}


def classes(text: str) -> dict:
    found = {}
    for line in text.strip().splitlines():
        head, _, fields = line.partition(":")
        name, _, parent = (part.strip() for part in head.partition("<"))
        found[name] = (parent, [(field, kind or "object") for field, _, kind in (item.partition(":") for item in fields.split())])
    return found


def shipped(id: str, item: dict) -> bool:
    if item["Category"] in (-7, -2):
        return False
    return id == "433" or not (item["Type"] in ("Arch", "Fish", "Minerals", "Cooking") or item["Category"] in NOT_SHIPPED
                               or item["ExcludeFromShippingCollection"])


def build(load) -> dict:
    """`load(name, language)` returns the content of a file; the language is "" for files with one version."""
    def word(family, key, ukrainian=None):
        found = {code: load(family, code)[key] for code in LANGUAGES}
        # "Items Shipped (Farm & Forage)": the page explains in brackets what the tab is
        found = {code: re.split(r"\s*[\n(（:：]", text)[0] if key == "Collections_Shipped" else text for code, text in found.items()}
        return {**found, "uk": ukrainian or found["en"]}

    seasons = []
    for key, ukrainian in zip(SEASONS, UKRAINIAN_SEASONS):
        season = word(CODE, key, ukrainian)
        season["es"] = season["es"].lower()   # Utility.getDateStringFor does the same
        seasons.append(season)

    raw = {code: {id: text.split("/") for id, text in load("Data/Quests", code).items()} for code in LANGUAGES}
    quests, monsters, people = {}, set(), set()
    for id, fields in raw["en"].items():
        kind, title, _, objective, conditions = fields[:5]
        if title == "...":   # two notes of secret gifts: there is nothing to read in them
            continue
        quests[id] = {"title": {code: raw[code][id][1] for code in LANGUAGES}, "objective": {code: raw[code][id][3] for code in LANGUAGES}}
        if kind == "Monster":
            monsters.add(conditions.split(" ")[0].replace("_", " "))
        elif kind == "LostItem":
            people.add(conditions.split(" ")[0])
    names = {code: load("Data/Monsters", code) for code in LANGUAGES}

    objects, villagers = load("Data/Objects", ""), load("Data/Characters", "")
    recipes, blueprints = load("Data/CookingRecipes", ""), load("Data/CraftingRecipes", "")
    lists = {
        "shipped": [id for id, item in objects.items() if shipped(id, item)],
        "fish": [id for id, item in objects.items() if item["Type"] == "Fish" and not item["ExcludeFromFishingCollection"]],
        "artifacts": [id for id, item in objects.items() if item["Type"] == "Arch"],
        "minerals": [id for id, item in objects.items()
                     if item["Type"] == "Minerals" or item["Category"] == -2 and item["Type"] not in ("Arch", "Fish")],
        "cooking": {name: text.split("/")[2].split(" ")[0] for name, text in recipes.items()},
        "crafting": [name for name in blueprints if name != "Wedding Ring"],
        # Utility.getMaxedFriendshipPercent: eight hearts are the most a villager you may marry gives before the wedding
        "friends": {name: 250 * (8 if person["CanBeRomanced"] else 10) for name, person in villagers.items()
                    if person["PerfectionScore"] and (person["CanSocialize"] or "").upper() != "FALSE"},
    }
    return {
        "seasons": seasons,
        "word": {**{key: word(*source) for key, source in WORDS.items()}, "skull_cavern": SKULL_CAVERN},
        "quests": quests,
        "monsters": {name: {code: names[code][name].split("/")[14] for code in LANGUAGES} for name in sorted(monsters)},
        "people": {name: {code: load("Strings/NPCNames", code)[name] for code in LANGUAGES} for name in sorted(people)},
        "lists": lists,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "plugin/py_modules/ddsaves/data/stardew_valley.json")
    args = parser.parse_args()
    files, contents, known = {}, {}, classes(CLASSES)

    def load(name, language):
        path = f"Content/{name}{LANGUAGES.get(language, '')}.xnb"
        if path not in contents:
            raw = (args.game / path).read_bytes()
            files[path] = hashlib.sha256(raw).hexdigest()
            contents[path] = xnb.load(raw, known)
        return contents[path]
    table = build(load)
    table["_source"] = {"files": dict(sorted(files.items())), "fallbacks": {"uk": "en"}}
    args.output.write_bytes((json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    print({key: len(value) for key, value in table.items()}, {key: len(value) for key, value in table["lists"].items()})


if __name__ == "__main__":
    main()
