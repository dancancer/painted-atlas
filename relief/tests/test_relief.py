import math, sys
from pathlib import Path

import numpy as np, pytest

R = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(R), str(R / "styles")]
import pencil, tiles
from view import D, View

if not (D / "land0.npy").exists(): pytest.skip(f"{D} 里没有地形数据，先运行 relief/data.py", allow_module_level=True)

RANGES = {"喜马拉雅": (86.5, 28.2), "阿尔卑斯": (8.2, 46.4), "安第斯": (-70, -32.5), "日本中部": (137.8, 36), "秦岭": (108.5, 34)}


def times(lon, lat, z):
    """最高的那些山，画面上的高度相当于把真实高度放大了几倍。"""
    pencil.SPY = spy = {}; pencil.paint(View(lon, lat, z, 220, 220, pad=pencil.PAD, reach=pencil.REACH)); pencil.SPY = None
    up, high = spy["rise"], spy["H"]; metre = 40075016 * math.cos(math.radians(lat)) / (512 * 2 ** z)
    tall = up > np.percentile(up, 99.5) * 0.8
    return float(np.median(up[tall] * metre / np.maximum(high[tall], 1)))


@pytest.mark.parametrize("name", RANGES)
def test_mountains_shrink_with_the_map(name):
    got = [times(*RANGES[name], z) for z in range(3, 9)]
    assert got[0] < 20 and got[-1] > 1.5, got                              # 不压时 3 级是 59～111 倍，山又高又尖
    assert all(b < a * 1.3 and b > a * 0.45 for a, b in zip(got, got[1:])), got      # 相邻两级差得不多，放大缩小时山不会突然变样


@pytest.mark.parametrize("z,x,y", [(4, 11, 6), (6, 48, 26), (7, 66, 45)])
def test_neighbours_meet_without_a_seam(z, x, y):
    k = 2 ** z; lat = tiles.place(z, x, y)[1]
    both = pencil.paint(View((x + 1) / k * 360 - 180, lat, z, 512, 512, pad=pencil.PAD, reach=pencil.REACH)).astype(int)
    a, b = (pencil.paint(View(*tiles.place(z, x + i, y), z, 512, 512, pad=pencil.PAD, reach=pencil.REACH)).astype(int) for i in (0, 1))
    off = np.abs(np.hstack([a[:, 256:], b[:, :256]]) - both).max(-1)
    assert (off > 12).mean() < 0.002, (off.max(), (off > 12).mean())


def test_every_continent_gets_tiles():
    got = set(tiles.wanted(5))
    for lon, lat in ((-58, -34), (25, -30), (134, -25), (91, 30), (-100, 40), (10, 50), (-42, 72), (100, -80), (178, -18)):
        for z in (3, 4, 5):
            k = 2 ** z; y = 0.5 - math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) / 2 / math.pi
            assert (z, int((lon + 180) / 360 * k), int(y * k)) in got, (lon, lat, z)
    assert (5, 5, 20) not in got                                             # 南太平洋中间一个岛都没有，不画


def test_world_view_is_made_from_level_three(tmp_path):
    full = np.zeros((1024, 1024, 4), np.uint8); full[:] = (10, 120, 200, 255); tiles.save(tmp_path, 3, 2, 5, full); tiles.shrink(tmp_path)
    assert sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.webp")) == ["0/0/0.webp", "1/0/1.webp", "2/1/2.webp", "3/2/5.webp"]


def test_the_caspian_is_water():
    """里海是欧亚大陆中间的一个洞，海岸线数过 180 度时洞要跟着挪。"""
    at = lambda lon, lat: int(np.load(D / "land0.npy", mmap_mode="r")[int((90 - lat) * 60), int((lon + 180) * 60)])
    assert (at(50.5, 41.8), at(51.5, 38.5), at(49.9, 45.5)) == (0, 0, 0)
    assert (at(49.7, 40.4), at(44.8, 41.7), at(58.4, 38), at(-179.5, 67.5)) == (255, 255, 255, 255)
