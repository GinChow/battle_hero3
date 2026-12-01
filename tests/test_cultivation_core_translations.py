"""2026-11-27 · Codex。校验骨架试玩的中文覆盖。

2026-12-01 · Claude：跟上 11-30 的宗门玩法——城堡按 cultivation-core 的 sect/faction.json 补丁合并后再核对（兵营只放凡人、去掉的建筑不要译名），
城堡建筑文案改由 gen.py 与 faction.json 同源写进 towns-chinese.json（不再有 castle-building-text.json），资源 9 种（加陨铁），“英雄候选”是正常用词。
"""
import json
import re
import unittest
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
ENGINE_CONFIG = ROOT / "engine/config"
CORE_MOD = ROOT / "mods/cultivation-core"
ARTIFACT_TRANSLATIONS = "config/translations/artifacts-chinese.json"
CREATURE_TRANSLATIONS = "config/translations/creatures-chinese.json"
MAP_TRANSLATIONS = "config/translations/maps-chinese.json"
TOWN_TRANSLATIONS = "config/translations/towns-chinese.json"
RESOURCE_TRANSLATIONS = "config/translations/resources-chinese.json"
CHINESE_MOD = Path.home() / "Library/Application Support/vcmi/Mods/chinese-translation"
CHINESE_GAME_TEXT = "config/vcmi-chinese/game.json"

# 原版物件重复 ID、方向变体和同一物件的备用名称键。
MAP_NAME_ALIASES = {
    "object.core.cursedGroundDUPLICATE.name": "object.core.cursedGround.name",
    "object.core.garrisonVertical.name": "object.core.garrisonHorizontal.name",
    "object.core.lakeDUPLICATE.name": "object.core.lake.name",
    "object.core.magicPlainsDUPLICATE.name": "object.core.magicPlains.name",
    "object.core.randomDwellingFaction.name": "object.core.randomDwelling.name",
    "object.core.randomDwellingLvl.name": "object.core.randomDwelling.name",
    "object.core.tradingPostDUPLICATE.name": "object.core.tradingPost.name",
    "object.core.treesDUPLICATE.name": "object.core.trees.name",
    "core.minename.0": "mapObject.core.mine.sawmill.name",
    "core.minename.1": "mapObject.core.mine.alchemistLab.name",
    "core.minename.2": "mapObject.core.mine.orePit.name",
    "core.minename.3": "mapObject.core.mine.sulfurDune.name",
    "core.minename.4": "mapObject.core.mine.crystalCavern.name",
    "core.minename.5": "mapObject.core.mine.gemPond.name",
    "core.minename.6": "mapObject.core.mine.goldMine.name",
    "core.minename.7": "object.core.abandonedMine.name",
    "mapObject.core.abandonedMine.mine.name": "object.core.abandonedMine.name",
    "mapObject.core.mine.abandoned.name": "object.core.abandonedMine.name",
    "mapObject.core.crypt.crypt.name": "object.core.crypt.name",
    "mapObject.core.derelictShip.derelictShip.name": "object.core.derelictShip.name",
    "mapObject.core.dragonUtopia.dragonUtopia.name": "object.core.dragonUtopia.name",
    "mapObject.core.pyramid.pyramid.name": "object.core.pyramid.name",
    "mapObject.core.refugeeCamp.object.name": "object.core.refugeeCamp.name",
    "mapObject.core.shipwreck.shipwreck.name": "object.core.shipwreck.name",
    "mapObject.core.warMachineFactory.object.name": "object.core.warMachineFactory.name",
}

# 《英雄属性与法器》§4.10 定稿。兵刃以试玩采用的剑形记录显示底材。
MATERIALS_BY_SLOT = {
    "HEAD": "布冠 竹冠 木冠 青玉冠 云纹冠 观星冠 赤霞冠 玉清道冠",
    "NECK": "木佩 铜佩 养魂玉 龙纹佩",
    "TORSO": "麻衣 布甲 云锦法衣 玄鳞甲",
    "RIGHT_HAND": "木剑 铁剑 寒铁剑 雷纹剑",
    "LEFT_HAND": "木盾 铜盾 铁匕 灵木盾 寒光匕 玄龟盾 龙牙匕 虎纹牌",
    "SHOULDERS": "草蓑 毡披 纱披 熊皮氅 鹤氅 火云披 星河披 凤羽氅",
    "FEET": "草鞋 布履 青云履 踏云履",
    "RING": (
        "铜环 铁戒 石戒 骨戒 木戒 赤铜戒 岩纹戒 明珠戒 纳气戒 惊雷戒 厚土戒 "
        "洞明戒 归元戒 龙骨戒 鹰眸戒 赤炎戒 玄冥戒 长春戒 太虚戒"
    ),
    "MISC": (
        "红绳结 兽牙坠 石坠 骨哨 铜铃 狼牙坠 龟甲片 灵骨笛 灵兽铃 蛟牙坠 "
        "岳石坠 司南 灵泉瓶 麒麟角 金翎 火鸦羽 卜甲 玉净瓶 八卦牌"
    ),
}
MATERIAL_SLOT_BY_NAME = {
    material: slot
    for slot, materials in MATERIALS_BY_SLOT.items()
    for material in materials.split()
}
MATERIAL_TITLES = frozenset((
    "锐锋 通玄 御宝 固元 坚凝 避劫 御敌 破将 济世 节元 蕴灵 饮血 临阵 "
    "疾行 远望 察微 养息 全身 履险 猎妖 澄心 善贾 巧匠 惜符 招抚 丰采"
).split())

# 原版槽位来自客户端依索引读取的 DATA/ARTRAITS.TXT。
# 记录试玩使用的原版槽位，便于在未装原版游戏数据的环境运行测试。
LEGACY_ARTIFACT_INDICES_BY_SLOT = {
    "HEAD": (19, 20, 21, 22, 23, 24, 36, 44, 123, 124, 136),
    "NECK": (33, 43, 54, 57, 66, 71, 76, 97, 100, 101, 102, 103, 104, 105, 106, 107, 108),
    "TORSO": (25, 26, 27, 28, 29, 30, 31, 40, 132, 134, 142),
    "RIGHT_HAND": (7, 8, 9, 10, 11, 12, 35, 38, 128, 129, 135, 143),
    "LEFT_HAND": (13, 14, 15, 16, 17, 18, 34, 39),
    "SHOULDERS": (42, 55, 58, 68, 72, 78, 83, 99, 109, 130, 141),
    "FEET": (32, 41, 56, 59, 90, 98),
    "RING": (37, 45, 67, 69, 70, 77, 94, 95, 110, 113, 139),
    "MISC": (
        1, 46, 47, 48, 49, 50, 51, 52, 53, 60, 61, 62, 63, 64, 65, 73, 74, 75,
        79, 80, 81, 82, 84, 85, 86, 87, 88, 89, 91, 92, 93, 96, 111, 112, 114,
        115, 116, 117, 118, 119, 120, 121, 122, 125, 126, 127, 131, 133, 137, 138, 140,
    ),
}
ARTIFACT_SLOT_BY_LEGACY_INDEX = {
    index: slot
    for slot, indices in LEGACY_ARTIFACT_INDICES_BY_SLOT.items()
    for index in indices
}
# DATA/ARTRAITS.TXT 中标为 R 的原版索引。引擎将 R 读作 RELIC。
LEGACY_RELIC_INDICES = frozenset({
    12, 18, 24, 30, 32, 33, 34, 35, 36, 40, 44, 59, 72, 86, 87, 88, 89, 90,
    93, 115, 123, 124, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137,
    138, 139, 140, 141, 142, 143,
})
# 《英雄属性与法器》§4.2 现行仙器，依 X 编号排列。
IMMORTAL_ARTIFACT_SLOTS = {
    "流霞宝衣": "TORSO",
    "三叠剑": "RIGHT_HAND",
    "明心冠": "HEAD",
    "守一佩": "NECK",
    "磐石盾": "LEFT_HAND",
    "夺元戒": "RING",
    "潮音螺": "MISC",
    "缩地履": "FEET",
    "旌麾氅": "SHOULDERS",
}
REMOVED_IMMORTAL_ARTIFACTS = {
    "斩将": "§4.2 明确删除 X9 斩将，现行仙器保留 X1 至 X8 及 X10。",
}
SLOT_FAMILIES = {
    "LEFT_RING": "RING", "RIGHT_RING": "RING",
    "MISC1": "MISC", "MISC2": "MISC", "MISC3": "MISC", "MISC4": "MISC", "MISC5": "MISC",
}
SPECIAL_ARTIFACT_INDICES = frozenset({0, 2, 3, 4, 5, 6})
RING_MATERIAL_EXCEPTION_REASON = (
    "原版 11 件戒位宝物中，ringOfTheMagi 是组合本体，其余 10 件均已分配底材。"
)
MATERIAL_EXCEPTIONS = {
    "骨戒": RING_MATERIAL_EXCEPTION_REASON,
    "赤铜戒": RING_MATERIAL_EXCEPTION_REASON,
    "明珠戒": RING_MATERIAL_EXCEPTION_REASON,
    "惊雷戒": RING_MATERIAL_EXCEPTION_REASON,
    "厚土戒": RING_MATERIAL_EXCEPTION_REASON,
    "洞明戒": RING_MATERIAL_EXCEPTION_REASON,
    "归元戒": RING_MATERIAL_EXCEPTION_REASON,
    "龙骨戒": RING_MATERIAL_EXCEPTION_REASON,
    "玄冥戒": RING_MATERIAL_EXCEPTION_REASON,
    "寒光匕": "原版八件副器中，哨兵之盾使用同槽仙器名磐石盾，其余七件已分配底材。",
}

# 原版配置允许注释和尾逗号。清理时保留字符串内的同样符号。
JSON_STRING = r'"(?:[^"\\]|\\.)*"'
JSON_COMMENTS = re.compile(JSON_STRING + r"|//[^\n]*|/\*[\s\S]*?\*/")
JSON_TRAILING_COMMAS = re.compile(JSON_STRING + r"|,(?=\s*[\]}])")
LEGACY_RESOURCE_NAMES = re.compile(r"木材|水银|矿石|硫磺|水晶|宝石|金币|黄金")
LEGACY_CREATURE_NAMES = re.compile(r"枪兵|戟兵|哥布林|半人马|狮鹫|食人魔|比蒙|独眼巨人|石像鬼|十字军")
LEGACY_EQUIPMENT_NAMES = re.compile(
    r"魔法书|弹药车|补给车|急救帐篷|投石车|弩车|泰坦之剑|毁灭之球|天使联盟|诅咒铠甲|魔力源泉|禁魔球"
)
LEGACY_SETTLEMENT_NAMES = re.compile(r"埃拉西亚|布拉卡达|克鲁罗德|泰塔利亚|恩洛斯|欧弗|迪雅|阿维利")
TEXT_PLACEHOLDERS = re.compile(r"%(?:%|s|[+]?d)")
INTERNAL_NOTES = re.compile(
    r"\d{4}\s*[-/.]\s*\d{1,2}\s*[-/.]\s*\d{1,2}|"
    r"(?:\d{4}\s*年\s*)?\d{1,2}\s*月\s*\d{1,2}\s*日|"
    r"未测|待测|(?<!英雄)候选|实测|复测|未单测|定稿|预算点数|PLACEHOLDER|\b[DR]\d{1,2}\b|"
    r"由\s*[^（）()。\n]{1,30}?(?:改名|更名|改(?=[）)。，、；;]|$))|"
    r"[（(]由\s*[^（）()。\n]{1,30}?改[为作成]",
    re.IGNORECASE,
)


def load_engine_json(path):
    def retain_strings(match):
        return match[0] if match[0].startswith('"') else ""

    without_comments = JSON_COMMENTS.sub(retain_strings, path.read_text(encoding="utf-8"))
    return json.loads(JSON_TRAILING_COMMAS.sub(retain_strings, without_comments))


def unique_json_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"重复翻译键：{key}")
        obj[key] = value
    return obj


def bonus_text_ids(prefix, entries, field):
    """按引擎规则读取原有能力的独立文案及复用的文本键。"""
    text_ids = set()
    for entity_id, entry in entries.items():
        for bonus_id, bonus in entry.get(field, {}).items():
            if not isinstance(bonus, dict):
                continue
            description = bonus.get("description")
            if isinstance(description, str) and description:
                text_id = f"{prefix}.{entity_id}.bonus.{bonus_id}"
                text_ids.add(description[1:] if description.startswith("@") else text_id)
    return text_ids


def merged_town_factions(mod):
    """原版各阵营叠上本模组 factions 补丁（引擎合并规则：建筑写 null 是删掉、对象逐键合并、列表整体替换）。"""
    factions = {}
    for path in load_engine_json(ENGINE_CONFIG / "gameConfig.json")["factions"]:
        factions.update(load_engine_json(ENGINE_CONFIG.parent / path))

    def merge(base, patch):
        for key, value in patch.items():
            if isinstance(value, dict) and isinstance(base.get(key), dict):
                merge(base[key], value)
            else:
                base[key] = value

    for path in mod["factions"]:
        for full_id, patch in load_engine_json(CORE_MOD / "Content" / path).items():
            # 带前缀的是补丁（core:castle），不带的是本模组新增的阵营（妖兽，没有城镇）
            merge(factions.setdefault(full_id.split(":", 1)[-1], {}), patch)
    return factions


def artifact_slot_families(artifact):
    """按引擎的槽位覆盖方式读取 JSON，缺省时使用原版索引。"""
    if "HERO" not in artifact["type"]:
        return set()
    slots = artifact.get("slot")
    if slots is None:
        legacy_index = artifact["index"]
        if legacy_index in SPECIAL_ARTIFACT_INDICES:
            return set()
        return {ARTIFACT_SLOT_BY_LEGACY_INDEX[legacy_index]}
    if isinstance(slots, str):
        slots = [slots]
    return {SLOT_FAMILIES.get(slot, slot) for slot in slots}


def artifact_is_relic(artifact):
    """优先使用 JSON 的等级，其次沿用原版遗留数据。"""
    if "class" in artifact:
        return artifact["class"] == "RELIC"
    return artifact["index"] in LEGACY_RELIC_INDICES


class CultivationCoreTranslationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_engine_json(CORE_MOD / "mod.json")
        cls.artifacts = load_engine_json(ENGINE_CONFIG / "artifacts.json")
        cls.creatures = {}
        for path in sorted((ENGINE_CONFIG / "creatures").glob("*.json")):
            cls.creatures.update(load_engine_json(path))
        cls.artifact_text, cls.creature_text, cls.map_text, cls.town_text, cls.resource_text = (
            json.loads((CORE_MOD / "Content" / path).read_text(encoding="utf-8"),
                       object_pairs_hook=unique_json_object)
            for path in (ARTIFACT_TRANSLATIONS, CREATURE_TRANSLATIONS, MAP_TRANSLATIONS,
                         TOWN_TRANSLATIONS, RESOURCE_TRANSLATIONS)
        )
        cls.engine_manifest = load_engine_json(ENGINE_CONFIG / "gameConfig.json")
        cls.sect_faction = load_engine_json(CORE_MOD / "Content/config/sect/faction.json")["core:castle"]
        cls.sect_creatures = load_engine_json(CORE_MOD / "Content/config/sect/creatures.json")

    def assert_valid_text(self, actual):
        self.assertIsInstance(actual, dict)
        for key, value in actual.items():
            with self.subTest(key=key):
                self.assertIsInstance(value, str)
                self.assertTrue(value.strip())
                self.assertNotRegex(value, INTERNAL_NOTES)

    def assert_text_keys(self, actual, expected):
        self.assert_valid_text(actual)
        self.assertEqual(set(actual), expected)

    def test_chinese_overrides_load_after_the_base_chinese_translation(self):
        translations = self.mod["chinese"]["translations"]
        for path in (ARTIFACT_TRANSLATIONS, CREATURE_TRANSLATIONS, MAP_TRANSLATIONS,
                     TOWN_TRANSLATIONS, RESOURCE_TRANSLATIONS):
            self.assertEqual(translations.count(path), 1, path)
        dependencies = set(self.mod.get("depends", [])) | set(self.mod.get("softDepends", []))
        self.assertEqual({"chinese-translation", "cultivation-map", "cultivation-town"} - dependencies,
                         set())

    def test_translation_files_do_not_replace_each_others_keys(self):
        seen = set()
        for data in (self.artifact_text, self.creature_text, self.map_text, self.town_text,
                     self.resource_text):
            self.assertEqual(seen & data.keys(), set())
            seen.update(data)

    def test_all_map_objects_have_names(self):
        groups = {}
        for path in self.engine_manifest["objects"]:
            groups.update(load_engine_json(ENGINE_CONFIG.parent / path))
        # 这两个旧随机巢穴类使用随机巢穴的同一个引擎名称。
        aliases = {"randomDwellingFaction", "randomDwellingLvl"}
        base_names = {f"object.core.{group}.name" for group in groups.keys() - aliases}
        subtype_names = {
            f"mapObject.core.{group}.{subtype}.name"
            for group, entry in groups.items()
            for subtype, config in entry.get("types", {}).items()
            if entry.get("handler") == "dwelling" or config.get("name")
        }
        self.assertEqual(len(base_names), 168)
        self.assertEqual(len(subtype_names), 96)
        required = base_names | subtype_names
        required.update(f"core.{kind}.{index}" for kind in ("minename", "mineevnt")
                        for index in range(8))
        required.update(f"mapObject.cultivation-core.mine.xirangField.{field}"
                        for field in ("name", "description"))
        self.assertEqual(required - (self.map_text.keys() | self.artifact_text.keys()), set())
        self.assert_valid_text(self.map_text)

        for index in range(8):
            name = self.map_text[f"core.minename.{index}"]
            with self.subTest(mine=name):
                self.assertIn(name, self.map_text[f"core.mineevnt.{index}"])

    def map_names_by_text(self):
        names = {}
        for key, value in (self.map_text | self.artifact_text).items():
            if key.startswith("core.minename.") or (
                key.startswith(("object.", "mapObject.")) and key.endswith(".name")
            ):
                names.setdefault(value.strip(), set()).add(MAP_NAME_ALIASES.get(key, key))
        return names

    def test_distinct_map_entities_have_distinct_names(self):
        collisions = {
            name: sorted(keys) for name, keys in self.map_names_by_text().items() if len(keys) > 1
        }
        self.maxDiff = None
        self.assertEqual(collisions, {})

    def test_map_town_and_creature_names_are_distinct(self):
        map_names = self.map_names_by_text().keys()
        town_names = {value.strip() for key, value in self.town_text.items() if key.endswith(".name")}
        creature_names = {
            value.strip() for key, value in self.creature_text.items()
            if key.endswith((".name.singular", ".name.plural"))
        }
        self.assertEqual(town_names & map_names, set())
        self.assertEqual(creature_names & map_names, set())
        self.assertEqual(creature_names & town_names, set())

    def test_map_names_only_share_their_own_artifacts_names(self):
        map_names = self.map_names_by_text()
        shared_artifacts = {"grail", "spellScroll"}
        for artifact in self.artifacts:
            name = self.artifact_text[f"artifact.core.{artifact}.name"].strip()
            expected = {f"object.core.{artifact}.name"} if artifact in shared_artifacts else set()
            with self.subTest(artifact=artifact, name=name):
                self.assertEqual(map_names.get(name, set()), expected)

    def test_building_names_are_distinct_within_each_town(self):
        names_by_town = {}
        for key, value in self.town_text.items():
            if key.endswith(".name"):
                _, _, town, building, _ = key.split(".")
                names = names_by_town.setdefault(town, {})
                name = value.strip()
                with self.subTest(town=town, building=building):
                    self.assertNotIn(name, names, names.get(name))
                names[name] = building

    def test_map_bonus_sources_and_rumors_use_current_names(self):
        # 原版加成的独立来源文案包括旧版的重复索引。
        origins = {
            "swanPond": (67,),
            "idolOfFortune": (68, 93),
            "fountainOfFortune": (69,),
            "pyramid": (70,),
            "faerieRing": (71,),
            "mermaids": (72,),
            "rallyFlag": (73, 102),
            "buoy": (94,),
            "oasis": (95,),
            "temple": (96, 97),
            "crypt": (98,),
            "shipwreck": (99,),
            "wateringHole": (100,),
            "derelictShip": (101,),
            "fountainOfYouth": (103,),
            "warriorTomb": (104,),
        }
        for entity, indices in origins.items():
            name = self.map_text[f"object.core.{entity}.name"]
            for index in indices:
                key = f"core.arraytxt.{index}"
                with self.subTest(key=key, entity=entity):
                    self.assertIn(name, self.map_text[key])
                    self.assertTrue(self.map_text[key].startswith("\n"))

        building = self.town_text["building.core.rampart.special2.name"]
        self.assertIn(building, self.map_text["core.randtvrn.146"])
        oasis = self.map_text["object.core.oasis.name"]
        for index in (23, 184):
            with self.subTest(rumor=index):
                self.assertIn(oasis, self.map_text[f"core.randtvrn.{index}"])
        self.assertEqual(self.map_text["core.genrltxt.159"], self.map_text["object.core.tradingPost.name"])

    def test_all_nine_towns_have_localized_building_names_and_descriptions(self):
        buildings = set()
        towns = set()
        # 这些自动扩展只给建筑场景补画面，没有建造交互文案。
        decorative = {"extraTownHall", "extraCityHall", "extraCapitol"}
        # 宗门禁用的原版建筑（gen.py 的 DISABLED_BUILDINGS：铁匠铺等改成 mode special、造不了），没有建造交互文案。
        disabled = {key for key, config in self.sect_faction["town"]["buildings"].items()
                    if config is not None and config.get("mode") == "special" and "name" not in config}
        for town, faction in merged_town_factions(self.mod).items():
            if "town" not in faction:
                continue
            towns.add(town)
            buildings.update(
                f"building.core.{town}.{key}.{field}"
                for key, config in faction["town"]["buildings"].items()
                if config is not None and key not in decorative
                and not (town == "castle" and key in disabled)
                for field in ("name", "description")
            )
            for tier, unit_ids in enumerate(faction["town"]["creatures"], start=1):
                for kind, unit in zip(("dwellingLvl", "dwellingUpLvl"), unit_ids):
                    key = f"building.core.{town}.{kind}{tier}.description"
                    if unit in self.sect_creatures:  # 宗门弟子院招的是本模组兵种（凡人）
                        unit_name = self.sect_creatures[unit]["name"]["singular"]
                    else:
                        unit_name = self.creature_text[f"creatures.core.{unit}.name.singular"]
                    with self.subTest(town=town, key=key):
                        self.assertIn(unit_name, self.town_text[key])
        self.assertEqual(len(towns), 9)
        self.assert_text_keys(self.town_text, buildings)

    def test_castle_building_text_matches_sect_faction(self):
        """宗门建筑的名称、说明由 gen.py 同时写进 faction.json 和 towns-chinese.json，两边必须一致；删掉的建筑不留译名。"""
        for building, entry in self.sect_faction["town"]["buildings"].items():
            prefix = f"building.core.castle.{building}"
            with self.subTest(building=building):
                if entry is None:
                    self.assertNotIn(f"{prefix}.name", self.town_text)
                    self.assertNotIn(f"{prefix}.description", self.town_text)
                    continue
                for field in ("name", "description"):
                    if field in entry:
                        self.assertEqual(self.town_text[f"{prefix}.{field}"], entry[field])

    def test_all_resources_use_cultivation_names(self):
        base = load_engine_json(ENGINE_CONFIG / "resources.json")
        added = load_engine_json(CORE_MOD / "Content/config/resources.json")
        resource_keys = {f"core.restypes.{data['index']}" for data in base.values()}
        resource_keys.update(f"resources.cultivation-core.{key}.name" for key in added)
        self.assert_text_keys(self.resource_text, resource_keys)
        self.assertEqual(len(set(self.resource_text.values())), 9)

        # 按骨架规则 §二和试玩的资源美术名核对引擎索引。
        fixed_names = {
            "wood": "灵木", "mercury": "玄冥汞", "ore": "灵矿", "sulfur": "赤炎晶",
            "crystal": "庚金", "gems": "灵乳", "gold": "灵石",
        }
        for resource, name in fixed_names.items():
            self.assertEqual(self.resource_text[f"core.restypes.{base[resource]['index']}"], name)
        self.assertEqual(self.resource_text["resources.cultivation-core.xirang.name"], "息壤")
        self.assertEqual(self.resource_text["resources.cultivation-core.yuntie.name"], "陨铁")

    def test_world_text_keeps_out_legacy_civilization_labels(self):
        for key, value in (self.map_text | self.town_text | self.resource_text).items():
            with self.subTest(key=key):
                self.assertNotRegex(value, LEGACY_RESOURCE_NAMES)
                self.assertNotRegex(value, LEGACY_CREATURE_NAMES)
                self.assertNotRegex(value, LEGACY_EQUIPMENT_NAMES)
                self.assertNotRegex(value, LEGACY_SETTLEMENT_NAMES)

    def test_all_artifacts_have_names_descriptions_and_pickup_text(self):
        self.assertEqual(len(self.artifacts), 144)
        expected = {
            f"artifact.core.{entity_id}.{field}"
            for entity_id in self.artifacts
            for field in ("name", "description", "event")
        }
        # 法术名未知时，客户端用这个文本替换符卷中的法术名占位符。
        expected.add("artifact.core.spellScroll.spellName.default")
        for field in ("bonuses", "instanceBonuses"):
            expected.update(bonus_text_ids("artifact.core", self.artifacts, field))
        # 符卷拾取、玉册购买、灵枢安奉和器械界面各自读取独立的旧版键。
        expected.update({
            "core.advevent.135",
            "core.genrltxt.151", "core.genrltxt.213", "core.genrltxt.214",
            "core.genrltxt.312", "core.genrltxt.400", "core.genrltxt.401",
            "core.genrltxt.597", "core.genrltxt.673",
            "core.help.419.help", "core.help.420.help", "core.help.421.help",
            "object.core.spellScroll.name",
        })
        self.assert_text_keys(self.artifact_text, expected)
        self.assertIn("[spell name]", self.artifact_text["artifact.core.spellScroll.description"])
        self.assertEqual(self.artifact_text["core.advevent.135"].count("%s"), 1)

    def test_all_creatures_have_both_names_and_localized_ability_text(self):
        self.assertEqual(len(self.creatures), 150)
        expected = {
            f"creatures.core.{entity_id}.{field}"
            for entity_id in self.creatures
            for field in ("name.singular", "name.plural", "description")
        }
        expected.update(bonus_text_ids("creatures.core", self.creatures, "abilities"))
        self.assert_text_keys(self.creature_text, expected)

    def test_design_immortal_names_use_original_relics_in_matching_slots(self):
        names = {}
        for entity_id, artifact in self.artifacts.items():
            name = self.artifact_text[f"artifact.core.{entity_id}.name"]
            names.setdefault(name, []).append(artifact)

        for name, slot in IMMORTAL_ARTIFACT_SLOTS.items():
            with self.subTest(name=name, slot=slot):
                matches = names.get(name, [])
                self.assertEqual(len(matches), 1, "现行仙器名必须且只能分配一次")
                artifact = matches[0]
                self.assertTrue(artifact_is_relic(artifact), "仙器必须对应原版圣物")
                self.assertIn(slot, artifact_slot_families(artifact))

        for name, reason in REMOVED_IMMORTAL_ARTIFACTS.items():
            with self.subTest(name=name):
                self.assertNotIn(name, names, reason)

    def test_ordinary_materials_use_available_matching_slots_once(self):
        self.assertEqual(len(MATERIAL_SLOT_BY_NAME), 78)

        assigned = {}
        available_by_slot = {slot: set() for slot in MATERIALS_BY_SLOT}
        for entity_id, artifact in self.artifacts.items():
            slots = artifact_slot_families(artifact)
            name = self.artifact_text[f"artifact.core.{entity_id}.name"]
            if not artifact.get("components") and name not in IMMORTAL_ARTIFACT_SLOTS:
                for slot in slots & available_by_slot.keys():
                    available_by_slot[slot].add(entity_id)
            material = name.rsplit("·", 1)[-1]
            if material not in MATERIAL_SLOT_BY_NAME:
                continue
            with self.subTest(artifact=entity_id, material=material):
                self.assertFalse(artifact.get("components"), "组合本体应使用套装名或名器名")
                self.assertIn(MATERIAL_SLOT_BY_NAME[material], slots)
                self.assertNotIn(material, assigned, assigned.get(material))
            assigned[material] = entity_id

        self.assertEqual(MATERIAL_SLOT_BY_NAME.keys() - assigned.keys(), MATERIAL_EXCEPTIONS.keys())
        assigned_items = set(assigned.values())
        for material, reason in MATERIAL_EXCEPTIONS.items():
            slot = MATERIAL_SLOT_BY_NAME[material]
            with self.subTest(material=material, reason=reason):
                self.assertFalse(available_by_slot[slot] - assigned_items, reason)

    def test_artifact_separator_only_joins_a_design_title_and_material(self):
        for entity_id in self.artifacts:
            name = self.artifact_text[f"artifact.core.{entity_id}.name"]
            if "·" not in name:
                continue
            with self.subTest(artifact=entity_id, name=name):
                title, _, material = name.partition("·")
                self.assertIn(title, MATERIAL_TITLES)
                self.assertIn(material, MATERIAL_SLOT_BY_NAME)

    def test_names_are_unique_and_keep_the_skeleton_names_available(self):
        town = load_engine_json(ROOT / "engine/Mods/cultivation-town/Content/config/castle.json")
        reserved = {
            building["name"] for building in town["core:castle"]["town"]["buildings"].values()
            if "name" in building
        }
        resources = load_engine_json(CORE_MOD / "Content/config/resources.json")
        reserved.update(resource["name"] for resource in resources.values())
        reserved.update(self.resource_text.values())
        reserved.update(name for key, name in self.town_text.items()
                        if key.startswith("building.") and key.endswith(".name"))
        # 骨架规则 §二至§四中预留的资源、建筑及下一周新增兵种。
        reserved.update({
            "灵石", "灵木", "灵矿", "庚金", "灵石矿", "灵木场", "灵矿脉", "庚金矿", "息壤田",
            "草庐", "迎客峰", "灵物库", "弟子院", "修炼院", "剑阁", "淬体池", "藏经阁", "仙宫",
            "凡人", "剑修炼气", "剑修筑基", "剑修金丹", "体修炼气", "体修筑基", "体修金丹",
        })

        owners = {}
        for entity_id in self.artifacts:
            key = f"artifact.core.{entity_id}.name"
            owners[key] = {self.artifact_text[key]}
        for entity_id in self.creatures:
            prefix = f"creatures.core.{entity_id}.name"
            owners[prefix] = {self.creature_text[f"{prefix}.{form}"] for form in ("singular", "plural")}

        by_name = {}
        for key, names in owners.items():
            for name in names:
                with self.subTest(key=key, name=name):
                    self.assertNotIn(name, reserved)
                    self.assertNotIn(name, by_name, by_name.get(name))
                by_name[name] = key

    def test_installed_chinese_names_are_replaced_and_do_not_collide(self):
        if (CHINESE_MOD / "content.zip").is_file():
            with ZipFile(CHINESE_MOD / "content.zip") as archive:
                original = json.loads(archive.read(CHINESE_GAME_TEXT))
        elif (CHINESE_MOD / "Content" / CHINESE_GAME_TEXT).is_file():
            original = load_engine_json(CHINESE_MOD / "Content" / CHINESE_GAME_TEXT)
        else:
            self.skipTest("需要已安装的原版中文翻译模组")

        reserved = {
            text for key, text in original.items()
            if key.startswith("core.restypes.") or (
                key.startswith(("building.", "mapObject.core.creatureGenerator"))
                and key.endswith(".name")
            )
        }
        for key, translation in (self.artifact_text | self.creature_text).items():
            if not key.endswith((".name", ".name.singular", ".name.plural")):
                continue
            with self.subTest(key=key):
                self.assertNotEqual(translation, original.get(key))
                self.assertNotIn(translation, reserved)

        for entity_id in self.artifacts:
            prefix = f"artifact.core.{entity_id}"
            old_name = original.get(f"{prefix}.name")
            if old_name:
                with self.subTest(artifact=entity_id):
                    self.assertNotIn(old_name, self.artifact_text[f"{prefix}.event"])

        for key, translation in self.map_text.items():
            if key in original:
                with self.subTest(key=key):
                    self.assertEqual(TEXT_PLACEHOLDERS.findall(translation),
                                     TEXT_PLACEHOLDERS.findall(original[key]))


if __name__ == "__main__":
    unittest.main()
