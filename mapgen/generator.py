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
from .natural import build_natural_layout
from .underground import ug_wave_shares

CONFIG_DIR = os.path.join(os.path.dirname(__file__), "config")
DEFAULT_CONFIG = os.path.join(CONFIG_DIR, "xiuxian_4p.json")
FORMAT = "xiuxian-mapgen/3"

TERRAIN_CHARS = {"plain": ".", "road": "=", "forest": "f", "hill": "h", "rock": "x", "cliff": "#",
                 "mountain": "^", "river": "~", "ford": "%", "water": "w", "slope": ":"}
TERRAIN_NAMES = {"plain": "平地", "road": "道路（主路或支路，平地）", "forest": "林地（困难）", "hill": "山地（困难）",
                 "rock": "乱石（不可通行）", "cliff": "山崖（rotational 模式的区域边界，不可通行）",
                 "mountain": "山脉（fair 模式的区域边界，不可通行）",
                 "river": "河道（区域边界，不可涉水、不能行船，只能走浅滩）", "ford": "浅滩（河道上的关口，可通行）",
                 "water": "水面（海、湖；只能从渡口登船）",
                 "slope": "山道（主路经过的山地：路程微调铺的，困难）"}
GROUND_CHARS = {"grass": "g", "dirt": "d", "lava": "l", "sand": "s", "snow": "n", "swamp": "m", "rough": "r",
                "water": "w", "subterranean": "u", "rock": "k"}
GROUND_NAMES = {"grass": "草地", "dirt": "泥土", "lava": "熔岩地", "sand": "沙地", "snow": "雪地", "swamp": "沼泽",
                "rough": "荒地", "water": "水", "subterranean": "地下", "rock": "岩层（地下墙）"}
OPTION_KEYS = ("symmetry", "water_ratio", "continents", "islands", "center_island",
               "underground", "caves", "underground_share", "underground_share_w1", "underground_center")
SYMMETRIES = ("fair", "rotational")
CONTINENTS = (1, 2, 4)


def resolve_options(cfg, options=None):
    """配置 options 默认值 ← presets[preset] ← 调用方显式给出的值（None 表示未给出）。"""
    out = {k: v for k, v in cfg.get("options", {}).items() if not k.startswith("_")}
    options = dict(options or {})
    preset = options.pop("preset", None) or out.pop("preset", None)
    presets = {k: v for k, v in cfg.get("presets", {}).items() if not k.startswith("_")}
    if preset:
        if preset not in presets:
            raise ValueError("--preset 未知预设：%s（可选 %s）" % (preset, "、".join(presets) or "无"))
        out.update({k: v for k, v in presets[preset].items() if not k.startswith("_")})
        out["preset"] = preset
    explicit = set(presets[preset]) if preset else set()
    for k, v in options.items():
        if k not in OPTION_KEYS:
            raise ValueError("未知生成选项：%s" % k)
        if v is not None:
            out[k] = v
            explicit.add(k)
    if options.get("caves") is not None and options.get("underground") is None:
        out["underground"] = True                   # 给了洞穴数就开地下层（第九轮），不用再写 --underground
        explicit.add("underground")
    if out.get("symmetry") == "rotational":
        # 旋转对称只支持全陆地：水域选项没有显式给出时按全陆地处理（配置默认的 water_ratio 不作数）
        for k, v in (("water_ratio", 0.0), ("continents", 1), ("islands", 0), ("center_island", False),
                     ("underground", False)):
            if k not in explicit:
                out[k] = v
    if out.get("symmetry", "fair") not in SYMMETRIES:
        raise ValueError("--symmetry（对称方式）只能是 %s，收到 %r" % (" / ".join(SYMMETRIES), out.get("symmetry")))
    out.setdefault("symmetry", "fair")
    out.setdefault("water_ratio", 0.0)
    out.setdefault("continents", 1)
    out.setdefault("islands", 0)
    out.setdefault("center_island", False)
    wr = out["water_ratio"]
    if isinstance(wr, bool) or not isinstance(wr, (int, float)) or not 0 <= wr <= 0.6:
        raise ValueError("--water-ratio（水面比例）应在 0–0.6 之间，收到 %r" % (wr,))
    out["water_ratio"] = float(wr)
    if out["continents"] not in CONTINENTS or isinstance(out["continents"], bool):
        raise ValueError("--continents（大陆数）只能是 1、2、4（四家同一块 / 两家一块 / 一家一块），收到 %r" % (out["continents"],))
    isl = out["islands"]
    if isinstance(isl, bool) or not isinstance(isl, int) or not 0 <= isl <= 12:
        raise ValueError("--islands（小岛数）应为 0–12 的整数，收到 %r" % (isl,))
    if not isinstance(out["center_island"], bool):
        raise ValueError("--center-island（中央岛）应为 true / false")
    out.setdefault("underground", False)
    out.setdefault("caves", 4)
    out.setdefault("underground_share", 0.25)
    out.setdefault("underground_share_w1", out["underground_share"])
    out.setdefault("underground_center", 0.0)
    if not isinstance(out["underground"], bool):
        raise ValueError("--underground（地下层）应为 true / false")
    cv = out["caves"]
    if isinstance(cv, bool) or not isinstance(cv, int) or not 1 <= cv <= 8:
        raise ValueError("--caves（地下洞穴数）应为 1–8 的整数，收到 %r" % (cv,))
    for k, hi in (("underground_share", 0.6), ("underground_share_w1", 0.6), ("underground_center", 0.5)):
        v = out[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= hi:
            raise ValueError("--%s（%s）应在 0–%s 之间，收到 %r" % (k.replace("_", "-"), {
                "underground_share": "第二、三波挪到地下的比例", "underground_share_w1": "第一波挪到地下的比例",
                "underground_center": "中央区挪到地下的比例"}[k], hi, v))
        out[k] = float(v)
    if out["continents"] >= 2:
        out["center_island"] = True                 # 多块大陆时中央区必须是岛，否则经中央区陆路相连
    if out["symmetry"] == "rotational":
        bad = [f for f, on in (("--water-ratio %g" % wr, wr > 0), ("--continents %d" % out["continents"], out["continents"] > 1),
                               ("--islands %d" % isl, isl > 0), ("--center-island", out["center_island"]),
                               ("--underground / --caves", out["underground"])) if on]
        if bad:
            raise ValueError("--symmetry rotational（旋转对称）只支持全陆地、单层，不能和 %s 一起用："
                             "请去掉这些参数，或改用 --symmetry fair" % "、".join(bad))
    elif wr == 0:
        bad = [f for f, on in (("--continents %d" % out["continents"], out["continents"] > 1), ("--islands %d" % isl, isl > 0),
                               ("--center-island", out["center_island"] and out["continents"] == 1)) if on]
        if bad:
            raise ValueError("%s 需要水面：--water-ratio 为 0 时没有海，请把 --water-ratio 设为大于 0（如 0.3）" % "、".join(bad))
    return out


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


def generate(seed, size=None, lineages=None, config=None, config_path=None, options=None):
    """生成一张地图，返回与 map.json 完全相同的 dict（字段见 mapgen/SCHEMA.md）。

    seed：整数或字符串；size：奇数边长（默认取配置 map.size = 97）；
    lineages：四家开局流派列表，如 ["剑修", "体修", "符修", "法修:木"]；config：已加载的配置 dict；
    options：生成选项 dict（symmetry、preset 等，见 resolve_options / SCHEMA.md），未给出的取配置默认值。
    同一 (seed, size, lineages, config, options) 结果完全一致。"""
    cfg = copy.deepcopy(config) if config else load_config(config_path)
    custom = config_path is None and _sha1(cfg) != _sha1(load_config())   # 内容与默认模板相同就按默认模板记
    if size is not None:
        cfg["map"]["size"] = validate_size(size)
    validate_size(cfg["map"]["size"])
    lins = parse_lineages(cfg, lineages)
    opts = resolve_options(cfg, options)
    cfg["options"] = dict(opts)
    if size is None and opts["symmetry"] == "fair" and "water" in cfg:
        from .water import auto_size
        cfg["map"]["size"] = auto_size(cfg, opts["water_ratio"])    # 水多时放大地图，陆地面积大致不变
    builder = build_natural_layout if opts["symmetry"] == "fair" else build_layout
    cfg_sha1 = _sha1(cfg)
    cfg_name = config_path or ("（调用方传入的配置）" if custom else "mapgen/config/xiuxian_4p.json")
    failures = []
    # fair 模式：放物件或检查没过时，同一张布局换子种子再放 content_retries 次（布局约占一次尝试的六成时间），
    # 还不行才重做布局（第八轮：多岛、群岛重试多）。rotational 不重放，结果与以前相同。
    content_retries = cfg["map"].get("content_retries", 0) if opts["symmetry"] == "fair" else 0
    for attempt in range(cfg["map"]["max_attempts"]):
        rngs = Rngs(seed, attempt)
        try:
            layout = builder(cfg, rngs, lins)
        except GenError as e:
            failures.append("尝试 %d：%s" % (attempt, e))
            continue
        for k in range(content_retries + 1):
            label = "%d" % attempt if k == 0 else "%d.%d" % (attempt, k)
            st = copy.deepcopy(layout) if k < content_retries else layout
            try:
                objects = build_content(st, cfg, rngs if k == 0 else Rngs(seed, label), lins)
            except GenError as e:
                failures.append("尝试 %s：%s" % (label, e))
                continue
            checks = run_checks(st, cfg, objects, lins)
            bad = [c for c in checks if not c["ok"]]
            if bad:
                failures.append("尝试 %s：检查未过 %s" % (label, [c["name"] for c in bad]))
                continue
            result = _assemble(cfg, st, objects, checks, seed, attempt, lins, failures, cfg_name)
            result["params"]["config_sha1"] = cfg_sha1
            result["content_attempt"] = k
            return result
    raise RuntimeError(_failure_message(seed, cfg, opts, failures))


def _failure_message(seed, cfg, opts, failures):
    """生成失败的中文说明：第一行是摘要（参数、最常见的原因、建议），后面是每次尝试的原因。"""
    reasons = Counter(re.sub(r"\d+(\.\d+)?", "N", f.split("：", 1)[-1])[:40] for f in failures)
    top = "；".join("%s（%d 次）" % (k, v) for k, v in reasons.most_common(3))
    if opts.get("symmetry") == "rotational":
        desc = "旋转对称"
    else:
        desc = "水面 %g、大陆 %d、小岛 %d%s%s" % (opts["water_ratio"], opts["continents"], opts["islands"],
                                          "、中央岛" if opts["center_island"] and opts["continents"] == 1 else "",
                                          "、地下 %d 洞" % opts["caves"] if opts["underground"] else "")
    return ("seed %s 用当前参数（%s%s）在 %d 次布局尝试内没有生成合格地图。最常见的原因：%s。"
            "可以换一个 seed，或调整 --water-ratio / --continents / --islands / --caves 等参数后再试。\n%s"
            % (seed, ("预设 %s，" % opts["preset"]) if opts.get("preset") else "", desc, cfg["map"]["max_attempts"], top,
               "\n".join(failures)))


def _sha1(cfg):
    return hashlib.sha1(json.dumps(cfg, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def validate_size(size):
    """地图边长：不小于 61 的奇数整数（更小放不下中央中枢），否则抛 ValueError / TypeError。"""
    if isinstance(size, bool) or not isinstance(size, int):
        raise TypeError("size 应为整数边长，收到 %r（流派请用 lineages= 关键字传）" % (size,))
    if size % 2 == 0 or size < 61:
        raise ValueError("地图边长必须是不小于 61 的奇数（更小放不下中央中枢），收到 %d" % size)
    return size


def generate_batch(seeds, size=None, lineages=None, config=None, config_path=None, options=None):
    """批量生成，逐个产出 (seed, result, error)。result 与 generate() 相同；
    某个 seed 在重试上限内没生成成功时 result 为 None、error 为原因。
    参数错误（尺寸、流派、配置）在开始前一次性抛出，不会逐个 seed 报错。"""
    cfg = config if config is not None else load_config(config_path)
    if size is not None:
        validate_size(size)
    else:
        validate_size(cfg["map"]["size"])
    parse_lineages(cfg, lineages)
    resolve_options(cfg, options)
    for seed in seeds:
        try:
            yield seed, generate(seed, size=size, lineages=lineages, config=cfg, config_path=config_path,
                                 options=options), None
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
        objs = [o for o in objects if o["type"] == t and not o.get("island")]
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
        **({"island_content": dict(Counter(o["type"] for o in objects if o.get("island")))} if any(o.get("island") for o in objects) else {}),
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
    ground = ["".join(GROUND_CHARS[st.ground[g.idx(x, y)]] for x in range(g.w)) for y in range(g.h)]
    zinfo = []
    obj_per_zone = Counter(o["zone"] for o in objects)
    far = st.cfg["terrain"].get("far_rock_distance", 6)
    for z in range(9):
        cells = [i for i in g.surface() if st.zone[i] == z]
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
                      "lineage": lins[z]["lineage"] if z < 4 else None,
                      "element": st.zone_element.get(z),
                      "ground": list(getattr(st, "zone_ground", {}).get(z, ()))})
    by_cell = {(o["x"], o["y"]): o for o in objects if not o.get("level")}     # 关口都在地表
    conns = []
    for gt in st.gates:
        a, b = [g.xy(c) for c in gt["cells"]]
        guard = by_cell.get(b)
        conns.append({"between": [zone_name(gt["a"]), zone_name(gt["b"])], "kind": gt.get("kind", "pass"),
                      "gate": [list(a), list(b)],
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
    fair_rows = getattr(st, "fairness", None)
    fairness = None
    if fair_rows:
        tol = cfg["fairness"]["tolerance"]
        # max_ratio / worst 只看按 tolerance（1.10）判的行；海上进攻三行容差另计（sea_tolerance，1.20），见 sea_max_ratio
        main = [r for r in fair_rows if r.get("kind") != "sea"] or fair_rows
        sea = [r for r in fair_rows if r.get("kind") == "sea"]
        worst = max(main, key=lambda r: r["ratio"])
        fairness = {"tolerance": tol, "max_ratio": worst["ratio"], "worst": worst["name"], "rows": fair_rows}
        if sea:
            sw = max(sea, key=lambda r: r["ratio"])
            fairness.update({"sea_tolerance": sw["tolerance"], "sea_max_ratio": sw["ratio"], "sea_worst": sw["name"]})
    return {
        "format": FORMAT,
        "template": cfg["name"],
        "title": cfg["title"],
        "seed": seed,
        "attempt": attempt,
        "rejected_attempts": failures,
        "width": g.w,
        "height": g.h,
        "params": {"size": g.w, "lineages": lins, "config": cfg_name, "options": cfg["options"]},
        "movement": cfg["movement"],
        "legend": {"terrain": {TERRAIN_CHARS[k]: {"name": TERRAIN_NAMES[k], "terrain": k,
                                                 "cost": cfg["movement"]["cost"].get(k)} for k in TERRAIN_CHARS},
                   "ground": {GROUND_CHARS[k]: {"name": GROUND_NAMES[k], "ground": k} for k in GROUND_CHARS},
                   "zones": {z["char"]: z["id"] for z in zinfo},
                   "object_types": {k: v for k, v in cfg["object_types"].items()}},
        "terrain": terrain,
        "ground": ground,
        "zones": zones,
        "rivers": [{"between": r["between"], "cells": [list(g.xy(c)) for c in r["cells"] if st.terrain[c] in ("river", "ford")]}
                   for r in st.rivers if any(st.terrain[c] in ("river", "ford") for c in r["cells"])],
        "zone_info": zinfo,
        "connections": conns,
        "portals": portals,
        "water": _water_info(st, objects),
        "underground": _underground_info(st),
        "pockets": [{"kind": p["kind"], "zone": zone_name(p["zone"]), "entrance": list(g.xy(p["entrance"])),
                     "inner": [list(g.xy(c)) for c in p["inner"]], "orbit_index": p["orbit_index"]}
                    for p in st.pockets],
        "town_distances": dist_rows,
        "center": list(g.xy(st.hub)),
        "hub": hub,
        "unused_yao_wang": getattr(st, "unused_yao_wang", []),
        "objects": objects,
        "summary": dict(summarize(cfg, objects), neutral_wave_distances=_wave_distances(st, objects, town_dist),
                        wave3_near_limit=max(st.wave3_limits.values()) if getattr(st, "wave3_limits", None) else None,
                        wave3_near_limits={"Z%d" % k: v for k, v in st.wave3_limits.items()}
                        if getattr(st, "wave3_limits", None) else None,
                        wave3_near_quantile=getattr(st, "wave3_quantile", None)),
        "fairness": fairness,
        "checks": checks,
        "warnings": st.warnings,
    }


def _underground_info(st):
    """地下层：与地表同形的 terrain / ground / zones，洞穴、地下通道、挪到地下的数量。无地下层时为 null。"""
    g = st.grid
    if st.levels < 2:
        return None
    rows = lambda f: ["".join(f(g.idx(x, y, 1)) for x in range(g.w)) for y in range(g.h)]
    return {
        "terrain": rows(lambda i: TERRAIN_CHARS[st.terrain[i]]),
        "ground": rows(lambda i: GROUND_CHARS[st.ground[i]]),
        "zones": rows(lambda i: str(st.zone[i])),
        "caves": [{"index": c["index"], "owners": [zone_name(z) for z in c["owners"]], "cells": len(c["cells"]),
                   "open": sum(1 for u in c["cells"] if st.passable(u))} for c in st.caves],
        "passages": [{"zone": zone_name(p["zone"]), "cave": p["cave"], "surface": list(g.xy(p["surface"])),
                      "underground": list(g.xy(p["underground"]))} for p in st.passages],
        "wave_share": {str(w): v for w, v in ug_wave_shares(st.cfg).items()},
        "moved": dict(getattr(st, "ug_moved", {})),
        "wave3_limits": {"Z%d" % k: v for k, v in getattr(st, "wave3_limits_under", {}).items()},
    }


def _water_info(st, objects):
    """水域摘要：实际水面比例、步行相连的大陆、小岛、渡口、海路守军（渡口与海路守军不计入预算）。"""
    g = st.grid
    if not st.boats and not any(st.water):
        return None
    from .checks import seas as _seas
    ss = _seas(st, objects)
    sea_of = {o["id"]: n for n, s in enumerate(ss) for o in s["ferries"]}
    order = ((0, 1), (-1, 1), (1, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (0, -1))

    def exits(o):
        out = []
        for dx, dy in order:
            x, y = o["x"] + dx, o["y"] + dy
            if g.inside(x, y) and st.water[g.idx(x, y)]:
                out.append([x, y])
        return out
    ferries = [{"id": o["id"], "zone": o["zone"], "x": o["x"], "y": o["y"], "kind": o.get("ferry_kind"),
                "sea": sea_of.get(o["id"]), "boat_exit": (exits(o) or [None])[0], "board_cells": exits(o)}
               for o in objects if o["type"] == "ferry"]
    # 可登陆的岸格（第十轮）：挨着海、可走的陆地格，按分区列出。出生区只有港口（渡口周围）这些格，任何一家的船都能在这里上岸
    landing = {}
    for i in g.surface():
        if not st.water[i] and st.passable(i) and any(st.water[j] for j in g.neighbors8[i]):
            landing.setdefault(zone_name(st.zone[i]), []).append(list(g.xy(i)))
    ports = {f["zone"]: f["id"] for f in ferries if f["zone"].startswith("B")}
    guards = [{"id": o["id"], "zone": o["zone"], "x": o["x"], "y": o["y"], "power": o["guard"]["power"],
               "tier": o["guard"]["tier"]} for o in objects if o["type"] == "sea_guard"]
    beach = {g.xy(gt["cells"][1]) for gt in st.gates if gt.get("kind") == "sea"}     # 海路关口：守军站在登岸滩上
    sea_gates = [o["id"] for o in objects if o["type"] == "gate_guard" and not o.get("level") and (o["x"], o["y"]) in beach]
    surf = list(g.surface())
    return {"ratio": round(sum(1 for i in surf if st.water[i]) / len(surf), 4),
            "islands": [{"zone": zone_name(isl["zone"]), "cells": len(isl["cells"]), "center": list(g.xy(isl["center"])),
                         "beach": list(g.xy(isl["beach"])) if isl.get("beach") is not None else None,
                         "content": [o["id"] for o in objects if o.get("island") and g.idx(o["x"], o["y"]) in isl["cells"]]}
                        for isl in getattr(st, "islands", [])],
            "split_zones": [zone_name(z) for z in getattr(st, "split_zones", [])],
            "ferries": ferries, "sea_guards": guards, "sea_gate_guards": sea_gates,
            "seas": [{"id": n, "cells": len(s["cells"]), "outer": s["edge"], "ferries": [o["id"] for o in s["ferries"]],
                      "zones": sorted({o["zone"] for o in s["ferries"]})} for n, s in enumerate(ss)],
            "landing": {z: {"port": ports.get(z), "cells": cs} for z, cs in sorted(landing.items())}}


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
        i = g.idx(o["x"], o["y"], o.get("level", 0))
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
    cell = lambda o: g.idx(o["x"], o["y"], o.get("level", 0))
    arms = [list(g.xy(g.idx(m + u, m + v))) for u, v in ((-r, -r), (r, -r), (r, r), (-r, r))]
    gates = [o for o in objects if o["type"] == "seal_yuanying"]
    inner = {}
    for o in objects:
        if cell(o) in st.pocket_cells and o["zone"] == "C":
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
