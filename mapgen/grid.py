"""网格工具：坐标、旋转、噪声、最短路。只用标准库。

坐标 (x, y)，下标 i = y * W + x。旋转 R(x, y) = (W-1-y, x) 为绕地图中心顺时针 90°（屏幕坐标系），
左上象限 → 右上 → 右下 → 左下，对应出生区 B0 → B1 → B2 → B3。
"""
import heapq
import math
from collections import deque

# 分区编号：0–3 出生区 B0–B3，4–7 中立区 Z0–Z3，8 中央区 C
CENTER = 8


def zone_name(z):
    if z < 4:
        return "B%d" % z
    if z < 8:
        return "Z%d" % (z - 4)
    return "C"


def zone_id(name):
    if name == "C":
        return CENTER
    k = int(name[1:]) % 4
    return k if name[0] == "B" else 4 + k


def zone_kind(z):
    return "birth" if z < 4 else ("neutral" if z < 8 else "center")


def rot_zone(z, k):
    if z < 4:
        return (z + k) % 4
    if z < 8:
        return 4 + (z - 4 + k) % 4
    return z


class Grid:
    """levels=2 时下标 [0, w*h) 为地表、[w*h, 2*w*h) 为地下；邻格只在同一层内，跨层只经地下通道（portals）。"""

    def __init__(self, w, h, levels=1):
        assert w == h, "地图须为正方形"
        self.w, self.h, self.levels = w, h, levels
        self.plane = w * h
        self.n = self.plane * levels
        self._rot = [self._rot_index(i) for i in range(self.n)]
        self.neighbors8 = [self._nbrs(i, True) for i in range(self.n)]
        self.neighbors4 = [self._nbrs(i, False) for i in range(self.n)]

    def xy(self, i):
        i %= self.plane
        return i % self.w, i // self.w

    def level(self, i):
        return i // self.plane

    def idx(self, x, y, level=0):
        return level * self.plane + y * self.w + x

    def surface(self):
        return range(self.plane)

    def inside(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h

    def _rot_index(self, i):
        x, y = self.xy(i)
        return self.idx(self.w - 1 - y, x, self.level(i))

    def rot(self, i, k=1):
        for _ in range(k % 4):
            i = self._rot[i]
        return i

    def orbit(self, i):
        return [self.rot(i, k) for k in range(4)]

    def in_tl(self, i):
        """基本域（左上四分之一）：偶数边长取 x、y 都在左上半；奇数边长以中心格 (m, m) 为原点，
        取 x < m 且 y <= m，正中心格不属于任何四分之一（它是唯一的旋转不变格）。"""
        x, y = self.xy(i)
        if self.w % 2 == 0:
            return x < self.w // 2 and y < self.h // 2
        m = self.w // 2
        return x < m and y <= m

    @property
    def center(self):
        """奇数边长时的正中心格下标，偶数边长为 None。"""
        if self.w % 2 == 0:
            return None
        m = self.w // 2
        return self.idx(m, m)

    def _nbrs(self, i, diag):
        x, y = self.xy(i)
        lv = self.level(i)
        out = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                if not diag and dx and dy:
                    continue
                nx, ny = x + dx, y + dy
                if self.inside(nx, ny):
                    out.append(self.idx(nx, ny, lv))
        return out

    def cheb(self, a, b):
        if self.level(a) != self.level(b):
            return 10 ** 6
        ax, ay = self.xy(a)
        bx, by = self.xy(b)
        return max(abs(ax - bx), abs(ay - by))


def rot_point(w, x, y, k):
    for _ in range(k % 4):
        x, y = w - 1 - y, x
    return x, y


class ValueNoise:
    """格点值噪声 + smoothstep 双线性插值，取值约 [0, 1)。"""

    def __init__(self, rng, w, h, cell):
        self.cell = cell
        self.gw = w // cell + 2
        self.gh = h // cell + 2
        self.v = [[rng.random() for _ in range(self.gw)] for _ in range(self.gh)]

    def __call__(self, x, y):
        fx, fy = x / self.cell, y / self.cell
        x0, y0 = int(math.floor(fx)), int(math.floor(fy))
        tx, ty = fx - x0, fy - y0
        tx = tx * tx * (3 - 2 * tx)
        ty = ty * ty * (3 - 2 * ty)
        x0 = min(max(x0, 0), self.gw - 2)
        y0 = min(max(y0, 0), self.gh - 2)
        a = self.v[y0][x0] * (1 - tx) + self.v[y0][x0 + 1] * tx
        b = self.v[y0 + 1][x0] * (1 - tx) + self.v[y0 + 1][x0 + 1] * tx
        return a * (1 - ty) + b * ty


class FractalNoise:
    """分形噪声（若干层值噪声叠加，每层格距减半、振幅乘 persistence），可选域扭曲（domain warp）：
    先用两张低频噪声把采样坐标推开 warp 格，等高线就不再是规整的方块/圆弧。取值约 [0, 1]。"""

    def __init__(self, rng, w, h, cell, octaves=4, persistence=0.5, warp=0.0, warp_cell=None):
        self.layers = []
        amp, c, tot = 1.0, float(cell), 0.0
        for _ in range(octaves):
            self.layers.append((amp, ValueNoise(rng, w + 2 * int(warp) + 4, h + 2 * int(warp) + 4, max(2, int(round(c))))))
            tot += amp
            amp *= persistence
            c /= 2
        self.tot = tot
        self.warp = warp
        self.off = int(warp) + 2
        if warp:
            wc = max(2, int(round(warp_cell or cell)))
            self.wx = ValueNoise(rng, w + 4, h + 4, wc)
            self.wy = ValueNoise(rng, w + 4, h + 4, wc)

    def __call__(self, x, y):
        if self.warp:
            x, y = x + self.warp * (2 * self.wx(x, y) - 1), y + self.warp * (2 * self.wy(x, y) - 1)
        x, y = x + self.off, y + self.off
        return sum(a * nz(x, y) for a, nz in self.layers) / self.tot


def travel(grid, sources, cost, portals=None, water=None, boats=None, board=2, land=2, sail=1, limit=None):
    """多源最短路（8 方向，斜走同价）。cost[i] 为走进陆地格 i 的点数，None 不可走。
    water[i] 为真的是可行船的水格：只能从 boats（渡口格）登船进入（board 点），水格之间每格 sail 点，
    从水格上岸到任何可走的陆地格 land 点（不看该格地形费用）。portals {i: j}：站在 i 上 0 点到 j（地下通道也按此连）。"""
    inf = float("inf")
    n = grid.n
    dist = [inf] * n
    heap = []
    for s in sources:
        dist[s] = 0
        heap.append((0, s))
    heapq.heapify(heap)
    nb = grid.neighbors8
    while heap:
        d, i = heapq.heappop(heap)
        if d > dist[i]:
            continue
        if limit is not None and d > limit:
            break
        on_water = water is not None and water[i]
        can_board = boats is not None and i in boats
        for j in nb[i]:
            if water is not None and water[j]:
                if on_water:
                    c = sail
                elif can_board:
                    c = board
                else:
                    continue
            else:
                c = cost[j]
                if c is None:
                    continue
                if on_water:
                    c = land
            nd = d + c
            if nd < dist[j]:
                dist[j] = nd
                heapq.heappush(heap, (nd, j))
        if portals and i in portals:
            j = portals[i]
            if d < dist[j]:
                dist[j] = d
                heapq.heappush(heap, (d, j))
    return dist


def bfs(grid, sources, passable, diag=True):
    """无权 BFS 步数；passable(i) 为 False 的格不进入。"""
    dist = [-1] * grid.n
    q = deque()
    for s in sources:
        dist[s] = 0
        q.append(s)
    nb = grid.neighbors8 if diag else grid.neighbors4
    while q:
        i = q.popleft()
        for j in nb[i]:
            if dist[j] < 0 and passable(j):
                dist[j] = dist[i] + 1
                q.append(j)
    return dist


def components(grid, cells, diag=False):
    """把集合 cells 拆成连通块，按大小降序返回。"""
    cells = set(cells)
    seen = set()
    out = []
    nb = grid.neighbors8 if diag else grid.neighbors4
    for c in sorted(cells):
        if c in seen:
            continue
        comp = [c]
        seen.add(c)
        q = deque([c])
        while q:
            i = q.popleft()
            for j in nb[i]:
                if j in cells and j not in seen:
                    seen.add(j)
                    comp.append(j)
                    q.append(j)
        out.append(comp)
    out.sort(key=lambda comp: (-len(comp), min(comp)))
    return out


def path_between(grid, start, goals, cost_fn):
    """带权最短路径（返回格子列表，含起终点）；cost_fn(i) 为 None 表示不可走。"""
    goals = set(goals)
    inf = float("inf")
    dist = {start: 0.0}
    prev = {}
    heap = [(0.0, start)]
    while heap:
        d, i = heapq.heappop(heap)
        if d > dist.get(i, inf):
            continue
        if i in goals:
            path = [i]
            while path[-1] != start:
                path.append(prev[path[-1]])
            return path[::-1]
        for j in grid.neighbors8[i]:
            c = cost_fn(j)
            if c is None:
                continue
            nd = d + c
            if nd < dist.get(j, inf):
                dist[j] = nd
                prev[j] = i
                heapq.heappush(heap, (nd, j))
    return None
