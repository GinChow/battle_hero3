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
        self.passable = {(x, y) for y in range(self.w) for x in range(self.w) if self.terrain[y][x] in ".=fh"}
        self.obj_cells = {(o["x"], o["y"]) for o in m["objects"]}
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
        cost = {".": 1, "=": 1, "f": 2, "h": 2}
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

    def guard_near(self, x, y):
        cells = [n for n in self._neighbors(x, y) if n in self.passable and n not in self.obj_cells]
        cells.sort(key=lambda n: (self.town_dist.get(n, math.inf), abs(n[0] - x) + abs(n[1] - y), n))
        return [list(n) for n in cells]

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
        if t == "wandering":
            return {"power": self.monster_for(o["guard"])["power"]}
        if t == "boss_lair":
            return {"power": self.mp["boss_lair"]["power"], "neverFlees": True}
        if t == "gate_guard":
            return {"army": self.army_for(o["guard"])}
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
        for o in objs:
            spec = self.mp["objects"][o["type"]]
            in_seal = (o["x"], o["y"]) in self.seal_inner
            clist = spec["candidates"]
            if in_seal and o["type"] in self.mp["in_pocket"]["candidates"]:
                clist = self.mp["in_pocket"]["candidates"][o["type"]]
            cands = []
            for k, (vt, vs) in enumerate(clist):
                vtype = self.resolve(o, vt, 0)
                vsub = self.resolve(o, vs, 1)
                cands.append({"type": vtype, "subtype": vsub, "options": self.options_for(o, vtype)})
            sh = self.mp["shift"]
            if (o["x"], o["y"]) in self.seal_inner:
                shift = sh["in_pocket"]
            elif (o["x"], o["y"]) in self.pocket_inner:
                shift = sh.get("in_hub_room", sh["in_pocket"])
            else:
                shift = sh["by_type"].get(o["type"], sh["default"])
            e = {"id": o["id"], "cell": [o["x"], o["y"]], "candidates": cands, "shift": shift,
                 "allowRoad": o["type"] in sh.get("allow_road", []),
                 "shiftRetry": shift + sh.get("retry_extra", 0) if shift > 0 else 0}
            if o["type"] in ("gate_guard", "seal_jindan", "seal_yuanying"):
                e["needVisit"] = self.need_visit(o)
            skip = in_seal and self.mp["in_pocket"]["skip_guard"]
            if o.get("guard") and not skip and not self.builtin_guard(o) and o["type"] not in ("wandering",):
                g = self.monster_for(o["guard"])
                g["near"] = self.guard_near(o["x"], o["y"])
                e["guard"] = g
            out.append(e)
        return out

    def spec(self, seed_label):
        tm = self.mp["terrain"]
        codes = {}
        for name in sorted(set(tm["map"].values())):
            codes[name] = "abcdefghijklmnopqrstuvwxyz"[len(codes)]   # 每种地形一个不重复的字符
        legend = {c: n for n, c in codes.items()}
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
            "name": "修仙宗门争霸 · mapgen seed %s" % seed_label,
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
    }


def export(seed=None, size=None, lineages=None, map_json=None, out=None, install=False, factions=None,
           check=True, mapping_path=None):
    mapping = load_mapping(mapping_path)
    if map_json:
        with open(map_json, encoding="utf-8") as f:
            m = json.load(f)
    else:
        m = generate(seed, size=size, lineages=lineages)
    seed_label = m["seed"]
    default_size = load_config()["map"]["size"]
    if out is None:
        sub = "seed-%s" % seed_label + ("" if m["width"] == default_size else "-s%d" % m["width"])
        out = os.path.join(ROOT, "results", "mapgen", sub, "xiuxian-seed%s.vmap" % seed_label)
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    ex = Exporter(m, mapping, factions)
    spec = ex.spec(seed_label)
    build_log = os.path.splitext(out)[0] + ".build.log"
    report = vcmi_tool.build_vmap(spec, out, build_log)
    result = {"vmap": out, "seed": seed_label, "size": m["width"], "factions": ex.factions,
              "faction_note": ex.faction_note, "summary": summarize(m, spec, report),
              "build_log": build_log}
    if check:
        check_log = os.path.splitext(out)[0] + ".check.log"
        chk = vcmi_tool.check_vmap(out, check_log, CHECK_MODS)
        problems = [p for p in vcmi_tool.log_problems(check_log) if not any(b in p for b in BENIGN_LOG)]
        result["check"] = chk
        result["check_log"] = check_log
        result["check_problems"] = problems
    if install:
        os.makedirs(INSTALL_DIR, exist_ok=True)
        dest = os.path.join(INSTALL_DIR, "XiuxianMapgen-seed%s.vmap" % seed_label)
        shutil.copyfile(out, dest)
        result["installed"] = dest
    with open(os.path.splitext(out)[0] + ".export.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m mapgen.export_vmap", description="把 mapgen 地图导出为 VCMI .vmap")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--seed", help="随机种子")
    src.add_argument("--map-json", help="读取已有的 map.json")
    ap.add_argument("--size", type=int, default=None, help="地图边长（奇数，默认 97）")
    ap.add_argument("--lineages", default=None, help="mapgen 四家开局流派，如 剑修,体修,符修,丹修")
    ap.add_argument("--factions", default=None,
                    help="直接指定 B0..B3 的 VCMI 城镇（castle,rampart,necropolis,tower），不改 mapgen 流派")
    ap.add_argument("--out", default=None, help="输出 .vmap 路径（默认 results/mapgen/seed-N/xiuxian-seedN.vmap）")
    ap.add_argument("--install", action="store_true", help="同时复制到 ~/Library/Application Support/vcmi/Maps/XiuxianMapgen-seedN.vmap")
    ap.add_argument("--no-check", action="store_true", help="不用引擎读回检查")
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
        r = export(seed, args.size, lins, args.map_json, args.out, args.install, facs, not args.no_check)
    except (ValueError, RuntimeError, vcmi_tool.ToolError) as e:
        print("导出失败：%s" % e, file=sys.stderr)
        return 1
    s = r["summary"]
    print("vmap: %s" % r["vmap"])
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
    if r.get("installed"):
        print("已安装：%s" % r["installed"])
    return 0 if not s["failed"] else 2


if __name__ == "__main__":
    sys.exit(main())
