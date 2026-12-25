"""准备画地形要用的数据：下载原始文件、核对校验值，再处理成各级网格。

    npm install                      # 海岸线来自 world-atlas
    uv run --project relief python relief/data.py

下载约 520 MB，处理后共占约 2.3 GB，放在 .cache/relief，也可以用环境变量 RELIEF_DATA 指定。已经下载好的不会重下。
"""
import hashlib, json, math, urllib.request, zipfile

import cv2, numpy as np

from view import D, Path

ROOT = Path(__file__).resolve().parent.parent
W, H = 21600, 10800
FILES = {
    "etopo60.tif": ("https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2022/data/60s/60s_surface_elev_gtif/ETOPO_2022_v1_60s_N90W180_surface.tif", "9d27d4b8ea8e76977e2988bca667d7c8fa68b927355feffcddd6b4875a7fd08e"),
    "ne2/NE2_50M_SR.zip": ("https://naciscdn.org/naturalearth/50m/raster/NE2_50M_SR.zip", "0e9838cb3acb10ce4674b74a8f79bd5aae02e4b715185d54f018afaf4d9451f4"),
    "ne_10m_lakes.geojson": ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_lakes.geojson", "2d036f53dedec578001c5c30c2959ee7d4eebc1306900fa4367c49929ec8f2d9"),
    "ne_10m_rivers_lake_centerlines.geojson": ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_rivers_lake_centerlines.geojson", "bb854a900ecbd3b408df46d5e16e3e0f974ba55993f9d8b5c26e855273c0905a")}


def fetch():
    for name, (url, digest) in FILES.items():
        to = D / name; to.parent.mkdir(parents=True, exist_ok=True)
        if not to.exists():
            print("Downloading", url, flush=True); part = to.with_name(to.name + ".part"); urllib.request.urlretrieve(url, part); part.rename(to)
        with to.open("rb") as f: got = hashlib.file_digest(f, "sha256").hexdigest()
        if got != digest: raise SystemExit(f"{to} has the wrong checksum. Delete it and run this script again.")
    if not (D / "ne2/NE2_50M_SR/NE2_50M_SR.tif").exists():
        with zipfile.ZipFile(D / "ne2/NE2_50M_SR.zip") as z: z.extractall(D / "ne2")


def land_mask() -> np.ndarray:
    topo = json.loads((ROOT / "node_modules/world-atlas/land-10m.json").read_text())
    (sx, sy), (tx, ty) = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = [np.cumsum(np.array(a), axis=0) * (sx, sy) + (tx, ty) for a in topo["arcs"]]
    mask = np.zeros((H, W), np.uint8)
    for g in topo["objects"]["land"]["geometries"]:
        for polygon in g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]:
            rings = []
            for ring in polygon:
                line = np.vstack([arcs[i] if i >= 0 else arcs[~i][::-1] for i in ring])
                # 跨过 180 度的接着数，不然会涂出横贯全图的一条；绕极点一圈的从极点那边合上
                line[:, 0] -= np.concatenate([[0], np.cumsum(np.round(np.diff(line[:, 0]) / 360) * 360)])
                if abs(line[-1, 0] - line[0, 0]) > 180:
                    line = np.vstack([line, [[line[-1, 0], -90], [line[0, 0], -90]]])
                # 外圈数到了 180 度以外，里面的洞要挪到同一段来，不然里海会被填成陆地
                if rings: line[:, 0] += 360 * math.ceil((rings[0][:, 0].min() - line[:, 0].min()) / 360)
                rings.append(line)
            for turn in (-360, 0, 360):
                if rings[0][:, 0].min() + turn < 180 and rings[0][:, 0].max() + turn > -180:
                    cv2.fillPoly(mask, [np.round(np.column_stack([(r[:, 0] + turn + 180) * W / 360, (90 - r[:, 1]) * H / 180])).astype(np.int32) for r in rings], 1)
    return mask


def prepare():
    raw = cv2.imread(str(D / "etopo60.tif"), cv2.IMREAD_UNCHANGED)
    print("ETOPO", raw.shape, raw.dtype, float(np.nanmin(raw)), float(np.nanmax(raw)))
    assert raw.shape == (10800, 21600)
    land = land_mask()
    high = np.where(land > 0, np.clip(raw, 0, None), 0).astype(np.float32); del raw
    np.save(D / "land0.npy", (land * 255).astype(np.uint8)); np.save(D / "high0.npy", np.round(high).astype(np.int16))
    lakes = np.zeros((10800, 21600), np.uint8)
    for f in json.loads((D / "ne_10m_lakes.geojson").read_text())["features"]:
        g = f["geometry"]
        for rings in [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]:
            cv2.fillPoly(lakes, [np.round([[(p[0] + 180) * 60, (90 - p[1]) * 60] for p in r]).astype(np.int32) for r in rings], 255)
    np.save(D / "lakes0.npy", lakes)
    mean = {"high": high, "land": (land * 255).astype(np.float32), "lakes": lakes.astype(np.float32)}; top = high
    for level in (1, 2, 3, 4):
        size = (21600 >> level, 10800 >> level)
        for name in mean:
            mean[name] = cv2.resize(mean[name], size, interpolation=cv2.INTER_AREA)
            np.save(D / f"{name}{level}.npy", np.round(mean[name]).astype(np.int16 if name == "high" else np.uint8))
        top = np.maximum.reduce([top[::2, ::2][:size[1], :size[0]], top[1::2, ::2][:size[1], :size[0]], top[::2, 1::2][:size[1], :size[0]], top[1::2, 1::2][:size[1], :size[0]]])
        np.save(D / f"peak{level}.npy", np.round(top).astype(np.int16))
    pic = cv2.imread(str(D / "ne2/NE2_50M_SR/NE2_50M_SR.tif"))
    for level in (1, 2, 3, 4):
        np.save(D / f"pic{level}.npy", pic if level == 1 else cv2.resize(pic, (21600 >> level, 10800 >> level), interpolation=cv2.INTER_AREA))


if __name__ == "__main__":
    fetch()
    prepare()
