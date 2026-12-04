"""水域（第七轮阶段 B，只在 fair 模式下）：海、海峡、内海、岛屿、渡口、岸线。

选项（cfg["options"]）：
  water_ratio   水面占全图比例（0–0.6）；
  continents    1 = 四家同在一块大陆（陆路相连）；2 = 两家一块（B0/B1 与 B2/B3，Z1、Z3 中间开海峡）；
                4 = 一家一块（四个中立区中间都开海峡）。continents ≥ 2 时中央区必为岛；
  islands       额外小岛数（0–12）：每个中立区 islands // 4 个，余数放中央区周围的海里（中央区不是岛时余数舍去并记提示）；
  center_island 中央区四周环海（内海预设）。

规则：
  - 主城、出生区在陆地上；出生区只有贴地图边缘的一带可以是海，出生区陆地只有一块（不会有出生区的岛）；
  - 每个出生区一个渡口（港口），四家到各自渡口的路程按公平检查 ±10%；出生区岸边除港口（渡口周围两圈）外都是礁岸（乱石），船只能在港口靠岸；
  - 中央岛、小岛的岸边也是礁岸，只留登岸滩：中央岛的登岸滩是“中立区 → 中央区”的海路关口（原关口守军站在滩上，换成鳞、介两类妖兽），
    小岛的登岸滩站一支海路守军（鳞、介，强度按所属分区）；中立区岸边不设礁岸，随处可靠岸；
  - 全图一片海（第十轮）：地图外圈 outer_ring 格必为海，其余水面从海往里长，不连海的水面（死水）填成陆地；
    内海预设（1 块大陆、中央岛）的中央环海单独一片（接外海就要切开一个中立区），由 Z0–Z3 四个海路渡口连着；
  - 任何一家的船都能在别家出生区的港口上岸（出生区岸边仍只有港口能靠岸）；
  - 河道只设在碰得到海的分界上，至少一端入海（河口）；mapgen 里河道仍不可涉水、不能行船，只能走浅滩。
"""
import math

from .grid import CENTER, ValueNoise, bfs, components, path_between, zone_kind, zone_name
from .layout import BARRIERS, GenError


def water_opts(cfg):
    o = cfg.get("options", {})
    ratio = float(o.get("water_ratio", 0) or 0)
    cont = int(o.get("continents", 1) or 1)
    isl = int(o.get("islands", 0) or 0)
    cisl = bool(o.get("center_island", False)) or cont >= 2
    return ratio, cont, isl, cisl


def has_water(cfg):
    ratio, cont, isl, cisl = water_opts(cfg)
    return ratio > 0 or cont > 1 or isl > 0 or cisl


def auto_size(cfg, ratio):
    """水多时把地图放大：陆地面积 ≈ land_area_factor × 基准图（配置边长、水面 base_ratio）的陆地面积，
    不小于配置边长（ratio ≤ base_ratio 时就用配置边长，水面顶替一部分乱石）。
    land_area_factor < 1 是第八轮的“保守放大”：图越大走得越久，群岛 127 格时第一波拿得太慢。"""
    wc = cfg["water"]
    base = cfg["map"]["size"]
    if ratio <= wc["auto_size_base_ratio"]:
        return base
    f = wc.get("land_area_factor", 1.0)
    s = base * math.sqrt(f * (1 - wc["auto_size_base_ratio"]) / (1 - ratio))
    s = max(base, int(math.ceil(s)))
    return s if s % 2 else s + 1


def _edge(g, i):
    x, y = g.xy(i)
    return min(x, y, g.w - 1 - x, g.h - 1 - y)


def _set_water(st, i, on):
    st.water[i] = on
    st.terrain[i] = "water" if on else "plain"


def build_water(st, rng):
    """在分区定好之后、屏障之前铺水：强制水（海峡、内海环）+ 按“低处 + 靠边”的势挑够比例 + 清理碎块 + 小岛。"""
    cfg = st.cfg
    if not has_water(cfg):
        st.islands = []
        return
    wc = cfg["water"]
    ratio, cont, nisl, cisl = water_opts(cfg)
    g, sc, m = st.grid, st.scale, st.m
    cells = list(g.surface())
    hub_keep = cfg["center_hub"]["radius"] + 3
    near_hub = lambda i: max(abs(g.xy(i)[0] - m), abs(g.xy(i)[1] - m)) <= hub_keep
    noise = ValueNoise(rng, st.w, st.w, max(3, int(round(wc["noise_cell"] * sc))))
    forced_w, forced_l = set(), set()
    # 出生区：离地图边缘超过 birth_coast 格的必须是陆地
    corner = wc["birth_corner"] * sc
    db_all = bfs(g, [i for i in cells if st.zone[i] < 4], lambda j: g.level(j) == 0)
    for i in cells:
        x, y = g.xy(i)
        # 出生区：离地图边缘超过 birth_coast（按噪声在 0.6–1.4 倍之间起伏，海岸线不呈直线）的必须是陆地
        if st.zone[i] < 4 and _edge(g, i) > wc["birth_coast"] * sc * (1 + ratio) * (0.6 + 0.8 * noise(x, y)):
            forced_l.add(i)
        # 中立区紧挨出生区的一带是陆地：出生区与相邻中立区（或其一半）始终陆路相接，关口开得出来
        if 4 <= st.zone[i] < 8 and 0 < db_all[i] <= wc["neutral_shore"] * sc:
            forced_l.add(i)
        # 中央区：中枢外 center_land 格（按噪声起伏）以内是陆地，中央岛不会只剩中枢一块
        if st.zone[i] == CENTER and math.hypot(x - m, y - m) <= hub_keep + wc["center_land"] * sc * (0.7 + 0.6 * noise(x, y)):
            forced_l.add(i)
        if near_hub(i):
            forced_l.add(i)
        x, y = g.xy(i)
        # 地图四角（出生区外角）留一片海，保证每个出生区都靠海
        if st.zone[i] < 4 and min(x, g.w - 1 - x) + min(y, g.h - 1 - y) <= corner:
            forced_w.add(i)
    # 海峡：被切开的中立区里，到两侧出生区距离差很小的一条带
    split = {2: (1, 3), 4: (0, 1, 2, 3)}.get(cont, ())
    st.split_zones = [4 + j for j in split]
    if split:
        db = [bfs(g, [i for i in cells if st.zone[i] == k], lambda j: g.level(j) == 0) for k in range(4)]
        half = wc["strait_half"] * sc
        for j in split:
            for i in cells:
                if st.zone[i] == 4 + j:
                    x, y = g.xy(i)
                    if abs(db[j][i] - db[(j + 1) % 4][i] + (noise(x, y) - 0.5) * 3) <= half:
                        forced_w.add(i)
    # 中央区环海：中央区外缘 ring_center 格 + 相邻中立区 ring_neutral 格
    if cisl:
        inside = [i for i in cells if st.zone[i] == CENTER]
        outside = [i for i in cells if st.zone[i] != CENTER]
        d_in = bfs(g, outside, lambda j: st.zone[j] == CENTER)       # 中央区格到区外的步数
        d_out = bfs(g, inside, lambda j: st.zone[j] != CENTER)       # 区外格到中央区的步数
        rc, rz = wc["ring_center"] * sc, wc["ring_neutral"] * sc
        for i in cells:
            if near_hub(i):
                continue
            if (st.zone[i] == CENTER and 0 < d_in[i] <= rc) or (4 <= st.zone[i] < 8 and 0 < d_out[i] <= rz):
                forced_w.add(i)
    forced_l -= {i for i in forced_w if not near_hub(i)}
    # 外海（第十轮）：地图外圈 outer_ring 格必为海，四家出生区的海、各中立区的海岸都连在这一片海上；
    # 被海峡切开的中立区、中央岛环海经海峡接到外圈（内海预设的中央环海不接，单独一片，见 SCHEMA 11.10）
    ring = int(wc.get("outer_ring", 0))
    for i in cells:
        if _edge(g, i) < ring and not near_hub(i):
            forced_w.add(i)
            forced_l.discard(i)
    # 势：低处、靠边、噪声；其余水面从已有的海往里按势逐格长出来（不会长出不连海的湖）
    target = int(round(ratio * len(cells)))
    band = wc["edge_band"] * sc
    pot = {}
    for i in cells:
        if i in forced_w or i in forced_l:
            continue
        x, y = g.xy(i)
        pot[i] = (wc["height_weight"] * (1 - st.height[i]) + wc["edge_weight"] * max(0.0, 1 - _edge(g, i) / band)
                  + wc["noise_weight"] * noise(x, y))
    for i in forced_w:
        _set_water(st, i, True)
    _grow_sea(st, pot, target)
    _sink_small_land(st, near_hub)
    for k in range(4):
        _one_birth_land(st, k)
    _smooth_coast(st, forced_w, near_hub)
    _bridge(st, forced_w)
    _drop_dead_water(st, forced_w)
    st.islets = {}
    _build_islands(st, rng, nisl, cisl)
    # 补足比例：小岛占掉的、清理时填平的水面，再从海往中立区、中央区里长回来（出生区、强制陆地、小岛不动）
    isl = {i for x in st.islands for i in x["cells"]}
    if target - sum(1 for i in cells if st.water[i]) > 0:
        _grow_sea(st, {i: p for i, p in pot.items() if st.zone[i] >= 4 and i not in isl}, target)
        _sink_small_land(st, near_hub, keep=isl)
        _smooth_coast(st, forced_w, near_hub, keep=isl)
        _bridge(st, forced_w, skip=isl)
    # 先填死水，再让出生区只留一块陆地（沉掉的碎块挨着把它隔开的那片海，不会变成死水）；
    # 平滑可能把出生区的一格宽陆地颈改成水
    _drop_dead_water(st, forced_w)
    for k in range(4):
        _one_birth_land(st, k, final=True)
    st.water_ratio_actual = sum(1 for i in cells if st.water[i]) / len(cells)


def _grow_sea(st, pot, target):
    """从已有的海往陆地长：每次把挨着海、势最高的一格改成海，直到水面达到 target 格。只长 pot 里的格。"""
    import heapq
    g = st.grid
    have = sum(1 for i in g.surface() if st.water[i])
    heap = [(-p, i) for i, p in pot.items() if not st.water[i] and any(st.water[j] for j in g.neighbors8[i])]
    heapq.heapify(heap)
    while have < target and heap:
        _, i = heapq.heappop(heap)
        if st.water[i]:
            continue
        _set_water(st, i, True)
        have += 1
        for j in g.neighbors8[i]:
            if j in pot and not st.water[j]:
                heapq.heappush(heap, (-pot[j], j))


def _sink_small_land(st, near_hub, keep=()):
    """太小的陆块（不含中枢附近、小岛）沉成海。"""
    g = st.grid
    land = [i for i in g.surface() if not st.water[i]]
    for comp in components(g, land, diag=True):
        if len(comp) < st.cfg["water"]["min_land"] and not any(near_hub(i) or i in keep for i in comp):
            for i in comp:
                _set_water(st, i, True)


def _one_birth_land(st, k, final=False):
    """出生区陆地只留最大的一块，其余沉成海。final（死水已填完之后）：沉掉的碎块要挨着海，否则会变成湖，换子种子。"""
    g = st.grid
    comps = components(g, [i for i in g.surface() if st.zone[i] == k and not st.water[i]], diag=True)
    if not comps:
        raise GenError("出生区 %s 全被水淹了" % zone_name(k))
    comps.sort(key=len, reverse=True)
    for comp in comps[1:]:
        if final and not any(st.water[j] for i in comp for j in g.neighbors8[i]):
            raise GenError("出生区 %s 有一块不挨海的碎陆地" % zone_name(k))
        for i in comp:
            _set_water(st, i, True)


def _drop_dead_water(st, forced_w):
    """死水填成陆地：不含强制海（外圈、海峡、中央环海）的水面都不连海，没有渡口能到，填平（地表按所在分区）。"""
    g = st.grid
    for comp in components(g, [i for i in g.surface() if st.water[i]], diag=True):
        if not any(i in forced_w for i in comp):
            for i in comp:
                _set_water(st, i, False)


def _smooth_coast(st, forced_w, near_hub, keep=(), rounds=3):
    """海岸平滑：一格宽的陆地条（上下或左右两边都是水）和四周大多是水的陆地尖角改成水，
    一格宽的水道和四周大多是陆地的水湾改成陆地。VCMI 画地形时会把这些形状“校正”掉（常把路、关口、登岸滩一起改成水），
    这里先改好，导出后才不走样。强制的水（海峡、内海环）、中枢周围、小岛不动。"""
    g = st.grid
    w = lambda j: st.water[j]
    for _ in range(rounds):
        flips = []
        for i in g.surface():
            if i in keep or near_hub(i):
                continue
            x, y = g.xy(i)
            nb = lambda dx, dy: (g.inside(x + dx, y + dy) and w(g.idx(x + dx, y + dy)))
            n8 = sum(1 for j in g.neighbors8[i] if w(j))
            if not w(i):
                if (nb(0, -1) and nb(0, 1)) or (nb(-1, 0) and nb(1, 0)) or n8 >= 6:
                    flips.append((i, True))
            elif i not in forced_w:
                land = lambda dx, dy: (g.inside(x + dx, y + dy) and not w(g.idx(x + dx, y + dy)))
                if (land(0, -1) and land(0, 1)) or (land(-1, 0) and land(1, 0)) or (8 - n8 - (8 - len(g.neighbors8[i]))) >= 6:
                    flips.append((i, False))
        if not flips:
            break
        for i, on in flips:
            _set_water(st, i, on)


def _bridge(st, forced_w, skip=()):
    """没被海峡切开的中立区、中央区不能被水意外切成几块：沿最短水路补陆桥（2 格宽）把大块连起来（小岛不算）。"""
    g = st.grid
    wc = st.cfg["water"]
    for z in [4 + k for k in range(4) if 4 + k not in st.split_zones] + [CENTER]:
        for _ in range(6):
            land = [i for i in g.surface() if st.zone[i] == z and not st.water[i] and i not in skip]
            comps = [c for c in components(g, land, diag=True) if len(c) >= wc["min_land"]]
            if len(comps) < 2:
                break
            main = set(comps[0])
            p = path_between(g, min(comps[1]), main,
                             lambda j, z=z: None if (st.zone[j] != z or j in forced_w or j in skip)   # 陆桥不穿过小岛
                             else (3 if st.water[j] else 1))
            if p is None:
                raise GenError("%s 被水切开，接不上" % zone_name(z))
            for c in p:
                for j in [c] + g.neighbors4[c]:          # 陆桥约 3 格宽（太窄会被 VCMI 的地形校正改回水）
                    if st.zone[j] == z and j not in forced_w and st.water[j]:
                        _set_water(st, j, False)
        else:
            land = [i for i in g.surface() if st.zone[i] == z and not st.water[i] and i not in skip]
            if len([c for c in components(g, land, diag=True) if len(c) >= wc["min_land"]]) > 1:
                raise GenError("%s 被水切成好几块，补不完陆桥" % zone_name(z))


def build_islet(st, z, td):
    """被海峡切开的中立区 z：在海峡里挑“坐船到两侧主城路程最接近”的深水处，堆一个小岛放本区的传送阵
    （两侧半区都要坐船去，不偏向哪一家）。td 为四家主城路程（坐船可达的水格也有路程）。返回小岛格。"""
    g = st.grid
    k = z - 4
    dl = bfs(g, [i for i in g.surface() if not st.water[i]], lambda j: g.level(j) == 0)
    cs = [i for i in g.surface() if st.water[i] and st.zone[i] == z and dl[i] >= 3 and _edge(g, i) >= 3
          and not math.isinf(td[k][i]) and not math.isinf(td[(k + 1) % 4][i])]
    if not cs:
        raise GenError("%s 的海峡太窄，放不下小岛" % zone_name(z))
    c = min(cs, key=lambda i: (abs(td[k][i] - td[(k + 1) % 4][i]), -dl[i], i))
    x0, y0 = g.xy(c)
    blob = [i for i in g.surface() if st.water[i] and st.zone[i] == z and dl[i] >= 2
            and math.hypot(g.xy(i)[0] - x0, g.xy(i)[1] - y0) <= 1.6]
    blob = max(components(g, blob), key=len, default=[])
    if len(blob) < 3:
        raise GenError("%s 的海峡太窄，放不下小岛" % zone_name(z))
    for i in blob:
        _set_water(st, i, False)
        st.zone[i] = z
    st.islets[z] = sorted(blob)
    return st.islets[z]          # 海峡小岛只放传送阵（调用方把其余格设为保留），别的物件放不下也上不去


def _build_islands(st, rng, nisl, cisl):
    wc = st.cfg["water"]
    g = st.grid
    st.islands = []
    per, rest = nisl // 4, nisl % 4
    owners = [4 + k for k in range(4) for _ in range(per)]
    if rest:
        if cisl:
            owners += [CENTER] * rest
        else:
            st.warnings.append("小岛 %d 个：每个中立区 %d 个，余下 %d 个没有放（中央区不是岛，周围没有海）" % (nisl, per, rest))
    if not owners:
        return
    r = max(2, int(round(wc["island_radius"] * st.scale)))
    min_cells = int(wc["island_min_cells"] * st.scale * st.scale)
    # 小岛只放在会有渡口的海里：挨着出生区（出生区渡口）或中央岛（海路关口渡口）的水面
    sea_ok = set()
    for comp in components(g, [i for i in g.surface() if st.water[i]], diag=True):
        if any(not st.water[j] and (st.zone[j] < 4 or (cisl and st.zone[j] == CENTER))
               for i in comp for j in g.neighbors8[i]):
            sea_ok.update(comp)
    for n, z in enumerate(owners):
        dl = bfs(g, [i for i in g.surface() if not st.water[i]], lambda j: g.level(j) == 0)
        # 小岛 = 以 c 为心、半径 r 的圆里离现有陆地 ≥ 2 格的水格（与陆地之间至少隔 1 格水）
        cands = [i for i in g.surface() if st.water[i] and i in sea_ok and dl[i] >= 3 and _edge(g, i) >= 2
                 and (st.zone[i] == z or (z == CENTER and _near_zone(st, i, CENTER, 2 * r + 4)))]
        rng.shuffle(cands)
        ok = []
        for c in cands[:80]:
            cx, cy = g.xy(c)
            win = [g.idx(x, y) for y in range(max(0, cy - r - 1), min(g.h, cy + r + 2))
                   for x in range(max(0, cx - r - 1), min(g.w, cx + r + 2))]
            blob = [i for i in win if st.water[i] and dl[i] >= 2 and _edge(g, i) >= 1
                    and math.hypot(g.xy(i)[0] - cx, g.xy(i)[1] - cy) <= r + 0.3]
            blob = max(components(g, blob, diag=False), key=len, default=[])
            if len(blob) >= min_cells:
                ok.append((c, blob))
            if len(ok) >= 6:
                break
        if not ok:
            raise GenError("%s 的海面放不下小岛" % zone_name(z))
        c, blob = rng.choice(ok)
        for i in blob:
            _set_water(st, i, False)
            st.zone[i] = z
        st.islands.append({"zone": z, "cells": sorted(blob), "center": c, "index": n, "beach": None})


def _near_zone(st, i, z, r):
    g = st.grid
    x, y = g.xy(i)
    for dy in range(-r, r + 1, 2):
        for dx in range(-r, r + 1, 2):
            if g.inside(x + dx, y + dy) and st.zone[g.idx(x + dx, y + dy)] == z and not st.water[g.idx(x + dx, y + dy)]:
                return True
    return False


# ---------------------------------------------------------------- 岸线、渡口、登岸滩

def coast(st, i):
    """陆地格且 8 邻有海。"""
    return not st.water[i] and any(st.water[j] for j in st.grid.neighbors8[i])


def _sea_ok(st, i):
    """渡口格：本身是可走的陆地，4 邻至少 1 格水、8 邻至少 2 格水，且所连的水面够大（不是小湖）。"""
    g = st.grid
    if st.water[i] or st.terrain[i] in BARRIERS or st.terrain[i] == "rock":
        return False
    w4 = [j for j in g.neighbors4[i] if st.water[j]]
    return bool(w4) and sum(1 for j in g.neighbors8[i] if st.water[j]) >= 2 and st._sea_size.get(w4[0], 0) >= 40


def _sea_index(st):
    g = st.grid
    st._sea_size = {}
    for comp in components(g, [i for i in g.surface() if st.water[i]], diag=True):
        for i in comp:
            st._sea_size[i] = len(comp)


def init_ferry_groups(st):
    """关口定好后登记航线渡口（中央岛海路关口、海峡另一半）；出生区渡口等地形铺完再放。"""
    st.ferry_groups = []
    if getattr(st, "sea_gate_ferries", None):
        st.ferry_groups.append({"kind": "sea_gate", "cells": dict(st.sea_gate_ferries)})
    if getattr(st, "half_ferries", None):
        # 四块大陆时四个中立区都有；两块大陆时只有 Z1、Z3（模板只落两份）
        st.ferry_groups.append({"kind": "half", "cells": dict(st.half_ferries)})


def sea_steps(st, f):
    """渡口 f 登船后到各水格的格数（与 f 相邻的水格为 0；8 邻；只走水面）。"""
    g = st.grid
    return bfs(g, [j for j in g.neighbors8[f] if st.water[j]], lambda j: st.water[j])


def port_cost(st, steps, f2):
    """坐船路程：登船 2 + 水上每格 1 + 在 f2 上岸 2（与 grid.travel 的算法一致）；到不了为 inf。"""
    ds = [steps[j] for j in st.grid.neighbors8[f2] if st.water[j] and steps[j] >= 0]
    return 4 + min(ds) if ds else float("inf")


def sea_attack_rows(walk, cost):
    """海上进攻的三行公平（第十轮）：walk[k] 主城到本家港口的路程，cost[k][j] 港口 k 坐船到港口 j。
    返回 [(名字, 四个数)]：到顺时针、逆时针相邻那家港口，到最近的别家港口。"""
    return [("主城→顺时针相邻家港口（坐船）", [walk[k] + cost[k][(k + 1) % 4] for k in range(4)]),
            ("主城→逆时针相邻家港口（坐船）", [walk[k] + cost[k][(k - 1) % 4] for k in range(4)]),
            ("主城→最近别家港口（坐船）", [walk[k] + min(cost[k][j] for j in range(4) if j != k) for k in range(4)])]


def place_birth_ferries(st, rng):
    """每个出生区一个渡口（在区内地形铺完之后放，按真实路程配对）：
    B0 在离主城 ferry_steps 点的岸边随机挑，其余三家挑路程最接近的。"""
    if not has_water(st.cfg):
        return
    _sea_index(st)
    wc = st.cfg["water"]
    g = st.grid
    lo, hi = wc["ferry_steps"][0] * st.scale, wc["ferry_steps"][1] * st.scale
    cells = {}
    away = {}
    for k in range(4):
        d = st.dist_from([st.towns[k]])
        gates = [c for gt in st.gates for c in gt["cells"] if st.zone[c] == k]
        away[k] = bfs(g, gates, lambda j, k=k: st.zone[j] == k and not st.water[j])     # 离本区关口的步数
        cs = [(i, d[i]) for i in g.surface() if st.zone[i] == k and 0 < d[i] < float("inf") and _sea_ok(st, i)
              and st.terrain[i] in ("plain", "forest", "hill") and i not in st.town_clear and i not in st.reserved]
        if not cs:
            raise GenError("出生区 %s 不靠海，放不下渡口" % zone_name(k))
        cells[k] = cs
    # 共同目标路程 t：四家都有岸边格离 t 最近的那个值（优先落在 ferry_steps 范围里）
    def worst(t):
        return max(min(abs(d - t) for _, d in cells[k]) for k in range(4))
    ts = sorted({d for k in range(4) for _, d in cells[k]})
    inr = [t for t in ts if lo <= t <= hi] or ts
    best_w = min(worst(t) for t in inr)
    t = rng.choice([t for t in inr if worst(t) <= best_w + 1e-9])
    # 渡口放在出生区外侧（离关口远），坐船去邻区的路就不会比走关口近太多，少牵扯“到相邻中立区”的公平
    pick = {}
    for k in range(4):
        best = min(abs(d - t) for _, d in cells[k])
        ties = sorted((i for i, d in cells[k] if abs(d - t) <= best + 0.5), key=lambda i: (-away[k][i], i))
        pick[k] = rng.choice(ties[:max(1, len(ties) // 2)])
    pick = _pick_ports_by_sea(st, rng, cells, t, away, pick)
    for k, c in pick.items():
        st.terrain[c] = "plain"
        st.boats.add(c)
        st.reserved.add(c)
    st.ferry_groups.insert(0, {"kind": "birth", "cells": pick})


def _pick_ports_by_sea(st, rng, cells, t, away, fallback):
    """海上进攻公平（第十轮）：每家取步行路程离共同目标 t 不超过 port_window 的岸边格，按相对主城的方位排好、均匀抽
    port_candidates 个，四家组合穷举：先满足“主城→本家港口 ≤ tolerance（1.10）、坐船到顺时针 / 逆时针相邻家港口和最近别家港口
    ≤ sea_tolerance（1.20）”，满足的里面挑四行最大比值最小的一组（多数图实际比 1.20 均衡得多）；同样均衡时离关口远的优先。
    港口之间坐船到不了（不在同一片海）时退回 fallback。"""
    import itertools
    from .natural import ratio
    wc = st.cfg["water"]
    win, n = wc.get("port_window", 4), wc.get("port_candidates", 14)
    g = st.grid
    cand = {}
    for k in range(4):
        best = min(abs(d - t) for _, d in cells[k])
        tx, ty = g.xy(st.towns[k])
        cs = sorted((c for c in cells[k] if abs(c[1] - t) <= best + win),
                    key=lambda c: (math.atan2(g.xy(c[0])[1] - ty, g.xy(c[0])[0] - tx), c[0]))
        step = max(1.0, len(cs) / n)
        cand[k] = [cs[int(m * step)] for m in range(min(n, len(cs)))]
    steps = {c[0]: sea_steps(st, c[0]) for k in range(4) for c in cand[k]}
    cost = {(a[0], b[0]): port_cost(st, steps[a[0]], b[0]) for k in range(4) for j in range(4) if j != k
            for a in cand[k] for b in cand[j]}
    # 先满足容差（步行一行 ≤ tolerance、海上三行 ≤ sea_tolerance），满足的组合里挑最大比值最小的；都不满足时挑超出最少的
    tol = st.cfg["fairness"]["tolerance"]
    sea_tol = st.cfg["fairness"].get("sea_tolerance", tol)
    best, good = (2, float("inf")), []
    for combo in itertools.product(*(cand[k] for k in range(4))):
        w = [c[1] for c in combo]
        rw = ratio(w)
        if best[0] == 0 and (rw > tol + 1e-9 or rw > best[1] + 0.005):
            continue
        ids = [c[0] for c in combo]
        cm = [[0 if j == k else cost[(ids[k], ids[j])] for j in range(4)] for k in range(4)]
        smax = max(ratio(v) for _, v in sea_attack_rows(w, cm))
        if math.isinf(smax):
            continue
        norm = max(rw / tol, smax / sea_tol)
        key = (0, max(rw, smax)) if norm <= 1 + 1e-9 else (1, norm)
        if key[0] < best[0] or (key[0] == best[0] and key[1] < best[1] - 0.005):
            good = [g2 for g2 in good if g2[0][0] == key[0] and g2[0][1] <= key[1] + 0.005]
        if key[0] < best[0] or (key[0] == best[0] and key[1] <= best[1] + 0.005):
            good.append((key, ids))
            best = min(best, key)
    good = [ids for key, ids in good if key[0] == best[0] and key[1] <= best[1] + 0.005]
    if not good:
        return fallback
    # 同样均衡时，港口放在出生区外侧（离本区关口远）：坐船去邻区的路就不会比走关口近太多
    far = lambda ids: sum(away[k][ids[k]] for k in range(4))
    top = max(far(ids) for ids in good)
    ids = rng.choice(sorted(ids for ids in good if far(ids) >= top - 4))
    return {k: ids[k] for k in range(4)}


def road_to_ferries(st):
    """主城到本家渡口铺路（走现有地形，不穿山、水、乱石）。"""
    g = st.grid
    for grp in getattr(st, "ferry_groups", []):
        if grp["kind"] != "birth":
            continue
        for k, f in grp["cells"].items():
            # 按真实地形费用走最短路铺路（铺出来的就是最短的那条，之后补山、礁岸都不会压到它）
            cost = lambda j, k=k: (None if (st.zone[j] != k or st.water[j]) else st.cost_table.get(st.terrain[j]))
            p = path_between(g, st.towns[k], [f], cost)
            if p is None:
                raise GenError("出生区 %s 主城到渡口没有路" % zone_name(k))
            for c in p:
                if st.terrain[c] == "plain":
                    st.terrain[c] = "road"


def sea_gates(st, rng):
    """中央岛的四条海路关口：每个中立区 Z_k 一个渡口 f、中央岛上一个登岸滩 b。
    四区按画像配对：(B_k 主城到 f 的步数, B_k+1 主城到 f 的步数（f 在被海峡切开的另一半时不比）, f 登船经水路上岸再走到中枢的步数)。
    返回 {k: (f, b)}。"""
    import heapq
    g = st.grid
    _sea_index(st)
    hub = st.hub
    isl = {i for x in getattr(st, "islands", []) for i in x["cells"]}    # 中央区周围的小岛不算中央岛的岸
    c_land = [i for i in g.surface() if st.zone[i] == CENTER and coast(st, i) and i not in st.hub_cells
              and st.terrain[i] not in BARRIERS and i not in isl]
    if not c_land:
        raise GenError("中央岛没有可登岸的岸边")
    inf = float("inf")
    sea = {}
    heap = []
    for b in c_land:
        base = 2 + g.cheb(b, hub)
        for j in g.neighbors8[b]:
            if st.water[j] and base < sea.get(j, inf):
                sea[j] = base
                heap.append((base, j))
    heapq.heapify(heap)
    while heap:
        d, i = heapq.heappop(heap)
        if d > sea.get(i, inf):
            continue
        for j in g.neighbors8[i]:
            if st.water[j] and d + 1 < sea.get(j, inf):
                sea[j] = d + 1
                heapq.heappush(heap, (d + 1, j))
    walk = [bfs(g, [t], lambda j: not st.water[j] and st.terrain[j] not in BARRIERS) for t in st.towns]
    rows = {}
    for k in range(4):
        zz = 4 + k
        own = _half_of(st, zz, k)
        cs = []
        for f in g.surface():
            if (st.zone[f] != zz or not _sea_ok(st, f) or (own is not None and f not in own) or f in st.reserved
                    or f in st.town_clear or walk[k][f] <= 0):
                continue
            sv = min((sea[j] for j in g.neighbors8[f] if st.water[j] and j in sea), default=None)
            if sv is None:
                continue
            far = walk[(k + 1) % 4][f] if own is None else None
            if own is None and far <= 0:
                continue
            cs.append((f, (walk[k][f], far, sv + 2)))
        if not cs:
            raise GenError("%s 没有通往中央岛的渡口位置" % zone_name(zz))
        rows[k] = cs
    dev = lambda p, q: max(abs(a - b) for a, b in zip(p, q) if a is not None and b is not None)
    good = sorted(rows[0], key=lambda c: (c[1][0] + c[1][2], c[0]))
    f0, tgt = rng.choice(good[:max(3, len(good) // 4)])
    out = {0: f0}
    for k in (1, 2, 3):
        best = min(dev(p, tgt) for _, p in rows[k])
        out[k] = rng.choice(sorted(f for f, p in rows[k] if dev(p, tgt) <= best + 0.5))
    # 被海峡切开的中立区：另一半（与 B_k+1 相连）也放一个渡口，画像 (B_k+1 到它的步数, 水路到中枢) 配上面的航线渡口，
    # 这样每家都是“一条共用航线 + 一个半区渡口”（两块大陆）或“两个半区渡口”（四块大陆），结构相同
    st.half_ferries = {}
    for k in range(4):
        zz = 4 + k
        if zz not in getattr(st, "split_zones", []):
            continue
        other = _half_of(st, zz, (k + 1) % 4)
        lane = dict(rows[k])[out[k]]
        want = (lane[0], lane[2])
        cs = []
        for f in g.surface():
            if (st.zone[f] != zz or not _sea_ok(st, f) or other is None or f not in other or f in st.reserved
                    or f in st.town_clear or walk[(k + 1) % 4][f] <= 0 or f == out[k]):
                continue
            sv = min((sea[j] for j in g.neighbors8[f] if st.water[j] and j in sea), default=None)
            if sv is not None:
                cs.append((f, (walk[(k + 1) % 4][f], sv + 2)))
        if not cs:
            raise GenError("被海峡切开的 %s 另一半没有渡口位置" % zone_name(zz))
        best = min(dev(p, want) for _, p in cs)
        f2 = rng.choice(sorted(f for f, p in cs if dev(p, want) <= best + 0.5))
        st.half_ferries[k] = f2
        st.boats.add(f2)
        st.reserved.add(f2)
    res = {}
    for k, f in out.items():
        df = bfs(g, [j for j in g.neighbors8[f] if st.water[j]], lambda j: st.water[j])
        bs = [(min(df[j] for j in g.neighbors8[i] if st.water[j] and df[j] >= 0) + g.cheb(i, hub), i) for i in c_land
              if i not in st.reserved and any(st.water[j] and df[j] >= 0 for j in g.neighbors8[i])]
        if not bs:
            raise GenError("中央岛与 %s 之间没有水路" % zone_name(4 + k))
        b = min(bs)[1]
        st.boats.add(f)
        st.reserved.update((f, b))
        res[k] = (f, b)
    return res


def _half_of(st, zz, k):
    """被海峡切开的中立区里，与出生区 B_k 相连（关口 B_k–zz 那一侧）的陆块；没切开返回 None。"""
    if zz not in getattr(st, "split_zones", []):
        return None
    g = st.grid
    land = [i for i in g.surface() if st.zone[i] == zz and not st.water[i]]
    for comp in components(g, land, diag=True):
        cs = set(comp)
        for gt in st.gates:
            if {gt["a"], gt["b"]} == {k, zz} and any(c in cs for c in gt["passage"]):
                return cs
    return None


def place_neutral_ferries(st, rng):
    """中立区渡口（不是中央岛航线的那些）：
    中央区不是岛时，每个中立区 1 个（有中立区没有可放渡口的海岸就换子种子）；
    被海峡切开的中立区，另一半（与 B_k+1 相连的一侧）再放 1 个。四区按到两侧主城的步数画像配对。"""
    if not has_water(st.cfg):
        return
    g = st.grid
    _sea_index(st)
    ratio, cont, nisl, cisl = water_opts(st.cfg)
    steps = [bfs(g, [t], lambda j: not st.water[j] and st.terrain[j] not in BARRIERS) for t in st.towns]
    groups = []        # (取哪块陆地, 按哪几家主城的步数配对)；海峡切开时一定是中央岛，半区渡口已在 sea_gates 里放好
    if not cisl:
        groups.append((lambda k: None, (0, 1)))                     # 整个中立区，比两侧主城
    for sel, roles in groups:
        rows = {}
        for k in range(4):
            part = sel(k)
            cs = [i for i in g.surface() if st.zone[i] == 4 + k and _sea_ok(st, i) and (part is None or i in part)
                  and i not in st.reserved and i not in st.town_clear and all(steps[(k + r) % 4][i] > 0 for r in roles)]
            rows[k] = cs
        if not all(rows.values()):
            # 设定是每个中立区 1 个渡口：缺一个就四区都没有，违背设定，换子种子重试（r4b 统计约 3% 的图）
            raise GenError("中立区 %s 没有可放渡口的海岸" % "、".join(zone_name(4 + k) for k in range(4) if not rows[k]))
        prof = lambda k, i: [steps[(k + r) % 4][i] for r in roles]
        c0 = rng.choice(rows[0])
        tgt = prof(0, c0)
        pick = {0: c0}
        for k in (1, 2, 3):
            dev = lambda i: max(abs(a - b) for a, b in zip(prof(k, i), tgt))
            best = min(dev(i) for i in rows[k])
            pick[k] = rng.choice(sorted(i for i in rows[k] if dev(i) <= best + 0.5))
        for c in pick.values():
            st.boats.add(c)
            st.reserved.add(c)
        st.ferry_groups.append({"kind": "neutral", "cells": pick})


def build_shores(st, rng):
    """礁岸：出生区岸边（港口两圈除外）、中央岛岸边（登岸滩除外）、小岛岸边（登岸滩除外）改成乱石。"""
    if not has_water(st.cfg):
        return
    g = st.grid
    ratio, cont, nisl, cisl = water_opts(st.cfg)
    harbors = set()          # 港口：渡口周围两圈不设礁岸（导出成 VCMI 船坞时要 3 格宽的占地和一块买船、上船的空地）
    for grp in st.ferry_groups:
        for c in grp["cells"].values():
            cx, cy = g.xy(c)
            for y in range(max(0, cy - 2), min(g.h, cy + 3)):
                for x in range(max(0, cx - 2), min(g.w, cx + 3)):
                    harbors.add(g.idx(x, y))
    beaches = set()
    for gt in st.gates:
        if gt.get("kind") == "sea":
            beaches.add(gt["cells"][1])
            for j in g.neighbors8[gt["cells"][1]]:          # 中央岛登岸滩同样加宽到 3 格左右
                if st.zone[j] == CENTER and coast(st, j) and j not in st.hub_cells and \
                        len([b for b in g.neighbors8[gt["cells"][1]] if b in beaches]) < 2:
                    beaches.add(j)
    # 小岛登岸滩：朝本区大陆（离主城近）一侧的岸边
    island_cells = {}
    for isl in st.islands:
        for i in isl["cells"]:
            island_cells[i] = isl
    if st.islands:
        _sea_index(st)
        main = [i for i in g.surface() if not st.water[i] and i not in island_cells]
        dm = bfs(g, main, lambda j: st.water[j] or j in island_cells)
        for isl in st.islands:
            shore = [i for i in isl["cells"] if coast(st, i)]
            if not shore:
                raise GenError("小岛没有岸边")
            shore.sort(key=lambda i: (min((dm[j] for j in g.neighbors8[i] if st.water[j] and dm[j] >= 0), default=99), i))
            isl["beach"] = shore[0]
            beaches.add(shore[0])
            # 登岸滩加宽：滩头两侧各留一格岸边不设礁岸（VCMI 的地形校正常把一格宽的滩头改成水，岛就上不去了）
            for j in g.neighbors8[shore[0]]:
                if j in isl["cells"] and coast(st, j) and len([b for b in g.neighbors8[shore[0]] if b in beaches]) < 2:
                    beaches.add(j)
            st.reserved.add(shore[0])
    # 渡口、登岸滩到本块陆地腹地的通道不能变礁岸（先按现有地形找最短路，路上的岸边格保留）
    keep = set()
    # 按真实地形费用找最短路（保住的就是最短的那条，礁岸不会让渡口变远）
    walk = lambda j: None if st.water[j] else st.cost_table.get(st.terrain[j])

    def link(a, goal):
        if goal is None or a == goal:
            return
        p = path_between(g, a, [goal], walk)
        if p is None:
            raise GenError("渡口或登岸滩接不到陆地腹地")
        _clear_start(a)
        keep.update(p)

    def _clear_start(a):       # 起点（渡口格、登岸滩）本身是乱石时清成平地，否则船靠得了岸却上不去
        if walk(a) is None and not st.water[a] and st.terrain[a] not in BARRIERS:
            st.terrain[a] = "plain"
    for grp in st.ferry_groups:
        for k, c in grp["cells"].items():
            if st.zone[c] < 4:
                link(c, st.towns[st.zone[c]])
    for gt in st.gates:                      # 出生区里的关口格
        for c in gt["cells"]:
            if st.zone[c] < 4:
                link(c, st.towns[st.zone[c]])
    apps = [g.rot(st.hub_approach, k) for k in range(4)]
    for b in beaches:
        if st.zone[b] == CENTER and b not in island_cells:   # 中央区周围的小岛（小岛数不是 4 的倍数时的余数）另按小岛连
            link(b, min(apps, key=lambda a: (g.cheb(a, b), a)))
    for isl in st.islands:
        # 岛心可能是乱石：目标取岛内可走的非岸边格；被乱石整个围住时，把路上的乱石清成平地
        inner = [i for i in isl["cells"] if not coast(st, i) and walk(i) is not None] or \
            [i for i in isl["cells"] if walk(i) is not None and i != isl["beach"]]
        p = path_between(g, isl["beach"], inner, walk) if inner else None
        if p is None:
            goal = min((i for i in isl["cells"] if not coast(st, i)), default=None,
                       key=lambda i: (g.cheb(i, isl["center"]), i))
            p = goal is not None and path_between(
                g, isl["beach"], [goal],
                lambda j: None if st.water[j] or j not in island_cells else (walk(j) or 8))
            if not p:
                raise GenError("小岛登岸滩接不到岛内")
            for j in p:
                if walk(j) is None:
                    st.terrain[j] = "plain"
        _clear_start(isl["beach"])
        keep.update(p)
        isl["path"] = list(p)
        # 岛腹地清为平地，避免小面积岛内乱石挤占建筑与访问格。
        for c in isl["cells"]:
            st.terrain[c] = "plain"
        st.reserved.update(p)
    from .layout import ROADS
    for i in g.surface():
        if not coast(st, i) or i in harbors or i in st.town_clear or st.terrain[i] in BARRIERS:
            continue
        z = st.zone[i]
        if z < 4:
            # 出生区岸边只有港口能靠岸（第十轮：别家的船也只能在港口上岸）：港口外的岸边一律礁岸，路、通道也不例外
            st.terrain[i] = "rock"
            continue
        if i in beaches or i in keep or i in st.reserved or st.terrain[i] in ROADS:
            continue
        if i in island_cells:
            continue
        if z == CENTER and cisl:
            st.terrain[i] = "rock"
    # 主城周围（town_clear）挨着海时，那几格不能改礁岸（主城要占地），别家的船就能在主城旁上岸，违背“出生区只在港口靠岸”：换子种子
    if any(st.zone[i] < 4 and coast(st, i) and i not in harbors and st.passable(i) for i in g.surface()):
        raise GenError("出生区主城挨着海，港口外有能靠岸的岸边")
    # 河道入海（第十轮）：河口不再改成山，船进不了河（mapgen 里河道不是水面，导出时铺障碍物封住）
