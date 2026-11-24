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
    def __init__(self, w, h):
        assert w == h, "旋转对称要求正方形地图"
        self.w, self.h, self.n = w, h, w * h
        self._rot = [self._rot_index(i) for i in range(self.n)]
        self.neighbors8 = [self._nbrs(i, True) for i in range(self.n)]
        self.neighbors4 = [self._nbrs(i, False) for i in range(self.n)]

    def xy(self, i):
        return i % self.w, i // self.w

    def idx(self, x, y):
        return y * self.w + x

    def inside(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h

    def _rot_index(self, i):
        x, y = self.xy(i)
        return self.idx(self.w - 1 - y, x)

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
        out = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                if not diag and dx and dy:
                    continue
                nx, ny = x + dx, y + dy
                if self.inside(nx, ny):
                    out.append(self.idx(nx, ny))
        return out

    def cheb(self, a, b):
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


def dijkstra(grid, sources, step_cost, portals=None, diag_factor=1.0, limit=None):
    """多源最短路。step_cost(i) 返回进入 i 的费用，None 表示不可通行。
    portals: {i: j} 传送阵，站在 i 上可 0 费用到 j（双向需两条都给）。"""
    inf = float("inf")
    dist = [inf] * grid.n
    heap = []
    for s in sources:
        dist[s] = 0
        heap.append((0, s))
    heapq.heapify(heap)
    w = grid.w
    while heap:
        d, i = heapq.heappop(heap)
        if d > dist[i]:
            continue
        if limit is not None and d > limit:
            break
        ix = i % w
        for j in grid.neighbors8[i]:
            c = step_cost(j)
            if c is None:
                continue
            if diag_factor != 1.0 and (j % w) != ix and (j - i) not in (w, -w):
                c = c * diag_factor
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
