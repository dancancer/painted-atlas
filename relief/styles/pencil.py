"""彩色铅笔加细钢笔：每一笔都是真的画上去的线，落点钉在世界坐标上，所以任意切块都接得上。

    paint(View(经度, 纬度, 级别, 宽, 高, pad=PAD, reach=REACH), dark=False) -> BGRA，海是透明的

先把细高程归并成“看得清的大山形”：山脊取高、山谷取低，不是抹平；再放大高低差斜着看过去；
最后一层层上铅笔：底色顺手斜涂 → 背光坡顺坡排线 → 最暗处换颜色交叉 → 山脊钢笔线。雪就是留白的纸。
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from view import *
cv2.setNumThreads(3)
# 山抬起的高度要跟着地图一起缩放：每放大一级，地面宽一倍，山高 1.3～1.6 倍，相当于把真实高度放大 14（3 级）、10、7、5、4、2.5 倍（8 级）。
# 不压的话 3 级会放大 60～110 倍，缩小后山又高又尖
EVEN = [3, 4, 5, 6, 7, 8], [0.16, 0.21, 0.31, 0.48, 0.75, 1.2]
PAD, REACH = 64, 100         # 画面外要多画多少屏幕像素；REACH 是下方再多取的地面，因为山会往上伸

rgb = lambda s: np.array([int(s[i:i + 2], 16) for i in (5, 3, 1)], np.float32)
def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
mix = lambda a, b, t: a + (b - a) * t[..., None]

# 真实植被底图上的颜色 → 铅笔盒里的颜色
KEY = [("#f1ebd4", "#f7dc98"), ("#ecdcca", "#f5d294"), ("#e0d5b5", "#ecda9a"), ("#ded0c3", "#efd0a0"), ("#d4c4b6", "#ebcb9e"),
       ("#d6d3b5", "#e2d596"), ("#e6e8b5", "#dee49a"), ("#cbd5ab", "#cbde92"), ("#b9cfa6", "#b7da8d"), ("#a7c1a0", "#a2d089"),
       ("#96c197", "#95ca8c"), ("#8cbc92", "#8bc488"), ("#b1cab3", "#aed3a6"), ("#dcdbd1", "#dde2c4"), ("#cccfcf", "#d0dcbe"),
       ("#d8d8d9", "#dfe4d2"), ("#e5e9f3", "#ffffff")]
DAY = dict(paper="#fdf4de", snow="#fffdf7", sun="#fff4d2", sunleaf="#edf3bd", lake="#a9daee", river="#6db2d6", line="#87604a", fill=0.5, glow=0.7, smudge=0.55, hatch=0.85, cross=0.7, pen=0.85)
NIGHT = dict(paper="#3a4350", snow="#a9b7cc", sun="#b5a585", sunleaf="#93a37a", lake="#2d5270", river="#5f98ba", line="#cdb992", fill=0.6, glow=0.22, smudge=0.6, hatch=0.75, cross=0.5, pen=0.66, dim=0.25, mist=0.54)


# ---------- 钉在世界坐标上的随机数和纸纹 ----------
def rnd(ix, iy, k):
    h = (ix.astype(np.uint32) * np.uint32(374761393)) ^ (iy.astype(np.uint32) * np.uint32(668265263)) ^ np.uint32((k * 2654435761) & 0xffffffff)
    h ^= h >> np.uint32(15); h *= np.uint32(2246822519); h ^= h >> np.uint32(13); h *= np.uint32(3266489917); h ^= h >> np.uint32(16)
    return h.astype(np.float32) / np.float32(4294967296)

def texture(seed, sx, sy, size=2048):
    """四边接得上的噪声，均值 0、标准差 1。"""
    n = np.random.default_rng(seed).random((size, size), np.float32); p = int(max(sx, sy) * 4) + 2
    n = cv2.GaussianBlur(cv2.copyMakeBorder(n, p, p, p, p, cv2.BORDER_WRAP), (0, 0), sigmaX=sx, sigmaY=sy)[p:-p, p:-p]
    return (n - n.mean()) / n.std()

@functools.cache
def tooth(ss):
    """纸的凹凸，0 到 1 均匀分布：先被铅笔碰到的是高处。"""
    n = texture(11, 0.62 * ss, 0.62 * ss) * 0.8 + texture(12, 1.5 * ss, 1.5 * ss) * 0.45
    order = np.empty(n.size, np.float32); order[np.argsort(n, axis=None)] = np.linspace(0, 1, n.size, dtype=np.float32)
    return order.reshape(n.shape)

@functools.cache
def ripple(ss): return texture(51, 5 * ss, 0.6 * ss)          # 湖面用的横着涂的笔触
@functools.cache
def tremble(): return texture(77, 0.5, 0.5, 1024).ravel()      # 手抖


# ---------- 地形 ----------
def gather(H, s, k=300):
    """缩小时的归并：靠近山脊的取附近的高处，靠近山谷的取附近的低处，主脊主谷反而更清楚。"""
    m = cv2.GaussianBlur(H, (0, 0), s * 1.8); e = np.exp(np.clip((H - m) / k, -20, 20))
    up, dn = m + k * np.log(cv2.GaussianBlur(e, (0, 0), s)), m - k * np.log(cv2.GaussianBlur(1 / e, (0, 0), s))
    w = smooth((cv2.GaussianBlur(H, (0, 0), s * 0.6) - dn) / np.maximum(up - dn, 1), 0.15, 0.85)
    return cv2.GaussianBlur(dn + (up - dn) * w, (0, 0), s * 0.35)

def around(v, *sigmas):
    """大范围的平均高度和起伏：另取一张粗的、四周留得很宽的底图来算，这样大半径的模糊也不会在图块边上露馅。"""
    q = 4; n = (v.x0 / v.ss / q, v.y0 / v.ss / q); u = View.__new__(View); grow = 60
    u.world, u.ss = v.world / v.ss / q, 1
    u.x0, u.y0 = math.floor(n[0]) - grow, math.floor(n[1]) - grow; u.W, u.H = math.ceil(v.W / v.ss / q) + 2 * grow + 2, math.ceil(v.H / v.ss / q) + 2 * grow + 2
    H = np.clip(u._take("high", 0), 0, None); out = []
    x, y = np.meshgrid(((np.arange(v.W) + 0.5) / v.ss / q + n[0] - u.x0 - 0.5).astype(np.float32), ((np.arange(v.H) + 0.5) / v.ss / q + n[1] - u.y0 - 0.5).astype(np.float32))
    back = lambda a: cv2.remap(a, x, y, cv2.INTER_CUBIC)
    for s in sigmas:
        m = cv2.GaussianBlur(H, (0, 0), s / q); out += [back(m), np.sqrt(np.clip(back(cv2.GaussianBlur(H * H, (0, 0), s / q) - m * m), 0, None))]
    return out


class Paper:
    """一张画纸：记着每个点的地形，往上落笔。x、y 是地面坐标，画的时候自动搬到斜看的画面上。"""
    def __init__(self, v, rise):
        self.v, self.ss, self.rise, self.rows, self.cols = v, v.ss, rise, v.H, v.W
        self.high = v.H - v.reach * v.ss                                  # 画面的行数
        row, jump = lift(rise); self.seen, self.jump = row[:self.high], jump[:self.high]
        self.ax, self.ay = math.floor(v.x0 + 0.5), math.floor(v.y0 + 0.5)
    def see(self, a): return look(a, self.seen)
    def world(self, tex):
        n = tex.shape[0]; return tex[np.ix_((np.arange(self.high) + self.ay) % n, (np.arange(self.cols) + self.ax) % n)]
    def seeds(self, cell, k):
        """每个小格子里放一个点，在格子里随便挪一挪。返回画面坐标和格子编号。"""
        n = round(self.v.world / (cell * self.ss)); c = self.v.world / n; x0, y0 = self.v.x0, self.v.y0
        gx = np.arange(math.floor(x0 / c), math.ceil((x0 + self.cols) / c)); gy = np.arange(math.floor(y0 / c), math.ceil((y0 + self.high) / c))
        gx, gy = (a.ravel() for a in np.meshgrid(gx, gy)); ix, iy = gx % n, gy + 65536
        x = (gx + 0.5 + (rnd(ix, iy, k) - 0.5) * 0.95) * c - x0; y = (gy + 0.5 + (rnd(ix, iy, k + 1) - 0.5) * 0.95) * c - y0
        ok = (x >= 0) & (x < self.cols - 1) & (y >= 0) & (y < self.high - 1)
        return x[ok].astype(np.float32), y[ok].astype(np.float32), ix[ok], iy[ok], gx[ok] - gx.min(), gy[ok] - gy.min()
    def at(self, a, x, y): return a[np.clip(y + 0.5, 0, a.shape[0] - 1).astype(np.int32), np.clip(x + 0.5, 0, a.shape[1] - 1).astype(np.int32)]
    def ease(self, a, x, y):
        """两个点之间按比例取值，笔画才不会抖出台阶。"""
        n = x.size; w = 4096; k = max(1, -(-n // w)); fx, fy = np.zeros(k * w, np.float32), np.zeros(k * w, np.float32); fx[:n] = x.ravel(); fy[:n] = y.ravel()
        return cv2.remap(a, fx.reshape(k, w), fy.reshape(k, w), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).ravel()[:n].reshape(x.shape)
    def trace(self, x, y, dx, dy, half, step, both=True):
        """从地面上的点出发顺着方向场走。half 是每一笔自己的步长。"""
        out = []
        for sign in (-1, 1) if both else (1,):
            px, py, side = x, y, []
            for _ in range(step):
                ux, uy = self.at(dx, px, py), self.at(dy, px, py); px, py = px + sign * ux * half, py + sign * uy * half; side.append((px, py))
            out.append(side)
        pts = (out[0][::-1] if both else []) + [(x, y)] + out[-1]
        return np.stack([p[0] for p in pts]), np.stack([p[1] for p in pts])
    def draw(self, x, y, weight, ids, colour=None, shake=0.5, dense=3, sigma=0.5):
        """把一批折线画上去。weight 是每个折点的用力大小。"""
        k = len(x); t = np.linspace(0, k - 1, (k - 1) * dense + 1); i = np.minimum(t.astype(int), k - 2); f = (t - i).astype(np.float32)[:, None]
        X, Y, P = (a[i] * (1 - f) + a[i + 1] * f for a in (x, y, weight)); S = Y - self.ease(self.rise, X, Y)
        gone = np.hypot(np.diff(X, axis=0), np.diff(S, axis=0)); P = P * np.clip(np.vstack([gone, gone[-1:]]), 0, 4)       # 用力按走过的长度算，陡坡上拉长的笔画不会断成点
        table = tremble(); h = (rnd(ids[0], ids[1], 91) * 1048575).astype(np.int64)[None] + np.arange(len(t))[:, None] * 7919
        X = X + table[h & 1048575] * shake; S = S + table[(h * 31 + 17) & 1048575] * shake
        xi, yi = np.floor(X + 0.5).astype(np.int32), np.floor(S + 0.5).astype(np.int32)
        ok = (xi >= 0) & (xi < self.cols) & (yi >= 0) & (yi < self.high) & (P > 0.01)
        near = np.zeros_like(ok); near[ok] = self.seen[yi[ok], xi[ok]] - Y[ok] < 5 * self.ss                             # 被前面的山挡住的不画
        flat = yi[near].astype(np.int64) * self.cols + xi[near]; w = P[near]; size = self.high * self.cols
        lay = lambda q: cv2.GaussianBlur(np.bincount(flat, q, size).astype(np.float32).reshape(self.high, self.cols), (0, 0), sigma * self.ss)
        d = lay(w)
        if colour is None: return d
        c = np.broadcast_to(colour[None], (*X.shape, 3))[near]
        return d, np.dstack([lay(w * c[:, j]) for j in range(3)]) / np.maximum(d, 1e-4)[..., None]


def spaced(gx, gy, x, y, ux, uy, gap, length, rank, reach):
    """平行的笔画之间留出间隔：两笔挨得太近时留下序号小的。"""
    n = len(x); grid = np.full((gy.max() + 1 + 2 * reach, gx.max() + 1 + 2 * reach), -1, np.int32); grid[gy + reach, gx + reach] = np.arange(n)
    A, B = [], []
    for oy in range(0, reach + 1):
        for ox in range(-reach, reach + 1):
            if oy == 0 and ox <= 0: continue
            j = grid[gy + reach + oy, gx + reach + ox]; i = np.nonzero(j >= 0)[0]; j = j[i]
            ex, ey = x[j] - x[i], y[j] - y[i]
            hit = (np.abs(ex * uy[i] - ey * ux[i]) < np.minimum(gap[i], gap[j])) & (np.abs(ex * ux[i] + ey * uy[i]) < 0.45 * (length[i] + length[j]))
            A.append(i[hit]); B.append(j[hit])
    A, B = np.concatenate(A), np.concatenate(B); swap = rank[A] > rank[B]; win, lose = np.where(swap, B, A), np.where(swap, A, B)
    state = np.zeros(n, np.int8)       # 0 没定，1 留下，2 去掉
    for _ in range(5):
        open_ = (state[win] == 0) & (state[lose] == 0)
        if not open_.any(): break
        beaten = np.bincount(lose[open_], minlength=n) > 0
        state[(state == 0) & ~beaten] = 1
        state[lose[(state[win] == 1) & (state[lose] == 0)]] = 2; state[win[(state[lose] == 1) & (state[win] == 0)]] = 2
    return state != 2


def crests(rise, ss, sigma, least, long=9):
    """找山脊：横着看是个尖、顺着看连得长的才算。返回亚像素的点、切线方向和有多突出。"""
    f = cv2.GaussianBlur(rise, (0, 0), sigma * ss); D = lambda a, i, j: cv2.Sobel(a, cv2.CV_32F, i, j, ksize=3) / 8
    a, b = D(f, 1, 0), D(f, 0, 1); xx, yy, xy = D(a, 1, 0), D(b, 0, 1), D(a, 0, 1)
    mean, diff = (xx + yy) / 2, np.sqrt(((xx - yy) / 2) ** 2 + xy ** 2); lam = mean - diff
    nx, ny = xy, lam - xx; nx = np.where(np.abs(ny) + np.abs(nx) < 1e-6, 1, nx); q = 1 / np.sqrt(nx * nx + ny * ny); nx, ny = nx * q, ny * q
    off = -(a * nx + b * ny) / np.minimum(lam, -1e-5); power = np.clip(-lam * ss, 0, None) * smooth(diff * 2 / np.maximum(-lam, 1e-5), 0.2, 0.7)
    on = (np.abs(off) < 0.75) & (power > least * 0.4); y, x = np.nonzero(on)
    if not len(x): return None
    side = lambda k: np.clip(-lam, 0, None)[np.clip(y + ny[y, x] * k * ss + 0.5, 0, f.shape[0] - 1).astype(int), np.clip(x + nx[y, x] * k * ss + 0.5, 0, f.shape[1] - 1).astype(int)]
    ok = side(3) + side(-3) < 0.9 * -lam[y, x]; x, y = x[ok], y[ok]; on[:] = False; on[y, x] = True                    # 圆锥形的山鼻子处处都像脊，两边一样弯的不算
    line = cv2.GaussianBlur(np.where(on, power, 0).astype(np.float32), (0, 0), 0.8); full = 0.36                          # 顺着脊走一段求平均，零碎的短线自己就淡掉了
    tx, ty = -ny, nx; total = line[y, x] / full; count = 1
    for sign in (-1, 1):
        px, py, ux, uy = x.astype(np.float32), y.astype(np.float32), sign * tx[y, x], sign * ty[y, x]
        for _ in range(long):
            px, py = px + ux * 1.4 * ss * 0.7, py + uy * 1.4 * ss * 0.7; i, j = np.clip(py + 0.5, 0, f.shape[0] - 1).astype(int), np.clip(px + 0.5, 0, f.shape[1] - 1).astype(int)
            wx, wy = tx[i, j], ty[i, j]; s = np.where(wx * ux + wy * uy < 0, -1, 1); ux, uy = ux * 0.5 + wx * s * 0.5, uy * 0.5 + wy * s * 0.5
            total = total + np.minimum(line[i, j] / full, 3 * total / count); count += 1
    p = total / count; ok = p > least; x, y, p = x[ok], y[ok], p[ok]
    return x, y, off[y, x], nx[y, x], ny[y, x], p


# ---------- 水 ----------
def courses(v):
    """该画的河：每条是一串地面坐标；顺便给出河谷有多宽的一张图。"""
    ss = v.ss; most = np.interp(v.zoom, [1.7, 2.6, 3.7, 4.8, 6], [1, 3, 5, 6, 8]); out = []; m = np.zeros((v.H, v.W), np.uint8)
    for rank, line in v.rivers():
        if rank > most: continue
        x, y = line[:, 0], line[:, 1]; far = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
        if far[-1] < 5 * ss: continue
        t = np.linspace(0, far[-1], int(far[-1]) + 2); a, b = np.interp(t, far, x), np.interp(t, far, y)
        k = min(len(t) - 1, int(np.interp(v.zoom, [3.7, 5.4], [4, 8]) * ss)); w = np.hanning(2 * k + 3)[1:-1]; w /= w.sum()                                  # 把碎弯顺一顺，两头不动
        a, b = (np.convolve(np.concatenate([2 * q[0] - q[k:0:-1], q, 2 * q[-1] - q[-2:-k - 2:-1]]), w, "valid") for q in (a, b))
        ok = (a > -9) & (a < v.W + 9) & (b > -9) & (b < v.H + 9)
        if ok.any(): out.append((rank, a[ok], b[ok])); cv2.polylines(m, [np.round(np.column_stack([a, b]) * 8).astype(np.int32)], False, 255, int(3 * ss), cv2.LINE_AA, 3)
    return out, np.clip(cv2.GaussianBlur(m, (0, 0), 2.6 * ss).astype(np.float32) / 255 * 1.6, 0, 1)

def river_ink(p, streams):
    v, ss = p.v, p.ss; ink = np.zeros((p.high, p.cols), np.float32); wx, wy, push = v.noise(7, 31), v.noise(7, 32), v.noise(14, 33)
    for lo, hi, sigma in ((-9, 3, 0.75), (3, 6, 0.55), (6, 99, 0.42)):
        q = [(a, b) for r, a, b in streams if lo <= r < hi]
        if not q: continue
        a, b = (np.concatenate(z) for z in zip(*q)); a, b = a + p.at(wx, a, b) * 0.5 * ss, b + p.at(wy, a, b) * 0.5 * ss
        s = b - p.ease(p.rise, a.astype(np.float32), b.astype(np.float32)); xi, yi = np.floor(a + 0.5).astype(int), np.floor(s + 0.5).astype(int)
        ok = (xi >= 0) & (xi < p.cols) & (yi >= 0) & (yi < p.high) & (b >= 0) & (b < p.rows); ok[ok] = p.seen[yi[ok], xi[ok]] - b[ok] < 6 * ss
        ink += cv2.GaussianBlur(np.bincount(yi[ok] * p.cols + xi[ok], (1 + 0.18 * p.at(push, a, b))[ok], p.high * p.cols).astype(np.float32).reshape(p.high, p.cols), (0, 0), sigma * ss) * sigma * ss * 1.25
    return ink


def paint(v, dark=False, debug=None):
    ss, z = v.ss, v.zoom; at = lambda *a: float(np.interp(z, [1.7, 3.7, 5.4], a)); D = lambda a, i, j: cv2.Sobel(a, cv2.CV_32F, i, j, ksize=3) / 8
    # ---- 地形：归并、压出河谷、放大高低差 ----
    raw = v.height(0); H = gather(raw, at(3.6, 4.0, 3.4) * ss, at(420, 300, 220)); L = v.land(); base, _ = around(v, 26); near, relief, _, rough = around(v, 11, 5)
    streams, wet = courses(v)
    carve = 1 - at(0.1, 0.45, 0.45) * wet; hill = np.clip(H - base + 60, 0, None) * carve
    # 高低差分三层放大：高原台面抬一点，山脉整体再抬一点，山脉里一道道山岭抬得最多，这样大山是一重一重的，不是一堵墙
    tall, massif, crag = at(9, 16, 24), at(17, 17, 24), at(24, 40, 45); up = (H - near) * carve; up = up / (1 + np.abs(up) / 2000)
    big = np.maximum(relief, rough * 1.25) - 0.035 * near                          # 这一带起伏多大；高原本身垫得高，要扣掉一点
    great = smooth(big, at(150, 60, 50), at(950, 720, 430)); some = smooth(big, at(60, -20, -40), at(420, 300, 170))      # 大山 / 一般的山：高度和排线主要花在这两样上
    r = (near - base) / 2000 * massif + up / 1000 * crag * (0.35 + 0.35 * some + 0.5 * great); r = 0.5 * (r + np.sqrt(r * r + 16)) - 2       # 低于四周的地方收成平平的谷底，不往下陷
    rise = cv2.GaussianBlur((H / 6000 * tall + r) * ss, (0, 0), 1.5 * ss) * smooth(cv2.GaussianBlur(L, (0, 0), 1.2 * ss), 0.2, 0.9)
    p = Paper(v, rise * float(np.interp(z, EVEN[0], EVEN[1]))); see = p.see      # 明暗和笔触仍按没压过的坡度算，压低了也看得出是山
    gx, gy = D(rise, 1, 0), D(rise, 0, 1); steep = np.sqrt(gx * gx + gy * gy)
    lx, ly, lz = -0.74, -0.17, 0.66; light = (-gx * lx - gy * ly + lz) / np.sqrt(1 + steep * steep)
    slope = smooth(steep, 0.08, 0.32)
    shade = smooth(lz - light, 0.05, 0.60) * slope; glow = smooth(light - lz, 0.03, 0.24) * slope * (0.25 + 0.4 * some + 0.35 * great)
    # ---- 底色 ----
    P = v.picture(0); blank = (P.min(-1) > 249.5).astype(np.float32); w = 1.001 - blank          # 底图上的海是空白，别让它沾到岸上
    P = cv2.GaussianBlur(P * w[..., None], (0, 0), 5 * ss) / cv2.GaussianBlur(w, (0, 0), 5 * ss)[..., None]; keys, inks = np.stack([rgb(a) for a, _ in KEY]), np.stack([rgb(b) for _, b in KEY])
    small = cv2.resize(P, (v.W // 4, v.H // 4), interpolation=cv2.INTER_AREA)
    d = ((small[..., None, :] - keys) ** 2).sum(-1); w = np.exp(-(d - d.min(-1, keepdims=True)) / 90); w /= w.sum(-1, keepdims=True)
    C = cv2.resize((w @ inks).astype(np.float32), (v.W, v.H), interpolation=cv2.INTER_LINEAR)
    lat = v.lat(); north = np.abs(lat); lon = ((np.arange(v.W) + 0.5 + v.x0) / v.world * 360 - 180)[None].astype(np.float32)
    dry = smooth(H, 2500, 3700) * smooth(48 - north, 0, 8); C = mix(C, rgb("#eed7aa"), 0.88 * dry)
    C = mix(C, rgb("#f3efbe"), 0.18 * (1 - smooth(H, 40, 420)))                    # 平原浅，越高越暖
    C = mix(C, rgb("#dccb8e"), 0.55 * smooth(H, 900, 2600) * (1 - dry)); C = mix(C, rgb("#d9b184"), 0.5 * smooth(hill, 500, 1700) * smooth(steep, 0.1, 0.5))
    line = np.interp(lat, [-55, -42, -33, -20, 0, 25, 31, 37, 42, 46, 50, 57, 65, 75], [1300, 2300, 4300, 5000, 4900, 5200, 5250, 4600, 3800, 2450, 2450, 2000, 1500, 900]).astype(np.float32)
    top = H + at(0.7, 0.5, 0.5) * (v.peaks(1.6) - H) + v.noise(5, 5) * 90
    line = line - at(450, 100, 0) - 0.4 * np.clip(top - base - 600, 0, 2000)                         # 大山拖着冰川，雪线更低；高原上的小山包不积雪
    snow = smooth(top, line, line + 350) * smooth(top - near, at(450, 400, 300), at(800, 750, 650))
    cold = cv2.resize(smooth(small[..., 0] - small[..., 2], 6, 14) * smooth((small[..., 0] + small[..., 2]) / 2 - small[..., 1], -8, -2), (v.W, v.H)); snow = np.maximum(snow, cold * smooth(north, 58, 62))
    lake = smooth(cv2.GaussianBlur(v.lakes(), (0, 0), at(2.0, 1.2, 0.9) * ss), 0.42, 0.58)
    caspian = blank * ((lon > 46.5) & (lon < 55.5)) * ((lat > 36) & (lat < 47.8))  # 里海在海陆数据里被当成了陆地，按植被底图上的空白补回来
    if caspian.any(): lake = np.maximum(lake, smooth(cv2.GaussianBlur(caspian, (0, 0), 1.6 * ss), 0.42, 0.58))
    if debug is not None: debug.update(p=p, H=H, base=base, relief=relief, great=great, some=some, snow=snow, shade=shade, C=C, rise=rise)
    # ---- 笔的走向：平地顺手斜着涂，山坡顺着往下 ----
    inv = 1 / np.maximum(steep, 1e-4); dx, dy = -gx * inv, -gy * inv
    ang = np.float32(math.radians(124)) + v.noise(60, 6) * 0.16; hx, hy = np.cos(ang), np.sin(ang); flip = np.where(hx * dx + hy * dy < 0, -1, 1); k = smooth(steep, 0.12, 0.4)
    fx, fy = hx * flip * (1 - k) + dx * k, hy * flip * (1 - k) + dy * k; n = 1 / np.maximum(np.sqrt(fx * fx + fy * fy), 1e-3); fx, fy = fx * n, fy * n
    pace = lambda ux, uy: np.clip(1 / np.maximum(np.sqrt(ux * ux + (uy - gx * ux - gy * uy) ** 2), 1e-3), 0.12, 1.25)      # 换算成画面上的长度
    m = pace(fx, fy); fx, fy = fx * m, fy * m; m = pace(dx, dy); dx, dy = dx * m, dy * m
    mood = 1 + 0.16 * v.noise(34, 41) + 0.10 * v.noise(11, 42)                     # 手上的劲儿时大时小
    # ---- 一层层上色 ----
    x, y, ix, iy, *_ = p.seeds(3.0, 100); g = p.at(p.seen, x, y); size = (0.75 + 0.6 * rnd(ix, iy, 102)) * 2.1 * ss
    tx, ty = p.trace(x, g, fx, fy, size, 5); t = np.linspace(-1, 1, len(tx), dtype=np.float32)[:, None]
    hue = p.at(C, x, g); j = rnd(ix, iy, 103)[:, None] - 0.5; hue = np.clip(hue * (1 + 0.08 * j) + j * np.float32([[-8, 3, 9]]), 0, 255)
    press = (1 - np.abs(t) ** 3) * (0.55 + 0.6 * rnd(ix, iy, 104)) * (1 - 0.97 * p.at(snow, tx, ty)) * (0.8 + 0.4 * (p.at(L, tx, ty) > 0.5)) * (1 - p.at(lake, tx, ty)) * (1 - 0.6 * p.at(glow, tx, ty)) * p.at(mood, tx, ty)
    fill_d, fill_c = p.draw(tx, ty, press * 0.72, (ix, iy), hue, sigma=0.55)
    # ---- 山坡背光的一面排线 ----
    def hatch(cell, seed, tone, dirx, diry, close, far, length, sigma=0.42):
        x, y, ix, iy, cx, cy = p.seeds(cell, seed); g = p.at(p.seen, x, y); a = p.at(tone, x, g)
        ok = a > 0.06 + 0.05 * rnd(ix, iy, seed + 5); x, y, ix, iy, cx, cy, g, a = (q[ok] for q in (x, y, ix, iy, cx, cy, g, a))
        if len(x) < 2: return np.zeros((p.high, p.cols), np.float32)
        ux, uy = p.at(dirx, x, g), p.at(diry, x, g); sy = uy - p.at(gx, x, g) * ux - p.at(gy, x, g) * uy; m = 1 / np.maximum(np.sqrt(ux * ux + sy * sy), 1e-4)
        size = length * (0.7 + 0.6 * rnd(ix, iy, seed + 2)) * (0.7 + 0.5 * a) * ss
        keep = spaced(cx, cy, x, y, ux * m, sy * m, (far + (close - far) * a) * ss, size, rnd(ix, iy, seed + 3), int(length / cell) + 1)
        x, ix, iy, g, a, size = (q[keep] for q in (x, ix, iy, g, a, size))
        tx, ty = p.trace(x, g, dirx, diry, size / 12, 6); t = np.linspace(-1, 1, 13, dtype=np.float32)[:, None]
        press = smooth(t, -1.05, -0.6) * (1 - 0.75 * smooth(t, -0.1, 1)) * smooth(p.at(tone, tx, ty), 0.02, 0.3) * (0.75 + 0.5 * rnd(ix, iy, seed + 4)) * (p.at(L, tx, ty) > 0.4)
        return p.draw(tx, ty, press * 0.8, (ix, iy), shake=0.35, sigma=sigma)
    foot = 0.35 + 0.65 * smooth((H - near) / (relief + 120), -1.3, 0.3)             # 排线从山脊往下越来越疏，山脚留白，山才不像一道帘子
    tone = shade * (0.12 + 0.43 * some + 0.45 * great) * foot
    one = hatch(1.7, 200, tone, dx, dy, 2.5, 6.0, 15)
    c, s = math.cos(math.radians(58)), math.sin(math.radians(58)); ex, ey = -gx * inv * c + gy * inv * s, -gx * inv * s - gy * inv * c; m = pace(ex, ey)
    two = hatch(1.9, 300, smooth(tone, 0.55, 0.98), ex * m, ey * m, 3.2, 5.5, 11)
    lit = hatch(1.9, 400, smooth(-lx * gx / np.sqrt(1 + steep * steep), 0.04, 0.3) * slope * (0.4 * some + 0.6 * great) * foot, dx, dy, 2.7, 6, 13) if dark else hatch(2.4, 400, glow * 0.6, dx, dy, 3.6, 8, 11)
    flow = river_ink(p, streams)
    # ---- 山脊线 ----
    pen = np.zeros((p.high, p.cols), np.float32); wx, wy, lean = v.noise(5, 21), v.noise(5, 22), v.noise(9, 23)
    found = crests(rise, ss, 1.3, 0.028)
    if found:
        rx, ry, o, nx, ny, power = found; g, m = great[ry, rx], some[ry, rx]
        f = smooth(power, 0.028, 0.12) * (0.12 + 0.45 * m + 0.43 * g) * (1 + 0.9 * g * smooth(power, 0.10, 0.26)) * (1 - 0.45 * smooth(-lean[ry, rx], 0.4, 1.8))      # 主脊下笔重
        down = nx * (1 - gy[ry, rx]) + gx[ry, rx] * ny; f = f * (0.38 + 0.62 * np.abs(ny) / np.maximum(np.hypot(ny, down), 1e-4))      # 天际线重，顺坡往下的支脊轻，不然像一排梳子
        tri = np.linspace(-0.45, 0.45, 7, dtype=np.float32)[:, None]                # 每个点沿着脊拆成几小点，线才连得上
        f = f * np.clip(np.hypot(ny, nx + gx[ry, rx] * ny - gy[ry, rx] * nx), 0.15, 3) * (1 - smooth(np.hypot(nx, ny - gx[ry, rx] * nx - gy[ry, rx] * ny), 1.4, 2.4))      # 斜看时被拉长的地方多用墨、压扁的少用；陡坡中间的折角不算脊
        X1 = (rx + o * nx + wx[ry, rx] * 0.5 * ss - ny * tri).astype(np.float32).ravel(); Y1 = (ry + o * ny + nx * tri).astype(np.float32).ravel()
        S = Y1 - p.ease(p.rise, X1, Y1) + np.tile(wy[ry, rx], 7) * 0.35 * ss; xi, yi = np.floor(X1 + 0.5).astype(int), np.floor(S + 0.5).astype(int); f = np.tile(f / 7, 7)
        ok = (xi >= 0) & (xi < p.cols) & (yi >= 0) & (yi < p.high); ok[ok] = p.seen[yi[ok], xi[ok]] - Y1[ok] < 4 * ss
        pen = cv2.GaussianBlur(np.bincount(yi[ok] * p.cols + xi[ok], f[ok], p.high * p.cols).astype(np.float32).reshape(p.high, p.cols), (0, 0), 0.42 * ss)
    edge = cv2.GaussianBlur(smooth(p.jump - 1, 2.0 * ss, 9 * ss), (0, 0), 0.5 * ss) * 1.25      # 前山挡住后山的地方，轮廓描一笔
    # ---- 合到一起 ----
    grit = p.world(tooth(ss)); chalk = lambda d, gain, soft=0.5, bite=0.8: np.clip((d * gain - grit * bite) / soft, 0, 1)
    K = NIGHT if dark else DAY; ink = lambda n: rgb(K[n]); A = smooth(see(L), 0.4, 0.75); SN = see(snow)[..., None]
    paper = ink("paper") * (1 - SN) + ink("snow") * SN; G = see(glow)[..., None] * (1 - SN); LF = see(smooth(C[..., 1] - C[..., 2], -6, 26))[..., None]
    under, fc = see(C), fill_c
    if dark:                                                                        # 夜里换成深色纸：颜色调浓再压暗，山的亮面用奶白铅笔提出来
        rich = lambda q: np.clip(q + (q - q.mean(-1, keepdims=True)) * 0.75, 0, 255) * K["dim"] + ink("paper") * K["mist"]; under, fc = rich(under), rich(fc)
    out = paper * (1 - 0.62 * (1 - SN)) + under * 0.62 * (1 - SN)
    a = chalk(fill_d, 1.5)[..., None] * K["fill"]; out = out * (1 - a) + fc * a
    G = G * (1 - 0.35 * LF) * (0.35 + 0.65 * (1 - chalk(fill_d, 1.3)[..., None])) * K["glow"]; out = out * (1 - G) + (ink("sun") * (1 - LF) + ink("sunleaf") * LF) * G      # 亮面是笔缝里露出来的纸
    def lay(out, a, dry, leaf, cold):
        tone = (rgb(dry) * (1 - LF) + rgb(leaf) * LF) * (1 - SN) + rgb(cold) * SN; a = a[..., None]; return out * (1 - a) + out * tone / 255 * a
    if dark: a = (chalk(lit, 2.0, 0.8, 0.45) * 0.6)[..., None]; out = out * (1 - a) + (rgb("#dccba4") * (1 - SN) + rgb("#eef3fb") * SN) * a
    else: out = lay(out, chalk(lit, 1.5) * 0.45, "#dcb98f", "#b9c98e", "#cfd8ea")
    out = lay(out, (0.45 + 0.55 * chalk(fill_d, 1.5) + 0.3 * (0.5 - grit)) * see(shade * (0.08 + 0.48 * some + 0.44 * great) * (0.3 + 0.7 * foot)) * K["smudge"], "#cba587", "#b4c596", "#c0cde8")
    out = lay(out, chalk(one, 2.3, 0.8, 0.4) * K["hatch"], "#b58a69", "#93a36a", "#a6b7da")
    out = lay(out, chalk(two, 2.3, 0.8, 0.4) * K["cross"], "#a088b4", "#7d9fa6", "#a0a6d6")
    pond = see(lake); shore = np.clip(cv2.GaussianBlur(pond, (0, 0), 0.9 * ss) * (1 - pond) * 3.2 + pond * (1 - cv2.GaussianBlur(pond, (0, 0), 1.2 * ss)) * 1.2, 0, 1)
    a = (pond * (0.80 + 0.16 * np.clip(1 + p.world(ripple(ss)), 0, 1.6)))[..., None]; out = out * (1 - a) + ink("lake") * a
    flow = flow * (1 - pond); a = (np.maximum(np.clip(flow * 1.5 * (0.8 + 0.4 * (1 - grit)), 0, 1), shore * 0.7) * 0.85)[..., None]; out = out * (1 - a) + ink("river") * a
    a = (np.maximum(np.clip(pen * 1.7, 0, 1), np.clip(edge * 1.3, 0, 1)) * (0.75 + 0.25 * (1 - grit)))[..., None] * K["pen"]; out = out * (1 - a) + ink("line") * a
    if debug is not None: debug.update(pen=pen, one=one, edge=edge)
    return v.finish(np.dstack([np.clip(out, 0, 255), np.maximum(A, edge * 0.8) * 255]))


VIEWS = dict(world=(70, 25, 1.7), china=(100, 34, 3.7), euro=(11, 46, 4.2), east=(112, 30, 5.4), west=(88, 33, 4.8), andes=(-66, -22, 3.4))
def flat(img, sea="#bfe3f2"):
    a = img[..., 3:].astype(np.float32) / 255; return np.clip(img[..., :3] * a + rgb(sea) * (1 - a), 0, 255).astype(np.uint8)
if __name__ == "__main__":
    import time
    here = Path(__file__).resolve().parent; dark = "dark" in sys.argv; out = here / "dark" if dark else here; out.mkdir(exist_ok=True)
    (out / "views.json").write_text(json.dumps({n: dict(lon=a, lat=b, zoom=z, image=f"{n}.png") for n, (a, b, z) in VIEWS.items() if not dark or n in ("china", "world")}))
    for n in [a for a in sys.argv[1:] if a in VIEWS] or (("china", "world") if dark else VIEWS):
        t = time.time(); img = paint(View(*VIEWS[n], 1000, 760, pad=PAD, reach=REACH), dark=dark); print(n, round(time.time() - t, 1), flush=True)
        cv2.imwrite(str(out / f"{n}.png"), img)
