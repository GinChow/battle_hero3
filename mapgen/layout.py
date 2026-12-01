"""区域布局与地形：分区 → 边界 → 关口 → 中央中枢 → 主城/空城址 → 主路与支路 → 地形 → 禁制密室 → 传送阵 → 封死孤立格。

对称做法：只在“基本域”F 里做随机决定，再绕中心旋转复制三份。
F = 出生区 B0 + 中立区 Z0 + 中央区落在左上四分之一的部分。地图边长为奇数，正中心格是唯一的旋转不变格，
其余每条 90° 轨道恰好与 F 交于一格。中央中枢按 (u, v) 相对坐标直接画出，本身旋转对称。
"""
import math

from .grid import CENTER, Grid, ValueNoise, bfs, components, path_between, rot_point, rot_zone, travel, zone_id

PASSABLE = {"plain", "road", "forest", "hill", "ford", "slope"}
ROADS = {"road", "slope"}          # slope：主路经过的山地（路程微调铺的，困难 2 点，导出时仍画路）
# 分区之间的屏障：cliff（旋转对称模式的 2 格山崖）、mountain（自然地形的山脉）、river（河道，不可涉水，只能走浅滩 ford）
BARRIERS = {"cliff", "mountain", "river"}


class GenError(Exception):
    """本次尝试失败（换子种子重试）。"""


class MapState:
    def __init__(self, cfg, mode="rotational", levels=1):
        self.cfg = cfg
        self.mode = mode
        w = cfg["map"]["size"]
        if w % 2 == 0:
            raise ValueError("地图边长必须是奇数（正中心要有旋转不变格），收到 %d" % w)
        self.grid = Grid(w, w, levels)
        self.levels = levels
        self.w = w
        self.m = w // 2                        # 中心格坐标 (m, m)
        self.scale = w / cfg["map"]["reference_size"]   # 配置里的长度按参考边长写，乘这个系数
        n = self.grid.n
        self.zone = [None] * n
        self.terrain = ["plain"] * n
        self.reserved = set()      # 关口通道、密室墙、传送阵等，不放普通物件
        self.pocket_cells = {}     # 格 -> 密室编号（密室内部格）
        self.town_clear = set()
        self.gates = []            # {"a", "b", "cells", "passage", "guard"}
        self.pockets = []
        self.portals = {}          # i -> j
        self.portal_pairs = []
        self.towns = [None] * 4
        self.city_sites = [None] * 4
        self.hub = self.grid.center            # 中央中枢的中心格（首领双巢）
        self.hub_cells = set()                 # 中枢范围内全部格
        self.warnings = []
        self.ground = [None] * n            # 地表类型（grass / dirt / lava / sand / snow / swamp / rough / water / subterranean / rock）
        self.water = [False] * n            # 可行船的水面（海、湖）；河道不算
        self.boats = set()                  # 渡口格：可从这里登船
        self.tunnels = {}                   # 地下通道两端 i -> j
        self.rivers = []                    # [{"between": [za, zb], "cells": [...]}]
        self.zone_element = {}              # 分区 -> 灵脉五行（中央区为 None）
        mv = cfg["movement"]
        self.cost_table = {k: v for k, v in mv["cost"].items()}
        self.diag_factor = mv.get("diagonal_factor", 1.0)
        if self.diag_factor != 1.0:
            raise ValueError("movement.diagonal_factor 只支持 1.0（斜走与直走同价）")

    # ---- 基础查询 ----
    def in_f(self, i):
        z = self.zone[i]
        if z == 0 or z == 4:
            return True
        return z == CENTER and self.grid.in_tl(i)

    def passable(self, i):
        return self.terrain[i] in PASSABLE

    def step_cost(self, i):
        return self.cost_table.get(self.terrain[i])

    @property
    def fair(self):
        return self.mode == "fair"

    def links(self):
        """传送阵与地下通道合在一起的瞬移连接。"""
        if not self.tunnels:
            return self.portals
        out = dict(self.portals)
        out.update(self.tunnels)
        return out

    def dist_from(self, sources, limit=None):
        ct = self.cost_table
        cost = [ct.get(t) for t in self.terrain]
        boat = self.cfg["movement"].get("boat", {})
        return travel(self.grid, sources, cost, self.links(),
                      self.water if self.boats else None, self.boats,
                      boat.get("board", 2), boat.get("land", 2), boat.get("sail", 1), limit)

    def copy_from_f(self, cells, attr="terrain"):
        arr = getattr(self, attr)
        for i in cells:
            for k in (1, 2, 3):
                arr[self.grid.rot(i, k)] = arr[i]


# ---------------------------------------------------------------- 分区

def build_zones(st, rng):
    cfg, g, w = st.cfg["zones"], st.grid, st.w
    seeds = []

    m, sc = st.m, st.scale

    def jit(spec):
        # pos / jitter 以半边长为单位、以中心为原点
        (u, v), (ju, jv) = spec["pos"], spec["jitter"]
        u, v = u + rng.uniform(-ju, ju), v + rng.uniform(-jv, jv)
        return m + u * m, m + v * m

    b, z = jit(cfg["seeds"]["birth"]), jit(cfg["seeds"]["neutral"])
    for k in range(4):
        seeds.append((k, rot_point(w, b[0], b[1], k), cfg["seeds"]["birth"]["weight"]))
        seeds.append((4 + k, rot_point(w, z[0], z[1], k), cfg["seeds"]["neutral"]["weight"]))
    seeds.append((CENTER, (float(m), float(m)), cfg["seeds"]["center"]["weight"]))
    # 每类分区两层平滑噪声（粗 + 细）；B_k / Z_k 取旋转回 B0 / Z0 坐标的值，中央区取四个旋转的平均，保证旋转等变
    octaves = [{"cell": max(2, int(round(o["cell"] * sc))), "amp": o["amp"] * sc} for o in cfg["noise_octaves"]]
    noise = {kind: [ValueNoise(rng, w, w, o["cell"]) for o in octaves] for kind in ("b", "z", "c")}

    def field(kind, x, y):
        return sum(o["amp"] * (nz(x, y) - 0.5) for o, nz in zip(octaves, noise[kind]))

    def nval(zid, x, y):
        if zid < 4:
            return field("b", *rot_point(w, x, y, (4 - zid) % 4))
        if zid < 8:
            return field("z", *rot_point(w, x, y, (4 - (zid - 4)) % 4))
        return sum(field("c", *rot_point(w, x, y, k)) for k in range(4)) / 4

    tl = [i for i in range(g.n) if g.in_tl(i)]
    for i in tl:
        x, y = g.xy(i)
        best = None
        for zid, (sx, sy), wt in seeds:
            d = math.hypot(x - sx, y - sy) / wt + nval(zid, x, y)
            if best is None or d < best[0]:
                best = (d, zid)
        st.zone[i] = best[1]
    st.zone[st.grid.center] = CENTER
    _copy_zones(st, tl)

    # 清掉碎块：非最大连通块并入相邻最多的分区，再按左上象限重新复制
    for _ in range(6):
        changed = False
        for zid in range(9):
            comps = components(g, [i for i in range(g.n) if st.zone[i] == zid])
            for comp in comps[1:]:
                for i in comp:
                    cnt = {}
                    for j in g.neighbors4[i]:
                        if st.zone[j] != zid:
                            cnt[st.zone[j]] = cnt.get(st.zone[j], 0) + 1
                    if cnt:
                        st.zone[i] = max(sorted(cnt), key=lambda k: cnt[k])
                        changed = True
        _copy_zones(st, tl)
        if not changed:
            break
    for zid in range(9):
        cells = [i for i in range(g.n) if st.zone[i] == zid]
        if len(components(g, cells)) != 1:
            raise GenError("分区 %d 不连通" % zid)
    lim = cfg["area_limits"]
    for zid, kind in ((0, "birth"), (4, "neutral"), (CENTER, "center")):
        area = sum(1 for i in range(g.n) if st.zone[i] == zid)
        lo, hi = lim[kind][0] * sc * sc, lim[kind][1] * sc * sc
        if not lo <= area <= hi:
            raise GenError("分区 %d 面积 %d 不在 [%d, %d]" % (zid, area, int(lo), int(hi)))


def _copy_zones(st, tl):
    for i in tl:
        for k in (1, 2, 3):
            st.zone[st.grid.rot(i, k)] = rot_zone(st.zone[i], k)


def build_borders(st):
    g = st.grid
    for i in range(g.n):
        if any(st.zone[j] != st.zone[i] for j in g.neighbors8[i]):
            st.terrain[i] = "cliff"


def interior(st, i):
    return st.terrain[i] not in BARRIERS and not st.water[i]


# ---------------------------------------------------------------- 关口

def _expand(name, i):
    return name.replace("{i-1}", str((i - 1) % 4)).replace("{i}", str(i))


def build_gates(st, rng):
    g = st.grid
    clear = st.cfg["connections"]["gate_clearance"]
    for spec in st.cfg["connections"]["list"]:
        za, zb = zone_id(_expand(spec["a"], 0)), zone_id(_expand(spec["b"], 0))
        cands = []
        for a in range(g.n):
            if st.zone[a] != za:
                continue
            for b in g.neighbors4[a]:
                if st.zone[b] != zb:
                    continue
                ok = True
                for c in (a, b):
                    cx, cy = g.xy(c)
                    for dy in range(-clear, clear + 1):
                        for dx in range(-clear, clear + 1):
                            if g.inside(cx + dx, cy + dy) and st.zone[g.idx(cx + dx, cy + dy)] not in (za, zb):
                                ok = False
                    # 地图外缘不开关口
                    if not (clear <= cx < g.w - clear and clear <= cy < g.h - clear):
                        ok = False
                if ok:
                    cands.append((a, b))
        if not cands:
            raise GenError("%s–%s 没有合适的关口位置" % (spec["a"], spec["b"]))
        mx = sum(g.xy(a)[0] + g.xy(b)[0] for a, b in cands) / (2 * len(cands))
        my = sum(g.xy(a)[1] + g.xy(b)[1] for a, b in cands) / (2 * len(cands))
        cands.sort(key=lambda ab: (math.hypot((g.xy(ab[0])[0] + g.xy(ab[1])[0]) / 2 - mx,
                                              (g.xy(ab[0])[1] + g.xy(ab[1])[1]) / 2 - my), ab))
        a, b = rng.choice(cands[:max(1, len(cands) // 3)])
        passage = [a, b]
        for c, zz in ((a, za), (b, zb)):
            if not any(st.zone[j] == zz and interior(st, j) for j in g.neighbors8[c]):
                d = bfs(g, [c], lambda j, zz=zz: st.zone[j] == zz)
                inner = [j for j in range(g.n) if st.zone[j] == zz and interior(st, j) and d[j] > 0]
                if not inner:
                    raise GenError("关口接不到分区内部")
                tgt = min(inner, key=lambda j: (d[j], j))
                p = path_between(g, c, [tgt], lambda j, zz=zz: 1 if st.zone[j] == zz else None)
                passage.extend(p[1:-1])
        for k in range(4):
            cells = [g.rot(c, k) for c in passage]
            for c in cells:
                st.terrain[c] = "plain"
                st.reserved.add(c)
            st.gates.append({
                "a": rot_zone(za, k), "b": rot_zone(zb, k), "k": k, "kind": "pass",
                "cells": cells[:2], "passage": cells, "guard": spec["guard"], "orbit": spec["a"] + "–" + spec["b"],
            })


def gate_cell(st, za, zb):
    """返回连接 za–zb 的关口在 za 一侧的格。"""
    for gt in st.gates:
        if gt["a"] == za and gt["b"] == zb:
            return gt["cells"][0]
        if gt["a"] == zb and gt["b"] == za:
            return gt["cells"][1]
    raise KeyError((za, zb))


# ---------------------------------------------------------------- 主城与空城址

def _centroid(st, zid):
    cells = [i for i in range(st.grid.n) if st.zone[i] == zid]
    xs = sum(st.grid.xy(i)[0] for i in cells) / len(cells)
    ys = sum(st.grid.xy(i)[1] for i in cells) / len(cells)
    return xs, ys


def _clear_ok(st, i, zid, r):
    g = st.grid
    x, y = g.xy(i)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if not g.inside(x + dx, y + dy):
                return False
            j = g.idx(x + dx, y + dy)
            if st.zone[j] != zid or not interior(st, j) or j in st.reserved:
                return False
    return True


def place_towns(st, rng):
    g = st.grid
    for zid, r, attr in ((0, 2, "towns"), (4, 1, "city_sites")):
        cx, cy = _centroid(st, zid)
        cands = [i for i in range(g.n) if st.zone[i] == zid and _clear_ok(st, i, zid, r)]
        if not cands:
            raise GenError("分区 %d 放不下城" % zid)
        cands.sort(key=lambda i: (math.hypot(g.xy(i)[0] - cx, g.xy(i)[1] - cy), i))
        c = rng.choice(cands[:6])
        for k in range(4):
            ck = g.rot(c, k)
            getattr(st, attr)[k] = ck
            x, y = g.xy(ck)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    st.town_clear.add(g.idx(x + dx, y + dy))


# ---------------------------------------------------------------- 主路

def build_roads(st, rng):
    g = st.grid
    noise = ValueNoise(rng, st.w, st.w, 6)

    def cost_in(region):
        def f(j):
            if j not in region or st.terrain[j] in ("cliff", "rock") or j in st.hub_cells:
                return None
            if st.terrain[j] == "road":
                return 0.35
            x, y = g.xy(j)
            return 1.0 + 1.6 * noise(x, y)
        return f

    def lay(start, goal, region):
        p = path_between(g, start, [goal], cost_in(region))
        if p is None:
            raise GenError("主路不通")
        for c in p:
            if st.terrain[c] != "cliff":
                st.terrain[c] = "road"
        return p

    def region_of(zid, tl_only=False):
        return {i for i in range(g.n) if st.zone[i] == zid and (not tl_only or g.in_tl(i))}

    b0 = region_of(0)
    lay(st.towns[0], gate_cell(st, 0, 4), b0)
    lay(st.towns[0], gate_cell(st, 0, 7), b0)
    z0 = region_of(4)
    site = st.city_sites[0]
    for other in (0, 1, CENTER):
        lay(site, gate_cell(st, 4, other), z0)
    c_tl = region_of(CENTER, tl_only=True)
    entry = None
    for k in range(4):
        c = gate_cell(st, CENTER, 4 + k)
        if c in c_tl:
            entry = c
    if entry is None:
        raise GenError("中央区左上四分之一没有关口")
    lay(entry, st.hub_approach, c_tl)
    # 支路：把离路最远的一带接回路网，避免大片无路区（大块乱石就长在那里）
    bc = st.cfg["terrain"]
    for region in (b0, z0, c_tl):
        for _ in range(bc.get("branch_max", 0)):
            roads = [i for i in region if st.terrain[i] == "road"]
            d = bfs(g, roads, lambda j, region=region: j in region and st.terrain[j] not in ("cliff", "rock")
                    and j not in st.hub_cells)
            far = [i for i in region if d[i] > bc["branch_gap"]]
            if not far:
                break
            top = max(d[i] for i in far)
            start = rng.choice(sorted(i for i in far if d[i] >= top - 1))
            p = path_between(g, start, roads, cost_in(region))
            if p is None:
                break
            for c in p:
                st.terrain[c] = "road"
    f_cells = [i for i in range(g.n) if st.in_f(i)]
    st.copy_from_f(f_cells)


# ---------------------------------------------------------------- 地形

def build_terrain(st, rng):
    g, tc = st.grid, st.cfg["terrain"]
    cell = max(2, int(round(tc["noise_cell"] * st.scale)))
    n1 = ValueNoise(rng, st.w, st.w, cell)
    n2 = ValueNoise(rng, st.w, st.w, cell + 2)
    n3 = ValueNoise(rng, st.w, st.w, cell + 4)
    # ridge：取噪声等值线附近的一条带（1 − |2n − 1|），乱石长成山脊线而不是大块
    shape = (lambda v: 1 - abs(2 * v - 1)) if tc.get("obstacle_style") == "ridge" else (lambda v: v)
    roads = [i for i in range(g.n) if st.terrain[i] == "road"]
    dr = bfs(g, roads, lambda j: st.terrain[j] != "cliff")
    st.road_dist = dr
    margin = tc["road_margin"]
    groups = {"birth": [], "neutral": [], "center": []}
    for i in range(g.n):
        if not st.in_f(i) or st.terrain[i] != "plain" or i in st.reserved or i in st.pocket_cells:
            continue
        kind = "birth" if st.zone[i] < 4 else ("neutral" if st.zone[i] < 8 else "center")
        groups[kind].append(i)
    for kind, cells in groups.items():
        spec = tc[kind]
        total = len(cells)
        x = lambda i: g.xy(i)
        elig = [i for i in cells if dr[i] > margin and i not in st.town_clear]
        cap = tc.get("road_distance_cap", 8)
        elig.sort(key=lambda i: (-(shape(n1(*x(i))) + tc["road_distance_weight"] * min(dr[i], cap)), i))
        n_obs = min(len(elig), int(round(spec["obstacle"] * total)))
        for i in elig[:n_obs]:
            st.terrain[i] = "rock"
        rest = [i for i in cells if st.terrain[i] == "plain" and dr[i] >= 1 and i not in st.town_clear]
        rest.sort(key=lambda i: (-n2(*x(i)), i))
        n_diff = min(len(rest), int(round(spec["difficult"] * total)))
        for i in rest[:n_diff]:
            st.terrain[i] = "forest" if n3(*x(i)) < spec["forest_share"] else "hill"
    st.copy_from_f([i for i in range(g.n) if st.in_f(i)])


# ---------------------------------------------------------------- 禁制密室

def _pocket_cells(st, c, side):
    g = st.grid
    cx, cy = g.xy(c)
    inner = [g.idx(cx + dx, cy + dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
    ring = [g.idx(cx + dx, cy + dy) for dy in range(-2, 3) for dx in range(-2, 3) if max(abs(dx), abs(dy)) == 2]
    dx, dy = {"n": (0, -1), "s": (0, 1), "w": (-1, 0), "e": (1, 0)}[side]
    ent = g.idx(cx + 2 * dx, cy + 2 * dy)
    out = g.idx(cx + 3 * dx, cy + 3 * dy)
    return inner, ring, ent, out


def pocket_candidates(st, zid, tl_only):
    g = st.grid
    res = []
    for c in range(g.n):
        if st.zone[c] != zid or (tl_only and not g.in_tl(c)):
            continue
        cx, cy = g.xy(c)
        if not (3 <= cx < g.w - 3 and 3 <= cy < g.h - 3):
            continue
        ok = True
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                j = g.idx(cx + dx, cy + dy)
                if (st.zone[j] != zid or st.terrain[j] in BARRIERS or st.terrain[j] == "road" or st.water[j]
                        or j in st.reserved
                        or j in st.town_clear or j in st.pocket_cells or (tl_only and not g.in_tl(j))):
                    ok = False
        if not ok:
            continue
        for side in ("n", "s", "w", "e"):
            _, _, ent, out = _pocket_cells(st, c, side)
            if (st.zone[out] == zid and st.terrain[out] not in BARRIERS and not st.water[out] and out not in st.reserved
                    and (not tl_only or g.in_tl(out))):
                res.append((c, side))
    return res


def carve_pocket(st, c, side, kind, region):
    """在 F 内挖一个 3×3 密室（外圈石墙，只留一个入口），并接到主路上；然后旋转复制。"""
    g = st.grid
    inner, ring, ent, out = _pocket_cells(st, c, side)
    touched = []
    for j in inner:
        st.terrain[j] = "plain"
    for j in ring:
        st.terrain[j] = "rock"
    st.terrain[ent] = "plain"
    if st.terrain[out] == "rock":
        st.terrain[out] = "plain"
    touched.extend(inner + ring + [out])
    blocked = set(inner) | set(ring)
    road = {i for i in region if st.terrain[i] == "road"}
    p = path_between(g, out, road, lambda j: (None if (j not in region or j in blocked or st.terrain[j] == "cliff")
                                               else (3 if st.terrain[j] == "rock" else 1)))
    if p is None:
        raise GenError("密室接不到主路")
    for j in p:
        if st.terrain[j] == "rock":
            st.terrain[j] = "plain"
        touched.append(j)
    st.copy_from_f(touched)
    base = len(st.pockets)
    for k in range(4):
        pk = {
            "kind": kind, "zone": rot_zone(st.zone[c], k), "center": g.rot(c, k),
            "entrance": g.rot(ent, k), "outside": g.rot(out, k),
            "inner": [g.rot(j, k) for j in inner], "ring": [g.rot(j, k) for j in ring], "orbit_index": k,
        }
        st.pockets.append(pk)
        for j in pk["inner"]:
            st.pocket_cells[j] = base + k
        st.reserved.update(pk["ring"])
        st.reserved.add(pk["entrance"])
    return st.pockets[base:base + 4]


def build_seal_pockets(st, rng):
    """中立区金丹禁制密室：放在离关口和空城址最远的一带。"""
    g = st.grid
    z0 = {i for i in range(g.n) if st.zone[i] == 4}
    srcs = [gate_cell(st, 4, o) for o in (0, 1, CENTER)] + [st.city_sites[0]]
    d = bfs(g, srcs, lambda j: j in z0 and st.terrain[j] != "cliff")
    cands = pocket_candidates(st, 4, False)
    if not cands:
        raise GenError("中立区放不下金丹禁制密室")
    cands.sort(key=lambda cs: (-d[cs[0]], cs))
    top = cands[:max(4, len(cands) // 5)]
    c, side = rng.choice(top)
    # 入口朝向离主路最近的一侧
    sides = [s for cc, s in cands if cc == c]
    side = min(sides, key=lambda s: (st.road_dist[_pocket_cells(st, c, s)[3]], s))
    carve_pocket(st, c, side, "seal_jindan", z0)


# ---------------------------------------------------------------- 传送阵

def build_portals(st, rng):
    g = st.grid
    dr = bfs(g, [i for i in range(g.n) if st.terrain[i] == "road"], lambda j: st.terrain[j] != "cliff")
    c_gate = gate_cell(st, 4, CENTER)
    dz = bfs(g, [c_gate], lambda j: st.zone[j] == 4 and st.passable(j))
    free = lambda i: (st.terrain[i] in ("plain", "forest", "hill") and i not in st.reserved
                      and i not in st.town_clear and i not in st.pocket_cells)
    za = [i for i in range(g.n) if st.zone[i] == 4 and free(i) and 1 <= dr[i] <= 2 and dz[i] > 0]
    if not za:
        raise GenError("中立区没有传送阵位置")
    za.sort(key=lambda i: (-dz[i], i))
    a = rng.choice(za[:max(3, len(za) // 4)])
    cliff = [i for i in range(g.n) if st.terrain[i] == "cliff"]
    dc = bfs(g, cliff, lambda j: True)
    cb = [i for i in range(g.n) if st.zone[i] == CENTER and g.in_tl(i) and free(i) and 2 <= dc[i] <= 3]
    if not cb:
        raise GenError("中央区外缘没有传送阵位置")
    dcg = bfs(g, [gate_cell(st, CENTER, 4 + k) for k in range(4)], lambda j: st.zone[j] == CENTER and st.passable(j))
    cb.sort(key=lambda i: (-max(dcg[i], 0), i))
    b = rng.choice(cb[:max(3, len(cb) // 4)])
    for k in range(4):
        ak, bk = g.rot(a, k), g.rot(b, k)
        st.portals[ak] = bk
        st.portals[bk] = ak
        st.portal_pairs.append((ak, bk))
        st.reserved.update((ak, bk))


# ---------------------------------------------------------------- 中央中枢

def hub_kind(u, v, r):
    """中枢里相对中心 (u, v) 的格属于什么：center / arm / gate / chamber / wall，范围外为 None。
    结构（半径 r，Chebyshev 距离）：
      - center：正中心，首领双巢；
      - arm：四条对角走廊 (±k, ±k)，k = 1..r，外端在中枢四角开口，各指向一家出生区；
      - gate：(0, ±2)、(±2, 0)，元婴禁制，各连两条走廊的内端；
      - chamber：四个三角形内室（|u| ≤ |v| − 3 或 |v| ≤ |u| − 3，且在 r − 1 圈以内），只能经禁制进入；
      - wall：其余（含外圈 r），不可通行。
    所有判断只用 |u|、|v|，天然 90° 旋转对称。"""
    au, av = abs(u), abs(v)
    a = max(au, av)
    if a > r:
        return None
    if a == 0:
        return "center"
    if au == av:
        return "arm"
    if (au == 0 and av == 2) or (av == 0 and au == 2):
        return "gate"
    if a <= r - 1 and (au <= av - 3 or av <= au - 3):
        return "chamber"
    return "wall"


def build_hub(st):
    """在正中心画中枢。四个内室登记为 seal_yuanying 密室（编号 0..3 = 北、东、南、西）。"""
    g, m = st.grid, st.m
    r = st.cfg["center_hub"]["radius"]
    for dv in range(-r - 1, r + 2):
        for du in range(-r - 1, r + 2):
            i = g.idx(m + du, m + dv)
            if st.zone[i] != CENTER or st.terrain[i] in BARRIERS or st.water[i]:
                raise GenError("中央区装不下中枢（半径 %d）" % r)
    chambers = {k: [] for k in range(4)}
    for dv in range(-r, r + 1):
        for du in range(-r, r + 1):
            i = g.idx(m + du, m + dv)
            kind = hub_kind(du, dv, r)
            st.hub_cells.add(i)
            st.terrain[i] = "rock" if kind == "wall" else "plain"
            if kind in ("center", "arm", "gate"):
                st.reserved.add(i)
            elif kind == "chamber":
                # 北 (v<0) = 0，东 = 1，南 = 2，西 = 3，与旋转 R 的方向一致
                if abs(du) < abs(dv):
                    k = 0 if dv < 0 else 2
                else:
                    k = 1 if du > 0 else 3
                chambers[k].append(i)
    base = len(st.pockets)
    for k in range(4):
        gu, gv = _rot_uv(0, -2, k)
        cu, cv = _rot_uv(0, -(r - 1), k)
        pk = {"kind": "seal_yuanying", "zone": CENTER, "center": g.idx(m + cu, m + cv),
              "entrance": g.idx(m + gu, m + gv), "outside": None, "inner": sorted(chambers[k]),
              "ring": [], "orbit_index": k}
        st.pockets.append(pk)
        for j in pk["inner"]:
            st.pocket_cells[j] = base + k
    # 西北走廊外端再往外一格：中央区主路的终点（左上四分之一里）
    st.hub_approach = g.idx(m - r - 1, m - r - 1)
    st.reserved.add(st.hub_approach)
    for k in range(1, 4):
        st.reserved.add(g.rot(st.hub_approach, k))


def _rot_uv(u, v, k):
    """相对中心的坐标按 R 旋转 k 次：(u, v) → (−v, u)。"""
    for _ in range(k % 4):
        u, v = -v, u
    return u, v


# ---------------------------------------------------------------- 收尾

def seal_unreachable(st):
    d = st.dist_from([st.towns[0]])
    for t in st.towns[1:]:
        if math.isinf(d[t]):
            raise GenError("主城之间不连通")
    for i in range(st.grid.n):
        if st.passable(i) and math.isinf(d[i]):
            st.terrain[i] = "rock"
    st.road_dist = bfs(st.grid, [i for i in range(st.grid.n) if st.terrain[i] in ROADS],
                       lambda j: st.terrain[j] not in BARRIERS and not st.water[j])


def align_parity(st):
    """中立区里“到两侧主城路程相等”的格，几乎都长在两家主城间最短路的正中间。
    若两家主城间路程是奇数，主路上没有正中格，等距格会非常少；
    这时把某个关口格改成山地（隘口，+1 点），让路程变成偶数。四份同改，保持对称。"""
    g = st.grid
    d = st.dist_from([st.towns[0]])
    if d[st.towns[1]] % 2 == 0:
        return
    cands = []
    for za, zb in ((0, 4), (0, 7), (4, CENTER)):
        gt = next(x for x in st.gates if x["a"] == za and x["b"] == zb)
        cands += [gt["cells"][1], gt["cells"][0]]
    for c in cands:
        cells = [g.rot(c, k) for k in range(4)]
        old = [st.terrain[i] for i in cells]
        for i in cells:
            st.terrain[i] = "hill"
        if st.dist_from([st.towns[0]])[st.towns[1]] % 2 == 0:
            st.pass_cells = cells
            st.road_dist = bfs(g, [i for i in range(g.n) if st.terrain[i] == "road"],
                               lambda j: st.terrain[j] != "cliff")
            return
        for i, t in zip(cells, old):
            st.terrain[i] = t
    raise GenError("两家主城路程奇偶无法调整")


def build_layout(cfg, rngs, lineages=None):
    """旋转对称模式（--symmetry rotational）的布局。"""
    st = MapState(cfg, "rotational")
    build_zones(st, rngs("zones"))
    build_borders(st)
    build_gates(st, rngs("gates"))
    build_hub(st)
    place_towns(st, rngs("towns"))
    build_roads(st, rngs("roads"))
    build_terrain(st, rngs("terrain"))
    build_seal_pockets(st, rngs("pockets"))
    build_portals(st, rngs("portals"))
    seal_unreachable(st)
    align_parity(st)
    if lineages:
        from .natural import assign_elements, paint_ground
        assign_elements(st, rngs("elements"), lineages)
        paint_ground(st, rngs("ground"), blend=False)
    return st
