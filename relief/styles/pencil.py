"""彩色铅笔画的地形（C 版）：真实高程斜着看过去，先归整成看得清的山，再一层层排线上色。

    paint(View(经度, 纬度, 级别, 宽, 高, pad=PAD, reach=REACH), dark=False) -> BGRA，海是透明的

1. shape()    山的形状。抬多高只由 LAW 定，跟着地图一起缩放；明暗另用一套坡度，矮山也看得出有山顶、有亮面暗面。
2. colours()  底色：植被、草坡、裸岩、雪、冰川、湖。交界处顺着山坡拉成一条条的，不是一块块的斑。
3. draft()    和白天黑夜无关的笔画：平涂的短笔、背光面和受光面的排线、山脊的钢笔线、河。同一个 View 先后画白天和夜里只算一次。
4. paint()    上色。白天是白纸彩铅，夜里是深色纸上的彩铅。
所有随机数、噪声和纸纹都钉在世界坐标上，滤镜半径都收在 PAD/REACH 里，大范围的平均另取一张宽图来算，图块分开画也接得上。
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from view import *
cv2.setNumThreads(3)
LAW = [3, 4, 5, 6, 7, 8], [14, 10, 7.5, 5.5, 4, 2.8]      # 每一级把真实高度放大几倍。放大一级，地面宽一倍，山在屏幕上高 1.4～1.5 倍
PAD, REACH = 64, 100         # 画面外要多画多少屏幕像素；REACH 是下方再多取的地面，因为山会往上伸
SPY = None                   # 量高度用：给一个 dict，draft 会把抬起的像素和高度放进去

rgb = lambda s: np.array([int(s[i:i + 2], 16) for i in (5, 3, 1)], np.float32)
def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
mix1 = lambda a, b, t: a + (b - a) * t
mix = lambda a, b, t: a + (b - a) * t[..., None]
blur = lambda a, s: cv2.GaussianBlur(a, (0, 0), s)
def wash(a, s):
    """抹得很开时先缩到四分之一再抹，快得多，结果几乎一样。"""
    return cv2.resize(blur(cv2.resize(a, (a.shape[1] // 4, a.shape[0] // 4), interpolation=cv2.INTER_AREA), s / 4), a.shape[::-1], interpolation=cv2.INTER_LINEAR)
slope_of = lambda a: (cv2.Sobel(a, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(a, cv2.CV_32F, 0, 1, ksize=3) / 8)

# 真实植被底图上的颜色 → 铅笔盒里的颜色（白天、夜里）
KEY = [("#f1ebd4", "#f7dc98", "#5b554c"), ("#ecdcca", "#f5d294", "#5d5349"), ("#e0d5b5", "#ecda9a", "#575448"), ("#ded0c3", "#efd0a0", "#595149"), ("#d4c4b6", "#ebcb9e", "#574f49"),
       ("#d6d3b5", "#e2d596", "#4f5547"), ("#e6e8b5", "#dee49a", "#4a5949"), ("#cbd5ab", "#cbde92", "#435849"), ("#b9cfa6", "#b7da8d", "#3d5749"), ("#a7c1a0", "#a9d186", "#385349"),
       ("#96c197", "#a0cc86", "#345048"), ("#8cbc92", "#99c883", "#314d47"), ("#b1cab3", "#b2d49c", "#3c564e"), ("#dcdbd1", "#dde2c4", "#4e5a57"), ("#cccfcf", "#d0dcbe", "#485857"),
       ("#d8d8d9", "#dfe4d2", "#55626a"), ("#e5e9f3", "#fbfcfb", "#a9b8d3")]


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

def ranked(n):
    order = np.empty(n.size, np.float32); order[np.argsort(n, axis=None)] = np.linspace(0, 1, n.size, dtype=np.float32)
    return order.reshape(n.shape)

@functools.cache
def tooth(ss):
    """纸的凹凸，0 到 1 均匀分布：先被铅笔碰到的是高处。"""
    n = texture(11, 0.62 * ss, 0.62 * ss) * 0.8 + texture(12, 1.5 * ss, 1.5 * ss) * 0.45
    return ranked(n)

@functools.cache
def ripple(ss): return texture(51, 5 * ss, 0.6 * ss)          # 湖面用的横着涂的笔触
@functools.cache
def tremble(): return texture(77, 0.5, 0.5, 1024).ravel()      # 手抖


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
    def trace(self, x, y, dx, dy, half, step):
        """从地面上的点出发，顺着方向场往两头走。half 是每一笔自己的步长。"""
        out = []
        for sign in (-1, 1):
            px, py, side = x, y, []
            for _ in range(step):
                ux, uy = self.at(dx, px, py), self.at(dy, px, py); px, py = px + sign * ux * half, py + sign * uy * half; side.append((px, py))
            out.append(side)
        pts = out[0][::-1] + [(x, y)] + out[1]
        return np.stack([p[0] for p in pts]), np.stack([p[1] for p in pts])
    def draw(self, x, y, weight, ids, shake=0.5, dense=3, sigma=0.5, extra=None):
        """把一批折线画上去。weight 是每个折点的用力大小；extra 是每一笔自己的一个数（换笔），有就一并给出它在画面上的平均。"""
        k = len(x); t = np.linspace(0, k - 1, (k - 1) * dense + 1); i = np.minimum(t.astype(int), k - 2); f = (t - i).astype(np.float32)[:, None]
        X, Y, P = (a[i] * (1 - f) + a[i + 1] * f for a in (x, y, weight)); S = Y - self.ease(self.rise, X, Y)
        gone = np.hypot(np.diff(X, axis=0), np.diff(S, axis=0)); P = P * np.clip(np.vstack([gone, gone[-1:]]), 0, 4)       # 用力按走过的长度算，陡坡上拉长的笔画不会断成点
        table = tremble(); h = (rnd(ids[0], ids[1], 91) * 1048575).astype(np.int64)[None] + np.arange(len(t))[:, None] * 7919
        X = X + table[h & 1048575] * shake; S = S + table[(h * 31 + 17) & 1048575] * shake
        xi, yi = np.floor(X + 0.5).astype(np.int32), np.floor(S + 0.5).astype(np.int32)
        ok = (xi >= 0) & (xi < self.cols) & (yi >= 0) & (yi < self.high) & (P > 0.01)
        near = np.zeros_like(ok); near[ok] = self.seen[yi[ok], xi[ok]] - Y[ok] < 5 * self.ss                             # 被前面的山挡住的不画
        flat = yi[near].astype(np.int64) * self.cols + xi[near]; w = P[near]
        lay = lambda q: blur(np.bincount(flat, q, self.high * self.cols).astype(np.float32).reshape(self.high, self.cols), sigma * self.ss); d = lay(w)
        return d if extra is None else (d, lay(w * np.broadcast_to(extra[None], X.shape)[near]) / np.maximum(d, 1e-4))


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


# ---------- 山的形状 ----------
def gather(H, s, k):
    """归并：靠近山脊的取附近的高处，靠近山谷的取附近的低处，主脊主谷反而更清楚。"""
    m = blur(H, s * 1.8); e = np.exp(np.clip((H - m) / k, -20, 20))
    up, dn = m + k * np.log(blur(e, s)), m - k * np.log(blur(1 / e, s))
    w = smooth((blur(H, s * 0.6) - dn) / np.maximum(up - dn, 1), 0.15, 0.85)
    return blur(dn + (up - dn) * w, s * 0.35)

@functools.cache
def blades(along, across, side, n=8):
    r = int(math.ceil(along * 2.5)); y, x = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32); out = []
    for i in range(n):
        t = math.pi * i / n; u, w = x * math.cos(t) + y * math.sin(t), -x * math.sin(t) + y * math.cos(t)
        a, b = (np.exp(-0.5 * (u * u / along ** 2 + w * w / c ** 2)) for c in (across, side)); out.append((t, a / a.sum() - b / b.sum()))
    return out

def chain(T, ss):
    """缩得小的时候，一串山头连成一条主脊：拿长条尺顺着各个方向量，取最像山脊的那个方向，加高一点。"""
    h, w = T.shape; t = cv2.resize(T, (w // ss, h // ss), interpolation=cv2.INTER_AREA)
    e = np.maximum.reduce([cv2.filter2D(t, cv2.CV_32F, b, borderType=cv2.BORDER_REPLICATE) for _, b in blades(9.0, 1.7, 5.5, 12)])
    return cv2.resize(np.clip(e, 0, None), (w, h), interpolation=cv2.INTER_CUBIC)

class Wide:
    """四个屏幕像素一格的粗图，四周留得很宽，大半径的平均在这上面算，图块边上不会露馅。"""
    def __init__(self, v, q=4, grow=64):
        n = (v.x0 / v.ss / q, v.y0 / v.ss / q); u = View.__new__(View); u.world, u.ss, u.zoom = v.world / v.ss / q, 1, v.zoom
        u.x0, u.y0 = math.floor(n[0]) - grow, math.floor(n[1]) - grow; u.W, u.H = math.ceil(v.W / v.ss / q) + 2 * grow + 2, math.ceil(v.H / v.ss / q) + 2 * grow + 2
        self.u, self.q = u, q; self.x, self.y = np.meshgrid(((np.arange(v.W) + 0.5) / v.ss / q + n[0] - u.x0 - 0.5).astype(np.float32), ((np.arange(v.H) + 0.5) / v.ss / q + n[1] - u.y0 - 0.5).astype(np.float32))
        self.H = np.clip(u._take("high", 0), 0, None)
    def back(self, a, how=cv2.INTER_CUBIC): return cv2.remap(a.astype(np.float32), self.x, self.y, how)
    def mean(self, s): return blur(self.H, s / self.q)
    def rough(self, s): m = self.mean(s); return np.sqrt(np.clip(blur(self.H * self.H, s / self.q) - m * m, 0, None))

def summits(T, tall, ss, size):
    """孤零零的山尖（火山多是这样）：四面八方都往下掉。返回位置和有多像，另给三张图：离山尖多近、山尖多高、山脚多高。"""
    f = blur(T, 1.3 * size * ss); r = int(6 * size * ss); y, x = np.nonzero((f >= cv2.dilate(f, np.ones((2 * r + 1, 2 * r + 1), np.uint8))) & (f > 300))
    d = 9 * size ** 0.7 * ss; t = np.arange(12) * math.pi / 6; at = lambda k: f[np.clip(y[:, None] + np.sin(t) * d * k + 0.5, 0, f.shape[0] - 1).astype(int), np.clip(x[:, None] + np.cos(t) * d * k + 0.5, 0, f.shape[1] - 1).astype(int)]
    drop = np.sort(f[y, x][:, None] - at(1), 1); px = tall[y, 0] / ss; c = smooth(drop[:, :3].mean(1) * px, 1.6, 4.5) * smooth(drop.mean(1), 350, 800); foot = at(1.9).mean(1); ok = c > 0.05; y, x, c, foot = y[ok], x[ok], c[ok], foot[ok]; s = 7.5 * size ** 0.7 * ss
    def stamp(q): m = np.zeros_like(T); m[y, x] = q; return wash(m, s) * 2 * math.pi * s * s
    m = stamp(c); n = np.maximum(m, 1e-3); return (x, y, c), smooth(m, 0.10, 0.45), stamp(c * f[y, x]) / n, stamp(c * foot) / n

def shape(v, wet):
    ss, z = v.ss, v.zoom; at = lambda *a: float(np.interp(z, [3, 4, 5, 6, 7, 8], a)); lat = v.lat(); north = np.abs(lat); L = v.land(); w = Wide(v); size = at(1, 1, 1, 1.2, 1.6, 2.3)      # 山画多大：高程数据的粗细有限，放得很大时山也跟着大
    base, near, rough = w.back(w.mean(44)), w.back(w.mean(11 * size)), np.maximum(w.back(w.rough(11 * size)), 0)
    raw = v.height(0); T = gather(raw, at(3.0, 3.3, 3.4, 3.9, 4.9, 6.8) * ss, at(380, 310, 250, 210, 170, 140))
    T = T + at(0.45, 0.40, 0.30, 0.30, 0.45, 0.55) * (blur(0.6 * raw + 0.4 * v.peaks(0), at(1, 1, 1, 1, 1.25, 1.7) * ss) - T)      # 归并时削掉的山尖补回一些
    k = at(0.6, 0.4, 0.2, 0, 0, 0)
    if k > 0: T = T + k * np.minimum(chain(T, ss), 900)
    m = blur(T, 3.2 * size * ss); T = m + (T - m) * (0.45 + 0.85 * smooth((m - near) / (rough + 60), -0.9, 0.9)) + 0.35 * np.clip(m - near, 0, 600)      # 分出主次：长在大山身上的山头更大，洼地里的小包收小，不然满眼一样大
    T = np.maximum(T - 0.4 * wet * np.clip(T - near + 150, 0, 900), 0)                    # 大河两边让出河谷
    tall = (np.interp(z, *LAW) * v.world / 40075016 / np.cos(np.radians(np.minimum(north, 72)))).astype(np.float32)       # 一米高画成多少个内部像素
    # ---- 抬多高：真实高度 × 倍数，所有地方一个尺子。山头比四周（只算陆地，不然海岛会高出一截）多抬一点，才数得出一座座；
    # 缩小时整片山地的底座少抬一点，山脊才不会盖到北边山谷里的城市 ----
    up = T - near; k = np.clip(w.u.land(), 0, 1); own = T - w.back(w.mean(11 * size) / np.maximum(blur(k, 11 * size / w.q), 0.3)); a, b, c = at(0.78, 0.83, 0.71, 0.65, 0.64, 0.66), at(0.5, 0.5, 0.3, 0.15, 0, 0), at(0.5, 0.6, 1.25, 1.6, 1.7, 1.8)
    r = (a * T - b * np.minimum(base, 1200) + c * own / (1 + np.abs(own) / 2500)) * tall / ss; r = 0.5 * (r + np.sqrt(r * r + 1.5)); rise = blur(r * ss, 0.8 * ss) * smooth(blur(L, 1.2 * ss), 0.2, 0.9)
    # ---- 明暗：另用一套坡度，低矮的山也调到看得清 ----
    fine = w.H - w.mean(8 * size); fine = w.back(np.sqrt(blur(fine * fine, 15 * size / w.q)))                 # 只看山岭本身的起伏，不算整块高原的大台阶
    amp = (0.35 * rough + 1.05 * fine) * tall / ss; gain = np.clip((2.4 / (amp + 0.35)) ** 0.42, 0.6, 1.7); lift_ = tall * at(4.2, 4.2, 4.6, 5.0, 5.4, 6.0) * gain
    big = rough * 1.25 - 0.045 * near; lo = [1.7, 3.7, 5.4, 8]; f = lambda *a: float(np.interp(z, lo, a)); great = smooth(big, f(150, 60, 50, 90), f(950, 720, 430, 480)); firm = smooth(big, f(40, 5, 5, 45), f(420, 330, 230, 290))      # 大山 / 一般的山
    k = at(0, 0, 0.3, 1, 1, 1); low = smooth(big + 0.045 * k * np.minimum(near, 2200), f(40, 5, 5, 45) * (1 - 0.4 * k), f(420, 330, 230, 290) * (1 - 0.38 * k)); some = np.maximum(firm, low)      # 放大以后丘陵也要有：起点放低，不因为长在高原上就扣分。它们只画亮面和几笔短线，不加深绿
    tops = v.peaks(1.0); lone = smooth(tops, 5550, 5900) * smooth(tops - near, 280, 580) * smooth(base, 4200, 4600) * smooth(lat, 28, 29.5); lone = smooth(blur(lone, 3.0 * ss), 0.04, 0.24); firm, some = np.maximum(firm, 0.85 * lone), np.maximum(some, 0.9 * lone)      # 青藏高原腹地零星的雪山
    ax, ay = slope_of(blur(T, 1.2 * ss)); sx, sy = ax * lift_, ay * lift_; steep = np.sqrt(sx * sx + sy * sy); bx, by = slope_of(blur(T, 3.6 * size * ss)); bx, by = bx * lift_, by * lift_; mass = np.sqrt(bx * bx + by * by)
    tip, cone, crown, skirt = summits(T, tall, ss, size); inv = 1 / np.maximum(steep, 0.05); fall = 0.8 * comb(v.noise(2.4, 8), sx * inv, sy * inv, 1.6 * ss * size ** 0.5) + 0.5 * v.noise(9, 7)      # fall 是顺坡的毛边
    # 两盏灯：一座座山头用左边来的光，左右两面一亮一暗，山头才数得清；整条山脉另用左上来的光淡淡铺一层，远看才连成一条。
    # 遇到和光平行的山脉就把第二盏灯偏一点，让每条山脉都有受光面和背光面（老派地图匠人的做法）
    ma, mb = slope_of(blur(w.H, 5 * size / w.q)); s = 13 * size / w.q; xx, yy, xy = blur(ma * ma, s), blur(mb * mb, s), blur(ma * mb, s); turn = 0.5 * np.arctan2(2 * xy, xx - yy); sure = np.sqrt((xx - yy) ** 2 + 4 * xy * xy) / (xx + yy + 1e-3)
    LX, LY = -0.62, -0.78; ca, sa = np.cos(turn), np.sin(turn); dot = ca * LX + sa * LY; k = 0.6 * smooth(sure, 0.1, 0.6) * smooth(np.abs(dot), 0.03, 0.3); ca, sa = LX * (1 - k) + ca * np.sign(dot) * k, LY * (1 - k) + sa * np.sign(dot) * k; lx, ly = w.back(ca), w.back(sa)
    lz = 0.65; k = 0.76 / np.maximum(np.sqrt(lx * lx + ly * ly), 1e-3); lx, ly = lx * k, ly * k; light = (sx * (0.72 + 0.23 * cone) + sy * (0.24 - 0.20 * cone) + lz) / np.sqrt(1 + steep * steep) - lz; far = (-bx * lx - by * ly + lz) / np.sqrt(1 + mass * mass) - lz
    part = np.clip(up / (rough * 1.3 + 60), -1.5, 1.8); foot = 0.12 + 0.88 * smooth(part + 0.22 * fall, -1.05, 0.5)          # 在这座山上的什么高度：排线往下越来越疏，山脚留白，下缘参差
    body = smooth(steep, 0.12, 0.60) * (0.08 + 0.92 * some); shade = smooth(-light - 0.25 * np.clip(far, -0.5, 0.2), 0.05, 0.62) * body * (0.32 + 0.34 * firm + 0.44 * great) * (0.5 + 0.5 * firm / np.maximum(some, 1e-3)); glow = smooth(light, 0.02, 0.27) * body * (0.72 + 0.28 * great)
    # 又长又陡的一整面坡：按坡上自己的支脊和沟来画，支脊顶上留纸，沟里加重，不然是一块地毯
    # 山前又平又斜的冲积扇没有自己的起伏，只是地面在往下倾，不能当成山坡涂黑
    s = min(5.5 * size, 9) * ss; m = wash(T, s); nub = T - m; own2 = wash(nub * nub, 1.6 * s); gx, gy = slope_of(m); bump = np.sqrt(own2) * tall / ss; rug = np.maximum(smooth(bump, 0.45, 1.1), smooth(bump / (np.sqrt(gx * gx + gy * gy) * tall * s / ss + 0.3), 0.20, 0.50)); rug = np.maximum(np.maximum(rug, cone), lone)
    nub = nub / np.sqrt(own2 + (0.30 * ss / tall) ** 2 + 400); shade = shade * (0.10 + 0.90 * rug); wide = smooth(wash(shade, min(9 * size ** 0.6, 10) * ss), 0.36, 0.62) * (1 - 0.6 * smooth(bump, 1.4, 2.6)) * (1 - 0.8 * cone)
    side = ((sy - by) * bx - (sx - bx) * by) / np.maximum(mass, 0.05); spur = nub + 0.9 * np.clip(side / 0.35, -1, 1) * smooth(mass, 0.1, 0.4)
    shade = shade * (1 - wide * 0.70 * smooth(spur, -0.35, 1.15)); glow = np.maximum(glow, 0.55 * wide * smooth(spur, 0.5, 1.7) * body)
    glow = glow * (0.30 + 0.70 * smooth(part, -0.7, 0.5)) * (0.15 + 0.85 * np.maximum(smooth(steep, 0.18, 0.5), 0.7 * smooth(part, 0.2, 0.9)))                                # 光落在山头上，山脚的缓坡不抢眼
    veil = smooth(-far, 0.04, 0.55) * smooth(mass, 0.05, 0.35) * some * (0.5 + 0.5 * great) * smooth(part, -0.9, 0.1) * at(0.60, 0.50, 0.3, 0.3, 0.3, 0.3); shade = np.clip(shade * at(1.30, 1.22, 1.12, 1.15, 1.15, 1.1), 0, 1)
    return dict(at=at, size=size, w=w, T=T, L=L, lat=lat, north=north, base=base, near=near, rise=rise, own=own, great=great, some=some, steep=steep, sx=sx, sy=sy, veil=veil, wide=wide, tip=tip, cone=cone, crown=crown, skirt=skirt, fall=fall, firm=firm, tops=tops, lone=lone, shade=shade, glow=glow, body=body, foot=foot, part=part, form=T * lift_)

def crests(rise, ss, sigma, least, long=9, loop=16):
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
    m = cv2.dilate(on.astype(np.uint8), np.ones((2 * ss + 1, 2 * ss + 1), np.uint8)); rings, kin = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    for i, c in enumerate(rings):                                                         # 绕成小圈的只留上半边，不然像一个个小坑
        if kin[0, i, 3] >= 0 and len(c) > 3 * ss:
            (a0, b0), (a1, b1) = c[:, 0].min(0), c[:, 0].max(0)
            if a1 - a0 < loop * ss and b1 - b0 < loop * ss: on[max(0, (b0 + b1 + 1) // 2 + 1):b1 + 3, max(0, a0 - 2):a1 + 3] = False
    keep = on[y, x]; x, y = x[keep], y[keep]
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

def comb(n, dx, dy, reach, steps=2):
    """把噪声顺着山坡拉长：雪、岩石和草坡的边就成了一道道往下淌的，不是一圈圈的斑。"""
    x, y = np.meshgrid(np.arange(n.shape[1], dtype=np.float32), np.arange(n.shape[0], dtype=np.float32)); out = n.copy()
    for k in range(1, steps + 1):
        for s in (-1, 1): out += cv2.remap(n, x + dx * (s * k * reach), y + dy * (s * k * reach), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out / (2 * steps + 1) ** 0.6

# 底图上带着山影，荒漠边上的背光坡发绿：从南到北的纬度、西边界、东边界、改成什么颜色
DRY = [([35.2, 35.8, 36.5, 37, 38, 39, 41, 42], [-118.0, -118.05, -118.3, -118.6, -119.35, -119.9, -120.2, -120.4], [-114] * 8, "#ecd3a0"),          # 内华达山以东
       ([41.6, 42.4, 43.1, 43.35, 43.6, 43.85], [86.5, 87.2, 87.6, 87.8, 87.9, 88.0], [97, 97, 97, 92.5, 90.3, 88.6], "#ecd5a0"),                              # 天山博格达南坡、吐鲁番
       ([8.6, 9.2, 10, 11, 12, 13, 14, 15.5], [39.7, 39.75, 39.75, 39.6, 39.5, 39.55, 39.45, 39.0], [40.6, 41, 41.2, 41.3, 41.3, 41.3, 41, 40], "#e4d79c"),
       ([26.5, 27.2, 30, 32, 34, 35.2, 35.75, 36.0, 36.25], [55.5, 54.6, 54.0, 53.5, 51, 50, 50, 50.4, 53.9], [62, 62, 61.5, 61, 60, 56, 55.0, 53.6, 54.5], "#ebd4a0")]      # 埃塞俄比亚东侧陡坡

def colours(v, g):
    """底色：植被的颜色抹匀，越放大抹得越开；山上按高度换成草坡、裸岩；雪；湖。"""
    ss, at, w, T, lat, north, some, great = v.ss, g["at"], g["w"], g["T"], g["lat"], g["north"], g["some"], g["great"]; u = w.u; P = raw = u._take("pic", 1); blank = (P.min(-1) > 249.5).astype(np.float32)          # 底图上的海是空白
    s = 1.4 / w.q; k = np.clip(1.0001 - blank, 0, 1); white = blur(raw[..., 2] * k, s) / np.maximum(blur(k, s), 1e-6)      # 冰雪在底图上是白的，冻土发灰
    s = at(5, 5, 7, 12, 22, 34) / w.q; k = np.clip(1.0001 - blank, 0, 1); P = blur(P * k[..., None], s) / np.maximum(blur(k, s), 1e-6)[..., None]; ulat = np.abs(u.lat())
    # 底图上带着山影，背光的荒坡会暗得像树林。认颜色时主要看偏绿还是偏黄，明暗只算一小半
    hue = np.float32([[0.45, 0.9, -0.6], [0.45, 0, 1.2], [0.45, -0.9, -0.6]]); keys = np.stack([rgb(a) for a, _, _ in KEY]) @ hue; d = (((P @ hue)[..., None, :] - keys) ** 2).sum(-1); d[..., -4:] += (900 * np.clip((54 - ulat) / 6, 0, 1))[..., None]                 # 灰白只留给高纬度
    k = np.exp(-(d - d.min(-1, keepdims=True)) / 70); k = (k / k.sum(-1, keepdims=True)).astype(np.float32); day, night = (k @ np.stack([rgb(t[i]) for t in KEY]) for i in (1, 2))
    ulon = ((np.arange(u.W) + 0.5 + u.x0) / u.world * 360 - 180)[None]
    k = np.interp(u.lat(), [-32, -31, -20, -17, -15, -12, -8, -4, -3], [-999, -70.3, -69.2, -70.4, -73.4, -76, -78.4, -80, -999]); k = smooth(k - ulon, -0.5, 0.3).astype(np.float32); k = np.maximum(k, 0.85 * smooth(u.lat(), -39, -37) * smooth(-u.lat(), 28, 29.5) * smooth(ulon, -70.5, -69.8) * smooth(-ulon, 66, 67.5)).astype(np.float32); day, night = mix(day, rgb("#f3d49c"), k), mix(night, rgb("#595149"), k)      # 安第斯山西坡、门多萨一带是荒漠，底图上却发绿
    k = (smooth(ulon, 119, 120) * smooth(149 - ulon, 0, 1) * smooth(u.lat(), 20, 21) * smooth(46 - u.lat(), 0, 1) * (1 - smooth(day[..., 1] - day[..., 2], 0, 22))).astype(np.float32); day, night = mix(day, rgb("#cbde92"), k), mix(night, rgb("#435849"), k)              # 台湾、日本沿海在底图上有几块发黄发红的斑，都是绿的才对
    for la, west, east, tone in DRY:
        q = u.lat(); k = 0.9 * smooth(ulon - np.interp(q, la, west), -0.15, 0.3) * smooth(np.interp(q, la, east) - ulon, -0.2, 0.5) * smooth(q, la[0], la[0] + 0.5) * smooth(la[-1] - q, 0, 0.4) * smooth(day[..., 1] - day[..., 2], -12, 12); k = k.astype(np.float32); day, night = mix(day, rgb(tone), k), mix(night, rgb("#575448"), k)
    leaf = smooth(day[..., 1] - day[..., 2], -4, 26); k = np.clip(1.0001 - blank, 0, 1); s = float(np.clip(45000 / 40075016 * v.world / ss, 4, 60)) / w.q
    k = 0.85 * leaf * (1 - smooth(blur(leaf * k, s) / np.maximum(blur(k, s), 1e-6), 0.18, 0.45)) * smooth(56 - ulat, 0, 5); day, night = mix(day, rgb("#ecd9a2"), k), mix(night, rgb("#575448"), k); leaf = w.back(leaf * (1 - k))      # 荒漠里孤零零几块绿也是山影造成的，去掉
    cold = w.back(smooth(P[..., 0] - P[..., 2], 6, 14) * smooth((P[..., 0] + P[..., 2]) / 2 - P[..., 1], -8, -2)); day, night = (w.back(a, cv2.INTER_LINEAR) for a in (day, night))
    fall = g["fall"]
    dry = smooth(T, 2600, 3800) * smooth(47 - north, 0, 8) * (1 - 0.6 * leaf * smooth(4300 - T, 0, 600)); day, night = mix(day, rgb("#f0d9ac"), 0.88 * dry), mix(night, rgb("#544d4c"), 0.85 * dry)
    chill = smooth(north, 53, 61) * (1 - leaf); k = smooth(T, 60, 750)[..., None]; day, night = mix(day, rgb("#c8df9e") * (1 - k) + rgb("#d5dfc6") * k, 0.68 * chill), mix(night, rgb("#4b5a58"), 0.6 * chill); leaf = np.maximum(leaf, 0.7 * smooth(north, 53, 61))      # 高纬度的冻原是灰绿的，不是沙漠
    lon = ((np.arange(v.W) + 0.5 + v.x0) / v.world * 360 - 180)[None].astype(np.float32); isle = leaf * smooth(lat, 20, 22) * smooth(46 - lat, 0, 3) * ((lon > 119.5) & (lon < 149))      # 台湾、日本又湿又多雪：树线低，日本的雪线也低
    trees = np.interp(np.abs(lat), [24, 28, 32, 38, 46, 55, 65, 75], [3300, 3500, 3300, 2700, 1850, 1200, 500, 0]).astype(np.float32) - at(450, 400, 350, 250, 100, 0) - 700 * isle; bare = smooth(T + fall * 170, trees - 500, trees + 800) * some * smooth(74 - north, 0, 8)
    k = np.maximum(g["crown"] - g["skirt"], 1); bare = np.maximum(bare, g["cone"] * smooth(k, 1000, 1700) * smooth(T + fall * 110, g["crown"] - 0.62 * k, g["crown"] - 0.22 * k) * smooth(56 - north, 0, 6))      # 孤立的火山，上面三分之一是褐色的石头
    day = mix(day, rgb("#f3efbe"), 0.18 * (1 - smooth(T, 40, 420)))                    # 平原浅，越高越暖
    k = 0.55 * some * leaf * (0.35 + 0.65 * smooth(g["steep"], 0.15, 0.45)) * (1 - smooth(T, trees - 1500, trees - 300)); day, night = mix(day, rgb("#aad28c"), k), mix(night, rgb("#375348"), k)      # 山坡上多是林子，绿得清爽一点
    warm = (0.40 * smooth(T + fall * 170, trees - 1900, trees - 500) + at(0.2, 0.2, 0.2, 0.3, 0.4, 0.4) * smooth(T, 600, 2200) + at(0.2, 0.25, 0.5, 0.6, 0.75, 0.75) * smooth(g["part"] + 0.18 * fall, 0.0, 1.2)) * some * some * leaf * (1 - bare); day, night = mix(day, rgb("#efddaa"), np.clip(warm, 0, 0.72)), mix(night, rgb("#4d5a4b"), np.clip(warm, 0, 0.72))      # 林子往上是金黄的草坡，再往上才是石头
    k = smooth(north, 53, 61)[..., None]; day, night = (a + (r * (1 - k) + s * k - a) * 0.75 * bare[..., None] for a, r, s in ((day, rgb("#e8cc9c"), rgb("#dfdcc2")), (night, rgb("#5c5452"), rgb("#535d62")))); leaf = leaf * (1 - bare * (1 - 0.55 * k[..., 0])) * (1 - 0.9 * dry)
    # ---- 雪：落在山头和山坡上，下边顺坡化开 ----
    line = np.interp(lat, [-55, -42, -36, -33, -30, -26, -18, -11, 0, 25, 31, 37, 42, 46, 50, 57, 65, 75], [900, 1900, 3050, 4150, 5000, 5450, 5150, 4750, 4500, 4750, 5000, 4400, 3450, 2650, 2300, 1700, 1100, 600]).astype(np.float32)
    k = at(3950, 4150, 4250, 4300, 4300, 4300); line = line + 1000 * smooth(g["base"], k, k + 500) * smooth(lat, -5, 5) * (1 - 0.42 * smooth(g["tops"], 5500, 5900)) - 480 * smooth(lat, -6, -5) * smooth(3 - lat, 0, 1) * ((lon > 28) & (lon < 40)) - 1950 * isle * smooth(lat, 33, 35) * (lon > 131)      # 高原腹地干，雪少
    top = 0.5 * T + 0.5 * v.peaks(1.6) + 0.5 * (T - blur(T, 3.5 * g["size"] * ss)) + fall * 90; over = top - line + at(330, 330, 300, 220, 120, 30); own = top - g["near"]
    snow = smooth(over, -60, 330) * smooth(own + 0.35 * np.clip(over - 300, 0, 1500) * great, at(320, 290, 240, 170, 100, 60), at(760, 690, 560, 420, 320, 230)) * smooth(some, 0.1, 0.6)
    snow = snow * np.maximum(smooth(blur(snow, 5 * ss), 0.12, 0.30), g["lone"])      # 零星的小白点不要
    if g["lone"].any(): r = int(6 * g["size"] * ss); k = T - g["near"]; k = k / np.maximum(blur(cv2.dilate(k, np.ones((2 * r + 1, 2 * r + 1), np.uint8)), 3 * ss), 150); snow = snow * (1 - g["lone"] * (1 - smooth(k + 0.10 * fall, 0.40, 0.75)))      # 高原腹地的孤峰只白山头
    if v.zoom < 4.5:                                                                      # 缩小时东阿尔卑斯只剩一道脊，因河谷里的城市会压在雪上：雪只画在脊的南侧，北沿让出绿色的河谷
        k = int(at(2.6, 3.6, 0, 0, 0, 0) * ss); inn = smooth(lon, 10.2, 10.9) * smooth(13.0 - lon, 0, 0.7) * smooth(lat, 46.5, 46.75) * smooth(47.9 - lat, 0, 0.2); m = np.minimum(snow, np.vstack([np.repeat(snow[:1], k, 0), snow[:-k]])); vale = inn * np.maximum(snow - m, smooth(lat, 46.95, 47.05)); snow = snow - inn * (snow - m)
        day, night = mix(day, rgb("#bcd992"), 0.85 * vale), mix(night, rgb("#40584a"), 0.85 * vale); leaf = np.maximum(leaf, vale)
    cap = np.where(lon < 0, 1130, np.interp(lat, [59, 61, 64, 67, 70], [1600, 1620, 1450, 1150, 950])).astype(np.float32); cap = smooth(T + v.noise(6, 9) * 20 + fall * 45, cap - 60, cap + 160) * smooth(lat, 58, 60) * smooth(71.5 - lat, 0, 1) * smooth(lon, -26, -25) * smooth(21 - lon, 0, 2)          # 冰岛、挪威的冰原：平顶的，不靠山尖
    ice = np.maximum(cold * smooth(north, 58, 62), smooth(-lat, 60, 62)); ice = np.maximum(ice, smooth(w.back(white) + 3 * fall - 16 * (1 - smooth(T, 150, 500)), 222, 234) * np.maximum(smooth(lat, 72, 73), smooth(lat, 62, 64) * smooth(-lon, 58, 60) * smooth(lon, -95, -93))); k = np.interp(lat, [73.2, 74.2, 76, 77.4, 78, 79.2, 80, 81], [900, 340, 200, 300, 480, 420, 130, 60]).astype(np.float32); ice = np.maximum(ice, smooth(T + fall * 60, k - 40, k + 130) * smooth(lat, 73, 73.6) * smooth(lon, 9, 10) * smooth(107 - lon, 0, 1) * (1 - smooth(lon, 70, 72) * smooth(78.2 - lat, 0, 0.4))); ice = np.maximum(ice, smooth(T, 1000 - 300 * smooth(lat, 74, 77), 1500 - 400 * smooth(lat, 74, 77)) * smooth(lat, 60, 61) * smooth(lon, -73, -71) * smooth(-lon, 20, 23)); ice = np.clip(ice, 0, 1); snow = np.maximum(np.maximum(snow, cap), ice)      # 格陵兰中间底图发灰发黄，按高度补成整片冰
    g["shade"] = g["shade"] * (1 - 0.45 * ice); g["veil"] = g["veil"] * (1 - 0.6 * ice) * (1 - 0.5 * leaf)      # 冰原要安静
    lake = smooth(blur(v.lakes(), at(1.5, 1.1, 0.9, 0.9, 0.9, 0.9) * ss), 0.42, 0.58)
    return dict(day=day, night=night, leaf=np.clip(leaf, 0, 1), snow=np.clip(snow, 0, 1), ice=ice, lake=lake)


# ---------- 笔画 ----------
def draft(v):
    ss = v.ss; streams, wet = courses(v); g = shape(v, wet); g.update(colours(v, g)); at, T, L, great, some, size = g["at"], g["T"], g["L"], g["great"], g["some"], g["size"]; rise = g["rise"]; p = Paper(v, rise)
    if SPY is not None: SPY.update(rise=rise / ss, H=v.height(1.0), near=g["near"], base=g["base"])
    gx, gy = slope_of(rise); steep = g["steep"]; dx, dy = slope_of(blur(T, 2.2 * size ** 0.5 * ss)); inv = -1 / np.maximum(np.sqrt(dx * dx + dy * dy), 1e-5); dx, dy = dx * inv - 0.06, dy * inv + 0.22; inv = 1 / np.maximum(np.sqrt(dx * dx + dy * dy), 1e-3); dx, dy = dx * inv, dy * inv      # 手总爱往下带，笔画才成片
    pace = lambda ux, uy: np.clip(1 / np.maximum(np.sqrt(ux * ux + (uy - gx * ux - gy * uy) ** 2), 1e-3), 0.12, 1.25)      # 换算成画面上的长度
    # ---- 平涂：一笔一笔短短的，平地上方向随手变，山坡上顺着往下 ----
    ang = np.float32(math.radians(122)) + v.noise(90, 6) * 0.16; hx, hy = np.cos(ang), np.sin(ang); flip = np.where(hx * dx + hy * dy < 0, -1, 1); k = smooth(steep, 0.18, 0.5) * g["firm"] * smooth(g["part"], -1.1, -0.3)
    fx, fy = hx * flip * (1 - k) + dx * k, hy * flip * (1 - k) + dy * k; n = 1 / np.maximum(np.sqrt(fx * fx + fy * fy), 1e-3); fx, fy = fx * n, fy * n; m = pace(fx, fy); fx, fy = fx * m, fy * m; m = pace(dx, dy); dx, dy = dx * m, dy * m
    mood = 1 + 0.16 * v.noise(34, 41) + 0.10 * v.noise(11, 42)                     # 手上的劲儿时大时小
    x, y, ix, iy, *_ = p.seeds(3.0, 100); q = p.at(p.seen, x, y); span = (0.55 + 0.9 * rnd(ix, iy, 102)) * 2.0 * ss; tx, ty = p.trace(x, q, fx, fy, span, 5); t = np.linspace(-1, 1, len(tx), dtype=np.float32)[:, None]
    press = (1 - np.abs(t) ** 3) * (0.55 + 0.6 * rnd(ix, iy, 104)) * (1 - 0.97 * p.at(g["snow"], tx, ty)) * (0.8 + 0.4 * (p.at(L, tx, ty) > 0.5)) * (1 - p.at(g["lake"], tx, ty)) * (1 - 0.45 * p.at(g["glow"], tx, ty)) * p.at(mood, tx, ty) * 0.72
    fill, tint = p.draw(tx, ty, press, (ix, iy), sigma=0.55, extra=rnd(ix, iy, 103) - 0.5)
    # ---- 山坡上的排线 ----
    def hatch(cell, seed, tone, way, close, far, length, sigma):
        x, y, ix, iy, cx, cy = p.seeds(cell, seed); q = p.at(p.seen, x, y); a = p.at(tone, x, q)
        ok = a > 0.06 + 0.06 * rnd(ix, iy, seed + 5); x, y, ix, iy, cx, cy, q, a = (o[ok] for o in (x, y, ix, iy, cx, cy, q, a))
        if len(x) < 2: return np.zeros((p.high, p.cols), np.float32)
        wx, wy = way; ux, uy = p.at(wx, x, q), p.at(wy, x, q); sy = uy - p.at(gx, x, q) * ux - p.at(gy, x, q) * uy; m = 1 / np.maximum(np.sqrt(ux * ux + sy * sy), 1e-4)
        span = length * (0.65 + 0.7 * rnd(ix, iy, seed + 2)) * (0.65 + 0.55 * a) * ss
        keep = spaced(cx, cy, x, y, ux * m, sy * m, (far + (close - far) * a) * (0.9 + 0.2 * rnd(ix, iy, seed + 6)) * ss, span, rnd(ix, iy, seed + 3), int(length / cell) + 1)
        x, ix, iy, q, a, span = (o[keep] for o in (x, ix, iy, q, a, span))
        tx, ty = p.trace(x, q, wx, wy, span / 12, 6); t = np.linspace(-1, 1, 13, dtype=np.float32)[:, None]
        press = smooth(t, -1.05, -0.6) * (1 - 0.75 * smooth(t, -0.1, 1)) * smooth(p.at(tone, tx, ty), 0.02, 0.3) * (0.7 + 0.6 * rnd(ix, iy, seed + 4)) * (p.at(L, tx, ty) > 0.4)
        return p.draw(tx, ty, press * 0.8, (ix, iy), shake=0.35, sigma=sigma)
    tone = np.clip(g["shade"] * g["foot"] * (0.62 + 0.45 * great), 0, 1) * (1 - g["ice"] * (0.30 + 0.65 * smooth(v.noise(13, 44), -0.5, 0.7))); k = size ** 0.4; one = hatch(1.7 * k, 200, tone, (dx, dy), 2.7 * k, 6.4 * k, 15 * k, 0.43)
    c, s = math.cos(math.radians(58)), math.sin(math.radians(58)); ex, ey = dx * c - dy * s, dx * s + dy * c; m = pace(ex, ey); two = hatch(1.9 * k, 300, smooth(tone, 0.50, 0.95), (ex * m, ey * m), 3.2 * k, 5.5 * k, 11 * k, 0.42)
    lit = hatch(2.3 * k, 400, g["glow"] * g["foot"] * 0.6 * (0.4 + 0.6 * great) * (0.25 + 0.75 * g["firm"]), (dx, dy), 3.4 * k, 7.5 * k, 12 * k, 0.45)
    # ---- 山脊线：细细的、断断续续的钢笔线；主脊重，支脊轻 ----
    pen = np.zeros((p.high, p.cols), np.float32); wx, wy, lean = v.noise(5, 21), v.noise(5, 22), v.noise(9, 23); F = g["form"]; low = at(0.05, 0.04, 0.024, 0.021, 0.017, 0.009); found = crests(F, ss, at(1.75, 1.6, 1.3, 1.45, 1.8, 2.4), low, 12, 17 * size)      # 主脊要连得长，碎的自己淡掉；缩小时只留主脊，不然像裂纹
    if found:
        rx, ry, o, nx, ny, power = found; a, m, n_ = great[ry, rx], some[ry, rx], 0.35 * some[ry, rx] + 0.65 * g["firm"][ry, rx]; ga, gb = slope_of(blur(F, 0.8 * ss)); main = smooth(g["part"][ry, rx], -0.1, 0.9)
        f = smooth(power, low, low + at(0.12, 0.10, 0.075, 0.062, 0.042, 0.026)) * (0.05 + 0.55 * m * n_ + 0.40 * a) * (1 + 0.9 * a * smooth(power, 0.10, 0.26)) * (1 - 0.45 * smooth(-lean[ry, rx], 0.4, 1.8)) * (1 - 0.35 * g["snow"][ry, rx]) * (at(0.25, 0.4, 0.95, 0.95, 1.1, 1.6) + at(1.25, 1.2, 0.85, 0.95, 1.2, 1.9) * main)
        down = nx * (1 - gb[ry, rx]) + ga[ry, rx] * ny; f = f * (0.34 + 0.66 * np.abs(ny) / np.maximum(np.hypot(ny, down), 1e-4))      # 天际线重，顺坡往下的支脊轻，不然像一排梳子
        tri = np.linspace(-0.45, 0.45, 7, dtype=np.float32)[:, None]                # 每个点沿着脊拆成几小点，线才连得上
        f = f * np.clip(np.hypot(ny, nx + gx[ry, rx] * ny - gy[ry, rx] * nx), 0.15, 3) * (1 - smooth(np.hypot(nx, ny - gx[ry, rx] * nx - gy[ry, rx] * ny), 1.4, 2.4))      # 斜看时被拉长的地方多用墨、压扁的少用；陡坡中间的折角不算脊
        X1 = (rx + o * nx + wx[ry, rx] * 0.5 * ss - ny * tri).astype(np.float32).ravel(); Y1 = (ry + o * ny + nx * tri).astype(np.float32).ravel()
        S = Y1 - p.ease(p.rise, X1, Y1) + np.tile(wy[ry, rx], 7) * 0.35 * ss; xi, yi = np.floor(X1 + 0.5).astype(int), np.floor(S + 0.5).astype(int); f = np.tile(f / 7, 7)
        ok = (xi >= 0) & (xi < p.cols) & (yi >= 0) & (yi < p.high); ok[ok] = p.seen[yi[ok], xi[ok]] - Y1[ok] < 4 * ss
        pen = blur(np.bincount(yi[ok] * p.cols + xi[ok], f[ok], p.high * p.cols).astype(np.float32).reshape(p.high, p.cols), at(0.42, 0.42, 0.42, 0.42, 0.42, 0.55) * ss)
    x, y, c = g["tip"]
    if len(x):                                                                            # 孤立的山尖补一笔短短的“人”字
        t = np.linspace(-1, 1, 121, dtype=np.float32)[:, None]; a = 6.5 * size ** 0.6 * ss * (0.85 + 0.3 * rnd(x.astype(np.int64) + p.ax, y.astype(np.int64) + p.ay, 501)); X = (x + t * a * np.where(t > 0, 1, 0.8)).astype(np.float32); Y = (y - 0.6 * ss + 0 * X).astype(np.float32); S = Y - p.ease(p.rise, X, Y)
        q = (0.9 * c * (1 - np.abs(t) ** 1.5) * np.hypot(np.gradient(X, axis=0), np.gradient(S, axis=0))).astype(np.float32); xi, yi = np.floor(X + 0.5).astype(int), np.floor(S + 0.5).astype(int); ok = (xi >= 0) & (xi < p.cols) & (yi >= 0) & (yi < p.high)
        pen = np.maximum(pen, blur(np.bincount(yi[ok] * p.cols + xi[ok], q[ok], p.high * p.cols).astype(np.float32).reshape(p.high, p.cols), 0.42 * ss))
    edge = blur(smooth(p.jump - 1, at(2, 2, 2, 2, 2, 1.6) * ss, at(9, 9, 9, 9, 9, 6.5) * ss), at(0.5, 0.5, 0.5, 0.5, 0.5, 0.68) * ss) * at(1.25, 1.25, 1.25, 1.25, 1.25, 2.1)                  # 前山挡住后山的地方，轮廓描一笔
    return dict(g, p=p, fill=fill, tint=tint, one=one, two=two, lit=lit, pen=pen, edge=edge, flow=river_ink(p, streams))


DAY = dict(table="day", paper="#fdf4de", snow="#fffdf7", sun="#fff6d8", sunleaf="#f9f4d3", lake="#a9daee", river="#6db2d6", line="#87604a", snowline="#8d7f8c", cover=0.62, fill=0.5, glow=0.80, smudge=0.50, hatch=0.84, cross=0.66, pen=0.85, cold=0.3,
           shade=("#cba587", "#a2c58a", "#c3d0ea"), one=("#b58a69", "#789c5e", "#a9badc"), two=("#a088b4", "#7d9fa6", "#a9b0da"), lit=("#dcb98f", "#b9c98e", "#cfd8ea"))
NIGHT = dict(table="night", paper="#46545a", snow="#bccbe6", sun="#98907f", sunleaf="#76967f", lake="#2b5674", river="#4f87ab", line="#cbbf9f", snowline="#5a6787", cover=0.85, fill=0.35, glow=0.85, smudge=0.62, hatch=0.66, cross=0.4, pen=0.55, cold=1,
             shade=("#827f92", "#7d9c9e", "#a6b3cd"), one=("#6b6476", "#5d7c80", "#8b9abd"), two=("#5d6788", "#567088", "#9297bd"), lit=("#bdb29c", "#9dba9f", "#dfe8f6"), polar="#7e90ae")

def paint(v, dark=False):
    d = v.__dict__.get("_draft") or draft(v); v._draft = d; K = NIGHT if dark else DAY; ink = lambda n: rgb(K[n]); p, ss = d["p"], v.ss; see = p.see
    A = smooth(see(d["L"]), 0.4, 0.75); SN = np.clip(see(d["snow"]), 0, 1)[..., None]; C = see(d[K["table"]]); LF = see(d["leaf"])[..., None]; G = see(d["glow"])[..., None]; ICE = see(d["ice"])[..., None]
    grit = p.world(tooth(ss)); chalk = lambda q, gain, soft=0.5, bite=0.8: np.clip((q * gain - grit * bite) / soft, 0, 1)[..., None]
    pair = lambda n: (rgb(K[n][0]) * (1 - LF) + rgb(K[n][1]) * LF) * (1 - SN) + rgb(K[n][2]) * SN
    lay = lambda out, a, n: out * (1 - a) + out * pair(n) / 255 * a
    paper = ink("paper") * (1 - SN) + ink("snow") * SN
    if dark: SN = SN * (1 - 0.40 * see(d["lone"] * smooth(1 - d["great"], 0.4, 0.8)))[..., None]              # 夜里高原腹地零星的雪峰压暗一点，不然像一把白点
    if dark: G = G * (0.40 + 0.60 * see(d["firm"] / np.maximum(d["some"], 1e-3)))[..., None]              # 夜里低丘的亮面太亮会成一块块的斑
    if dark: paper = paper * (1 - 0.9 * ICE) + ink("polar") * 0.9 * ICE                 # 南极和格陵兰一大片，夜里太亮会晃眼
    out = paper * (1 - K["cover"] * (1 - SN)) + C * K["cover"] * (1 - SN)
    j = d["tint"][..., None]; a = chalk(d["fill"], 1.5) * K["fill"] * (1 - SN); out = out * (1 - a) + np.clip(C * (1 + 0.08 * j) + j * np.float32([-8, 3, 9]), 0, 255) * a
    m = G * (1 - SN) * (1 - 0.35 * LF) * (0.35 + 0.65 * (1 - chalk(d["fill"], 1.3))) * K["glow"]; out = out * (1 - m) + (ink("sun") * (1 - LF) + ink("sunleaf") * LF) * m      # 亮面是笔缝里露出来的纸
    if dark: a = chalk(d["lit"], 2.0, 0.8, 0.45) * 0.5 * (1 - 0.8 * ICE); out = out * (1 - a) + pair("lit") * a
    else: out = lay(out, chalk(d["lit"], 1.5) * 0.45, "lit")
    out = lay(out, (0.70 + 0.30 * chalk(d["fill"], 1.5) + 0.2 * (0.5 - grit[..., None])) * see(d["shade"] * mix1(d["foot"] * 0.80, 0.24 + 0.76 * d["foot"], np.maximum(d["leaf"], d["snow"])) + d["veil"] * (0.6 + 0.4 * d["leaf"]))[..., None] * K["smudge"], "shade")
    out = lay(out, chalk(d["one"], 2.3, 0.8, 0.4) * K["hatch"], "one"); out = lay(out, chalk(d["two"], 2.3, 0.8, 0.4) * K["cross"], "two")
    # ---- 水 ----
    pond = np.clip(see(d["lake"]), 0, 1); shore = np.clip(blur(pond, 0.9 * ss) * (1 - pond) * 3.2 + pond * (1 - blur(pond, 1.2 * ss)) * 1.2, 0, 1)
    m = (pond * (0.80 + 0.16 * np.clip(1 + p.world(ripple(ss)), 0, 1.6)))[..., None]; out = out * (1 - m) + ink("lake") * m
    flow = d["flow"] * (1 - pond); m = (np.maximum(np.clip(flow * 1.5 * (0.8 + 0.4 * (1 - grit)), 0, 1), shore * 0.7) * 0.85)[..., None]; out = out * (1 - m) + ink("river") * m
    # ---- 山脊和轮廓 ----
    m = (np.maximum(np.clip(d["pen"] * 1.7, 0, 1), np.clip(d["edge"] * 1.3, 0, 1)) * (0.75 + 0.25 * (1 - grit)))[..., None] * K["pen"]; m = m * (1 - 0.6 * ICE); out = out * (1 - m) + (ink("line") * (1 - K["cold"] * SN) + ink("snowline") * K["cold"] * SN) * m
    return v.finish(np.dstack([np.clip(out, 0, 255), np.maximum(A, np.clip(d["edge"], 0, 1) * 0.8) * 255]))


VIEWS = dict(china=(100, 34, 3.7), west=(88, 33, 4.8), euro=(11, 46, 4.2), east=(112, 30, 5.4), andes=(-66, -22, 3.4), japan=(138.2, 36, 6.2), hubei=(112.1, 31, 6.8),
             shaanxi=(108.8, 34.6, 6.4), taiwan=(120.95, 23.7, 7.2), italy=(12.5, 42.5, 5.7), swiss=(8.2, 46.7, 7.6))
def flat(img, sea="#bfe3f2"):
    a = img[..., 3:].astype(np.float32) / 255; return np.clip(img[..., :3] * a + rgb(sea) * (1 - a), 0, 255).astype(np.uint8)
if __name__ == "__main__":
    import time
    dark = "dark" in sys.argv; out = HERE / "dark" if dark else HERE; out.mkdir(exist_ok=True)
    for n in [a for a in sys.argv[1:] if a in VIEWS] or list(VIEWS):
        t = time.time(); img = paint(View(*VIEWS[n], 1000, 760, pad=PAD, reach=REACH), dark=dark); print(n, round(time.time() - t, 1), flush=True)
        cv2.imwrite(str(out / f"{n}.png"), img)
