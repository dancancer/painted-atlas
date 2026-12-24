# Painted Atlas 世界绘卷

[中文](README.md)

A hand-drawn world base map for [MapLibre GL JS](https://maplibre.org/maplibre-gl-js/docs/). It has city names in Chinese and English, small drawings of landmarks, a light and a dark theme, and optional coloured-pencil relief drawn from real elevation data. All data and pictures are in the package, so showing the map makes no requests to other websites.

![Map of East Asia with coloured-pencil relief, English city names and landmark drawings](docs/en.webp)

![The same area in the dark theme, with Chinese names](docs/dark.webp)

## Install

```bash
npm install github:dancancer/painted-atlas maplibre-gl
```

Needs maplibre-gl 6, or 5.x from 5.24.2.

npm 12 refuses packages from GitHub by default and reports `EALLOWGIT`. Add the line `allow-git=root` to the `.npmrc` file of your project.

## Use

```js
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { paintedAtlas } from "painted-atlas";

const map = new maplibregl.Map({ container: "map", style: { version: 8, sources: {}, layers: [] }, center: [10, 45], zoom: 3, maxZoom: 14 });
const atlas = await paintedAtlas(map, { lang: "en", theme: "light" });
```

It works with Vite, with webpack 5 and on pages without a bundler.

With a bundler, MapLibre 6 needs the address of its worker file before the map is created; without it the map shows only sea. MapLibre 5 does not need this. In Vite:

```js
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
maplibregl.setWorkerUrl(workerUrl);
```

In webpack 5:

```js
maplibregl.setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).href);
```

Vite 7 and older also need one entry in `vite.config.js`. Without it, the development server cannot find the pictures and data in the package, and `paintedAtlas` rejects. Vite 8 does not need it:

```js
export default { optimizeDeps: { exclude: ["painted-atlas"] } };
```

Vite 6 and older cannot build code with `await` at the top level. Put the code above in an async function, or add `build: { target: "es2022" }` to the same file.

A page without a bundler can look like this. Change the addresses to where the files are on your site:

```html
<!doctype html>
<meta charset="utf-8">
<link rel="stylesheet" href="/node_modules/maplibre-gl/dist/maplibre-gl.css">
<style>html, body, #map { height: 100%; margin: 0; }</style>
<div id="map"></div>
<script type="importmap">
{ "imports": { "maplibre-gl": "/node_modules/maplibre-gl/dist/maplibre-gl.mjs", "painted-atlas": "/node_modules/painted-atlas/dist/index.js" } }
</script>
<script type="module">
  import * as maplibregl from "maplibre-gl";
  import { paintedAtlas } from "painted-atlas";

  const map = new maplibregl.Map({ container: "map", style: { version: 8, sources: {}, layers: [] }, center: [10, 45], zoom: 3, maxZoom: 14 });
  await paintedAtlas(map, { lang: "en" });
</script>
```

The map is drawn in one go once every file has arrived. The browser downloads about 1.6 MB, or 4.3 MB if the server does not compress. If a download fails, `paintedAtlas` rejects and leaves nothing on the map. Removing the map during the download causes no error.

### Options

| Option | Default | Meaning |
| --- | --- | --- |
| `lang` | `"zh"` | Names in Chinese (`"zh"`) or English (`"en"`). Places without a Chinese name keep their original one |
| `theme` | `"light"` | `"light"` or `"dark"` |
| `colors` | | Replaces some of the colours, separately for each theme, for example `{ light: { sea: "#cde4ee" }, dark: { name: "white" } }` |
| `relief` | | Address of the relief tiles, for example `"/tiles/{theme}/{z}/{x}/{y}.webp"`. `{theme}` becomes `light` or `dark`; leave it out to use one set for both. Without this option there is no relief |
| `reliefTop` | `8` | The highest zoom level that has tiles. The relief starts to fade one level above it and is gone two levels above it |

`colors` accepts `sea`, `shallow` (water near the coast), `foam` (the waves along the coast), `land`, `coast` (the coastline), `town` (the city dots) and `name` (the city names).

### Methods

| Method | Meaning |
| --- | --- |
| `atlas.avoid(points)` | Keeps names and drawings clear of circles that the page puts on the map. Pass all points every time |
| `atlas.setLang(lang)` | Changes the language |
| `atlas.setTheme(theme)` | Changes the theme |
| `atlas.remove()` | Takes the base map off the map. Not needed if the map itself has been removed |

Each point is `{ lng, lat, size }`. `size` is the diameter of the circle in pixels, 40 if left out. MapLibre coordinates such as `marker.getLngLat()` can be passed as they are. Points with missing or invalid coordinates are skipped. Call `avoid` again when the points change; zooming and moving are handled by the package.

```js
atlas.avoid([{ lng: 114.3, lat: 30.6, size: 58 }, { lng: 139.7, lat: 35.7 }]);
```

### Notes

- The base map goes below the layers that the map already has, except `background` layers in its style.
- The names of layers, sources and images start with `painted-atlas-`. To put your own layer below the city names, use `map.addLayer(layer, "painted-atlas-names")`.
- Names are drawn with system fonts. Do not set `glyphs` in the style, or MapLibre will look for letters at that address first.
- `map.setStyle()` clears the map, so the base map has to be drawn again. Keep `diff: false`: without it, the base map is drawn on the old style while the new one is downloading, and is then cleared with it.

  ```js
  atlas.remove();
  map.setStyle(style, { diff: false });
  atlas = await paintedAtlas(map, { lang: "en" });
  ```

## Relief tiles

The package contains no relief tiles. Draw them with the tools in this repository and put them on your site. Tiles without any land are not created. The server should answer 404 for them, and MapLibre carries on as usual. Without relief, the map shows a few extra drawings of snowy mountains and pines.

You need Node.js, [uv](https://docs.astral.sh/uv/) and about 3 GB of disk space (for level 5).

```bash
git clone https://github.com/dancancer/painted-atlas.git
cd painted-atlas
npm install                                             # coastline data
uv run --project relief python relief/data.py           # downloads about 540 MB and prepares the grids
uv run --project relief python relief/tiles.py pencil tiles/light --top 5
uv run --project relief python relief/tiles.py pencil tiles/dark --top 5 --dark
```

Put the two folders in `tiles/` under `/tiles/` on your site and use them like this. `reliefTop` must match `--top`:

```js
await paintedAtlas(map, { relief: "/tiles/{theme}/{z}/{x}/{y}.webp", reliefTop: 5 });
```

Relief drawn up to level 5 starts to fade at level 6 and is gone from level 7. To see it when zoomed in further, draw more levels. The elevation data has one point about every 1.85 km, which is sharp enough up to level 8 and blurry beyond that. The table shows roughly what one set of tiles takes; light and dark are one set each. Sizes and times are estimates from drawing about 180 sample tiles with 4 processes on an M3 Max:

| Up to level | Tiles | Size | Time |
| --- | --- | --- | --- |
| 5 | 1,000 | 40 MB | 15 minutes |
| 6 | 3,400 | 130 MB | 40 minutes |
| 7 | 12,000 | 500 MB | 2 hours |
| 8 | 43,000 | 1.8 GB | 8 hours |

`--procs` is the number of processes, 4 by default. `--box west,south,east,north` draws only one area. If you stop the drawing, running it again continues where it left off.

Drawing styles are in `relief/styles/`, one file each. To add one, write a `paint` function like the one in `pencil.py` and pass the file name to `tiles.py`.

## What the map leaves out

Places related to China follow China's official position, and their names are written as on Chinese maps. Foreign places have the Chinese names that are usual in mainland China; those of small towns mostly come from GeoNames and were not checked one by one. The map shows no national or provincial borders and no country names. Disputed areas get no drawings and no names, except for fewer than twenty larger cities.

## Credit

The place names come from [GeoNames](https://www.geonames.org) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), and every page that uses this package must say so. MapLibre's attribution control does this automatically. If you turn it off (`attributionControl: false`), write it elsewhere on the page, for example "Place names from GeoNames (CC BY 4.0), modified", with both links.

## Development

```bash
npm install
npm run demo     # demo page with switches for relief, language, theme and sample circles
npm run check    # type check
npm test
npm run dist     # rebuild dist/ after changing src/, and commit both
uv run --project relief pytest relief/tests   # the relief tools; run relief/data.py first, without its data every test is skipped
```

`dist/` is kept in the repository so that installing from GitHub needs no build. The demo reads relief tiles from `tiles/light` and `tiles/dark`, finds out by itself how many levels there are, and shows only the flat map if there are none. Restart it after drawing new tiles.

### Place names

Three tables in `tools/` control the names: `places.tsv` lists Chinese counties and well-known small places in China and abroad, `names.tsv` corrects the Chinese names of foreign places, and `famous.txt` decides which places appear early. After changing them, run this to rebuild `assets/cities.json`:

```bash
python3 tools/cities.py
```

It needs macOS and Python 3.10 or later, because it uses a macOS function to convert traditional characters to simplified ones. All the data it reads is in the repository: `tools/places.json.gz` (0.3 MB, prepared from Natural Earth) and `tools/geonames.tsv.gz` (1.3 MB, taken from the GeoNames `cities500` file of 16 June 2026). With unchanged tables the result is byte for byte the file in the repository. The top of `tools/cities.py` explains how to use a newer GeoNames file.

### Drawings

The drawings were made for this project with an image generator. The originals are in `tools/art/`, on a magenta background, one per cell. `uv run tools/art.py` removes the background and arranges them into the three pictures in `assets/`. Their positions on the map are in `src/spots.ts`.

## License

The code and the drawings are under the [MIT License](LICENSE). [THIRD_PARTY.md](THIRD_PARTY.md) lists the data sources and their licenses.
