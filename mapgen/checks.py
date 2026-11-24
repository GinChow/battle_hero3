"""生成后自动检查。每项返回 {"name", "ok", "detail"}。"""
import math
from collections import Counter

from .grid import CENTER, rot_zone, zone_id, zone_name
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

    cell_of = lambda o: g.idx(o["x"], o["y"])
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
    for i in range(g.n):
        if not st.passable(i):
            continue
        for j in g.neighbors8[i]:
            if st.passable(j) and st.zone[i] != st.zone[j] and (st.zone[i], st.zone[j]) not in allowed:
                leaks.add((zone_name(st.zone[i]), zone_name(st.zone[j])))
    add("分区只经关口相通", not leaks, ("越界 %s" % sorted(leaks)) if leaks else "%d 个关口，出生区之间不直连" % len(st.gates))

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
    limit = getattr(st, "wave3_limit", None)
    if limit is not None:
        far3 = []
        for o in objects:
            if o["zone_kind"] == "neutral" and o["wave"] == 3:
                k = zone_id(o["zone"]) - 4
                c = cell_of(o)
                if min(town_dist[k][c], town_dist[(k + 1) % 4][c]) > limit:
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
    return res


def _fmt(v):
    return "∞" if math.isinf(v) else int(v) if float(v).is_integer() else round(v, 2)
