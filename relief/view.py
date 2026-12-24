"""细数据版的底子：ETOPO 2022（1 角分，约 1.85 公里一个点，高度连续）+ Natural Earth 植被、河湖。

    v = View(经度, 纬度, 缩放级别, 宽, 高)      # 地图上的一块，内部四周多画一圈，滤镜不会在边上露馅
    v.height(sigma)   地面高度（米），按屏幕像素磨平；v.peaks(sigma) 保住山尖的高度，缩小时用来判断雪线
    v.picture(sigma)  真实植被的颜色（BGR 0~255）；v.land()  v.lakes()  0~1；v.lat() 每行的纬度
    v.noise(px, seed) 钉在地面上的噪声（均值 0、标准差约 1），相邻图块接得上
    v.rivers()        [(等级, 点)]，点是内部像素坐标，已裁到画面附近
    row, jump = lift(rise)   rise 是每个地面点要抬高多少内部像素；row 是画面上每点看到的地面行号（小数），jump 是和上一行差了几行，大就是山脊挡住了后面
    look(img, row)    把画在地面上的图按 row 取到画面上
    v.finish(bgra)    裁掉多画的一圈并缩到屏幕大小（带透明度地缩）
内部数组的大小都是 (v.H, v.W)，一个屏幕像素是 v.ss 个内部像素。下方多取了 v.reach 个屏幕像素的地面，因为斜着看时下面的山会伸上来。
"""
import functools, json, math, os
from pathlib import Path
import cv2, numpy as np

D = Path(os.environ.get("RELIEF_DATA") or Path(__file__).resolve().parent.parent / ".cache/relief")     # 原始数据和处理好的网格都在这里，约 2.3 GB
FULL = 21600


def mercator(lat):
    return 0.5 - np.log(np.tan(math.pi / 4 + np.radians(np.clip(lat, -84, 84)) / 2)) / (2 * math.pi)


@functools.cache
def grid(name): return np.load(D / f"{name}.npy", mmap_mode="r")


@functools.cache
def _rivers():
    out = []
    for f in json.loads((D / "ne_10m_rivers_lake_centerlines.geojson").read_text())["features"]:
        g, r = f["geometry"], f["properties"].get("scalerank", 9)
        for line in ([g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]) if g else []:
            a = np.array([p[:2] for p in line], np.float64)
            if len(a) > 1: out.append((r, np.column_stack([(a[:, 0] + 180) / 360, mercator(a[:, 1])])))
    return out


class View:
    def __init__(self, lon, lat, zoom, w, h, ss=2, pad=40, reach=60):
        self.lon, self.lat0, self.zoom, self.w, self.h, self.ss, self.pad, self.reach = lon, lat, zoom, w, h, ss, pad, reach
        self.world = 512 * 2 ** zoom * ss
        self.x0 = (lon + 180) / 360 * self.world - (w / 2 + pad) * ss
        self.y0 = float(mercator(lat)) * self.world - (h / 2 + pad) * ss
        self.W, self.H = (w + 2 * pad) * ss, (h + 2 * pad + reach) * ss

    def lat(self):
        m = (np.arange(self.H) + 0.5 + self.y0) / self.world
        return np.degrees(2 * np.arctan(np.exp((0.5 - m) * 2 * math.pi)) - math.pi / 2)[:, None].astype(np.float32)

    def _take(self, name, first, how=cv2.INTER_LINEAR):
        # 选刚好够细的那一级，太细的缩小时会闪
        level = min(4, max(first, math.floor(math.log2(max(1, FULL / self.world)) + 0.35)))
        g = grid(f"{name}{level}"); rows, cols = g.shape[:2]
        u = (np.arange(self.W) + 0.5 + self.x0) / self.world * cols - 0.5
        v = (90 - self.lat()[:, 0]) / 180 * rows - 0.5
        a, b = math.floor(u[0]) - 2, math.ceil(u[-1]) + 3
        top, end = max(0, math.floor(v.min()) - 2), min(rows, math.ceil(v.max()) + 3)
        part = np.asarray(g[top:end][:, np.arange(a, b) % cols]).astype(np.float32)
        x, y = np.meshgrid((u - a).astype(np.float32), (v - top).astype(np.float32))
        return cv2.remap(part, x, y, how, borderMode=cv2.BORDER_REPLICATE)

    def _soft(self, a, sigma): return cv2.GaussianBlur(a, (0, 0), sigma * self.ss) if sigma > 0.2 else a
    def height(self, sigma=0.0): return np.clip(self._soft(self._take("high", 0, cv2.INTER_CUBIC), sigma), 0, None)
    def peaks(self, sigma=0.0): return self._soft(self._take("peak", 1), sigma)
    def picture(self, sigma=0.0): return self._soft(self._take("pic", 1), sigma)
    def land(self): return self._take("land", 0) / 255
    def lakes(self): return self._take("lakes", 0) / 255

    def noise(self, px, seed=0):
        step = px * self.ss
        i0, j0 = math.floor(self.x0 / step) - 2, math.floor(self.y0 / step) - 2
        n, m = math.ceil(self.W / step) + 6, math.ceil(self.H / step) + 6
        turn = max(1, round(self.world / step))                    # 绕地球一圈后接得上
        i = ((np.arange(n) + i0) % turn).astype(np.uint64)[None]; j = (np.arange(m) + j0 + 10 ** 6).astype(np.uint64)[:, None]
        with np.errstate(over="ignore"):
            k = i * np.uint64(0x9E3779B97F4A7C15) ^ j * np.uint64(0xC2B2AE3D27D4EB4F) ^ np.uint64(seed * 7919 + 1)
            for s, f in ((30, 0xBF58476D1CE4E5B9), (27, 0x94D049BB133111EB)): k = (k ^ (k >> np.uint64(s))) * np.uint64(f)
        cell = ((k >> np.uint64(40)).astype(np.float32) / 2 ** 24 - 0.5) * 4.6
        x, y = np.meshgrid(((np.arange(self.W) + 0.5 + self.x0) / step - i0 - 0.5).astype(np.float32), ((np.arange(self.H) + 0.5 + self.y0) / step - j0 - 0.5).astype(np.float32))
        return cv2.remap(cell, x, y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    def rivers(self):
        out, edge = [], 30 * self.ss
        for r, a in _rivers():
            for turn in (-1, 0, 1):
                p = np.column_stack([(a[:, 0] + turn) * self.world - self.x0, a[:, 1] * self.world - self.y0])
                if p[:, 0].max() > -edge and p[:, 0].min() < self.W + edge and p[:, 1].max() > -edge and p[:, 1].min() < self.H + edge: out.append((r, p))
        return out

    def finish(self, bgra):
        p, s = self.pad * self.ss, self.ss
        a = bgra[p:p + self.h * s, p:p + self.w * s].astype(np.float32)
        a[..., :3] *= a[..., 3:] / 255
        a = cv2.resize(a, (self.w, self.h), interpolation=cv2.INTER_AREA)
        a[..., :3] /= np.maximum(a[..., 3:] / 255, 1e-3)
        return np.clip(np.round(a), 0, 255).astype(np.uint8)


def lift(rise):
    rows, cols = rise.shape
    y = np.arange(rows, dtype=np.float32)[:, None]; s = y - rise
    slot = np.clip(np.ceil(s), 0, rows - 1).astype(np.int64)
    seen = np.zeros((rows, cols), np.int32); at = np.broadcast_to(np.arange(cols), slot.shape)
    np.maximum.at(seen, (slot, at), np.broadcast_to(np.arange(rows, dtype=np.int32)[:, None], slot.shape))
    np.maximum.accumulate(seen, axis=0, out=seen)
    nxt = np.minimum(seen + 1, rows - 1); here, there = np.take_along_axis(s, seen.astype(np.int64), 0), np.take_along_axis(s, nxt.astype(np.int64), 0)
    row = seen + np.clip((y - here) / np.maximum(there - here, 1e-3), 0, 1).astype(np.float32)
    return row.astype(np.float32), np.diff(row, axis=0, prepend=row[:1]).astype(np.float32)


def look(img, row):
    x = np.broadcast_to(np.arange(img.shape[1], dtype=np.float32)[None], row.shape)
    return cv2.remap(img.astype(np.float32), np.ascontiguousarray(x), row, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
