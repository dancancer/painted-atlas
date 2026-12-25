# Painted Atlas

English | [简体中文](README.zh-CN.md)

Painted Atlas is a hand-drawn world basemap for [MapLibre GL JS](https://maplibre.org/maplibre-gl-js/docs/). It renders land, place names in English or Chinese, and illustrations of landmarks and animals. All data and images are included in the package. No API key, tile server, or font server is required.

![Light theme with relief tiles](docs/light.webp)

| Dark theme with relief tiles | Light theme without relief tiles |
| --- | --- |
| ![Dark theme with relief tiles](docs/dark.webp) | ![Light theme without relief tiles](docs/plain.webp) |

Relief tiles are optional and are not included in the package. See [Relief tiles](#relief-tiles).

## Features

- About 24,000 place names, of which about 15,500 are also available in Chinese
- Light and dark themes with configurable colors
- Optional colored-pencil relief from raster tiles
- Label placement that avoids circular markers
- TypeScript definitions

The coastline is based on 1:10,000,000 data. The basemap is intended for world, continent, and country views, not for street-level maps.

## Requirements

Painted Atlas requires `maplibre-gl` 6.x, or 5.x from version 5.24.2.

## Installation

Install the package from GitHub:

```sh
npm install github:dancancer/painted-atlas maplibre-gl
```

npm 12 blocks packages from GitHub by default and reports the error `EALLOWGIT`. To allow the installation, add the following line to the `.npmrc` file of the project:

```ini
allow-git=root
```

## Usage

The following example uses Vite 8 and MapLibre GL JS 6. For other environments, see [Environment setup](#environment-setup).

Add a container element. The element must have a height.

```html
<div id="map" style="height: 100vh"></div>
```

Create a map with an empty style, and pass it to `paintedAtlas()`:

```js
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import { paintedAtlas } from "painted-atlas";

maplibregl.setWorkerUrl(workerUrl);

const map = new maplibregl.Map({
	container: "map",
	style: { version: 8, sources: {}, layers: [] },
	center: [10, 45],
	zoom: 3,
	maxZoom: 14,
});

const atlas = await paintedAtlas(map, { lang: "en" });
```

MapLibre GL JS 6 loads its worker from a separate file. If the map displays only the sea, the worker failed to load. Verify the URL passed to `setWorkerUrl()`, and verify that the server returns `.mjs` files with the `text/javascript` content type. The default configuration of nginx does not.

The package files total 4.3 MB, or 1.6 MB with gzip compression. The basemap is displayed after all files are loaded.

## Environment setup

### webpack 5

Replace the `workerUrl` import and the `setWorkerUrl()` call with the following code:

```js
maplibregl.setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).href);
```

### MapLibre GL JS 5

Install `maplibre-gl@5`. Remove the `workerUrl` import and the `setWorkerUrl()` call. MapLibre GL JS 5 does not require a worker URL.

### Vite 7 and earlier

Exclude the package from dependency pre-bundling in `vite.config.js`. Otherwise, the development server cannot resolve the package files, and `paintedAtlas()` rejects.

```js
export default {
	optimizeDeps: { exclude: ["painted-atlas"] },
	build: { target: "es2022" }, // Vite 6 and earlier: enables top-level await
};
```

### Browser without a bundler

The following page requires MapLibre GL JS 6. Adjust the paths to the location of the packages on the server.

```html
<!doctype html>
<meta charset="utf-8">
<link rel="stylesheet" href="/node_modules/maplibre-gl/dist/maplibre-gl.css">
<div id="map" style="height: 100vh"></div>
<script type="importmap">
{
	"imports": {
		"maplibre-gl": "/node_modules/maplibre-gl/dist/maplibre-gl.mjs",
		"painted-atlas": "/node_modules/painted-atlas/dist/index.js"
	}
}
</script>
<script type="module">
	import * as maplibregl from "maplibre-gl";
	import { paintedAtlas } from "painted-atlas";

	const map = new maplibregl.Map({
		container: "map",
		style: { version: 8, sources: {}, layers: [] },
		center: [10, 45],
		zoom: 3,
		maxZoom: 14,
	});
	await paintedAtlas(map, { lang: "en" });
</script>
```

If the files are copied to another directory, preserve the following structure:

- The `dist` and `assets` directories of `painted-atlas` must share the same parent directory.
- `maplibre-gl-worker.mjs` must be in the same directory as `maplibre-gl.mjs`.

## API reference

### `paintedAtlas(map, options?)`

```ts
function paintedAtlas(map: maplibregl.Map, options?: Options): Promise<Atlas>;
```

Adds the basemap to `map`. The function can be called before the map style is loaded. If a file fails to load, the promise rejects and the map is not modified.

#### Options

| Option | Type | Default | Description |
| --- | --- | --- | --- |
| `lang` | `"zh" \| "en"` | `"zh"` | Language of the place names. With `"zh"`, places without a Chinese name are displayed with their original name. |
| `theme` | `"light" \| "dark"` | `"light"` | Color theme. |
| `colors` | `{ light?, dark? }` | | Color overrides for each theme. See [Colors](#colors). |
| `relief` | `string` | | URL template of the relief tiles, for example `"/tiles/{theme}/{z}/{x}/{y}.webp"`. `{theme}` is replaced with `light` or `dark`. If omitted, no relief is displayed. |
| `reliefTop` | `number` | `8` | Highest zoom level of the relief tiles. The relief starts to fade at `reliefTop + 1` and is hidden from `reliefTop + 2`. |

#### Colors

| Key | Element |
| --- | --- |
| `sea` | Sea |
| `shallow` | Shallow water along the coast |
| `foam` | Surf along the coast |
| `land` | Land and the halo of place names |
| `coast` | Coastline |
| `town` | City markers |
| `name` | Place names |

Values must be CSS color names, hexadecimal colors, `rgb()`, or `hsl()`. Other formats, such as `var()`, are not supported. Keys that are omitted keep their default values.

```js
await paintedAtlas(map, {
	colors: {
		light: { sea: "#cde4ee" },
		dark: { name: "white" },
	},
});
```

### `atlas.avoid(points)`

Prevents place names and illustrations from overlapping circular elements that the page draws on the map, such as markers. Elements that cannot be moved are hidden.

```js
atlas.avoid([
	{ lng: 2.35, lat: 48.86, size: 58 },
	{ lng: 12.5, lat: 41.9 },
]);
```

| Property | Type | Default | Description |
| --- | --- | --- | --- |
| `lng`, `lat` | `number` | | Center of the circle. Points with missing or invalid coordinates are ignored. |
| `size` | `number` | `40` | Diameter of the circle in pixels. |

MapLibre `LngLat` objects are also accepted. Each call replaces the previous points. The layout is updated automatically when the map is moved or zoomed.

### `atlas.setLang(lang)`

Sets the language of the place names to `"zh"` or `"en"`.

### `atlas.setTheme(theme)`

Sets the color theme to `"light"` or `"dark"`.

### `atlas.remove()`

Removes all layers, sources, and images of the basemap from the map. Other layers are not affected. Calling `atlas.remove()` after `map.remove()` is not required.

### Types

The package exports the types `Atlas`, `Options`, `Colors`, `Point`, `Lang`, and `Theme`.

## Integration with other layers

### Layer order

The basemap is inserted below the existing layers of the map. `background` and `custom` layers at the bottom of the style are covered by the basemap. Layers that are added later are placed above it.

To place a layer above the land and below the place names, specify `painted-atlas-names` as the `beforeId` argument:

```js
map.addLayer(layer, "painted-atlas-names");
```

The IDs of all layers, sources, and images of the basemap start with `painted-atlas-`.

### Style changes

`map.setStyle()` removes the basemap. Declare `atlas` with `let`, and add the basemap again after the style is changed:

```js
atlas.remove();
map.setStyle(style, { diff: false });
atlas = await paintedAtlas(map, { lang: "en" });
```

The `diff: false` option is required if `style` is a URL. Otherwise, the basemap can be added to the previous style while the new style is loading, and is then removed together with it.

### Fonts

Place names are rendered with system fonts. Do not set `glyphs` in the map style. If `glyphs` is set, MapLibre requests font files before it uses the system fonts.

## Relief tiles

Mountains, vegetation, rivers, and lakes are rendered from raster tiles. The tiles for zoom levels 0 to 5 are available as an archive: [`relief-0-5.tar`](https://github.com/dancancer/painted-atlas/releases/download/relief-v1/relief-0-5.tar) (57 MB). The light theme requires 35 MB and the dark theme 21 MB. Extract the archive to the `/tiles/` directory of the website, and [add the tiles to the map](docs/relief.md#add-the-tiles-to-a-map).

To generate tiles for other zoom levels or in a different style, see [Generating relief tiles](docs/relief.md).

## Attribution

Most place names are derived from [GeoNames](https://www.geonames.org) data, which is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Applications that use this package must display the attribution. The MapLibre `AttributionControl` displays it by default.

If the control is disabled with `attributionControl: false`, include the attribution elsewhere on the page:

```html
Place names: <a href="https://www.geonames.org">GeoNames</a> (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>), modified
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

The code and the illustrations are licensed under the [MIT License](LICENSE). The data sources and their licenses are listed in [THIRD_PARTY.md](THIRD_PARTY.md#english).
