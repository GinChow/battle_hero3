"""生成入口：模板 → 区域布局 → 地形 → 物件 → 守军 → 检查，失败换子种子重试。"""
import copy
import hashlib
import json
import os
import random
import re
from collections import Counter

from .checks import run_checks, zone_distances
from .content import build_content
from .grid import zone_kind, zone_name
from .grid import components
from .layout import GenError, build_layout

CONFIG_DIR = os.path.join(os.path.dirname(__file__), "config")
DEFAULT_CONFIG = os.path.join(CONFIG_DIR, "xiuxian_4p.json")

TERRAIN_CHARS = {"plain": ".", "road": "=", "forest": "f", "hill": "h", "rock": "x", "cliff": "#"}
TERRAIN_NAMES = {"plain": "平地", "road": "道路（主路或支路，平地）", "forest": "林地（困难）", "hill": "山地（困难）",
                 "rock": "乱石（不可通行）", "cliff": "山崖（区域边界，不可通行）"}


def load_config(path=None):
    with open(path or DEFAULT_CONFIG, encoding="utf-8") as f:
        return json.load(f)


def parse_lineages(cfg, specs=None):
    """['剑修', '法修:木', ...] → [{'lineage', 'element'}]"""
    specs = specs or cfg["default_lineages"]
    if len(specs) != cfg["map"]["players"]:
        raise ValueError("需要 %d 家开局流派，收到 %d" % (cfg["map"]["players"], len(specs)))
    out = []
    for s in specs:
        name, _, el = s.strip().partition(":")
        name = name.strip()
        if name not in cfg["lineages"]:
            raise ValueError("未知流派：%s（可选 %s）" % (name, "、".join(cfg["lineages"])))
        base = cfg["lineages"][name]["element"]
        el = el.strip() or base
        if not el:
            raise ValueError("法修需指定五行，例如 法修:木")
        if el not in cfg["elements"]:
            raise ValueError("未知五行：%s" % el)
        if base and el != base:
            raise ValueError("%s 的五行固定为 %s" % (name, base))
        out.append({"lineage": name, "element": el})
    return out


class Rngs:
    """按名字分流的随机数源，同一 seed / attempt / 名字结果固定，互不牵连。"""

    def __init__(self, seed, attempt):
        self.seed, self.attempt, self.cache = seed, attempt, {}

    def __call__(self, name):
        if name not in self.cache:
            self.cache[name] = random.Random("%s|%s|%s" % (self.seed, self.attempt, name))
        return self.cache[name]


def generate(seed, size=None, lineages=None, config=None, config_path=None):
    """生成一张地图，返回与 map.json 完全相同的 dict（字段见 mapgen/SCHEMA.md）。

    seed：整数或字符串；size：奇数边长（默认取配置 map.size = 97）；
    lineages：四家开局流派列表，如 ["剑修", "体修", "符修", "法修:木"]；config：已加载的配置 dict。
    同一 (seed, size, lineages, config) 结果完全一致。"""
    cfg = copy.deepcopy(config) if config else load_config(config_path)
    custom = config_path is None and _sha1(cfg) != _sha1(load_config())   # 内容与默认模板相同就按默认模板记
    if size is not None:
        cfg["map"]["size"] = validate_size(size)
    validate_size(cfg["map"]["size"])
    lins = parse_lineages(cfg, lineages)
    cfg_sha1 = _sha1(cfg)
    cfg_name = config_path or ("（调用方传入的配置）" if custom else "mapgen/config/xiuxian_4p.json")
    failures = []
    for attempt in range(cfg["map"]["max_attempts"]):
        rngs = Rngs(seed, attempt)
        try:
            st = build_layout(cfg, rngs)
            objects = build_content(st, cfg, rngs, lins)
        except GenError as e:
            failures.append("尝试 %d：%s" % (attempt, e))
            continue
        checks = run_checks(st, cfg, objects, lins)
        bad = [c for c in checks if not c["ok"]]
        if bad:
            failures.append("尝试 %d：检查未过 %s" % (attempt, [c["name"] for c in bad]))
            continue
        result = _assemble(cfg, st, objects, checks, seed, attempt, lins, failures, cfg_name)
        result["params"]["config_sha1"] = cfg_sha1
        return result
    raise RuntimeError("seed %s 在 %d 次尝试内没有生成合格地图：\n%s" % (seed, cfg["map"]["max_attempts"], "\n".join(failures)))


def _sha1(cfg):
    return hashlib.sha1(json.dumps(cfg, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def validate_size(size):
    """地图边长：不小于 61 的奇数整数（更小放不下中央中枢），否则抛 ValueError / TypeError。"""
    if isinstance(size, bool) or not isinstance(size, int):
        raise TypeError("size 应为整数边长，收到 %r（流派请用 lineages= 关键字传）" % (size,))
    if size % 2 == 0 or size < 61:
        raise ValueError("地图边长必须是不小于 61 的奇数（更小放不下中央中枢），收到 %d" % size)
    return size


def generate_batch(seeds, size=None, lineages=None, config=None, config_path=None):
    """批量生成，逐个产出 (seed, result, error)。result 与 generate() 相同；
    某个 seed 在重试上限内没生成成功时 result 为 None、error 为原因。
    参数错误（尺寸、流派、配置）在开始前一次性抛出，不会逐个 seed 报错。"""
    cfg = config if config is not None else load_config(config_path)
    if size is not None:
        validate_size(size)
    else:
        validate_size(cfg["map"]["size"])
    parse_lineages(cfg, lineages)
    for seed in seeds:
        try:
            yield seed, generate(seed, size=size, lineages=lineages, config=cfg, config_path=config_path), None
        except RuntimeError as e:
            yield seed, None, str(e)


def parse_seeds(text):
    """'1-300' / '1,5,9' / '1-10,42' → 种子列表（整数）。"""
    out = []
    for part in text.replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        mt = re.fullmatch(r"(-?\d+)-(-?\d+)", part)
        if mt:
            a, b = int(mt.group(1)), int(mt.group(2))
            if b < a:
                raise ValueError("种子区间 %s 写反了" % part)
            out.extend(range(a, b + 1))
        else:
            try:
                out.append(int(part))
            except ValueError:
                raise ValueError("看不懂的种子：%s（写法如 1-300、1,5,9）" % part)
    return out


def summarize(cfg, objects):
    types = cfg["object_types"]
    rows = []
    for t in types:
        objs = [o for o in objects if o["type"] == t]
        if not objs:
            continue
        per_zone = Counter(o["zone"] for o in objs)
        b = [per_zone.get("B%d" % k, 0) for k in range(4)]
        z = [per_zone.get("Z%d" % k, 0) for k in range(4)]
        budget = cfg["budget"].get(t, {})
        # 首领双巢按巢数计
        n = sum(o.get("lair_count", 1) for o in objs)
        cn = sum(o.get("lair_count", 1) for o in objs if o["zone"] == "C")
        rows.append({"type": t, "name": types[t]["name"], "class": types[t]["class"],
                     "birth": b, "neutral": z, "center": cn, "total": n, "objects": len(objs),
                     "budget": budget.get("total"), "tolerance": budget.get("tolerance", 0)})
    waves = Counter((o["zone_kind"], o["wave"]) for o in objects if o["wave"])
    form = Counter(o["formation_lineage"] for o in objects if o.get("formation_lineage"))
    adv = Counter(o["adventure_name"] for o in objects if o["type"] == "adventure")
    tiers = Counter(o["guard"]["tier"] for o in objects if o.get("guard"))
    return {
        "by_type": rows,
        "total_objects": len(objects),
        "one_time_by_wave": {"%s/第%d波" % (k, w): n for (k, w), n in sorted(waves.items())},
        "formations": dict(sorted(form.items())),
        "adventures": dict(sorted(adv.items(), key=lambda kv: -kv[1])),
        "guard_tiers": dict(tiers),
    }


def _assemble(cfg, st, objects, checks, seed, attempt, lins, failures, cfg_name):
    g = st.grid
    terrain = ["".join(TERRAIN_CHARS[st.terrain[g.idx(x, y)]] for x in range(g.w)) for y in range(g.h)]
    zones = ["".join(str(st.zone[g.idx(x, y)]) for x in range(g.w)) for y in range(g.h)]
    zinfo = []
    obj_per_zone = Counter(o["zone"] for o in objects)
    far = st.cfg["terrain"].get("far_rock_distance", 6)
    for z in range(9):
        cells = [i for i in range(g.n) if st.zone[i] == z]
        rock = [i for i in cells if st.terrain[i] == "rock" and i not in st.hub_cells]
        passable = sum(1 for i in cells if st.passable(i))
        nobj = obj_per_zone.get(zone_name(z), 0)
        blobs = components(g, rock)
        zinfo.append({"id": zone_name(z), "char": str(z), "kind": zone_kind(z), "area": len(cells),
                      "passable": passable,
                      "objects": nobj,
                      "passable_per_object": round(passable / nobj, 2) if nobj else None,
                      "rock": len(rock),
                      "rock_blob_max": len(blobs[0]) if blobs else 0,
                      "rock_far_from_road": sum(1 for i in rock if st.road_dist[i] < 0 or st.road_dist[i] > far),
                      "family": z if z < 4 else None,
                      "lineage": lins[z]["lineage"] if z < 4 else None})
    by_cell = {(o["x"], o["y"]): o for o in objects}
    conns = []
    for gt in st.gates:
        a, b = [g.xy(c) for c in gt["cells"]]
        guard = by_cell.get(b)
        conns.append({"between": [zone_name(gt["a"]), zone_name(gt["b"])], "gate": [list(a), list(b)],
                      "passage": [list(g.xy(c)) for c in gt["passage"]],
                      "guard_id": guard["id"] if guard else None,
                      "guard_power": guard["guard"]["power"] if guard and guard.get("guard") else None})
    portals = [{"ends": [list(g.xy(a)), list(g.xy(b))], "zones": [zone_name(st.zone[a]), zone_name(st.zone[b])]}
               for a, b in st.portal_pairs]
    dist_rows = []
    town_dist = getattr(st, "town_dist", None) or [st.dist_from([t]) for t in st.towns]
    hub = _hub_info(st, objects, town_dist)
    for k, (right, left, center) in enumerate(zone_distances(st, town_dist)):
        dist_rows.append({"family": "B%d" % k, "lineage": lins[k]["lineage"],
                          "right_neutral": right, "left_neutral": left, "center": center,
                          "right_neutral_zone": zone_name(4 + k), "left_neutral_zone": zone_name(4 + (k - 1) % 4)})
    return {
        "format": "xiuxian-mapgen/2",
        "template": cfg["name"],
        "title": cfg["title"],
        "seed": seed,
        "attempt": attempt,
        "rejected_attempts": failures,
        "width": g.w,
        "height": g.h,
        "params": {"size": g.w, "lineages": lins, "config": cfg_name},
        "movement": cfg["movement"],
        "legend": {"terrain": {TERRAIN_CHARS[k]: {"name": TERRAIN_NAMES[k], "terrain": k,
                                                 "cost": cfg["movement"]["cost"].get(k)} for k in TERRAIN_CHARS},
                   "zones": {z["char"]: z["id"] for z in zinfo},
                   "object_types": {k: v for k, v in cfg["object_types"].items()}},
        "terrain": terrain,
        "zones": zones,
        "zone_info": zinfo,
        "connections": conns,
        "portals": portals,
        "pockets": [{"kind": p["kind"], "zone": zone_name(p["zone"]), "entrance": list(g.xy(p["entrance"])),
                     "inner": [list(g.xy(c)) for c in p["inner"]], "orbit_index": p["orbit_index"]}
                    for p in st.pockets],
        "town_distances": dist_rows,
        "center": list(g.xy(st.hub)),
        "hub": hub,
        "unused_yao_wang": getattr(st, "unused_yao_wang", []),
        "objects": objects,
        "summary": dict(summarize(cfg, objects), neutral_wave_distances=_wave_distances(st, objects, town_dist),
                        wave3_near_limit=getattr(st, "wave3_limit", None),
                        wave3_near_quantile=getattr(st, "wave3_quantile", None)),
        "checks": checks,
        "warnings": st.warnings,
    }


def _wave_distances(st, objects, town_dist):
    """中立区一次性物件按波次：到两侧较近主城的平均路程、到本区空城址（约在区中心）的平均路程。"""
    g = st.grid
    site_dist = {4 + k: st.dist_from([st.city_sites[k]]) for k in range(4)}
    acc = {}
    for o in objects:
        if o["zone_kind"] != "neutral" or not o["wave"]:
            continue
        z = 4 + int(o["zone"][1])
        k = z - 4
        i = g.idx(o["x"], o["y"])
        a = acc.setdefault(o["wave"], [0, 0.0, 0.0, 0, 0])
        d = min(town_dist[k][i], town_dist[(k + 1) % 4][i])
        a[0] += 1
        a[1] += d
        a[2] += site_dist[z][i]
        a[3] += d <= 20
        a[4] += d <= 25
    return {str(w): {"count": n, "to_nearest_town": round(t / n, 2), "to_zone_center": round(c / n, 2),
                     "share_within_20": round(s20 / n, 4), "share_within_25": round(s25 / n, 4)}
            for w, (n, t, c, s20, s25) in sorted(acc.items())}


def _hub_info(st, objects, town_dist):
    """中枢结构与四家到中枢各物件的路程（忽略守军、禁制按可通行）。"""
    g, m = st.grid, st.m
    r = st.cfg["center_hub"]["radius"]
    cell = lambda o: g.idx(o["x"], o["y"])
    arms = [list(g.xy(g.idx(m + u, m + v))) for u, v in ((-r, -r), (r, -r), (r, r), (-r, r))]
    gates = [o for o in objects if o["type"] == "seal_yuanying"]
    inner = {}
    for o in objects:
        if g.idx(o["x"], o["y"]) in st.pocket_cells and o["zone"] == "C":
            key = "#%d %s" % (o["adventure_id"], o["adventure_name"]) if o["type"] == "adventure" else o["name"]
            inner.setdefault(key, []).append(o)
    fam = []
    for k, d in enumerate(town_dist):
        row = {"family": "B%d" % k, "boss_lair": d[st.hub],
               "seal_gates": sorted(d[cell(o)] for o in gates)}
        for key, objs in sorted(inner.items()):
            row[key] = sorted(d[cell(o)] for o in objs)
        fam.append(row)
    return {"center": list(g.xy(st.hub)), "radius": r, "bounds": [m - r, m - r, m + r, m + r],
            "arm_entrances": arms, "approach_cells": [list(g.xy(g.rot(st.hub_approach, k))) for k in range(4)],
            "seal_gates": [[o["x"], o["y"]] for o in gates],
            "family_distances": fam}


def write_outputs(result, out_dir, preview=True):
    """写 map.json（和 preview.html），返回 (json 路径, html 路径或 None)。"""
    from .render import render_html
    os.makedirs(out_dir, exist_ok=True)
    jp = os.path.join(out_dir, "map.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    hp = None
    if preview:
        hp = os.path.join(out_dir, "preview.html")
        with open(hp, "w", encoding="utf-8") as f:
            f.write(render_html(result))
    return jp, hp
