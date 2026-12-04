"""生成后自动检查。每项返回 {"name", "ok", "detail"}。"""
import math
import statistics
from collections import Counter

from .grid import CENTER, components, rot_zone, zone_id, zone_name
from .layout import PASSABLE


def _families_of(zn):
    z = zone_id(zn)
    if z < 4:
        return [z]
    if z < 8:
        return [z - 4, (z - 3) % 4]
    return [0, 1, 2, 3]


CENTER_PAIR = {"marrow_pool", "中央禁制后奇遇#14", "中央禁制后奇遇#15"}


def category(o):
    if o["type"] == "adventure":
        if o.get("adventure_id") in (14, 15):
            return "中央禁制后奇遇#%d" % o["adventure_id"]
        return "阵图奇遇" if o.get("formation_lineage") else "其他奇遇"
    return o["type"]


def zone_distances(st, town_dist):
    """每家主城到 [右邻中立区, 左邻中立区, 中央区] 的最短路程。"""
    rows = []
    for k, d in enumerate(town_dist):
        row = []
        for z in (4 + k, 4 + (k - 1) % 4, CENTER):
            row.append(min(d[i] for i in range(st.grid.n) if st.zone[i] == z))
        rows.append(row)
    return rows


def run_checks(st, cfg, objects, lineages):
    g = st.grid
    res = []

    def add(name, ok, detail):
        res.append({"name": name, "ok": bool(ok), "detail": detail})

    cell_of = lambda o: g.idx(o["x"], o["y"], o.get("level", 0))
    town_dist = [st.dist_from([t]) for t in st.towns]
    st.town_dist = town_dist

    # 1. 物件不重叠、不在不可通行格上
    cells = Counter(cell_of(o) for o in objects)
    dup = [g.xy(c) for c, n in cells.items() if n > 1]
    bad = [o["id"] for o in objects if st.terrain[cell_of(o)] not in PASSABLE]
    add("物件不重叠", not dup, "重叠格 %s" % dup[:5] if dup else "共 %d 个物件，无重叠" % len(objects))
    add("物件不在不可通行格", not bad, ("不可通行 %s" % bad[:5]) if bad else "全部在平地/林地/山地/主路上")

    # 2. 连通：忽略守军（禁制按可通行），每个主城能走到全部物件
    unreach = []
    for k, d in enumerate(town_dist):
        miss = [o["id"] for o in objects if math.isinf(d[cell_of(o)])]
        if miss:
            unreach.append("B%d 到不了 %s" % (k, miss[:5]))
    add("主城可达全部物件", not unreach, "; ".join(unreach) if unreach else "四家主城均可走到全部 %d 个物件（忽略守军）" % len(objects))

    # 3. 分区之间只在关口处相通
    allowed = set()
    for gt in st.gates:
        allowed.add((gt["a"], gt["b"]))
        allowed.add((gt["b"], gt["a"]))
    leaks = set()
    for i in g.surface():
        if not st.passable(i):
            continue
        for j in g.neighbors8[i]:
            if st.passable(j) and st.zone[i] != st.zone[j] and (st.zone[i], st.zone[j]) not in allowed:
                leaks.add((zone_name(st.zone[i]), zone_name(st.zone[j])))
    add("分区只经关口相通", not leaks, ("越界 %s" % sorted(leaks)) if leaks else "%d 个关口，出生区之间不直连" % len(st.gates))

    islands = getattr(st, "islands", [])
    if islands:
        errors = []
        ic = cfg["water"]["island_content"]
        for isl in islands:
            items = [o for o in objects if o.get("island") and cell_of(o) in isl["cells"]]
            main = sum(o["type"] in ic["main"] for o in items)
            small = sum(o["type"] in ic["small"] for o in items)
            if main != 1 or not ic["small_count"][0] <= small <= ic["small_count"][1] or any(o["wave"] is not None for o in items):
                errors.append(str(isl["index"]))
        add("小岛内容", not errors, "每岛1建筑及配置数量的小物件，不分波" if not errors else "内容不符的小岛：" + ",".join(errors))
    objects = [o for o in objects if not o.get("island")]
    if st.fair:
        _fair_checks(st, cfg, objects, town_dist, add, cell_of)
    else:
        _rotational_checks(st, cfg, objects, town_dist, add, cell_of)
    _common_checks(st, cfg, objects, lineages, town_dist, add, cell_of)
    return res


def _rotational_checks(st, cfg, objects, town_dist, add, cell_of):
    g = st.grid
    # 4. 地形与分区旋转对称
    asym = [i for i in range(g.n)
            if st.terrain[g.rot(i)] != st.terrain[i] or st.zone[g.rot(i)] != rot_zone(st.zone[i], 1)]
    add("地形与分区 90° 旋转对称", not asym, ("不对称格 %d 个" % len(asym)) if asym else "逐格一致")

    # 5. 出生区物件逐个对称（位置旋转后类型、守军、奖励一致）
    bkey = lambda o: (o["type"], repr(o.get("guard")), repr(o.get("reward")), o.get("wave"), o.get("adventure_id"))
    b0 = {cell_of(o): o for o in objects if o["zone"] == "B0"}
    miss = []
    for k in (1, 2, 3):
        bk = {cell_of(o): o for o in objects if o["zone"] == "B%d" % k}
        if len(bk) != len(b0):
            miss.append("B%d 数量 %d≠%d" % (k, len(bk), len(b0)))
        for c, o in b0.items():
            ok = bk.get(g.rot(c, k))
            if ok is None or bkey(ok) != bkey(o):
                miss.append("B%d 缺 %s 的对称物件" % (k, o["id"]))
    counts = [Counter(o["type"] for o in objects if o["zone"] == "B%d" % k) for k in range(4)]
    add("出生区物件对称", not miss and all(c == counts[0] for c in counts),
        "; ".join(miss[:5]) if miss else "每家 %d 件：%s" % (sum(counts[0].values()),
                                                         "、".join("%s %d" % (cfg["object_types"][t]["name"], n)
                                                                  for t, n in sorted(counts[0].items()))))

    # 6. 主城到各自两个中立区和中央区的最短路程
    rows = zone_distances(st, town_dist)
    add("主城到相邻中立区/中央区路程一致", all(r == rows[0] for r in rows),
        "B0–B3：%s（顺序：右邻中立区、左邻中立区、中央区）" % [list(map(_fmt, r)) for r in rows])

    # 7. 每类物件到各家的路程多重集合一致（出生区、相邻两个中立区、中央区）
    unfair = []
    pair_gap = 0
    tol = cfg["center_hub"].get("pair_tolerance", 0)
    groups = {}
    for o in objects:
        groups.setdefault(category(o), []).append((cell_of(o), _families_of(o["zone"])))
        if o["zone_kind"] == "neutral" and o["wave"]:     # 各波整体也要四家一致
            groups.setdefault("中立区第%d波" % o["wave"], []).append((cell_of(o), _families_of(o["zone"])))
    cats = sorted(groups)
    for cat in cats:
        lists = [sorted(town_dist[k][c] for c, fams in groups[cat] if k in fams) for k in range(4)]
        if cat in CENTER_PAIR:
            gap = max(sum(abs(a - b) for a, b in zip(l, lists[0])) for l in lists)
            pair_gap = max(pair_gap, gap)
            if gap > tol:
                unfair.append(cat)
        elif any(l != lists[0] for l in lists):
            unfair.append(cat)
    add("各类物件到四家路程一致", not unfair,
        ("不一致：%s" % unfair) if unfair else
        "%d 类物件逐类比较四家路程多重集合：%d 类完全相同（含首领双巢、元婴禁制）；中枢内室成对物件（洗髓池、#14、#15）最大差 %s 点（容差 %s）"
        % (len(cats), len([c for c in cats if c not in CENTER_PAIR]), _fmt(pair_gap), tol))


def _common_checks(st, cfg, objects, lineages, town_dist, add, cell_of):
    # 8. 数量与预算
    have = Counter()
    for o in objects:
        have[o["type"]] += o.get("lair_count", 1)
    have["formation_adventures"] = sum(1 for o in objects if o.get("formation_lineage") or o.get("adventure_id") == 15)
    over = []
    for t, spec in cfg["budget"].items():
        if t.startswith("_"):
            continue
        tol = spec.get("tolerance", 0)
        if abs(have.get(t, 0) - spec["total"]) > tol:
            over.append("%s %d（预算 %d±%d）" % (t, have.get(t, 0), spec["total"], tol))
    add("全图数量符合预算", not over, "; ".join(over) if over else "%d 项预算全部吻合" % sum(1 for t in cfg["budget"] if not t.startswith("_")))

    # 9. 波次规则
    types = cfg["object_types"]
    wv = cfg["waves"]
    errs = []
    for o in objects:
        one = types[o["type"]].get("one_time", False)
        kind = o["zone_kind"]
        if not one and o["wave"] is not None:
            errs.append("%s 不应分波" % o["id"])
        if one and kind == "birth" and o["wave"] != wv["birth_wave"]:
            errs.append("%s 出生区应开局" % o["id"])
        if one and kind == "center" and o["wave"] != wv["center_wave"]:
            errs.append("%s 中央区应第 %d 波" % (o["id"], wv["center_wave"]))
        if o.get("formation_lineage") and o["wave"] != 1:
            errs.append("%s 阵图不在第一波" % o["id"])
    split = {}
    for z in range(4):
        c = Counter(o["wave"] for o in objects if o["zone"] == "Z%d" % z and types[o["type"]].get("one_time"))
        split["Z%d" % z] = [c.get(1, 0), c.get(2, 0), c.get(3, 0)]
    if len({tuple(v) for v in split.values()}) != 1:
        errs.append("四个中立区各波数量不等 %s" % split)
    n = sum(split["Z0"])
    target = [round(n * f) for f in wv["neutral_split"]]
    if n and any(abs(a - b) > 1 for a, b in zip(split["Z0"], target)):
        errs.append("中立区分波 %s 偏离 %s" % (split["Z0"], target))
    limits = getattr(st, "wave3_limits", None)
    limit = None
    if limits is not None:
        limit = "/".join(str(_fmt(limits[k])) for k in range(4)) if len(set(limits.values())) > 1 else _fmt(limits[0])
        far3 = []
        under = getattr(st, "wave3_limits_under", None) or limits
        for o in objects:
            if o["zone_kind"] == "neutral" and o["wave"] == 3:
                k = zone_id(o["zone"]) - 4
                c = cell_of(o)
                lim_k = (under if o.get("level") else limits)[k]          # 地下的第三波另有上限
                if min(town_dist[k][c], town_dist[(k + 1) % 4][c]) > lim_k:
                    far3.append(o["id"])
        if far3:
            errs.append("第三波不在近出生区一带 %s" % far3[:5])
    add("波次规则", not errs, "; ".join(errs[:5]) if errs else "中立区每区一次性 %d 处，按波 %s；阵图全在第一波；第三波全在近出生区一带（≤ %s 点）；中央一次性全在第 %d 波" % (n, split["Z0"], limit, wv["center_wave"]))

    # 10. 阵图分配
    errs = []
    per = Counter()
    for o in objects:
        if o.get("formation_lineage"):
            per[o["formation_lineage"]] += 1
    for z in range(4):
        fs = [o["formation_lineage"] for o in objects if o["zone"] == "Z%d" % z and o.get("formation_lineage")]
        if len(fs) != len(set(fs)):
            errs.append("Z%d 阵图重复 %s" % (z, fs))
    for k, L in enumerate(lineages):
        bs = [o for o in objects if o["zone"] == "B%d" % k and o.get("formation_lineage")]
        if len(bs) != 1 or bs[0]["formation_lineage"] != L["lineage"]:
            errs.append("B%d 保底阵图不是开局流派" % k)
    copies = cfg["formation_copies_per_lineage"]
    need = getattr(st, "formation_need", None) or {}
    for ln in cfg["lineages"]:
        starts = sum(1 for L in lineages if L["lineage"] == ln)
        want = starts + need.get(ln, max(0, copies - starts))
        if per[ln] != want:
            errs.append("%s 阵图 %d 份（应 %d）" % (ln, per[ln], want))
    add("阵图分配", not errs, "; ".join(errs) if errs else "每种流派 %d 份：%s；同一中立区不重复" % (
        copies, "、".join("%s %d" % (k, v) for k, v in sorted(per.items()))))

    # 11. 全局只领一次的内容只放在中立区和中央区（出生区的一次性物件逐家对称、各领各的）
    shared = [o["id"] for o in objects if o["zone_kind"] == "birth" and o["type"] in ("vault", "seated_cave", "bounty", "secret_realm")]
    add("全局一次性内容不进出生区", not shared, ("出生区出现 %s" % shared) if shared else "宝库、坐化洞府、悬赏、秘境都在中立区或中央区")

    # 13. 中央区一次性物件都要有元婴档以上的守军（档位不在 tier_order 里的按战力判断）
    order = cfg["tier_order"]
    floor = order.index("center_yuanying")
    lo = cfg["guard_tiers"]["center_yuanying"]["power"][0]

    def too_weak(gd):
        if not gd or gd["power"] < lo:
            return True
        return gd["tier"] in order and order.index(gd["tier"]) < floor

    weak = [o["id"] for o in objects if o["zone_kind"] == "center" and types[o["type"]].get("one_time")
            and too_weak(o.get("guard"))]
    n_center = sum(1 for o in objects if o["zone_kind"] == "center" and types[o["type"]].get("one_time"))
    add("中央一次性物件守军不低于元婴档", not weak,
        ("守军不足 %s" % weak[:6]) if weak else "中央区 %d 处一次性物件都有元婴或化神守军（等效战力 ≥ %s）" % (n_center, lo))
    if st.boats or any(st.water):
        _water_checks(st, cfg, objects, town_dist, add, cell_of)
    if st.levels > 1:
        _underground_checks(st, cfg, objects, town_dist, add, cell_of)


def _underground_checks(st, cfg, objects, town_dist, add, cell_of):
    """地下：各中立区挪到地下的一次性内容逐波相同、比例约为 underground_share；洞与洞之间隔着岩壁；
    每个洞都有地下通道；地下物件四家都到得了（已在“主城可达全部物件”里）。"""
    from .underground import ug_opts
    g = st.grid
    types = cfg["object_types"]
    on, n, share, cshare = ug_opts(cfg)
    errs = []
    per = {}
    tot = {}
    for o in objects:
        if 4 <= zone_id(o["zone"]) < 8 and types[o["type"]].get("one_time") and o["wave"]:
            tot.setdefault(o["zone"], Counter())[o["wave"]] += 1
            if o.get("level"):
                per.setdefault(o["zone"], Counter())[o["wave"]] += 1
    rows = {z: tuple(per.get(z, Counter()).get(w, 0) for w in (1, 2, 3)) for z in ("Z0", "Z1", "Z2", "Z3")}
    if len(set(rows.values())) != 1:
        errs.append("四个中立区地下各波数量不同 %s" % rows)
    t0 = sum(tot.get("Z0", Counter()).values())
    u0 = sum(rows["Z0"])
    want = tuple(st.ug_moved.get("neutral_wave%d" % w, 0) for w in (1, 2, 3))   # 每波 round(share × 件数)，不超过可挪的件数
    if rows["Z0"] != want:
        errs.append("地下各波 %s，应为 %s" % (list(rows["Z0"]), list(want)))
    owner = {}
    for cave in st.caves:
        for u in cave["cells"]:
            owner[u] = cave["index"]
    touch = 0
    for u, ci in owner.items():
        if not st.passable(u):
            continue
        for v in g.neighbors8[u]:
            if v in owner and owner[v] != ci and st.passable(v):
                touch += 1
    if touch:
        errs.append("不同洞穴之间有 %d 处没隔岩壁" % touch)
    with_pass = {p["cave"] for p in st.passages}
    lost = [c["index"] for c in st.caves if c["index"] not in with_pass]
    if lost:
        errs.append("洞穴 %s 没有地下通道" % lost)
    if any(o.get("formation_lineage") and o["wave"] != 1 for o in objects):
        errs.append("地下阵图不在第一波")
    add("地下规则", not errs, "; ".join(errs) if errs else
        "洞穴 %d 个、地下通道 %d 对；每个中立区地下一次性内容按波 %s（共 %d / %d，约 %.0f%%）%s；洞与洞之间隔着岩壁"
        % (len(st.caves), len(st.passages), list(rows["Z0"]), u0, t0, 100 * u0 / max(1, t0),
           "；中央区挪下 %d 处" % st.ug_moved.get("center", 0) if st.ug_moved.get("center") else ""))


def _water_checks(st, cfg, objects, town_dist, add, cell_of):
    """水域：每个出生区有渡口；要坐船才能到的一次性内容只在中立区、中央区；大陆数；中枢所在陆地四家都能到；河道不连海。"""
    from .grid import travel
    from .water import water_opts
    g = st.grid
    types = cfg["object_types"]
    errs = []
    ferries = Counter(o["zone"] for o in objects if o["type"] == "ferry")
    for k in range(4):
        if not ferries.get("B%d" % k):
            errs.append("B%d 没有渡口" % k)
    cost = [st.cost_table.get(t) for t in st.terrain]
    land = [travel(g, [t], cost, st.links()) for t in st.towns]            # 不坐船（可走传送阵、地下通道）
    # 要坐船才能到：四家主城都没法不坐船走到（小岛、海峡小岛等）
    boat_only = [o for o in objects if all(math.isinf(land[k][cell_of(o)]) for k in range(4))]
    bad = [o["id"] for o in boat_only if types[o["type"]].get("one_time") and o["zone_kind"] == "birth"]
    if bad:
        errs.append("出生区有要坐船才能到的一次性内容 %s" % bad[:4])
    for k in range(4):
        miss = [o["id"] for o in objects if o["zone"] == "B%d" % k and math.isinf(land[k][cell_of(o)])]
        if miss:
            errs.append("B%d 自家物件陆路到不了 %s" % (k, miss[:3]))
    walk = [travel(g, [t], cost, None) for t in st.towns]                    # 只靠步行
    groups = []
    for k in range(4):
        for grp in groups:
            if not math.isinf(walk[k][st.towns[grp[0]]]):
                grp.append(k)
                break
        else:
            groups.append([k])
    want = water_opts(cfg)[1]
    if len(groups) != want:
        errs.append("步行相连的大陆 %d 块（应 %d 块）：%s" % (len(groups), want, groups))
    if any(math.isinf(town_dist[k][st.hub]) for k in range(4)):
        errs.append("中枢所在陆地有主城到不了")
    n_boat = sum(1 for o in boat_only if types[o["type"]].get("one_time"))
    add("水路规则", not errs, "; ".join(errs[:5]) if errs else
        "渡口 %d 个（出生区各 %d）；要坐船才能到的一次性内容 %d 处，全在中立区或中央区；步行相连的大陆 %d 块 %s；四家都能到中枢"
        % (sum(ferries.values()), ferries.get("B0", 0), n_boat, len(groups), ["/".join("B%d" % k for k in grp) for grp in groups]))
    _sea_checks(st, cfg, objects, add)


def seas(st, objects):
    """各片水域（8 邻连通）：[{"cells": [...], "edge": 是否碰到地图边, "ferries": [渡口物件...]}]，渡口按相邻水格归到所在水域。"""
    g = st.grid
    from .water import _edge
    comps = components(g, [i for i in g.surface() if st.water[i]], diag=True)
    of = {}
    for n, comp in enumerate(comps):
        for i in comp:
            of[i] = n
    out = [{"cells": comp, "edge": any(_edge(g, i) == 0 for i in comp), "ferries": []} for comp in comps]
    for o in objects:
        if o["type"] != "ferry" or o.get("level"):
            continue
        f = g.idx(o["x"], o["y"])
        for n in sorted({of[j] for j in g.neighbors8[f] if j in of}):
            out[n]["ferries"].append(o)
    return out


def _sea_checks(st, cfg, objects, add):
    """水域连通（第十轮）：外海是一片；每片水域至少连着 2 个不同分区的渡口（没有死水）；
    每条河道至少一端入海、不接湖；每个渡口坐船到得了同片水域的其他渡口。"""
    g = st.grid
    errs = []
    ss = seas(st, objects)
    edge = [s for s in ss if s["edge"]]
    if len(edge) > 1:
        errs.append("外海断成 %d 片" % len(edge))
    for s in ss:
        zones = {o["zone"] for o in s["ferries"]}
        if len(zones) < 2:
            errs.append("死水 %d 格（渡口 %s）" % (len(s["cells"]), sorted(zones) or "无"))
    sea_of = {}
    for n, s in enumerate(ss):
        for i in s["cells"]:
            sea_of[i] = n
    for r in getattr(st, "rivers", []):
        cells = [g.idx(x, y) for x, y in r["cells"]] if r["cells"] and isinstance(r["cells"][0], (list, tuple)) else r["cells"]
        touch = {sea_of[j] for i in cells for j in g.neighbors8[i] if j in sea_of}
        if not touch:
            errs.append("河道 %s 不入海" % "–".join(r["between"]))
        elif any(len({o["zone"] for o in ss[n]["ferries"]}) < 2 for n in touch):
            errs.append("河道 %s 接湖" % "–".join(r["between"]))
    # 每个渡口都挨着水（能登船）；同一片水域按 8 邻连通，挨着同一片水的渡口彼此坐船都到得了
    # （引擎里的连通由导出的 sea_check 读回核对）
    lone = [o["id"] for o in objects if o["type"] == "ferry" and not o.get("level")
            and not any(st.water[j] for j in g.neighbors8[g.idx(o["x"], o["y"])])]
    if lone:
        errs.append("渡口不挨水 %s" % lone[:3])
    add("水域连通", not errs, "; ".join(errs[:5]) if errs else
        "水域 %d 片（外海 1 片）：%s；河道 %d 条都入海" % (
            len(ss), "；".join("%d 格、渡口 %d 个（%s）" % (len(s["cells"]), len(s["ferries"]),
                                                      "/".join(sorted({o["zone"] for o in s["ferries"]}))) for s in ss),
            len(getattr(st, "rivers", []))))


def fairness_rows(st, cfg, objects, town_dist, cell_of):
    """fair 模式的物件级公平检查（布局级的在 natural.layout_fairness）。每行四个数（四家），要求 max ≤ min × tolerance。
    “顺时针侧”指 B_k 与 Z_k（B_k 顺时针方向的邻区），“逆时针侧”指 B_k 与 Z_(k-1)。"""
    from .content import wave_groups
    from .natural import ratio
    tol = cfg["fairness"]["tolerance"]
    types = cfg["object_types"]
    rows = []

    def add(name, vals, group):
        r = ratio(vals)
        rows.append({"name": name, "group": group, "values": [round(v, 2) for v in vals], "ratio": round(r, 4),
                     "ok": r <= tol + 1e-9, "tolerance": tol})

    one = lambda o: types[o["type"]].get("one_time", False)
    by_zone = {}
    for o in objects:
        by_zone.setdefault(o["zone"], []).append(o)
    sides = (("顺时针侧", lambda k: k), ("逆时针侧", lambda k: (k - 1) % 4))
    for side, zk in sides:
        add("主城→%s中立区一次性物件中位路程" % side,
            [statistics.median(town_dist[k][cell_of(o)] for o in by_zone["Z%d" % zk(k)] if one(o)) for k in range(4)],
            "相邻中立区")
    for t in sorted({o["type"] for o in by_zone["B0"]}):
        if t == "town":
            continue
        vals = []
        for k in range(4):
            ds = [town_dist[k][cell_of(o)] for o in by_zone["B%d" % k] if o["type"] == t]
            vals.append(sum(ds) / len(ds))
        add("出生区 %s 平均路程" % types[t]["name"], vals, "出生区物件")
    wg = wave_groups(objects, town_dist, types, key_zone=lambda o: zone_id(o["zone"]), cell=cell_of)
    for w in (1, 2, 3):
        for s, (side, _) in enumerate(sides):
            add("中立区第 %d 波（%s）中位路程" % (w, side), wg.get((w, s), [0, 0, 0, 0]), "中立区分波")
    return rows


def _fair_checks(st, cfg, objects, town_dist, add, cell_of):
    # 4'. 出生区内容同类同量：守军、奖励、波次逐件相同（位置不同）
    bkey = lambda o: (o["type"], repr(o.get("guard")), repr(o.get("reward")), o.get("wave"), o.get("adventure_id"))
    sets = [sorted(bkey(o) for o in objects if o["zone"] == "B%d" % k) for k in range(4)]
    counts = Counter(o["type"] for o in objects if o["zone"] == "B0")
    add("出生区内容同类同量", all(x == sets[0] for x in sets),
        "每家 %d 件，类型、守军、奖励逐件相同（位置不同）：%s" % (len(sets[0]), "、".join(
            "%s %d" % (cfg["object_types"][t]["name"], n) for t, n in sorted(counts.items())))
        if all(x == sets[0] for x in sets) else "四家出生区内容不一致")
    # 5'. 布局级公平（生成时已检查，这里按最终地形重算）
    from .natural import layout_fairness
    lay = layout_fairness(st, town_dist)
    rows = fairness_rows(st, cfg, objects, town_dist, cell_of)
    st.fairness = lay + rows
    tol = cfg["fairness"]["tolerance"]
    for name, part in (("公平：布局（主城到相邻中立区、中枢，出生区面积）", lay), ("公平：物件路程（出生区、相邻中立区、各波）", rows)):
        bad = [r for r in part if not r["ok"]]
        main = [r for r in part if r.get("kind") != "sea"] or part
        worst = max(main, key=lambda r: r["ratio"])
        sea = [r for r in part if r.get("kind") == "sea"]
        extra = ("；海上进攻 %d 行 ≤ ×%.2f，最大 %.3f" % (len(sea), sea[0]["tolerance"], max(r["ratio"] for r in sea))) if sea else ""
        add(name, not bad, ("超出容差：" + "；".join("%s %s（%.3f，容差 ×%.2f）" % (r["name"], r["values"], r["ratio"],
                                                                         r.get("tolerance", tol)) for r in bad[:4]))
            if bad else "%d 组 ≤ ×%.2f，最大偏差 %.1f%%（%s）%s" % (len(main), tol, (worst["ratio"] - 1) * 100, worst["name"], extra))


def _fmt(v):
    return "∞" if math.isinf(v) else int(v) if float(v).is_integer() else round(v, 2)
