#!/usr/bin/env python3
"""修仙宗门争霸 · cultivation-core 数据生成器。

2026-11-30 · Claude。依据《流派分支与城镇经营 引擎改造方案》P0（battle_hero3/documents/2026-11-30-流派分支与城镇经营-引擎改造方案.md）。

数据单一来源：设定库的《修仙宗门争霸_城镇经营数值_v0.3.xlsx》。设定改了数字就重跑本脚本，不手改生成出来的文件。
读取的工作表：建筑总表、境界属性倍率、流派属性、流派分支、培养突破、藏经阁研究、设施等级参数、转修与散修、坊市汇率、收入来源。

生成（都在 mods/cultivation-core/Content/config/ 下）：
- sect/faction.json   把原版城堡阵营改成“宗门”：37 个建筑等级、兵营只放凡人、大殿布局、城镇画面建筑位
- sect/creatures.json 凡人 + 六流派炼气 + 18 分支 × 筑基至化神 + 御兽本命灵兽（外观借原版兵种；凡人和剑修、体修共 27 个用本模组的正式美术，见 ART_GRAPHICS、ART_SCHOOLS）
- sect/heroes.json    城堡英雄开局带 20 名本流派炼气弟子，头像用宗主头像；名字、小传在 translations/heroes-chinese.json（见 HERO_TEXTS）
- sect/heroBodies.json、sect/heroClasses.json  英雄肉身兵种与职业的 commander（美术战斗帧到位后才生成，见 HERO_BODIES）
- sect/mines.json     矿点产量（×10 计量）
- sect/bonuses.json   流派、境界、分支、防御等标签加成
- beasts/creatures.json、beasts/faction.json  野外妖兽：11 个新兵种（见 BEASTS）和它们的“妖兽”阵营（不建城，随机图模板只放这个阵营的野怪）
- mod.json            顶层 settings.cultivation.rules（引擎 lib/cultivation 读取的规则表）
- translations/towns-chinese.json 中城堡建筑的中文名与说明（与 faction.json 同源，避免被旧译名盖掉）
- Content/scripts/    手写的 Lua 战斗脚本，从本目录的 scripts/ 原样拷过去（源文件只改那边）
- 手写文件            本目录 static/ 下按模组里的相对路径原样拷过去（源文件只改那边）：config/terrains.json（地形行动力）、
                      objects.json（息壤田等矿点外观）、resources.json（息壤、陨铁）、rmg/skeleton.json（随机地图模板）、
                      translations/ 下宝物、兵种、地图物件、资源的译名，NAMING.md（命名映射表）；
                      translations/towns-chinese.json 是底稿（其他城镇建筑的译名），拷过去后再由 update_translations 写入城堡建筑的生成译名

2026-12-01 起整个 mods/ 不进 git（用户要求外层仓库只推代码，模组资源靠 NAS 备份）：生成出来的文件、美术图都只在本机和 NAS；
进 git 的是本脚本、scripts/ 下的 Lua 源文件、static/ 下的手写文件和设定数值表（在设定库）。

计量：灵石以外的资源一律 ×10（骨架规则子集 v1“计量单位”，2026-11-24 用户确认）。
用法：uv run --with openpyxl python tools/core_gen/gen.py [--xlsx 路径]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
from collections import OrderedDict
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / "engine"
MOD = ROOT / "mods" / "cultivation-core"
OUT = MOD / "Content" / "config"
# 手写的 Lua 战斗脚本：源文件在这里进 git，生成时整目录拷到 Content/scripts/（2026-12-01 起 mods/ 不进 git，见 README）
SCRIPTS_SRC = Path(__file__).resolve().parent / "scripts"
# gen.py 不生成的手写文件（地形、资源、模板、译名、命名表）：源文件在这里进 git，按相对路径原样拷进模组（2026-12-01）
STATIC_SRC = Path(__file__).resolve().parent / "static"
DEFAULT_XLSX = Path.home() / "Library/Mobile Documents/iCloud~md~obsidian/Documents/my_dev/修仙游戏设定/修仙宗门争霸_城镇经营数值_v0.3.xlsx"
TOWN_ART = ENGINE / "Mods" / "cultivation-town" / "Content" / "config" / "castle.json"

SCALE = 10  # 灵石以外资源的计量倍数

# ---------------------------------------------------------------------------
# 一、固定的命名与映射（设定只给中文名，键名在这里定）
# ---------------------------------------------------------------------------

# 五行 → VCMI 资源。灵乳、玄冥汞、赤炎晶、庚金是原版宝石、水银、硫磺、水晶的换皮；息壤是本模组新增资源
ELEMENTS = OrderedDict([
	("metal", {"name": "金", "resource": "crystal"}),
	("wood", {"name": "木", "resource": "gems"}),
	("water", {"name": "水", "resource": "mercury"}),
	("fire", {"name": "火", "resource": "sulfur"}),
	("earth", {"name": "土", "resource": "xirang"}),
])

# 流派：编号从 1 起（0 表示凡人、无流派）。法修的主资源在宗门首次研究时选定，这里不写死
SCHOOLS = OrderedDict([
	("sword", {"index": 1, "name": "剑修", "element": "metal", "special": "剑阁", "base": "swordsman", "heroClasses": ["knight"]}),
	("body", {"index": 2, "name": "体修", "element": "earth", "special": "淬体池", "base": "ogre", "heroClasses": ["cleric"]}),
	("beast", {"index": 3, "name": "御兽", "element": "wood", "special": "灵兽苑", "base": "goblinWolfRider", "heroClasses": []}),
	("talisman", {"index": 4, "name": "符修", "element": "water", "special": "符堂", "base": "mage", "heroClasses": []}),
	("alchemy", {"index": 5, "name": "丹修", "element": "fire", "special": "丹房", "base": "monk", "heroClasses": []}),
	("spell", {"index": 6, "name": "法修", "element": None, "special": "观法台", "base": "magog", "heroClasses": []}),
])

# 分支：每流派三条，按输出、抗伤、辅助排，编号 1–3
BRANCHES = OrderedDict([
	("sword", [("flying", "御剑"), ("guard", "守剑"), ("array", "阵剑")]),
	("body", [("berserk", "狂战"), ("protect", "守护"), ("escort", "护卫")]),
	("beast", [("pack", "兽群"), ("armor", "灵甲"), ("command", "驭灵")]),
	("talisman", [("blast", "爆符"), ("ward", "护符"), ("seal", "禁符")]),
	("alchemy", [("poison", "毒丹"), ("healing", "回春"), ("elixir", "灵丹")]),
	("spell", [("focus", "凝聚"), ("barrier", "结界"), ("channel", "灵引")]),
])

# 近战普攻形状（2026-12-06 第一版默认表）：(形状, 大小)，形状的几何见引擎 lib/battle/AttackShape.h——
#   single 相邻单体；around 周身六格；line 直线贯穿（大小 = 格数，线上敌人全挨打，障碍和城墙截断）；
#   fan 正前方扇形（大小 = 圈数，1 圈是正前三格）。
# 先按流派给默认，再按分支覆盖。远程流派（符、丹、法）不写；凡人、御兽、本命灵兽不写，即相邻单体。野外妖兽见 BEAST_ATTACK_SHAPES。
ATTACK_SHAPES = {
	"sword": ("line", 2),
	"body": ("fan", 1),
}
ATTACK_SHAPE_BRANCHES = {
	("sword", "flying"): ("line", 3),    # 御剑：剑气及远
	("body", "berserk"): ("around", 1),  # 狂战：抡一圈
}

REALMS = ["mortal", "qi", "foundation", "core", "nascent", "spirit"]
REALM_NAMES = ["凡人", "炼气", "筑基", "金丹", "元婴", "化神"]
REALM_SUFFIX = {"qi": "Qi", "foundation": "Foundation", "core": "Core", "nascent": "Nascent", "spirit": "Spirit"}

RANGED_SHOTS = 24        # 设定没有弹药概念，给一个足够大的数
SPIRIT_BEAST_BASE = "hellHound"
MORTAL_BASE = "peasant"  # 数值模板与音效仍借原版农民；战斗动画和头像已换成 ART_GRAPHICS 里的正式美术

# 已有正式美术的兵种：动画路径（Content/Sprites*/ 下，同名 .json 是动画描述），头像在同目录的 portrait-small/large.png。
# 图由美术仓库 h3_art_design/unit-sprites-2026-11-26 的 `tools/export.py <兵种> --core` 导进本模组，这里只负责指过去。
# 2026-12-01 凡人换上原创形象（十三四岁的杂役弟子，设定在 h3_art_design/mortal-2026-12-01），不再借原版农民的动画和头像。
ART_GRAPHICS = {
	"mortal": "cultivation-core/units/mortal/fanren",
}
# 2026-12-01 剑修、体修转正：美术按境界出帧（导到 Sprites*/cultivation-core/units/<流派>/<境界目录>/），
# 炼气一个兵种用一套；筑基到化神每境三条分支各一个兵种，先共用该境界的帧，分支外观以后再画。数值模板和音效仍借 SCHOOLS 的 base。
ART_SCHOOLS = ("sword", "body")
ART_REALM_DIRS = {"qi": "lianqi", "foundation": "zhuji", "core": "jindan", "nascent": "yuanying", "spirit": "huashen"}
# 美术帧按 frames.py 的节奏出：攻击、受击、防御、死亡每秒 20 帧（帧数即时长），待机每秒 10 帧
ART_ANIMATION_TIME = OrderedDict([("attack", 1.0), ("walk", 1.0), ("idle", 10.0), ("frameRate", 20.0)])

# 野外妖兽（2026-12-01，用户：“把测试地图中的野外生物换成目前已经制作好 sprite 的那批妖兽”）：
# 美术 h3_art_design/beasts-2026-11-29 做好战斗帧、头像、大地图形象的 11 只（野生妖兽 10 只 + 妖王九尾狐），
# 由该目录 `tools/export_beasts.py --core` 导到 Sprites*/cultivation-core/units/beast/<键>/（大地图动画 <键>-map.json）。
# 这里生成 11 个新兵种，归“妖兽”阵营（beasts/faction.json，不建城），随机图模板“修仙骨架 2-4 人”只放这个阵营的野怪。
# 设定《野外妖兽与首领 v0.1》还没有野怪数值，数值、能力、音效先照抄美术测试时顶替的原版兵种（host 列；
# 数值取自英雄无敌 3 的 CRTRAITS.TXT，引擎 config/creatures 里没有，所以写在这里），强度和原来随机图上的原版野怪一样。
# 名字、说明取自 creatures-chinese.json 里 Codex 11-27 按设定写的妖兽文本（那批名字挂在长得像的原版兵种上，见 NAMING.md），
# 按设定的外形（毕方独足、化蛇人面豺身、旋龟鸟首虺尾、狰五尾一角）略作补充。原版兵种上的同名暂未改，要不要改名待设定定。
BEAST_STAT_KEYS = ("gold", "fightValue", "aiValue", "growth", "horde", "hitPoints", "speed", "attack", "defense",
				   "dmgMin", "dmgMax", "advMin", "advMax")
BEASTS = OrderedDict([
	# 键: (美术键, 名, 原版兵种, 等级, 数值（BEAST_STAT_KEYS 顺序）, 说明)
	("beastWolf", ("wolf", "铁脊苍狼", "gnoll", 1, (50, 70, 56, 12, 6, 6, 4, 3, 5, 2, 3, 20, 50),
				   "铁背苍毫的群猎妖兽，循山径伏行，扑咬时彼此照应。")),
	("beastQingshe", ("qingshe", "青鳞蛇", "troglodyte", 1, (50, 73, 59, 14, 7, 5, 4, 4, 3, 1, 3, 20, 50),
					  "青鳞覆体的蛇妖，常藏于阴湿岩穴，蓄势后猛然出击。")),
	("beastShijin", ("shijin", "噬金虫", "gremlin", 1, (30, 55, 44, 16, 0, 4, 4, 3, 3, 1, 2, 20, 50),
					 "以矿砂和金铁为食的妖虫，常从矿脉附近成群涌出。")),
	("beastXingxing", ("xingxing", "狌狌", "hobgoblin", 1, (50, 65, 78, 15, 8, 5, 7, 5, 3, 1, 2, 20, 30),
					   "林中白耳猿灵，相传识人声名，伏行如猿，奔走如人。")),
	("beastHuoya", ("huoya", "火鸦", "harpy", 2, (130, 140, 154, 8, 0, 14, 6, 6, 5, 1, 4, 16, 30),
					"衔火灵禽，多成群绕树而飞，翅影掠过即留几点火星。")),
	("beastBifang", ("bifang", "毕方", "serpentFly", 3, (220, 215, 268, 8, 0, 20, 9, 7, 9, 2, 5, 10, 20),
					 "青羽赤纹的独足火禽，相传它出现的地方常起异火。")),
	("beastHuashe", ("huashe", "化蛇", "mummy", 3, (300, 270, 270, 7, 0, 30, 5, 7, 7, 3, 5, 12, 25),
					 "人面豺身、生翼蛇行的水泽异兽，出没时水气骤涨，啸声如叱。")),
	("beastXuangui", ("xuangui", "旋龟", "stoneGolem", 3, (200, 412, 412, 6, 0, 35, 5, 9, 10, 4, 5, 12, 20),
					  "鸟首虺尾的旋龟，甲壳厚重，遇敌会伏低身子，守在泥石之间。")),
	("beastZheng", ("zheng", "狰", "demon", 4, (250, 445, 445, 4, 0, 35, 5, 10, 10, 7, 9, 10, 20),
					"状如赤豹、五尾一角的狰兽，以犄角与獠牙抵敌，啸声如石相击。")),
	("beastShanxiao", ("shanxiao", "山魈", "hornedDemon", 4, (270, 480, 480, 4, 0, 40, 6, 10, 10, 7, 9, 10, 16),
					   "潜行于深山的精怪，入夜后啸声回荡山壑。")),
	("beastJiuwei", ("jiuwei", "九尾狐", "pitFiend", 5, (500, 765, 765, 3, 0, 45, 6, 13, 13, 13, 17, 8, 16),
					 "世代隐居青丘的灵狐，抬尾时灵光忽明忽灭，令人难辨虚实。")),
])
# 野外妖兽的普攻形状（2026-12-06 第一版，按外形取意；没写的是相邻单体）。妖兽自己的主动技能另算，以后接
BEAST_ATTACK_SHAPES = {
	"beastQingshe": ("line", 2),   # 青鳞蛇：蓄势弹身，长身突刺
	"beastShijin": ("around", 1),  # 噬金虫：成群涌上，四面啃噬
	"beastBifang": ("fan", 1),     # 毕方：振翅扇火
	"beastXuangui": ("around", 1), # 旋龟：甲壳一旋，虺尾横扫
	"beastZheng": ("line", 2),     # 狰：独角前抵
	"beastShanxiao": ("fan", 1),   # 山魈：长臂横扫
	"beastJiuwei": ("fan", 2),     # 九尾狐（妖王）：九尾扇扫
}
BEAST_ART = "cultivation-core/units/beast"
BEAST_FACTION = "beast"

# 建筑：设定建筑名 + 等级 → (VCMI 建筑键, 自定义编号或 None)。None 表示用原版同名建筑位
BUILDING_KEYS = {
	("草庐", 1): ("villageHall", None),
	("议事堂", 2): ("townHall", None),
	("宗门大殿", 3): ("cityHall", None),
	("仙宫", 4): ("capitol", None),
	("坊市", 1): ("marketplace", None),
	("灵物库", 1): ("resourceSilo", None),
	("灵物库", 2): ("spiritVault2", 200),
	("护山大阵", 1): ("fort", None),
	("护山大阵", 2): ("citadel", None),
	("护山大阵", 3): ("castle", None),
	("弟子院", 1): ("dwellingLvl1", None),
	("弟子院", 2): ("discipleCourt2", 201),
	("弟子院", 3): ("discipleCourt3", 202),
	("迎客峰", 1): ("tavern", None),
	("迎客峰", 2): ("guestPeak2", 203),
	("修炼院", 1): ("trainingHall1", 210),
	("修炼院", 2): ("trainingHall2", 211),
	("修炼院", 3): ("trainingHall3", 212),
	("修炼院", 4): ("trainingHall4", 213),
	("修炼院", 5): ("trainingHall5", 214),
	("藏经阁", 1): ("mageGuild1", None),
	("藏经阁", 2): ("mageGuild2", None),
	("藏经阁", 3): ("mageGuild3", None),
	("藏经阁", 4): ("mageGuild4", None),
	("藏经阁", 5): ("mageGuild5", None),
}
SPECIAL_IDS = {"sword": 220, "body": 222, "beast": 224, "talisman": 226, "alchemy": 228, "spell": 230}
for _school, _info in SCHOOLS.items():
	BUILDING_KEYS[(_info["special"], 1)] = (f"{_school}Special1", SPECIAL_IDS[_school])
	BUILDING_KEYS[(_info["special"], 2)] = (f"{_school}Special2", SPECIAL_IDS[_school] + 1)

LEVEL_NAMES = {"藏经阁": ["一层", "二层", "三层", "四层", "五层"], "护山大阵": ["一阶", "二阶", "三阶"]}

# 原版城堡里设定没有的建筑：兵营 2–7 级、全部升级兵营、豪华兵营、铁匠铺、灵驹驿、旧淬体池（special3）。
# 保留船坞（宗门渡口）与观潮楼，水路地图要用；保留圣杯（镇岳气运坛）
REMOVED_BUILDINGS = (
	[f"dwellingLvl{i}" for i in range(2, 8)]
	+ [f"dwellingUpLvl{i}" for i in range(1, 8)]
	+ ["horde1", "horde1Upgr"]
)
# 原版结构表等处还引用这几座，删掉会报标识符错误；改成不可建造（mode special），也不放进大殿
DISABLED_BUILDINGS = ["blacksmith", "special2", "special3"]

# 城镇画面：新建筑借体修山门里已不用的兵营画面位置（灰盒，画面与名称暂不对应，等美术重画）
STRUCTURE_SOURCES = {
	"discipleCourt2": "dwellingLvl1",
	"discipleCourt3": "dwellingLvl1",
	"guestPeak2": "tavern",
	"mageGuild5": "mageGuild4",
	"trainingHall1": "dwellingLvl2", "trainingHall2": "dwellingLvl2", "trainingHall3": "dwellingLvl2",
	"trainingHall4": "dwellingLvl2", "trainingHall5": "dwellingLvl2",
	"swordSpecial1": "dwellingLvl3", "swordSpecial2": "dwellingLvl3",
	"bodySpecial1": "dwellingLvl4", "bodySpecial2": "dwellingLvl4",
	"beastSpecial1": "dwellingLvl5", "beastSpecial2": "dwellingLvl5",
	"talismanSpecial1": "dwellingLvl6", "talismanSpecial2": "dwellingLvl6",
	"alchemySpecial1": "dwellingLvl7", "alchemySpecial2": "dwellingLvl7",
	# 观法台没有空位，只能在大殿里建
}

# 前置：建筑总表的“前置”列是中文，这里按设定逐条翻成建筑键。
# 弟子院2 的“护山大阵1”按设定保留（骨架曾去掉，见骨架 §三）
REQUIRES = {
	"villageHall": [],
	"townHall": ["villageHall", "tavern"],
	"cityHall": ["townHall", "marketplace", "trainingHall1"],
	"capitol": ["cityHall", "castle"],
	"marketplace": [],
	"resourceSilo": ["marketplace"],
	"spiritVault2": ["resourceSilo", "townHall"],
	"fort": ["dwellingLvl1"],
	"citadel": ["fort", "townHall"],
	"castle": ["citadel"],
	"dwellingLvl1": [],
	"discipleCourt2": ["dwellingLvl1", "fort"],
	"discipleCourt3": ["discipleCourt2", "townHall"],
	"tavern": [],
	"guestPeak2": ["tavern", "townHall"],
	"trainingHall1": ["dwellingLvl1"],
	"trainingHall2": ["trainingHall1"],
	"trainingHall3": ["trainingHall2", "townHall"],
	"trainingHall4": ["trainingHall3", "cityHall"],
	"trainingHall5": ["trainingHall4", "castle"],
	"mageGuild1": [],
	"mageGuild2": ["mageGuild1"],
	"mageGuild3": ["mageGuild2", "townHall"],
	"mageGuild4": ["mageGuild3", "cityHall"],
	"mageGuild5": ["mageGuild4"],
}
for _school in SCHOOLS:
	REQUIRES[f"{_school}Special1"] = ["trainingHall1"]
	REQUIRES[f"{_school}Special2"] = [f"{_school}Special1", "trainingHall3"]

# 同一条建造线：后一级 upgrades 前一级
UPGRADES = {
	"spiritVault2": "resourceSilo",
	"discipleCourt2": "dwellingLvl1",
	"discipleCourt3": "discipleCourt2",
	"guestPeak2": "tavern",
	"trainingHall2": "trainingHall1", "trainingHall3": "trainingHall2",
	"trainingHall4": "trainingHall3", "trainingHall5": "trainingHall4",
}
for _school in SCHOOLS:
	UPGRADES[f"{_school}Special2"] = f"{_school}Special1"

HALL_SLOTS = [
	[["villageHall", "townHall", "cityHall", "capitol"], ["fort", "citadel", "castle"], ["tavern", "guestPeak2"], ["marketplace"]],
	[["resourceSilo", "spiritVault2"], ["dwellingLvl1", "discipleCourt2", "discipleCourt3"],
	 [f"trainingHall{i}" for i in range(1, 6)], [f"mageGuild{i}" for i in range(1, 6)]],
	[["swordSpecial1", "swordSpecial2"], ["bodySpecial1", "bodySpecial2"], ["beastSpecial1", "beastSpecial2"], ["talismanSpecial1", "talismanSpecial2"]],
	[["alchemySpecial1", "alchemySpecial2"], ["spellSpecial1", "spellSpecial2"]],
	[["shipyard", "special1"]],  # 引擎要求大殿至少 5 行
]


# ---------------------------------------------------------------------------
# 二、读数值表
# ---------------------------------------------------------------------------

def rows(ws):
	"""按行返回值列表；只读模式下行长短不一，统一补到 20 列。"""
	for r in ws.iter_rows(values_only=True):
		row = list(r)
		yield row + [None] * (20 - len(row))


def num(v, default=0):
	if v is None or v == "-" or v == "":
		return default
	if isinstance(v, (int, float)):
		return v
	m = re.match(r"^\s*([-+]?\d+(?:\.\d+)?)", str(v))
	return float(m.group(1)) if m else default


def round_half_up(x: float) -> int:
	return int(math.floor(x + 0.5))


class Sheet:
	"""数值表的读取结果。"""

	def __init__(self, path: Path):
		wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
		self.realm_stats = self._realm_stats(wb["境界属性倍率"])
		self.school_attr = self._school_attr(wb["流派属性"])
		self.branch_attr = self._branch_attr(wb["流派分支"])
		self.stages = self._stages(wb["培养突破"])
		self.research = self._research(wb["藏经阁研究"])
		self.facility = self._facility(wb["设施等级参数"])
		self.transfer, self.mercenaries = self._transfer(wb["转修与散修"])
		self.market = self._market(wb["坊市汇率"])
		self.buildings = self._buildings(wb["建筑总表"])
		self.income = self._income(wb["收入来源"])

	@staticmethod
	def _realm_stats(ws):
		out = {}
		for r in rows(ws):
			if r and r[0] in REALM_NAMES and isinstance(r[1], (int, float)) and len(out) < 6:
				out[REALMS[REALM_NAMES.index(r[0])]] = {
					"hp": num(r[2]), "attack": num(r[3]), "defense": num(r[4]), "power": num(r[9]),
				}
		assert len(out) == 6, out
		return out

	@staticmethod
	def _school_attr(ws):
		out = {}
		names = {v["name"]: k for k, v in SCHOOLS.items()}
		for r in rows(ws):
			if r and r[0] in names and isinstance(r[1], (int, float)) and names[r[0]] not in out:
				out[names[r[0]]] = {
					"hp": num(r[1]), "attack": num(r[2]), "defense": num(r[3]), "speed": int(num(r[4])),
					"ranged": r[5] == "远程", "range": int(num(r[6])), "initiative": int(num(r[7])),
				}
		# 体修炼气单独用生命 1.3、攻击 0.9（流派属性说明第 1 条，v07 实测确认）
		out["body"]["qiOverride"] = {"hp": 1.3, "attack": 0.9}
		assert len(out) == 6, out
		return out

	@staticmethod
	def _branch_attr(ws):
		out = {}
		school_names = {v["name"]: k for k, v in SCHOOLS.items()}
		for r in rows(ws):
			if not r or r[0] not in school_names or not isinstance(r[3], (int, float)):
				continue
			school = school_names[r[0]]
			keys = {name: key for key, name in BRANCHES[school]}
			branch = keys[r[1]]
			out[(school, branch)] = {
				"role": r[2], "hp": num(r[3]), "attack": num(r[4]), "defense": num(r[5]), "speed": int(num(r[6])),
				"strength": num(r[7]), "entry": r[8], "mastery": r[9], "replaces": r[10],
			}
		assert len(out) == 18, out.keys()
		return out

	@staticmethod
	def _stages(ws):
		"""培养突破：每个目标境界的单阶段每 10 人费用与回合。"""
		out = {}
		for r in rows(ws):
			if r and isinstance(r[1], str) and r[1] in REALM_NAMES and r[0] != "阶段":
				realm = REALMS[REALM_NAMES.index(r[1])]
				out[realm] = {
					"gold": num(r[3]), "main": num(r[4]), "wood": num(r[5]), "ore": num(r[6]), "iron": num(r[7]),
					"cultivate": int(num(r[8])), "breakthrough": int(num(r[9])),
				}
		assert set(out) == set(REALMS), out.keys()
		return out

	@staticmethod
	def _research(ws):
		out = {}
		for r in rows(ws):
			if r and r[0] in REALM_NAMES[1:] and isinstance(r[1], (int, float)):
				realm = REALMS[REALM_NAMES.index(r[0])]
				out[realm] = {"library": int(r[1]), "gold": num(r[2]), "main": num(r[3]), "wood": num(r[4]),
							  "ore": num(r[5]), "iron": num(r[6]), "turns": num(r[7])}
		assert len(out) == 5, out
		return out

	@staticmethod
	def _facility(ws):
		out = {"recruit": [], "queues": [], "capacity": [], "projects": [], "speed": []}
		for r in rows(ws):
			if r and isinstance(r[0], int) and 1 <= r[0] <= 5:
				if isinstance(r[1], (int, float)):
					out["recruit"].append(int(r[1]))
				out["queues"].append(int(r[3]))
				out["capacity"].append(int(r[4]))
				out["projects"].append(int(r[6]))
				out["speed"].append(round_half_up(num(r[7]) * 100))
		return out

	@staticmethod
	def _transfer(ws):
		transfer, mercs = {}, []
		mode = "transfer"
		for r in rows(ws):
			if not r or r[0] is None:
				continue
			if str(r[0]).startswith("散修"):
				mode = "merc"
				continue
			if r[0] in REALM_NAMES[1:]:
				realm = REALMS[REALM_NAMES.index(r[0])]
				if mode == "transfer" and isinstance(r[1], (int, float)):
					transfer[realm] = {"main": num(r[1]), "gold": num(r[2]), "turns": int(num(r[3]))}
				elif mode == "merc" and isinstance(r[2], (int, float)):
					mercs.append({"realm": realm, "gold": num(r[1]), "pool": int(r[2]), "tavernLevel": int(num(r[3]))})
		return transfer, mercs

	@staticmethod
	def _market(ws):
		out = []
		for r in rows(ws):
			if r and isinstance(r[0], int) and 1 <= r[0] <= 5 and isinstance(r[1], (int, float)):
				out.append({
					"buyBasic": num(r[1]), "buyRare": num(r[2]), "sellBasic": num(r[3]), "sellRare": num(r[4]),
					"rareSwap": int(str(r[5]).split(":")[0]), "basicToRare": int(str(r[6]).split(":")[0]),
					"rareCap": int(r[7]), "basicCap": int(r[8]),
				})
		assert len(out) == 5, out
		return out

	@staticmethod
	def _buildings(ws):
		out = {}
		header = None
		for r in rows(ws):
			if r and r[0] == "编号":
				header = r
				continue
			if header is None or not r or not isinstance(r[3], (int, float)):
				continue
			key = (r[2], int(r[3]))
			out[key] = {
				"code": r[0], "category": r[1], "gold": num(r[5]), "wood": num(r[6]), "ore": num(r[7]),
				"vein": num(r[8]), "main": num(r[9]), "iron": num(r[10]), "effect": r[11] or "",
				"limit": r[12] if isinstance(r[12], str) else "",
			}
		return out

	@staticmethod
	def _income(ws):
		out = {}
		for r in rows(ws):
			if r and r[0] in ("草庐", "议事堂", "宗门大殿", "仙宫", "灵石矿") and isinstance(r[2], (int, float)):
				out[r[0]] = int(r[2])
		return out


# ---------------------------------------------------------------------------
# 三、原版数据（兵种外观、英雄名单、城镇画面）
# ---------------------------------------------------------------------------

def load_json_with_comments(path: Path):
	text = path.read_text(encoding="utf-8")
	text = re.sub(r"(?m)^\s*//.*$", "", text)
	text = re.sub(r"(?m)([,{\[\s])//[^\n\"]*$", r"\1", text)
	return json.loads(text, object_pairs_hook=OrderedDict)


def engine_creatures():
	out = {}
	for f in sorted((ENGINE / "config" / "creatures").glob("*.json")):
		for key, value in load_json_with_comments(f).items():
			out[key] = value
	return out


def creature_graphics(base: dict):
	"""借原版兵种的战斗动画、头像与音效。头像帧号 = 兵种编号 + 2（CPRSMALL/TWCRPORT 前两帧是空位）。"""
	index = base["index"] + 2
	g = OrderedDict()
	g["animation"] = base["graphics"]["animation"]
	if "missile" in base["graphics"]:
		# 原版远程兵的弹道角度、出手点、出手帧来自 H3 的 CRANIM.TXT，不在 JSON 里；模组兵种必须写全。灰盒统一给一组近似值
		missile = OrderedDict(base["graphics"]["missile"])
		missile["frameAngles"] = [0]
		missile["offset"] = {"upperX": 30, "upperY": -50, "middleX": 30, "middleY": -30, "lowerX": 30, "lowerY": -10}
		missile["attackClimaxFrame"] = 4
		g["missile"] = missile
	g["iconSmall"] = f"CPRSMALL.DEF:0:{index}"
	g["iconLarge"] = f"TWCRPORT.DEF:0:{index}"
	g["animationTime"] = {"attack": 1.0, "walk": 1.0, "idle": 1.0}
	g["timeBetweenFidgets"] = 1
	return g, base["sound"]


def art_graphics(path: str):
	"""正式美术兵种的外观：动画、头像都在本模组 Sprites*/<path>/ 下（见 ART_GRAPHICS）。"""
	g = OrderedDict()
	g["animation"] = path
	g["iconSmall"] = f"{path}/portrait-small.png"
	g["iconLarge"] = f"{path}/portrait-large.png"
	g["animationTime"] = OrderedDict(ART_ANIMATION_TIME)
	g["timeBetweenFidgets"] = 1
	return g


# ---------------------------------------------------------------------------
# 四、兵种
# ---------------------------------------------------------------------------

def scaled_cost(gold, main=0, wood=0, ore=0, iron=0, main_res=None):
	"""每人费用（VCMI 单位）。设定按每 10 人给价：灵石 ÷10；其余 ×10 计量后 ÷10，数字不变。"""
	cost = OrderedDict()
	if gold:
		cost["gold"] = round_half_up(gold / 10)
	if main and main_res:
		cost[main_res] = round_half_up(main)
	if wood:
		cost["wood"] = round_half_up(wood)
	if ore:
		cost["ore"] = round_half_up(ore)
	if iron:
		cost["yuntie"] = round_half_up(iron)
	return cost


def cumulative_stage(stages, realm):
	"""从凡人累计到某境界的每 10 人费用。"""
	total = {"gold": 0, "main": 0, "wood": 0, "ore": 0, "iron": 0}
	for r in REALMS[: REALMS.index(realm) + 1]:
		for k in total:
			total[k] += stages[r][k]
	return total


def tag(bonus_type, value):
	return OrderedDict([("type", bonus_type), ("val", value)])


def shape_bonus(shape):
	"""(形状, 大小) → ATTACK_SHAPE 奖励；None 原样返回。"""
	if not shape:
		return None
	kind, size = shape
	return OrderedDict([("type", "ATTACK_SHAPE"), ("val", size), ("addInfo", kind)])


def attack_shape(school, branch):
	"""近战普攻形状奖励（见 ATTACK_SHAPES）；没配的返回 None。"""
	return shape_bonus(ATTACK_SHAPE_BRANCHES.get((school, branch)) or ATTACK_SHAPES.get(school))


def creature_id(school, branch, realm):
	"""兵种键：凡人 mortal；炼气 swordQi；分支 swordFlyingFoundation（流派 + 分支 + 境界）。branch 是分支键字符串。"""
	if realm == "mortal":
		return "mortal"
	if realm == "qi":
		return f"{school}Qi"
	return f"{school}{branch[0].upper()}{branch[1:]}{REALM_SUFFIX[realm]}"


def spirit_beast_id(branch, realm):
	if realm == "qi":
		return "spiritBeastQi"
	return f"spiritBeast{branch[0].upper()}{branch[1:]}{REALM_SUFFIX[realm]}"


def trigger(script, **params):
	"""挂战斗事件脚本的加成（COMBAT_EVENT_TRIGGER），参数进 addInfo。"""
	b = OrderedDict([("type", "COMBAT_EVENT_TRIGGER"), ("subtype", script), ("val", 1)])
	if params:
		b["addInfo"] = OrderedDict(params)
	return b


def branch_abilities(school, branch, realm):
	"""分支节点的战斗能力（流派分支 v0.1 §二—§五之四）。筑基、金丹用入门节点，元婴、化神用大成节点。
	依赖基础技能的节点（御剑斩改造、守剑式、凝香、法修五行元素）和依赖镇守的节点（坚守、砥柱、山岳）暂不实现，见方案 6.3。"""
	mastery = realm in ("nascent", "spirit")
	a = OrderedDict()
	if school == "sword":
		if branch == "flying" and mastery:
			a["zhuxie"] = tag("CULTIVATION_ANTI_RANGED", 15)  # 诛邪：对远程单位 +15%
		if branch == "guard" and mastery:
			a["lanjian"] = tag("CULTIVATION_INTERCEPT", 15)  # 拦剑：本编队及相邻友军受远程单体 −15%（未做每轮 1 次）
		if branch == "array":
			a["jianming"] = trigger("sectAttack", mark="CULTIVATION_SWORD_MARK", markValue=15 if mastery else 10, markTurns=2)  # 剑鸣：剑痕
	elif school == "body":
		if branch == "berserk":
			a["xuezhan"] = tag("CULTIVATION_BLOOD_FURY", 5)  # 血战
			if mastery:
				a["pojun"] = trigger("sectAttack", splash=35, splashFrom="attacker")  # 破军：另对相邻一敌 35%
		if branch == "escort":
			a["gangqi"] = trigger("sectSupport", kind="shield", value=22 if mastery else 18, targets=1, radius=2)  # 罡气
	elif school == "alchemy":
		if branch == "poison":
			a["dandu"] = trigger("sectAttack", poison=11 if mastery else 8)  # 丹毒
		if branch == "healing":
			a["yaoqi"] = trigger("sectSupport", kind="heal", value=11 if mastery else 8, targets=1, radius=2)  # 药气
		if branch == "elixir":
			a["yaoyin"] = trigger("sectSupport", kind="elixir", value=8, targets=1, radius=2)  # 药引
	elif school == "beast":
		pact = 20 if branch == "armor" else 15
		a["shouqi"] = tag("CULTIVATION_BEAST_PACT", pact)  # 兽契：灵兽在场时受伤 −15%（灵甲 −20%）
		a["benming"] = trigger("sectSpiritBeast", creature="cultivation-core:" + spirit_beast_id(branch, realm), percent=50, rounds=6 if mastery else 4)  # 本命灵兽
		if branch == "pack":
			a["qunxi"] = trigger("sectAttack", followUp=100)  # 群袭
		if branch == "command":
			a["baojia"] = tag("CULTIVATION_FLANK", 13 if mastery else 12)  # 包夹
	elif school == "talisman":
		if branch == "blast":
			a["baolie"] = trigger("sectAttack", splash=50 if mastery else 35, splashFrom="target")  # 爆裂
		if branch == "ward":
			a["tishen"] = trigger("sectSupport", kind="substitute", value=18, targets=2 if mastery else 1, radius=2)  # 替身符
		if branch == "seal":
			a["fengling"] = trigger("sectAttack", mark="CULTIVATION_SEAL_MARK", markValue=18 if mastery else 12, markTurns=2)  # 封灵
	elif school == "spell":
		if branch == "barrier":
			a["yuanjie"] = tag("CULTIVATION_BARRIER", 8 if mastery else 5)  # 元界：2 格内友方受伤 −5%（大成 −8%）
	return a


def build_creatures(sheet: Sheet, base_creatures: dict):
	creatures = OrderedDict()
	std = sheet.realm_stats

	def make(cid, name, level, hp, attack, defense, speed, ranged, base_key, cost, upgrades, tags, power, description, art=None):
		base = base_creatures[base_key]
		g, sound = creature_graphics(base)
		art = art or ART_GRAPHICS.get(cid)
		if art:
			g = art_graphics(art)
		c = OrderedDict()
		c["name"] = {"singular": name, "plural": name}
		c["description"] = description
		c["faction"] = "castle"
		c["level"] = level
		c["special"] = True  # 不作为野外随机兵出现，也就不需要冒险地图动画
		c["advMapAmount"] = {"min": 10, "max": 30}
		# 设定的防御走自己的公式（防御系数 100/(100+防御)，由战斗脚本结算），原版攻防置 0 让原版公式不加不减
		c["attack"] = 0
		c["defense"] = 0
		c["hitPoints"] = max(1, round_half_up(hp))
		c["speed"] = speed
		c["damage"] = {"min": max(1, round_half_up(attack)), "max": max(1, round_half_up(attack))}
		c["cost"] = cost
		value = max(1, round_half_up(power * 100))
		c["fightValue"] = value
		c["aiValue"] = value
		c["growth"] = 1
		c["upgrades"] = upgrades
		abilities = OrderedDict()
		for k, v in tags.items():
			abilities[k] = v
		if ranged:
			c["shots"] = RANGED_SHOTS
			abilities["shooter"] = OrderedDict([("type", "SHOOTER")])
			abilities["shootingRange"] = OrderedDict([("type", "LIMITED_SHOOTING_RANGE"), ("val", ranged)])
		c["abilities"] = abilities
		c["graphics"] = g
		c["sound"] = sound
		creatures[cid] = c

	# 凡人：只有它能在弟子院招收；升级到六流派炼气
	mortal = std["mortal"]
	make("mortal", "凡人", 1, mortal["hp"], mortal["attack"], mortal["defense"], 3, 0, MORTAL_BASE,
		 scaled_cost(sheet.stages["mortal"]["gold"]),
		 [creature_id(s, None, "qi") for s in SCHOOLS],
		 OrderedDict([("realm", tag("CULTIVATION_REALM", 0)), ("defense", tag("CULTIVATION_DEFENSE", mortal["defense"]))]),
		 mortal["power"], "宗门招收的凡人弟子。可在修炼院培养成任一已掌握流派的炼气修士。")
	creatures["mortal"]["growth"] = sheet.facility["recruit"][0]  # 弟子院一级每周期 45

	for school, info in SCHOOLS.items():
		attr = sheet.school_attr[school]
		main_res = ELEMENTS[info["element"]]["resource"] if info["element"] else None
		for realm in REALMS[1:]:
			realm_index = REALMS.index(realm)
			cum = cumulative_stage(sheet.stages, realm)
			cost = scaled_cost(cum["gold"], cum["main"], cum["wood"], cum["ore"], cum["iron"], main_res)
			s = std[realm]
			variants = [(None, None)] if realm == "qi" else BRANCHES[school]
			for branch in variants:
				bkey, bname = branch
				if realm == "qi":
					coef = dict(attr)
					if "qiOverride" in attr:
						coef.update(attr["qiOverride"])
					speed = attr["speed"]
					strength_ratio = 1.0
					upgrades = [creature_id(school, b, "foundation") for b, _ in BRANCHES[school]]
					name = f"{info['name']}{REALM_NAMES[realm_index]}"
					desc = f"{info['name']}炼气。炼气不分支，筑基起须选一条分支。"
				else:
					battr = sheet.branch_attr[(school, bkey)]
					coef = {"hp": battr["hp"], "attack": battr["attack"], "defense": battr["defense"]}
					speed = battr["speed"]
					strength_ratio = battr["strength"]
					nxt = REALMS[realm_index + 1] if realm_index + 1 < len(REALMS) else None
					upgrades = [creature_id(school, bkey, nxt)] if nxt else []
					name = f"{info['name']}·{bname}{REALM_NAMES[realm_index]}"
					node = battr["entry"] if realm in ("foundation", "core") else battr["mastery"]
					desc = f"{battr['role']}分支。{'筑基入门' if realm in ('foundation', 'core') else '元婴大成'}：{node}"
				hp = s["hp"] * coef["hp"]
				attack = s["attack"] * coef["attack"]
				defense = s["defense"] + coef.get("defense", attr["defense"])
				tags = OrderedDict([
					("school", tag("CULTIVATION_SCHOOL", info["index"])),
					("realm", tag("CULTIVATION_REALM", realm_index)),
				])
				if bkey:
					tags["branch"] = tag("CULTIVATION_BRANCH", [b for b, _ in BRANCHES[school]].index(bkey) + 1)
				tags["defense"] = tag("CULTIVATION_DEFENSE", defense)
				if school == "sword":
					# 剑修流派特性：不受体修镇守牵引，炼气起生效（流派分支 §一.10）
					tags["tauntImmune"] = tag("CULTIVATION_TAUNT_IMMUNE", 1)
				tags["guard"] = trigger("sectGuard")  # 护盾回补、替身符消耗
				if bkey:
					tags.update(branch_abilities(school, bkey, realm))
				shape = None if attr["ranged"] else attack_shape(school, bkey)
				if shape:
					tags["attackShape"] = shape
				# AI 估值：等效战力 × √强度（骨架 §四的口径；分支强度按“相对标准兵种”的化神强度近似）
				if realm == "qi":
					strength = coef["hp"] * coef["attack"] * (100 + s["defense"] + attr["defense"]) / (100 + s["defense"])
				else:
					strength = strength_ratio
				power = s["power"] * math.sqrt(strength)
				art = f"cultivation-core/units/{school}/{ART_REALM_DIRS[realm]}" if school in ART_SCHOOLS else None
				make(creature_id(school, bkey, realm), name, realm_index + 1, hp, attack, defense, speed,
					 attr["range"] if attr["ranged"] else 0, info["base"], cost, upgrades, tags, power, desc, art)

	def beast_tags(bkey, realm, realm_index, s):
		t = OrderedDict([("realm", tag("CULTIVATION_REALM", realm_index)), ("defense", tag("CULTIVATION_DEFENSE", s["defense"])),
						 ("summoned", tag("CULTIVATION_SPIRIT_BEAST", 1)), ("guard", trigger("sectGuard"))])
		if bkey != "qi":
			t["expire"] = trigger("sectSpiritBeast", expire=True)  # 到期移出战场
		if bkey == "armor" and realm in ("nascent", "spirit"):
			t["huqun"] = tag("CULTIVATION_PACK_GUARD", 10)  # 护群：与灵兽相邻的友方受伤 −10%
		return t

	# 御兽本命灵兽（召唤物，不能招募、不能升级）。属性 = 御兽同境界标准 × 灵兽倍率；分支倍率见流派分支 §五之二
	beast_attr = {
		"qi": {"hp": 0.8, "attack": 0.6},
		"pack": {"hp": 0.8, "attack": {"foundation": 0.7, "core": 0.7, "nascent": 0.85, "spirit": 0.85}},
		"armor": {"hp": 1.3, "attack": 0.4},
		"command": {"hp": 0.8, "attack": 0.6},
	}
	for realm in REALMS[1:]:
		realm_index = REALMS.index(realm)
		s = std[realm]
		variants = [("qi", "唤灵")] if realm == "qi" else BRANCHES["beast"]
		for bkey, bname in variants:
			m = beast_attr[bkey]
			atk = m["attack"][realm] if isinstance(m["attack"], dict) else m["attack"]
			cid = spirit_beast_id(bkey, realm)
			label = "唤灵灵兽" if bkey == "qi" else f"{bname}本命灵兽"
			make(cid, f"{label}·{REALM_NAMES[realm_index]}", realm_index + 1, s["hp"] * m["hp"], s["attack"] * atk, s["defense"],
				 4, 0, SPIRIT_BEAST_BASE, {"gold": 0}, [],
				 beast_tags(bkey, realm, realm_index, s),
				 s["power"] * 0.3, "御兽编队召唤的灵兽，战后消散。")
			creatures[cid]["growth"] = 0
	return creatures


# ---------------------------------------------------------------------------
# 五、建筑与阵营补丁
# ---------------------------------------------------------------------------

def requirement(keys):
	"""建筑前置的逻辑表达式。无前置写成空的 allOf（引擎读空数组会越界）；补丁里必须写出来才能覆盖原版前置。"""
	if not keys:
		return ["allOf"]
	if len(keys) == 1:
		return [keys[0]]
	return ["allOf"] + [[k] for k in keys]


def building_cost(row, school_res=None):
	cost = OrderedDict()
	if row["gold"]:
		cost["gold"] = int(row["gold"])
	if row["wood"]:
		cost["wood"] = int(row["wood"] * SCALE)
	if row["ore"]:
		cost["ore"] = int(row["ore"] * SCALE)
	if row["main"] and school_res:
		cost[school_res] = int(row["main"] * SCALE)
	if row["iron"]:
		cost["yuntie"] = int(row["iron"] * SCALE)
	return cost


def building_display_name(name, level, max_level):
	if name in LEVEL_NAMES:
		return name + LEVEL_NAMES[name][level - 1]
	if max_level > 1 and name not in ("草庐", "议事堂", "宗门大殿", "仙宫"):
		return f"{name}{['一', '二', '三', '四', '五'][level - 1]}级" if name != "灵物库" else f"灵物库{['一', '二'][level - 1]}级"
	return name


def build_faction(sheet: Sheet):
	max_level = {}
	for (name, level) in sheet.buildings:
		max_level[name] = max(max_level.get(name, 0), level)

	buildings = OrderedDict()
	vein_costs = OrderedDict()
	special_school = {}
	school_by_special = {info["special"]: school for school, info in SCHOOLS.items()}
	for (name, level), row in sheet.buildings.items():
		if (name, level) not in BUILDING_KEYS:
			raise SystemExit(f"建筑总表里有未映射的建筑：{name} {level}")
		key, custom_id = BUILDING_KEYS[(name, level)]
		school = school_by_special.get(name)
		school_res = None
		if school and SCHOOLS[school]["element"]:
			school_res = ELEMENTS[SCHOOLS[school]["element"]]["resource"]
		b = OrderedDict()
		if custom_id is not None:
			b["id"] = custom_id
		b["name"] = building_display_name(name, level, max_level[name])
		effect = row["effect"].replace("（替代）", "（替代前一级）")
		if row["vein"]:
			effect += f"。建造另需本城灵脉稀有资源 {int(row['vein'])} 份"
		if school == "spell" and row["main"]:
			# 法修主资源要等宗门首次研究时才选定，建筑造价先按本城灵脉稀有收
			effect += f"。建造另需本城灵脉稀有资源 {int(row['main'])} 份"
		if row["limit"]:
			effect += f"。{row['limit']}"
		b["description"] = effect.rstrip("。") + "。"
		b["cost"] = building_cost(row, school_res)
		if key in UPGRADES:
			b["upgrades"] = UPGRADES[key]
		b["requires"] = requirement(REQUIRES[key])
		if row["vein"]:
			vein_costs[key] = int(row["vein"] * SCALE)
		if school == "spell" and row["main"]:
			vein_costs[key] = vein_costs.get(key, 0) + int(row["main"] * SCALE)
		if school:
			special_school[key] = school
		buildings[key] = b

	# 收入：大厅四级（原版大厅产出写在 produce 里）
	for key, name in [("villageHall", "草庐"), ("townHall", "议事堂"), ("cityHall", "宗门大殿"), ("capitol", "仙宫")]:
		buildings[key]["produce"] = {"gold": sheet.income[name]}
		if key != "villageHall":
			buildings[key]["upgrades"] = {"townHall": "villageHall", "cityHall": "townHall", "capitol": "cityHall"}[key]
	buildings["villageHall"]["mode"] = "auto"  # 开局自带
	# 灵物库的实际产出由引擎按本城灵脉结算（lib/cultivation）；这里给 1 份灵脉占位，避免原版按主资源补默认值
	buildings["resourceSilo"]["produce"] = {"wood": 0, "ore": 0}
	# 弟子院：1 级是凡人兵营（周产 45 写在凡人兵种上），2、3 级用 1 级兵种的周产加成
	recruit = sheet.facility["recruit"]
	buildings["discipleCourt2"]["bonuses"] = [{"type": "CREATURE_GROWTH", "subtype": "creatureLevel1", "val": recruit[1] - recruit[0]}]
	buildings["discipleCourt3"]["bonuses"] = [{"type": "CREATURE_GROWTH", "subtype": "creatureLevel1", "val": recruit[2] - recruit[0]}]
	buildings["discipleCourt3"]["upgradeReplacesBonuses"] = True
	buildings["dwellingLvl1"]["requires"] = requirement([])
	buildings["fort"]["requires"] = requirement(["dwellingLvl1"])
	for key in REMOVED_BUILDINGS:
		buildings[key] = None
	for key in DISABLED_BUILDINGS:
		buildings[key] = OrderedDict([("mode", "special"), ("requires", requirement([]))])

	structures = OrderedDict()
	art = {}
	if TOWN_ART.exists():
		art = json.loads(TOWN_ART.read_text(encoding="utf-8"))["core:castle"]["town"]["structures"]
	for key, src in STRUCTURE_SOURCES.items():
		if src in art:
			s = OrderedDict(art[src])
			structures[key] = s
	for key in REMOVED_BUILDINGS:
		structures[key] = None

	faction = OrderedDict()
	faction["core:castle"] = OrderedDict([
		("town", OrderedDict([
			("mageGuild", 5),
			("horde", []),
			("creatures", [["mortal"], [], [], [], [], [], []]),
			("buildings", buildings),
			("structures", structures),
			("hallSlots", HALL_SLOTS),
		])),
	])
	return faction, vein_costs, special_school


# ---------------------------------------------------------------------------
# 六、规则表（settings.cultivation.rules）
# ---------------------------------------------------------------------------

def stage_cost_per_person(stage):
	"""培养阶段每人费用，键 main 表示该流派主资源，由引擎按流派替换。"""
	cost = OrderedDict()
	if stage["gold"]:
		cost["gold"] = round_half_up(stage["gold"] / 10)
	if stage["main"]:
		cost["main"] = round_half_up(stage["main"])
	if stage["wood"]:
		cost["wood"] = round_half_up(stage["wood"])
	if stage["ore"]:
		cost["ore"] = round_half_up(stage["ore"])
	if stage["iron"]:
		cost["yuntie"] = round_half_up(stage["iron"])
	return cost


def build_rules(sheet: Sheet, vein_costs, special_school):
	stages = []
	for realm in REALMS:
		st = sheet.stages[realm]
		stages.append(OrderedDict([
			("realm", realm), ("cost", stage_cost_per_person(st)),
			("cultivateTurns", st["cultivate"]), ("breakthroughTurns", st["breakthrough"]),
		]))
	research = []
	for realm in REALMS[1:]:
		r = sheet.research[realm]
		cost = OrderedDict([("gold", int(r["gold"]))])
		if r["main"]:
			cost["main"] = int(r["main"] * SCALE)
		if r["wood"]:
			cost["wood"] = int(r["wood"] * SCALE)
		if r["ore"]:
			cost["ore"] = int(r["ore"] * SCALE)
		if r["iron"]:
			cost["yuntie"] = int(r["iron"] * SCALE)
		research.append(OrderedDict([("realm", realm), ("cost", cost), ("turns", r["turns"])]))
	transfer = []
	for realm in REALMS[1:]:
		t = sheet.transfer[realm]
		transfer.append(OrderedDict([("realm", realm), ("cost", {"gold": round_half_up(t["gold"] / 10), "main": round_half_up(t["main"])}),
									 ("turns", t["turns"])]))
	market = []
	for m in sheet.market:
		market.append(OrderedDict([
			("buyBasic", round_half_up(m["buyBasic"] / SCALE)), ("buyRare", round_half_up(m["buyRare"] / SCALE)),
			("sellBasic", round_half_up(m["sellBasic"] / SCALE)), ("sellRare", round_half_up(m["sellRare"] / SCALE)),
			("rareSwap", m["rareSwap"]), ("basicToRare", m["basicToRare"]),
			("rareCap", m["rareCap"] * SCALE), ("basicCap", m["basicCap"] * SCALE),
		]))
	schools = OrderedDict()
	for school, info in SCHOOLS.items():
		schools[school] = OrderedDict([
			("index", info["index"]), ("name", info["name"]), ("element", info["element"]),
			("specialBuildings", [f"{school}Special1", f"{school}Special2"]),
			("heroClasses", info["heroClasses"]),
			("branches", [b for b, _ in BRANCHES[school]]),
		])
	vault = sheet.buildings[("灵物库", 1)], sheet.buildings[("灵物库", 2)]

	rules = OrderedDict()
	rules["enabled"] = True
	rules["aiAutoManage"] = True  # 电脑玩家的培养、研究由服务器按简单规则托管（Nullkiller2 不懂修炼院）
	rules["factions"] = ["castle"]
	rules["resourceScale"] = SCALE
	rules["elements"] = OrderedDict((k, v["resource"]) for k, v in ELEMENTS.items())
	rules["schools"] = schools
	rules["realms"] = REALMS
	rules["heroLevelsPerRealm"] = 5
	rules["heroes"] = OrderedDict([
		("hideBattleImage", True),  # 英雄本人以肉身上场，战场两侧不画英雄
		("bodyLevels", False),  # 肉身不走指挥官升级（不弹选技能窗口、不加每级属性）
		("startingHeroes", [f"core:{k}" for k in STARTING_HEROES]),
	])
	rules["startingResources"] = OrderedDict([
		("gold", 20000), ("wood", 20 * SCALE), ("ore", 20 * SCALE),
		("crystal", 8 * SCALE), ("gems", 8 * SCALE), ("mercury", 8 * SCALE), ("sulfur", 8 * SCALE), ("xirang", 8 * SCALE),
		("yuntie", 0),
	])
	rules["buildings"] = OrderedDict([
		("trainingHall", [f"trainingHall{i}" for i in range(1, 6)]),
		("library", [f"mageGuild{i}" for i in range(1, 6)]),
		("spiritVault", ["resourceSilo", "spiritVault2"]),
		("guestPeak", ["tavern", "guestPeak2"]),
		("market", "marketplace"),
		("specialLimit", 3),
		("veinCost", vein_costs),
		("specialSchool", special_school),
	])
	# 灵物库 Lv1 每 2 回合 3 份 → ×10 后每回合 15；Lv2 每回合 3 份 → 30
	rules["spiritVault"] = OrderedDict([("perTurn", [15, 30])])
	rules["recruit"] = OrderedDict([("carryOver", False), ("fortPercent", [0, 50, 100])])
	rules["training"] = OrderedDict([
		("stages", stages),
		("queues", sheet.facility["queues"]),
		("capacity", sheet.facility["capacity"]),
		("specialTurnPercent", 20), ("veinTurnPercent", 10), ("specialCostPercent", 15),
		("rounding", "nearest"), ("minStageTurns", 1),
		("refundOnCancel", False),
	])
	rules["research"] = OrderedDict([
		("realms", research),
		("speedPercent", sheet.facility["speed"]),
		("projects", sheet.facility["projects"]),
		("heroBonusPercent", 25),
	])
	rules["transfer"] = transfer
	rules["mercenaries"] = [OrderedDict([("realm", m["realm"]), ("price", round_half_up(m["gold"] / 10)),
										 ("pool", m["pool"]), ("guestPeakLevel", m["tavernLevel"])]) for m in sheet.mercenaries]
	rules["awakening"] = OrderedDict([("lastDay", 39), ("multiplier", 2)])
	rules["market"] = OrderedDict([("rates", market), ("noTrade", ["yuntie"]),
								   ("basic", ["wood", "ore"]), ("rare", [v["resource"] for v in ELEMENTS.values()])])
	return rules


# ---------------------------------------------------------------------------
# 七、英雄、矿点、加成类型
# ---------------------------------------------------------------------------

# 英雄（2026-12-01 用户试玩反馈：“测试地图的英雄没有使用已经制作好 sprite 的新英雄”“战斗时旁边的英雄形象应该去掉”
# “按之前设定的英雄要直接作为单位上场作战”）：
# - 名字：设定《英雄系统准备 v1》第二节的 6 名具名英雄；其余 10 个英雄位是引擎会话起的临时名（用户选“我先起临时名”，待设定定，见 NAMING.md）。
#   原版英雄位的男女不改，名字按男女分配。具名宗主沈砚秋、陆长庚进规则表 heroes.startingHeroes：随机开局优先给人类玩家，电脑尽量不抽到。
# - 头像：同流派共用美术 hero-sprites-2026-11-22 导进 cultivation-map 的宗主头像（生成时拷进本模组，见 copy_hero_portraits）；大地图行走动画由美术按职业（骑士 AH00_ / 牧师 AH01_）导出。
# - 肉身：英雄本人借 VCMI 指挥官（commander）上场，同流派共用一个肉身兵种（名牌显示英雄名），数值按【骨架】第五节的炼气 Lv1 公式，
#   暂不随等级、四维成长（第 3 周英雄系统）。阵亡后本场不能再施法，回到本宗城镇（来访或回合开始时驻城）免费复原（用户选）。
#   用户选“先请美术出战斗帧”：美术把沈砚秋、陆长庚的战斗帧导到 Sprites/cultivation-core/units/hero/<流派>.json 之前，
#   不生成肉身兵种、不开指挥官模块，只是战场两侧不画英雄（heroes.hideBattleImage）。
# 宗主头像：美术导进 cultivation-map（cultmap/hero/<流派>/）；英雄 images 只能引用本模组和硬依赖里的图（JSON 校验），所以生成时拷一份过来
HERO_PORTRAIT_SRC = ENGINE / "Mods" / "cultivation-map" / "Content"
HERO_PORTRAIT = "cultivation-core/heroes/{school}/portrait-{size}.png"
HERO_BODY_ART = "cultivation-core/units/hero/{school}"
TEMP_HERO_BIO = "临时名字，具名英雄待设定。"
HERO_TEXTS = OrderedDict([
	# 原版英雄键：(名字, 小传)。剑修 = 骑士职业，体修 = 牧师职业（SCHOOLS 的 heroClasses）
	("orrin", ("沈砚秋", "默认剑修宗主，攻守均衡。")),
	("valeska", ("裴照雪", "以神识见长的剑修，剑诀更痛，普攻和生命偏低。")),
	("edric", ("程砺锋", "武力见长的剑修，品阶低一档，靠普攻破敌。")),
	("sylvia", ("白听澜", TEMP_HERO_BIO)),
	("lordHaart", ("顾行舟", TEMP_HERO_BIO)),
	("sorsha", ("林栖梧", TEMP_HERO_BIO)),
	("christian", ("温既白", TEMP_HERO_BIO)),
	("tyris", ("秦素衣", TEMP_HERO_BIO)),
	("rion", ("陆长庚", "默认体修宗主，标准的护阵肉盾。")),
	("adela", ("岳红缨", "偏攻的体修，普攻和反击更痛，也能照应前排。")),
	("cuthbert", ("宁守拙", "纯粹的肉盾体修，品阶低一档。")),
	("adelaide", ("柳青禾", TEMP_HERO_BIO)),
	("ingham", ("雷振川", TEMP_HERO_BIO)),
	("sanya", ("常小满", TEMP_HERO_BIO)),
	("loynis", ("祁铁山", TEMP_HERO_BIO)),
	("caitlin", ("叶疏桐", TEMP_HERO_BIO)),
])
STARTING_HEROES = ["orrin", "rion"]  # 沈砚秋、陆长庚（《英雄系统准备 v1》：剑修开局给沈砚秋，体修开局给陆长庚）
# 【骨架】第五节：初始四维（武力 / 体魄 / 神识 / 灵蕴）与战斗移动
HERO_BODIES = OrderedDict([
	("sword", {"id": "heroSword", "name": "剑修英雄", "stats": (5, 4, 3, 1), "speed": 5}),
	("body", {"id": "heroBody", "name": "体修英雄", "stats": (3, 6, 2, 2), "speed": 4}),
])


def hero_school(hero):
	return next((s for s, info in SCHOOLS.items() if hero.get("class") in info["heroClasses"]), "sword")


def build_heroes():
	heroes = load_json_with_comments(ENGINE / "config" / "heroes" / "castle.json")
	assert set(heroes) == set(HERO_TEXTS), sorted(set(heroes) ^ set(HERO_TEXTS))
	out = OrderedDict()
	for key, hero in heroes.items():
		school = hero_school(hero)
		out[f"core:{key}"] = OrderedDict([
			("army", [{"creature": f"{school}Qi", "min": 20, "max": 20}]),
			# 专长图标照原版（UN32 / UN44 第 index 帧）；写了 images 就必须四项写全
			("images", OrderedDict([("large", HERO_PORTRAIT.format(school=school, size="large")),
									("small", HERO_PORTRAIT.format(school=school, size="small")),
									("specialtyLarge", f"UN44.DEF:0:{hero['index']}"),
									("specialtySmall", f"UN32.DEF:0:{hero['index']}")])),
		])
	return out


def copy_hero_portraits():
	for school in sorted({hero_school(h) for h in load_json_with_comments(ENGINE / "config" / "heroes" / "castle.json").values()}):
		for sprites in ("Sprites", "Sprites2x", "Sprites3x"):
			for size in ("large", "small"):
				src = HERO_PORTRAIT_SRC / sprites / "cultmap" / "hero" / school / f"portrait-{size}.png"
				if not src.exists():
					if sprites == "Sprites":
						raise SystemExit(f"缺宗主头像 {src}（美术 hero-sprites-2026-11-22 导出到 cultivation-map）")
					continue
				dest = MOD / "Content" / sprites / HERO_PORTRAIT.format(school=school, size=size)
				dest.parent.mkdir(parents=True, exist_ok=True)
				shutil.copyfile(src, dest)


def build_hero_translations():
	"""英雄名字、小传走中文译名（原版英雄的中文名由 chinese-translation 给，本模组在它之后加载、覆盖）。"""
	data = OrderedDict()
	for key, (name, bio) in HERO_TEXTS.items():
		data[f"hero.core.{key}.name"] = name
		data[f"hero.core.{key}.biography"] = bio
	return data


def hero_body_art_ready():
	return all((MOD / "Content" / "Sprites" / f"{HERO_BODY_ART.format(school=s)}.json").exists() for s in HERO_BODIES)


def build_hero_bodies(sheet: Sheet, base_creatures: dict):
	"""英雄肉身兵种与骑士、牧师职业的 commander。数值 =【骨架】第五节炼气 Lv1：攻击 = 标准攻击 × 5 ×（1 + 4% × 武力），
	生命 = 标准生命 × 8 ×（1 + 5% × 体魄），防御 = 标准防御 +（体魄 − 10）。"""
	qi = sheet.realm_stats["qi"]
	creatures = OrderedDict()
	classes = OrderedDict()
	for school, body in HERO_BODIES.items():
		info = SCHOOLS[school]
		might, physique, _, _ = body["stats"]
		attack = round_half_up(qi["attack"] * 5 * (1 + 0.04 * might))
		hp = round_half_up(qi["hp"] * 8 * (1 + 0.05 * physique))
		defense = max(0, qi["defense"] + physique - 10)
		_, sound = creature_graphics(base_creatures[info["base"]])
		abilities = OrderedDict([
			("school", tag("CULTIVATION_SCHOOL", info["index"])),
			("realm", tag("CULTIVATION_REALM", 1)),
			("defense", tag("CULTIVATION_DEFENSE", defense)),
			("tauntImmune", tag("CULTIVATION_TAUNT_IMMUNE", 1)),  # 镇守对英雄无效（流派分支：英雄、剑修编队不受影响）
			("guard", trigger("sectGuard")),
		])
		strength = (hp / qi["hp"]) * (attack / qi["attack"]) * (100 + defense) / (100 + qi["defense"])
		value = max(1, round_half_up(qi["power"] * math.sqrt(strength) * 100))
		c = OrderedDict()
		c["name"] = {"singular": body["name"], "plural": body["name"]}
		c["description"] = f"{info['name']}英雄本人（肉身）。阵亡后本场不能再施法，回到本宗城镇免费复原。"
		c["faction"] = "castle"
		c["level"] = 1
		c["special"] = True  # 不进随机野怪、不能招收
		c["attack"] = 0
		c["defense"] = 0
		c["hitPoints"] = hp
		c["speed"] = body["speed"]
		c["damage"] = {"min": attack, "max": attack}
		c["cost"] = {"gold": 0}
		c["resurrectionPrice"] = {}  # 复原不收费：引擎回城、回合开始时直接复原，不弹询问
		c["fightValue"] = value
		c["aiValue"] = value
		c["growth"] = 0
		c["upgrades"] = []
		c["abilities"] = abilities
		c["graphics"] = art_graphics(HERO_BODY_ART.format(school=school))
		c["sound"] = sound
		creatures[body["id"]] = c
		for hero_class in info["heroClasses"]:
			classes[f"core:{hero_class}"] = {"commander": body["id"]}
	return creatures, classes


def build_mines(sheet: Sheet):
	gold = sheet.income.get("灵石矿", 1500)
	basic = 3 * SCALE
	rare = 15  # 每 2 回合 3 份 → ×10 后每回合 15
	types = OrderedDict([
		("goldMine", gold), ("sawmill", basic), ("orePit", basic),
		("crystalCavern", rare), ("gemPond", rare), ("alchemistLab", rare), ("sulfurDune", rare),
	])
	mines = {"core:mine": {"types": OrderedDict((k, {"defaultQuantity": v}) for k, v in types.items())}}
	# 地图资源堆：设定“地图拾取 灵石 500–1,500、基础 5–10 份、稀有 3–6 份”，灵石以外 ×10 计量
	piles = OrderedDict((r, {"amountMultiplier": SCALE}) for r in ["wood", "ore", "mercury", "sulfur", "crystal", "gems"])
	piles["gold"] = {"amounts": list(range(5, 16))}
	mines["core:resource"] = {"types": piles}
	return mines


def build_bonuses():
	b = OrderedDict()
	b["CULTIVATION_SCHOOL"] = {"description": "{流派}\n1 剑修、2 体修、3 御兽、4 符修、5 丹修、6 法修。", "hidden": True}
	b["CULTIVATION_REALM"] = {"description": "{境界}\n0 凡人、1 炼气、2 筑基、3 金丹、4 元婴、5 化神。", "hidden": True}
	b["CULTIVATION_BRANCH"] = {"description": "{分支}\n1 输出、2 抗伤、3 辅助。", "hidden": True}
	b["CULTIVATION_DEFENSE"] = {"description": "{防御}\n受到伤害 × 100 /（100 + 防御）。", "hidden": True}
	b["CULTIVATION_TAUNT_IMMUNE"] = {"description": "{不受镇守}\n不受体修镇守牵引。", "hidden": True}
	b["CULTIVATION_SPIRIT_BEAST"] = {"description": "{本命灵兽}\n御兽编队召唤的灵兽。", "hidden": True}
	shown = [
		("CULTIVATION_ANTI_RANGED", "诛邪", "对远程单位造成的伤害 +${val}%。"),
		("CULTIVATION_INTERCEPT", "拦剑", "本编队及相邻友军受到远程攻击时伤害 −${val}%。"),
		("CULTIVATION_SWORD_MARK", "剑痕", "受到我方普通编队的伤害 +${val}%。"),
		("CULTIVATION_SEAL_MARK", "封灵", "造成的伤害 −${val}%。"),
		("CULTIVATION_BLOOD_FURY", "血战", "普攻与反击 +${val}%，本编队每阵亡开战人数的 10% 再 +5%（额外最多 +25%）。"),
		("CULTIVATION_FLANK", "包夹", "友方普攻与本编队或其灵兽相邻的目标时伤害 +${val}%。"),
		("CULTIVATION_BARRIER", "元界", "2 格内的友方受到伤害 −${val}%。"),
		("CULTIVATION_BEAST_PACT", "兽契", "本方灵兽在场时受到伤害 −${val}%。"),
		("CULTIVATION_PACK_GUARD", "护群", "与本灵兽相邻的友方受到伤害 −${val}%。"),
		("CULTIVATION_SUBSTITUTE", "替身符", "下一次受到攻击时伤害 −${val}%。"),
		("CULTIVATION_ELIXIR", "药力", "下一次普攻伤害 +${val}%。"),
		("CULTIVATION_SHIELD", "护盾", "可抵消 ${val} 点伤害。"),
	]
	for key, name, text in shown:
		b[key] = {"description": "{" + name + "}\n" + text, "hidden": False}
	b["CULTIVATION_BEAST_EXPIRE"] = {"description": "{灵兽持续}\n还剩 ${val} 轮。", "hidden": True}
	return b


def copy_scripts():
	"""把手写的 Lua 战斗脚本（SCRIPTS_SRC）整目录拷进模组的 Content/scripts/，先清掉旧的，免得删掉的脚本还留在模组里。"""
	dest = MOD / "Content" / "scripts"
	shutil.rmtree(dest, ignore_errors=True)
	shutil.copytree(SCRIPTS_SRC, dest)


def copy_static():
	"""把手写文件（STATIC_SRC）按相对路径逐个拷进模组，覆盖同名文件；模组里其他文件（生成文件、美术图）不动。"""
	for src in sorted(STATIC_SRC.rglob("*")):
		if src.is_file() and src.name != ".DS_Store":
			dest = MOD / src.relative_to(STATIC_SRC)
			dest.parent.mkdir(parents=True, exist_ok=True)
			shutil.copyfile(src, dest)


def build_beasts(base_creatures: dict):
	"""野外妖兽：11 个新兵种 + “妖兽”阵营（见 BEASTS）。返回 (creatures, faction)。"""
	creatures = OrderedDict()
	for cid, (art, name, host, level, stats, description) in BEASTS.items():
		s = dict(zip(BEAST_STAT_KEYS, stats))
		base = base_creatures[host]
		c = OrderedDict()
		c["name"] = {"singular": name, "plural": name}
		c["description"] = description
		c["faction"] = BEAST_FACTION
		c["level"] = level
		c["cost"] = {"gold": s["gold"]}
		c["fightValue"] = s["fightValue"]
		c["aiValue"] = s["aiValue"]
		c["growth"] = s["growth"]
		c["horde"] = s["horde"]
		c["hitPoints"] = s["hitPoints"]
		c["speed"] = s["speed"]
		c["attack"] = s["attack"]
		c["defense"] = s["defense"]
		c["damage"] = {"min": s["dmgMin"], "max": s["dmgMax"]}
		c["advMapAmount"] = {"min": s["advMin"], "max": s["advMax"]}
		c["upgrades"] = []  # 不能在野外升级点升成原版兵种
		c["abilities"] = OrderedDict(base.get("abilities", {}))  # 原版能力（飞行、施法等）照抄，设定的妖兽技能以后接
		shape = shape_bonus(BEAST_ATTACK_SHAPES.get(cid))
		if shape:
			c["abilities"]["attackShape"] = shape
		g = art_graphics(f"{BEAST_ART}/{art}")
		g["map"] = f"{BEAST_ART}/{art}-map"
		g["mapMask"] = ["VV", "VA"]  # 原版大地图怪物的 2×2 占格，右下格可访问
		c["graphics"] = g
		c["sound"] = base["sound"]
		creatures[cid] = c
	faction = OrderedDict([(BEAST_FACTION, OrderedDict([
		("name", "妖兽"),
		("description", "野外妖兽，不建城，只作为大地图上的游荡妖兽与守军出现。"),
		("alignment", "none"),
		("nativeTerrain", "none"),
		("boat", "boatFortress"),
		("creatureBackground", {"120px": "TPCASNEU", "130px": "CRBKGNEU"}),  # 借原版中立兵种的兵种卡底图
	]))])
	return creatures, faction


def build_scripts():
	"""战斗脚本注册表：伤害公式补丁 + 分支事件脚本（手写，源文件在 tools/core_gen/scripts/，生成时拷进 Content/scripts/）。"""
	def schema(props):
		return {"properties": OrderedDict((k, {"type": t}) for k, t in props.items()), "additionalProperties": False}

	return OrderedDict([
		("core:damageCalculator", {"patches": {"appendItems": ["damage/sectFormula"]}}),
		("sectAttack", OrderedDict([
			("implements", "combatEvent"), ("script", "combat/sectAttack"), ("patches", []), ("priority", 100),
			("schema", schema({"mark": "string", "markValue": "integer", "markTurns": "integer", "poison": "integer",
							   "splash": "integer", "splashFrom": "string", "followUp": "integer"})),
			("description", "{命中效果}\n普攻命中后附加分支效果（剑痕、封灵、丹毒、破军、爆裂、群袭）。"),
		])),
		("sectSupport", OrderedDict([
			("implements", "combatEvent"), ("script", "combat/sectSupport"), ("patches", []), ("priority", 100),
			("schema", schema({"kind": "string", "value": "integer", "targets": "integer", "radius": "integer"})),
			("description", "{护持}\n本编队每次行动后照应 2 格内的友军（罡气、药气、药引、替身符）。"),
		])),
		("sectGuard", OrderedDict([
			("implements", "combatEvent"), ("script", "combat/sectGuard"), ("patches", []), ("priority", 150),
			("schema", schema({})),
			("description", "{护身}\n护盾抵消伤害；替身符受击后消耗。"),
		])),
		("sectSpiritBeast", OrderedDict([
			("implements", "combatEvent"), ("script", "combat/sectSpiritBeast"), ("patches", []), ("priority", 100),
			("schema", schema({"creature": "string", "percent": "integer", "rounds": "integer", "expire": "boolean"})),
			("description", "{本命灵兽}\n开战时灵兽随编队出场，持续数轮。"),
		])),
		("sectPoisonTick", OrderedDict([
			("implements", "combatEvent"), ("script", "combat/sectPoisonTick"), ("patches", []), ("priority", 100),
			("schema", schema({})),
			("description", "{中毒}\n每回合开始受到 ${val} 点伤害。"),
		])),
	])


# ---------------------------------------------------------------------------
# 八、写文件
# ---------------------------------------------------------------------------

HEADER = "// 由 tools/core_gen/gen.py 生成，请勿手改；数字来自《修仙宗门争霸_城镇经营数值_v0.3.xlsx》。\n"


def write_json(path: Path, data, header=True):
	path.parent.mkdir(parents=True, exist_ok=True)
	text = json.dumps(data, ensure_ascii=False, indent="\t")
	path.write_text((HEADER if header else "") + text + "\n", encoding="utf-8")


def k_building(text_id, prefix):
	"""building.core.castle.<建筑键>.name → 建筑键。"""
	return text_id[len(prefix):].split(".")[0]


def update_translations(faction):
	"""城堡建筑的中文译名与 faction.json 同源；删掉已移除建筑的旧译名。"""
	path = OUT / "translations" / "towns-chinese.json"  # copy_static 刚从 static/ 拷来的底稿
	data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=OrderedDict)
	prefix = "building.core.castle."
	touched = faction["core:castle"]["town"]["buildings"]
	for key in [k for k in data if k.startswith(prefix)]:
		if k_building(key, prefix) in touched and "name" in (touched[k_building(key, prefix)] or {"name": ""}):
			del data[key]
	for key, b in touched.items():
		if b is None or "name" not in b:
			continue
		data[f"{prefix}{key}.name"] = b["name"]
		data[f"{prefix}{key}.description"] = b["description"]
	data = OrderedDict(sorted(data.items()))
	path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


MOD_JSON_TEMPLATE = OrderedDict([
	("name", "修仙宗门玩法"),
	("description", "宗门阵营（原版城堡改造）、9 种资源、六流派 18 分支兵种、培养与研究规则（纯 JSON，规则由引擎 lib/cultivation 结算）。"
					 "数据由 tools/core_gen/gen.py 从设定数值表生成。只有引擎会话改这个 mod。2026-11-24 起，Claude Code。"),
	("version", "0.2.0"),
	("author", "Claude Code"),
	("modType", "Mechanics"),
	("keepDisabled", True),
	("depends", ["vcmi"]),
	("softDepends", ["chinese-translation", "cultivation-map", "cultivation-town"]),
	("chinese", {"translations": [
		"config/translations/artifacts-chinese.json",
		"config/translations/creatures-chinese.json",
		"config/translations/maps-chinese.json",
		"config/translations/towns-chinese.json",
		"config/translations/resources-chinese.json",
		"config/translations/heroes-chinese.json",
	]}),
	("settings", None),
	("resources", ["config/resources.json"]),
	("bonuses", ["config/sect/bonuses.json"]),
	("scripts", ["config/sect/scripts.json"]),
	("creatures", ["config/sect/creatures.json", "config/beasts/creatures.json"]),
	("factions", ["config/sect/faction.json", "config/beasts/faction.json"]),
	("heroes", ["config/sect/heroes.json"]),
	("objects", ["config/objects.json", "config/sect/mines.json"]),
	("terrains", ["config/terrains.json"]),
	("templates", ["config/rmg/skeleton.json"]),
])


def write_mod_json(rules, hero_bodies=False):
	mod = OrderedDict(MOD_JSON_TEMPLATE)
	if hero_bodies:
		mod["creatures"] = mod["creatures"] + ["config/sect/heroBodies.json"]
		mod["heroClasses"] = ["config/sect/heroClasses.json"]
	# 规则表指纹：引擎按设置对象缓存解析结果，指纹变了就重新解析
	rules = OrderedDict(rules)
	rules["fingerprint"] = hashlib.sha1(json.dumps(rules, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
	mod["settings"] = OrderedDict([
		# 陆地行动力和兵速无关，固定 2000（平地每格 100，走 20 格）；2026-11-24 探路④
		("heroes", {"movementPointsLand": [2000]}),
		# 设定没有原版的“某某周”“瘟疫月”“双倍月”，招收只来自弟子院
		("creatures", {"allowRandomSpecialWeeks": False, "weekSpecialProbability": 0,
					   "monthDoubleGrowthProbability": 0, "monthPlagueProbability": 0}),
		("cultivation", {"rules": rules}),
	])
	if hero_bodies:
		mod["settings"]["modules"] = {"commanders": True}  # 英雄肉身借指挥官上场
	write_json(MOD / "mod.json", mod)


def main():
	parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	parser.add_argument("--xlsx", type=Path, default=Path(os.environ.get("CORE_XLSX", DEFAULT_XLSX)))
	args = parser.parse_args()

	sheet = Sheet(args.xlsx)
	base = engine_creatures()
	creatures = build_creatures(sheet, base)
	faction, vein_costs, special_school = build_faction(sheet)
	rules = build_rules(sheet, vein_costs, special_school)

	write_json(OUT / "sect" / "creatures.json", creatures)
	write_json(OUT / "sect" / "faction.json", faction)
	write_json(OUT / "sect" / "heroes.json", build_heroes())
	copy_hero_portraits()
	hero_bodies = hero_body_art_ready()
	for stale in ("heroBodies.json", "heroClasses.json"):
		(OUT / "sect" / stale).unlink(missing_ok=True)
	if hero_bodies:
		bodies, hero_classes = build_hero_bodies(sheet, base)
		write_json(OUT / "sect" / "heroBodies.json", bodies)
		write_json(OUT / "sect" / "heroClasses.json", hero_classes)
	write_json(OUT / "sect" / "mines.json", build_mines(sheet))
	write_json(OUT / "sect" / "bonuses.json", build_bonuses())
	beasts, beast_faction = build_beasts(base)
	write_json(OUT / "beasts" / "creatures.json", beasts)
	write_json(OUT / "beasts" / "faction.json", beast_faction)
	write_json(OUT / "sect" / "scripts.json", build_scripts())
	copy_scripts()
	copy_static()  # 须在 update_translations 之前：它在 towns-chinese.json 底稿上写城堡建筑译名
	update_translations(faction)
	write_json(OUT / "translations" / "heroes-chinese.json", build_hero_translations(), header=False)
	write_mod_json(rules, hero_bodies)
	n_branch = sum(1 for c in creatures if c != "mortal" and not c.endswith("Qi") and not c.startswith("spiritBeast"))
	print("英雄肉身：" + ("已开（指挥官模块）" if hero_bodies else "美术战斗帧未到，暂不开（" + "、".join(HERO_BODY_ART.format(school=s) for s in HERO_BODIES) + "）"))
	print(f"妖兽 {len(beasts)} 个；兵种 {len(creatures)} 个（分支兵种 {n_branch}），建筑 {sum(1 for b in faction['core:castle']['town']['buildings'].values() if b and b.get('mode') != 'special')} 个等级")


if __name__ == "__main__":
	main()
