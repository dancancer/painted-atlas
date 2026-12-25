"""把一种画法画成地图图块。

    uv run --project relief python relief/tiles.py 画法 输出目录 [--dark] [--top 级别] [--procs 进程数] [--box 西,南,东,北]

3 级到 --top 级逐块画，0～2 级由 3 级缩成：山在世界地图上太小，直接画会变形。没有陆地的图块不写文件。
图块是 512 像素的格子，存成两倍大（1024）的 WebP。已经有的不会重画，按 Ctrl+C 停下后可以接着跑。
"""
import argparse, gc, importlib, math, signal, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import cv2, numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent / "styles")]
from view import View, grid


def place(z, x, y):
    k = 2 ** z
    return (x + 0.5) / k * 360 - 180, math.degrees(2 * math.atan(math.exp((0.5 - (y + 0.5) / k) * 2 * math.pi)) - math.pi / 2)


def draw(style, z, x, y, dark=False):
    v = View(*place(z, x, y), z, 512, 512, pad=style.PAD, reach=style.REACH); p, n = v.pad * v.ss, 512 * v.ss
    v.finish = lambda a: np.clip(a[p:p + n, p:p + n], 0, 255).astype(np.uint8)      # 不缩小，保留两倍大的画面
    return style.paint(v, dark=dark)


def save(out, z, x, y, a):
    to = out / str(z) / str(x) / f"{y}.webp"; to.parent.mkdir(parents=True, exist_ok=True)
    part = to.with_suffix(".part.webp"); cv2.imwrite(str(part), a, [cv2.IMWRITE_WEBP_QUALITY, 88]); part.rename(to)


def one(name, out, dark, t):
    cv2.setNumThreads(1); a = draw(importlib.import_module(name), *t, dark)
    if a[..., 3].max() > 8: save(out, *t, a)
    gc.collect()      # View 和画到一半的草稿互相引用，等它自己回收，每画一块会多占一两百 MB


def shrink(out):
    for z in (2, 1, 0):
        for x in range(2 ** z):
            for y in range(2 ** z):
                big, some = np.zeros((2048, 2048, 4), np.float32), False
                for i in range(2):
                    for j in range(2):
                        f = out / str(z + 1) / str(2 * x + i) / f"{2 * y + j}.webp"
                        if not f.exists(): continue
                        t = cv2.imread(str(f), cv2.IMREAD_UNCHANGED); some = True
                        t = (t if t.shape[2] == 4 else np.dstack([t, np.full(t.shape[:2], 255, np.uint8)])).astype(np.float32)
                        t[..., :3] *= t[..., 3:] / 255; big[j * 1024:(j + 1) * 1024, i * 1024:(i + 1) * 1024] = t
                if some:
                    a = cv2.resize(big, (1024, 1024), interpolation=cv2.INTER_AREA); a[..., :3] /= np.maximum(a[..., 3:] / 255, 1e-3)
                    save(out, z, x, y, np.clip(np.round(a), 0, 255).astype(np.uint8))


def wanted(top, box=(-180, -90, 180, 90)):
    """有陆地、又和范围相交的图块。按陆地网格挑，海上的一块都不画。"""
    land = grid("land4"); rows, cols = land.shape; w, s, e, n = box
    for z in range(3, top + 1):
        k = 2 ** z; lat = [math.degrees(2 * math.atan(math.exp((0.5 - y / k) * 2 * math.pi)) - math.pi / 2) for y in range(k + 1)]
        for y in range(k):
            if lat[y] < s or lat[y + 1] > n: continue
            a, b = int((90 - lat[y]) / 180 * rows), max(int((90 - lat[y]) / 180 * rows) + 1, math.ceil((90 - lat[y + 1]) / 180 * rows) + 1)
            for x in range(k):
                if (x + 1) / k * 360 - 180 < w or x / k * 360 - 180 > e: continue
                if np.asarray(land[a:b, int(x / k * cols):math.ceil((x + 1) / k * cols) + 1]).any(): yield z, x, y


if __name__ == "__main__":
    q = argparse.ArgumentParser(); q.add_argument("style"); q.add_argument("out", type=Path); q.add_argument("--dark", action="store_true")
    q.add_argument("--top", type=int, default=6); q.add_argument("--procs", type=int, default=4); q.add_argument("--box", default="-180,-90,180,90"); o = q.parse_args()
    todo = [t for t in wanted(o.top, tuple(map(float, o.box.split(",")))) if not (o.out / str(t[0]) / str(t[1]) / f"{t[2]}.webp").exists()]
    t0, bad = time.time(), 0; print(len(todo), "tiles to render", flush=True)
    # 按 Ctrl+C 时子进程不理会，画完手上的一块就停，不会留下半张图
    with ProcessPoolExecutor(o.procs, initializer=signal.signal, initargs=(signal.SIGINT, signal.SIG_IGN)) as p:
        jobs = {p.submit(one, o.style, o.out, o.dark, t): t for t in todo}
        try:
            for i, f in enumerate(as_completed(jobs), 1):
                if f.exception(): bad += 1; print("failed", jobs[f], f.exception(), flush=True)
                if i % 100 == 0: print(f"{i} of {len(todo)}, {time.time() - t0:.0f} s", flush=True)
        except KeyboardInterrupt:
            p.shutdown(cancel_futures=True); sys.exit("Stopped. Run the same command again to continue.")
    shrink(o.out); print(f"Done in {time.time() - t0:.0f} s, {bad} tiles failed", flush=True); sys.exit(bool(bad))
