"""mapgen 地图 → VCMI .vmap 导出器。

    python3 -m mapgen.export_vmap --seed 20261120 [--size 97] [--lineages 剑修,体修,符修,丹修]
                                  [--factions castle,rampart,necropolis,tower] [--map-json 路径]
                                  [--out 文件] [--install] [--no-check]

流程：mapgen 生成（或读 map.json）→ 按 config/vmap_mapping.json 把地形、物件、守军换成原版 VCMI 内容 →
vcmi/vmap_tool.cpp（链接已构建的 libvcmi）用引擎自己的编辑操作建图并保存 → 用引擎读回检查。
默认输出 results/mapgen/seed-N/xiuxian-seedN.vmap；--install 再复制到
~/Library/Application Support/vcmi/Maps/XiuxianMapgen-seedN.vmap（只写这一个文件名）。
"""
import argparse
import hashlib
import heapq
import json
import math
import os
import shutil
import sys
from collections import Counter

from . import vcmi_tool
from .cli_options import add_generation_args, option_tag, option_title, options_from_args
from .generator import generate, load_config
from .layout import hub_kind

HERE = os.path.dirname(os.path.abspath(__file__))
MAPPING_PATH = os.path.join(HERE, "config", "vmap_mapping.json")
ROOT = os.path.dirname(HERE)
INSTALL_DIR = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "vcmi", "Maps")
CHECK_MODS = ["cultivation-map", "cultivation-town"]
BENIGN_LOG = ("Stream seek failed", "music/", "musicTheme", "Data in dungeon is invalid", "Loading mod: Issues found")


def load_mapping(path=None):
    with open(path or MAPPING_PATH, encoding="utf-8") as f:
        return json.load(f)


def _pick(options, key):
    """按物件 id 稳定地从列表里挑一个（同一张图每次一样）。"""
    h = int(hashlib.sha1(key.encode("utf-8")).hexdigest(), 16)
    return options[h % len(options)]


class Exporter:
    def __init__(self, m, mapping, factions=None):
        self.m = m
        self.mp = mapping
        self.cfg = load_config()
        self.w = m["width"]
        self.terrain = m["terrain"]
        self.zones = m["zones"]
        tmap = mapping["terrain"]
        self.passable = {(x, y) for y in range(self.w) for x in range(self.w) if self.terrain[y][x] in ".=fh%:"}
        ug = m.get("underground")
        self.ug_passable = ({(x, y) for y in range(self.w) for x in range(self.w) if ug["terrain"][y][x] in ".=fh%:"}
                            if ug else set())
        self.obj_cells = {(o["x"], o["y"]) for o in m["objects"] if not o.get("level")}
        self.ug_obj_cells = {(o["x"], o["y"]) for o in m["objects"] if o.get("level")}
        self.sea_gate_guards = set((m.get("water") or {}).get("sea_gate_guards", []))
        lins = [L["lineage"] for L in m["params"]["lineages"]]
        fac = mapping["factions"]
        if factions:
            self.factions = list(factions)
            self.faction_note = "命令行指定"
        else:
            self.factions = [fac["lineage"].get(l) or fac["fallback"][l] for l in lins]
            self.faction_note = "按流派对应；%s" % ("、".join("%s→%s（回退）" % (l, fac["fallback"][l])
                                                       for l in lins if l not in fac["lineage"]) or "无回退")
        self.colors = mapping["players"]["colors"]
        self.town_dist = self._town_distance()
        self.monsters = self.cfg["monsters"]

    # ---------------------------------------------------------------- 工具
    def _town_distance(self):
        cost = {".": 1, "=": 1, "f": 2, "h": 2, "%": 1, ":": 2}
        dist = {}
        heap = []
        for o in self.m["objects"]:
            if o["type"] == "town":
                dist[(o["x"], o["y"])] = 0
                heap.append((0, (o["x"], o["y"])))
        heapq.heapify(heap)
        while heap:
            d, (x, y) = heapq.heappop(heap)
            if d > dist[(x, y)]:
                continue
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (x + dx, y + dy)
                    if (dx or dy) and n in self.passable:
                        nd = d + cost[self.terrain[n[1]][n[0]]]
                        if nd < dist.get(n, math.inf):
                            dist[n] = nd
                            heapq.heappush(heap, (nd, n))
        return dist

    def title(self, seed_label):
        """游戏里显示的地图名，带上生成参数（第九轮），如「修仙宗门争霸 · seed 7 · 水30% · 2陆 · 6岛 · 4洞」。
        第三版以前的 map.json 没有完整的生成选项，沿用旧名字。"""
        try:
            return option_title(load_config(), self.m["params"]["options"], seed_label)
        except (KeyError, TypeError, ValueError):
            return "修仙宗门争霸 · mapgen seed %s" % seed_label

    def _neighbors(self, x, y):
        return [(x + dx, y + dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                if (dx or dy) and 0 <= x + dx < self.w and 0 <= y + dy < self.w]

    def _unit_class(self, unit):
        name = unit["name"]
        if name in self.monsters["species"]:
            return self.monsters["species"][name]
        return self.mp["creatures"]["identity_class"].get(name, "修士")

    def _unit_power(self, unit):
        mc = self.cfg["monsters"]
        return unit["count"] * mc["realm_unit_power"][unit["realm"]] * mc["class_factor"].get(self._unit_class(unit), 1.0)

    def _creature(self, cls, realm):
        cr = self.mp["creatures"]
        row = cr["by_class"].get(cls) or cr["by_class"]["修士"]
        return row[cr["realm_index"][realm]]

    def _head_power(self, guard):
        head = guard.get("head")
        if not head:
            return 0
        hp = self.mp["creatures"]["head_power"]
        if guard.get("tier") == "yao_wang":
            return hp["妖王"]
        return hp["凶兽化神"] if head.get("realm") == "化神" else hp["凶兽元婴"]

    def monster_for(self, guard):
        """单一兵种的野怪：取战力最大的一组的兵种，总战力 = 守军等效战力 + 头目估值。"""
        units = guard.get("units") or []
        main = max(units, key=self._unit_power) if units else {"name": "修士", "realm": guard.get("realm", "筑基")}
        return {"creature": self._creature(self._unit_class(main), main["realm"]),
                "power": round(guard["power"] + self._head_power(guard), 2)}

    def army_for(self, guard):
        """关隘守军：每组换成原版兵种，同兵种合并，最多 7 组；没有阵容时按总战力配一组修士。"""
        merged = {}
        for u in guard.get("units") or []:
            c = self._creature(self._unit_class(u), u["realm"])
            merged[c] = merged.get(c, 0) + self._unit_power(u)
        if not merged:
            merged[self._creature("修士", guard.get("realm", "筑基"))] = guard["power"]
        stacks = [{"creature": c, "power": round(p, 2)} for c, p in sorted(merged.items(), key=lambda kv: -kv[1])]
        if len(stacks) > 7:
            rest = sum(st["power"] for st in stacks[6:])
            stacks = stacks[:6] + [{"creature": stacks[6]["creature"], "power": round(rest, 2)}]
        stacks[0]["power"] = round(stacks[0]["power"] + self._head_power(guard), 2)
        return stacks

    def guard_near(self, x, y, level=0):
        passable, occ = (self.ug_passable, self.ug_obj_cells) if level else (self.passable, self.obj_cells)
        cells = [n for n in self._neighbors(x, y) if n in passable and n not in occ]
        cells.sort(key=lambda n: (self.town_dist.get(n, math.inf) if not level else 0, abs(n[0] - x) + abs(n[1] - y), n))
        return [list(n) + ([level] if level else []) for n in cells]

    def _zone_of(self, x, y):
        return self.zones[y][x]

    # ---------------------------------------------------------------- 物件
    def resolve(self, o, token, k):
        mp = self.mp
        if token == "@faction":
            return self.factions[int(o["zone"][1])]
        if token == "@city_faction":
            return mp["factions"]["city_site_by_element"].get(o.get("element"), "castle")
        if token == "@element_mine":
            return mp["resources"]["element_mine"][o["element"]]
        if token == "@element_resource":
            return mp["resources"]["element"][o["reward"]["element"]]
        if token == "@nest":
            return mp["nests"]["species_dwelling"].get(o.get("species"), "gnollHut")
        if token == "@vault_bank":
            return _pick(mp["vault_banks"][o["reward"]["grade"]], o["id"])
        if token == "@adventure":
            ad = mp["adventures"]
            if o.get("formation_lineage"):
                pair = ad["formation_birth"] if o["zone_kind"] == "birth" else ad["formation_neutral"]
            else:
                pair = ad["by_id"][str(o["adventure_id"])]
            return pair[k]
        if token == "@boss_creature":
            return mp["boss_lair"]["creature"]
        if token == "@guard_creature":
            return self.monster_for(o["guard"])["creature"]
        if token == "@monolith":
            return "monolith%d" % (self.portal_index[(o["x"], o["y"])] + 1)
        return token

    def options_for(self, o, vtype):
        t = o["type"]
        if vtype == "town":
            fam = o["zone"].startswith("B")
            return {"owner": self.colors[int(o["zone"][1])] if fam else "neutral", "fort": fam}
        if t == "storage_bag":
            return {"amount": int(o["reward"]["choose_one"][0]["灵石"])}
        if t == "spirit_item":
            return {"amount": int(o["reward"]["amount"])}
        if t in ("wandering", "sea_guard") or (t == "gate_guard" and o["id"] in self.sea_gate_guards):
            return {"power": self.monster_for(o["guard"])["power"]}
        if t == "boss_lair":
            return {"power": self.mp["boss_lair"]["power"], "neverFlees": True}
        if t == "gate_guard":
            # army：驻军（关隘）；power：放不下驻军时兜底的野怪
            return {"army": self.army_for(o["guard"]), "power": self.monster_for(o["guard"])["power"]}
        if t in ("seal_jindan", "seal_yuanying"):
            s = self.mp["seals"][t]
            return {"army": [{"creature": self._creature(s["class"], s["realm"]), "power": s["power"]}]}
        if t == "bounty":
            b = json.loads(json.dumps(self.mp["bounties"][o["bounty"]["kind"]]))
            lim = b["limiter"]
            if "resources" in lim and "@resource" in lim["resources"]:
                need = o["bounty"]["need"]
                el = next((e for e, r in self.cfg["element_resource"].items() if r in need), "金")
                lim["resources"] = {self.mp["resources"]["element"][el]: lim["resources"]["@resource"]}
            return {"json": {"quests": [{"limiter": lim}], "rewardable": {"info": [{"reward": b["reward"]}]}}}
        return {}

    def need_visit(self, o):
        """关隘：两侧各至少有一格能进入（关口两侧的分区、禁制的内外）。"""
        x, y = o["x"], o["y"]
        nbrs = [n for n in self._neighbors(x, y) if n in self.passable and n not in self.obj_cells]
        if o["type"] == "gate_guard":
            a, b = o["gate"]["between"]
            za = next(z for z, n in self.m["legend"]["zones"].items() if n == a)
            zb = next(z for z, n in self.m["legend"]["zones"].items() if n == b)
            groups = [[list(n) for n in nbrs if self._zone_of(*n) == z] for z in (za, zb)]
        else:
            inner = set()
            for p in self.m["pockets"]:
                if tuple(p["entrance"]) == (x, y):
                    inner = {tuple(c) for c in p["inner"]}
            groups = [[list(n) for n in nbrs if n not in inner], [list(n) for n in nbrs if n in inner]]
        return [g for g in groups if g]

    def builtin_guard(self, o):
        spec = self.mp["objects"][o["type"]]
        if spec.get("builtin_guard"):
            return True
        return o["type"] == "adventure" and o.get("adventure_id") in self.mp["adventures"]["builtin_guard_ids"]

    def entries(self):
        self.pocket_inner = {tuple(c) for p in self.m["pockets"] for c in p["inner"]}
        self.seal_inner = {tuple(c) for p in self.m["pockets"] if p["kind"] == "seal_jindan" for c in p["inner"]}
        self.portal_index = {}
        for i, p in enumerate(self.m["portals"]):
            for end in p["ends"]:
                self.portal_index[tuple(end)] = i
        order = {t: i for i, t in enumerate(self.mp["order"])}
        objs = sorted(self.m["objects"], key=lambda o: (order.get(o["type"], 99), o["id"]))
        out = []
        ids = {o["id"] for o in objs}
        for o in objs:
            spec = self.mp["objects"][o["type"]]
            lv = o.get("level", 0)
            in_seal = not lv and (o["x"], o["y"]) in self.seal_inner
            clist = spec["candidates"]
            sea_gate = o["type"] == "gate_guard" and o["id"] in self.sea_gate_guards
            if sea_gate:      # 中央岛的海路关口：守军站在登岸滩上，换成野怪（关隘要两侧都能进，滩头一侧是水）
                clist = self.mp["objects"]["sea_guard"]["candidates"]
            if in_seal and o["type"] in self.mp["in_pocket"]["candidates"]:
                clist = self.mp["in_pocket"]["candidates"][o["type"]]
            cands = []
            for k, (vt, vs) in enumerate(clist):
                vtype = self.resolve(o, vt, 0)
                vsub = self.resolve(o, vs, 1)
                cands.append({"type": vtype, "subtype": vsub, "options": self.options_for(o, vtype)})
            sh = self.mp["shift"]
            if in_seal:
                shift = sh["in_pocket"]
            elif not lv and (o["x"], o["y"]) in self.pocket_inner:
                shift = sh.get("in_hub_room", sh["in_pocket"])
            else:
                shift = sh["by_type"].get(o["type"], sh["default"])
            if sea_gate:      # 登岸滩常被 VCMI 的地形校正改成水，允许挪到旁边的陆地
                shift = max(shift, self.mp["shift"].get("sea_gate", 2))
            retry = shift + sh.get("retry_extra", 0) if shift > 0 else 0
            if o["type"] == "gate_guard" and not shift:
                retry = 1     # 关口格被 VCMI 的地形校正改成水时，兜底挪 1 格
            e = {"id": o["id"], "cell": [o["x"], o["y"]] + ([lv] if lv else []), "candidates": cands, "shift": shift,
                 "allowRoad": o["type"] in sh.get("allow_road", []),
                 "shiftRetry": retry,
                 # 渡口之后放的物件：每座主城单独出发都要走得到（主城出口不会被堵死）
                 "everyRoot": o["type"] not in ("town", "ferry")}
            if o["type"] in ("gate_guard", "seal_jindan", "seal_yuanying") and not sea_gate:
                e["needVisit"] = self.need_visit(o)
            if o["type"] == "town" and o["zone_kind"] == "birth":
                e["root"] = True             # 各家主城：连通检查的起点
            if o["type"] == "ferry":
                e["needWater"] = True
                e["boat"] = self.mp["objects"]["ferry"].get("boat", "boatCastle")
            if o["type"] == "underground_gate":
                a, b = o["pair_id"].split("~")
                e["pairWith"] = b if a == o["id"] else a
                if e["pairWith"] not in ids:
                    raise ValueError("地下通道 %s 找不到另一端" % o["id"])
            skip = in_seal and self.mp["in_pocket"]["skip_guard"]
            if o.get("guard") and not skip and not self.builtin_guard(o) and o["type"] not in ("wandering",) and not sea_gate:
                g = self.monster_for(o["guard"])
                g["near"] = self.guard_near(o["x"], o["y"], lv)
                e["guard"] = g
            out.append(e)
        return out

    def spec(self, seed_label):
        tm = self.mp["terrain"]
        codes = {}
        for name in sorted(set(tm["map"].values())):
            codes[name] = "abcdefghijklmnopqrstuvwxyz"[len(codes)]   # 每种地形一个不重复的字符
        for name in sorted(set(tm["ground"].values())):    # 地表层、地下层用的地形（没有 ground 只有地下层时也要有）
            codes.setdefault(name, "abcdefghijklmnopqrstuvwxyz"[len(codes)])
        legend = {c: n for n, c in codes.items()}
        if self.m.get("ground"):
            # xiuxian-mapgen/3：按地表层（五行地表、水面）写地形。河道 ~（第十轮）：陆地 + 河流贴图 + 障碍物（见 obstacle_chars），
            # 只留浅滩 % 可过；陆地不会被 VCMI 的地形校正改成水，船也开不进河。旧 map.json 里河道地表是水的，按相邻陆地改成陆地
            gmap = tm["ground"]
            ground = [list(row) for row in self.m["ground"]]
            for y in range(self.w):
                for x in range(self.w):
                    if self.terrain[y][x] in "~%" and ground[y][x] == "w":
                        nb = [ground[ny][nx] for nx, ny in self._neighbors(x, y)
                              if ground[ny][nx] != "w" and self.terrain[ny][nx] not in "~%"]
                        ground[y][x] = nb[0] if nb else "d"
            rows = ["".join(codes[gmap[ch]] for ch in row) for row in ground]
        else:
            rows = ["".join(codes[tm["map"][ch]] for ch in row) for row in self.terrain]
        roads = [[x, y] for y in range(self.w) for x in range(self.w) if self.terrain[y][x] in tm["road_chars"]]
        obst = [[x, y] for y in range(self.w) for x in range(self.w) if self.terrain[y][x] in tm["obstacle_chars"]]
        keep = set()
        for c in self.m["connections"]:
            keep.update(tuple(p) for p in c["passage"])
        hub = self.m["hub"]
        cx, cy = hub["center"]
        r = hub["radius"]
        for dy in range(-r - 1, r + 2):
            for dx in range(-r - 1, r + 2):
                if hub_kind(dx, dy, r) == "arm" or (max(abs(dx), abs(dy)) == r + 1 and abs(dx) == abs(dy)):
                    keep.add((cx + dx, cy + dy))
        keep -= self.obj_cells
        lins = self.m["params"]["lineages"]
        desc = ("由 mapgen 生成：seed %s，%d×%d，四家 %s。各物件、兵种为原版近似（禁制=加强关隘，秘境=龙之乌托邦，"
                "首领双巢=蓝龙守军，分批开放、灵脉沉降、首领轮换、天象都没有实现），详见 mapgen/config/vmap_mapping.json。"
                % (seed_label, self.w, self.w, "、".join("%s(%s)" % (L["lineage"], f) for L, f in zip(lins, self.factions))))
        players = []
        for o in self.m["objects"]:
            if o["type"] == "town":
                k = int(o["zone"][1])
                players.append({"color": self.colors[k], "faction": self.factions[k], "town": [o["x"], o["y"]],
                                "townId": o["id"]})
        players.sort(key=lambda p: self.colors.index(p["color"]))
        return {
            "name": self.title(seed_label),
            "description": desc,
            "size": self.w,
            "seed": int(hashlib.sha1(str(seed_label).encode()).hexdigest()[:7], 16),
            "mods": self.mp["mods"],
            "baseTerrain": tm["base"],
            "terrainLegend": legend,
            "terrain": rows,
            "decorationsPercentage": tm["decorations_percentage"],
            "roads": roads,
            "roadType": tm["road_type"],
            "rivers": [[x, y] for y in range(self.w) for x in range(self.w) if self.terrain[y][x] in tm.get("river_chars", [])],
            "levels": 2 if self.m.get("underground") else 1,
            "undergroundTerrain": (["".join(codes[tm["ground"][ch]] for ch in row) for row in self.m["underground"]["ground"]]
                                   if self.m.get("underground") else []),
            "riverType": tm.get("river_type", "waterRiver"),
            "keepFree": [list(p) for p in sorted(keep)],
            "obstacleCells": obst,
            "players": players,
            "objects": self.entries(),
            "powerToAiValue": self.mp["creatures"]["power_to_ai_value"],
        }


def summarize(m, spec, report):
    placed = {p["id"]: p for p in report.get("placed", [])}
    by_type = Counter()
    fallback = Counter()
    vtypes = Counter()
    for o in m["objects"]:
        p = placed.get(o["id"])
        if p:
            by_type[o["type"]] += 1
            vtypes["%s/%s" % (p["type"], p["subtype"])] += 1
            if p["candidate"]:
                fallback[o["type"]] += 1
    shifted = sum(1 for k, p in placed.items() if p.get("shifted") and not k.endswith("#guard"))
    over_road = sorted(k for k, p in placed.items() if p.get("overRoad"))
    max_shift = max([p.get("shiftDistance", 0) for k, p in placed.items() if not k.endswith("#guard")] or [0])
    guards = sum(1 for k in placed if k.endswith("#guard"))
    wanted_guards = sum(1 for e in spec["objects"] if e.get("guard"))
    failed = [f["id"] for f in report.get("failed", [])]
    return {
        "mapgen_objects": len(m["objects"]),
        "placed": sum(by_type.values()),
        "failed": [f for f in failed if not f.endswith("#guard")],
        "fallback_used": dict(fallback),
        "shifted": shifted,
        "over_road": over_road,
        "max_shift": max_shift,
        "guards_placed": guards,
        "guards_wanted": wanted_guards,
        "vcmi_objects_total": report.get("objects"),
        "obstacles": report.get("obstacles"),
        "obstacle_cells": report.get("obstacleCells"),
        "uncovered_rock_cells": report.get("uncoveredRock"),
        "vcmi_types": dict(sorted(vtypes.items())),
        "warnings": report.get("warnings", []),
        "shipyards": vtypes.get("shipyard/object", 0),
        "ferry_boat_only": sum(v for k, v in vtypes.items() if k.startswith("boat/")),   # 船坞放不下、只停了一条船的渡口
        "boats": len(report.get("boats", [])) + sum(v for k, v in vtypes.items() if k.startswith("boat/")),
        "subterranean_gates": by_type.get("underground_gate", 0),
        "underground_placed": sum(1 for k, p in placed.items() if p.get("level")),
        # 关口守军按野怪放的：中央岛海路关口（设计如此）+ 驻军放不下时的兜底
        "gate_guard_as_monster": sum(1 for o in m["objects"] if o["type"] == "gate_guard"
                                     and placed.get(o["id"], {}).get("type") == "monster"),
    }


def _probe_cells(m):
    """引擎读回时要看的格：河道 ~、浅滩 %、出生区港口的可登陆岸格（第十轮）。返回 (格, 种类)。"""
    probes, kinds = [], []
    for y, row in enumerate(m["terrain"]):
        for x, ch in enumerate(row):
            if ch in "~%":
                probes.append([x, y])
                kinds.append(ch)
    for z, info in sorted(((m.get("water") or {}).get("landing") or {}).items()):
        if z.startswith("B"):
            for c in info["cells"]:
                probes.append(list(c))
                kinds.append("port:" + z)
    return probes, kinds


def _sea_check(m, report, chk, kinds):
    """按引擎读回核对水路（第十轮）：
    - 河道格都不可走（不能绕过浅滩）；被地形校正改成水的河道格（多在河口，船能开进一两格，过不了河）单独计数；浅滩格可走（守军站的格也算可走）；
    - mapgen 同一片水域里的渡口，导出后船（船坞出船格、只停船的船）也在引擎的同一片水域里（地形校正没把海峡改断）；
    - 每家港口至少有一格可走的岸边挨着这片水域（任何一家的船都能在别家港口上岸）。"""
    probes = chk.get("probes", [])
    out = {"river_cells": 0, "river_open": [], "river_water": [], "ford_cells": 0, "ford_closed": [], "split_seas": [],
           "port_landing": {},
           "vcmi_seas": len(chk.get("seaSizes", []))}
    port_seas = {}
    for k, p in zip(kinds, probes):
        pos = p["pos"][:2]
        if k == "~":
            out["river_cells"] += 1
            if p.get("walkable"):
                out["river_open"].append(pos)
            elif p.get("water"):
                out["river_water"].append(pos)
        elif k == "%":
            out["ford_cells"] += 1
            if not p.get("walkable"):
                out["ford_closed"].append(pos)
        elif k.startswith("port:") and p.get("walkable"):
            port_seas.setdefault(k[5:], set()).update(p.get("seas", []))
    sea_at = {tuple(b["pos"][:2]): b["sea"] for b in chk.get("boatSeas", [])}
    boat_tile = {b["id"][:-5]: tuple(b["tile"][:2]) for b in report.get("boats", []) if b["id"].endswith("#boat")}
    for p in report.get("placed", []):
        if p.get("type") == "boat":
            boat_tile[p["id"]] = tuple(p["visit"][:2])
    seas_of_ferry = {}
    for s in (m.get("water") or {}).get("seas", []):
        got = {}
        for fid in s["ferries"]:
            t = boat_tile.get(fid)
            if t in sea_at:
                got[fid] = sea_at[t]
                seas_of_ferry[fid] = sea_at[t]
        if len(set(got.values())) > 1:
            out["split_seas"].append({"sea": s["id"], "vcmi": got})
    for f in (m.get("water") or {}).get("ferries", []):
        if f["zone"].startswith("B"):
            sea = seas_of_ferry.get(f["id"])
            out["port_landing"][f["zone"]] = sea is not None and sea in port_seas.get(f["zone"], set())
    out["ok"] = (not out["river_open"] and not out["ford_closed"] and not out["split_seas"]
                 and all(out["port_landing"].values()))
    return out


def export(seed=None, size=None, lineages=None, map_json=None, out=None, install=False, factions=None,
           check=True, mapping_path=None, options=None):
    mapping = load_mapping(mapping_path)
    if map_json:
        with open(map_json, encoding="utf-8") as f:
            m = json.load(f)
    else:
        m = generate(seed, size=size, lineages=lineages, options=options)
    seed_label = m["seed"]
    default_size = load_config()["map"]["size"]
    opts = m.get("params", {}).get("options", {})
    # 文件名带预设名和与默认不同的参数，如 XiuxianMapgen-seed1-群岛.vmap、XiuxianMapgen-seed7-w30-c2-i6-cv4.vmap（第九轮）
    try:
        tag = option_tag(load_config(), opts)
    except (KeyError, TypeError, ValueError):       # 第三版以前的 map.json
        tag = ("-" + opts["preset"]) if opts.get("preset") else ""
    if out is None:
        sub = "seed-%s" % seed_label + ("" if m["width"] == default_size else "-s%d" % m["width"]) + tag
        out = os.path.join(ROOT, "results", "mapgen", sub, "xiuxian-seed%s%s.vmap" % (seed_label, tag))
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    ex = Exporter(m, mapping, factions)
    spec = ex.spec(seed_label)
    build_log = os.path.splitext(out)[0] + ".build.log"
    report = vcmi_tool.build_vmap(spec, out, build_log)
    result = {"vmap": out, "seed": seed_label, "name": spec["name"], "size": m["width"], "factions": ex.factions,
              "faction_note": ex.faction_note, "summary": summarize(m, spec, report),
              "build_log": build_log}
    if check:
        check_log = os.path.splitext(out)[0] + ".check.log"
        probes, kinds = _probe_cells(m)
        chk = vcmi_tool.check_vmap(out, check_log, CHECK_MODS, probes)
        problems = [p for p in vcmi_tool.log_problems(check_log) if not any(b in p for b in BENIGN_LOG)]
        result["check"] = chk
        result["check_log"] = check_log
        result["check_problems"] = problems
        # 引擎开局时的地下通道配对（check 模式按引擎规则模拟）要与 mapgen 设计的成对关系一致
        placed = {p["id"]: p for p in report.get("placed", [])}
        pos = lambda pid: "(%d %d %d)" % (placed[pid]["visit"][0], placed[pid]["visit"][1], placed[pid].get("level", 0))
        want = set()
        for e in spec["objects"]:
            if e.get("pairWith") and e["id"] in placed and e["pairWith"] in placed and len(e["cell"]) == 2:
                want.add(tuple(sorted((pos(e["id"]), pos(e["pairWith"])))))
        got = {tuple(sorted(p)) for p in chk.get("gatePairs", [])}      # 不论两端先后
        result["gate_pair_mismatch"] = sorted(want ^ got)
        result["sea_check"] = _sea_check(m, report, chk, kinds)
    if install:
        os.makedirs(INSTALL_DIR, exist_ok=True)
        dest = os.path.join(INSTALL_DIR, "XiuxianMapgen-seed%s%s.vmap" % (seed_label, tag))
        shutil.copyfile(out, dest)
        result["installed"] = dest
    with open(os.path.splitext(out)[0] + ".export.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="python3 -m mapgen.export_vmap", description="把 mapgen 地图导出为 VCMI .vmap（也可用 python3 -m mapgen ... --install 一步完成）",
        epilog="例：python3 -m mapgen.export_vmap --seed 7 --water-ratio 0.3 --continents 2 --islands 6 --caves 4 --install")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--seed", help="随机种子")
    src.add_argument("--map-json", help="读取已有的 map.json（此时生成选项以 map.json 为准，不能再给生成选项）")
    ap.add_argument("--size", type=int, default=None, help="地图边长（奇数；不给时按水面比例自动定，水面 0.15 时为 97）")
    ap.add_argument("--lineages", default=None, help="mapgen 四家开局流派，如 剑修,体修,符修,丹修")
    ap.add_argument("--factions", default=None,
                    help="直接指定 B0..B3 的 VCMI 城镇（castle,rampart,necropolis,tower），不改 mapgen 流派")
    ap.add_argument("--out", default=None,
                    help="输出 .vmap 路径（默认 results/mapgen/seed-N[-s边长][-参数]/xiuxian-seedN[-参数].vmap）")
    ap.add_argument("--install", action="store_true",
                    help="同时复制到 ~/Library/Application Support/vcmi/Maps/XiuxianMapgen-seedN[-参数].vmap")
    ap.add_argument("--no-check", action="store_true", help="不用引擎读回检查")
    add_generation_args(ap)
    args = ap.parse_args(argv)
    seed = None
    if args.seed is not None:
        try:
            seed = int(args.seed)
        except ValueError:
            seed = args.seed
    lins = args.lineages.replace("，", ",").split(",") if args.lineages else None
    facs = args.factions.replace("，", ",").split(",") if args.factions else None
    if facs and len(facs) != 4:
        print("--factions 需要 4 个", file=sys.stderr)
        return 1
    try:
        options = options_from_args(args)
        if args.map_json and any(v is not None for v in options.values()):
            raise ValueError("--map-json 读取已有地图时不能再给生成选项（%s）" % "、".join(
                "--" + k.replace("_", "-") for k, v in options.items() if v is not None))
        if not args.map_json:
            from .generator import resolve_options
            resolve_options(load_config(), options)        # 先校验参数，报错时不用等生成
    except ValueError as e:
        print("参数错误：%s" % e, file=sys.stderr)
        return 1
    try:
        r = export(seed, args.size, lins, args.map_json, args.out, args.install, facs, not args.no_check, options=options)
    except (ValueError, RuntimeError, vcmi_tool.ToolError) as e:
        print("导出失败：%s" % str(e).splitlines()[0], file=sys.stderr)
        return 1
    return print_result(r)


def print_result(r):
    """打印导出结果；有物件放不下或地下通道配对不符时返回 2。"""
    s = r["summary"]
    print("vmap: %s" % r["vmap"])
    print("地图名：%s" % r.get("name", ""))
    print("seed %s · %d×%d · 城镇 %s（%s）" % (r["seed"], r["size"], r["size"], r["factions"], r["faction_note"]))
    print("mapgen 物件 %d，放下 %d（其中访问格平移 %d），失败 %d；邻格守军 %d/%d；候选回退 %s" % (
        s["mapgen_objects"], s["placed"], s["shifted"], len(s["failed"]), s["guards_placed"], s["guards_wanted"], s["fallback_used"]))
    print("VCMI 物件共 %d（含障碍物 %d）；不可通行格 %d，未被障碍物盖住改成岩石 %d" % (
        s["vcmi_objects_total"], s["obstacles"], s["obstacle_cells"], s["uncovered_rock_cells"]))
    if "check" in r:
        c = r["check"]
        print("引擎读回：%d×%d，%d 层，物件 %d；日志问题 %d 条" % (c["width"], c["height"], c["levels"], c["objects"], len(r["check_problems"])))
        for p in c.get("players", []):
            print("  %s %s 主城=%s 开局英雄=%s 可达物件 %d/%d" % (p["color"], p["faction"], p["hasMainTown"], p["generateHero"],
                                                         p["reachable"], p["visitableObjects"]))
    if s.get("boats") is not None:
        print("船坞 %d、船 %d（其中 %d 个渡口放不下船坞、只停船）；地下通道 %d（引擎配对 %d 对，与设计不符 %d 处）" % (
            s["shipyards"], s["boats"], s["ferry_boat_only"], s["subterranean_gates"],
            len(r.get("check", {}).get("gatePairs", [])), len(r.get("gate_pair_mismatch", []))))
    if s["failed"]:
        print("放不下的物件：%s" % "、".join(s["failed"]))
    sc = r.get("sea_check")
    if sc:
        print("水路读回：引擎水域 %d 片；河道 %d 格，可走 %d 格、被改成水 %d 格；浅滩 %d 格，走不了 %d 格；"
              "mapgen 同片水域被改断 %d 处；港口可登陆 %s" % (
                  sc["vcmi_seas"], sc["river_cells"], len(sc["river_open"]), len(sc.get("river_water", [])), sc["ford_cells"],
                  len(sc["ford_closed"]),
                  len(sc["split_seas"]), "、".join("%s=%s" % (z, "是" if v else "否") for z, v in sorted(sc["port_landing"].items()))))
    short = [p["color"] for p in r.get("check", {}).get("players", []) if p["reachable"] < p["visitableObjects"]]
    if short:
        print("引擎读回：%s 走不到全部物件" % "、".join(short))
    if r.get("installed"):
        print("已安装：%s" % r["installed"])
    return 0 if not s["failed"] and not r.get("gate_pair_mismatch") and not short and (not sc or sc["ok"]) else 2


if __name__ == "__main__":
    sys.exit(main())
