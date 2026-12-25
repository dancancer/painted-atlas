# Generating relief tiles

English | [简体中文](relief.zh-CN.md)

This guide describes how to generate the colored-pencil relief tiles and add them to a map. The tiles are rendered from [ETOPO 2022](https://doi.org/10.25921/fd45-gt74) elevation data and from [Natural Earth](https://www.naturalearthdata.com) vegetation, river, and lake data.

Prebuilt tiles for zoom levels 0 to 5 are available as [`relief-0-5.tar`](https://github.com/dancancer/painted-atlas/releases/download/relief-v1/relief-0-5.tar). To use them, skip to [Add the tiles to a map](#add-the-tiles-to-a-map).

## Prerequisites

- Git
- Node.js 22.12 or a later LTS version
- [uv](https://docs.astral.sh/uv/)
- 3 GB of free disk space for zoom levels 0 to 5

## Generate the tiles

1. Clone the repository and install the dependencies. The scripts read the coastline from the `world-atlas` package.

	```sh
	git clone https://github.com/dancancer/painted-atlas.git
	cd painted-atlas
	npm install
	```

2. Download and prepare the source data. The download size is 520 MB. The data is stored in `.cache/relief`. To use a different directory, set the `RELIEF_DATA` environment variable.

	```sh
	uv run --project relief python relief/data.py
	```

3. Render the tiles for each theme. The following commands render zoom levels 0 to 5. To select a different range, see [Zoom levels](#zoom-levels).

	```sh
	uv run --project relief python relief/tiles.py pencil tiles/light --top 5
	uv run --project relief python relief/tiles.py pencil tiles/dark --top 5 --dark
	```

	To interrupt the process, press Ctrl+C. To resume it, run the same command again. Existing tiles are skipped.

4. Preview the tiles. The demo page displays the tiles in `tiles/light` and `tiles/dark`.

	```sh
	npm run demo
	```

## Add the tiles to a map

Copy `tiles/light` and `tiles/dark` to the `/tiles/` directory of the website. Set `relief` to the URL template of the tiles, and set `reliefTop` to the value of `--top`:

```js
await paintedAtlas(map, {
	relief: "/tiles/{theme}/{z}/{x}/{y}.webp",
	reliefTop: 5,
});
```

Tiles without land are not generated. For these tiles, the server must return the status code 404 and not a fallback page such as `index.html`.

To use one set of tiles for both themes, replace `{theme}` with the directory name, for example `/tiles/light/{z}/{x}/{y}.webp`.

## Zoom levels

The relief is displayed at full opacity up to the zoom level `reliefTop + 1` and is hidden from `reliefTop + 2`. To display the relief at higher zoom levels, increase `--top`.

The resolution of the elevation data is 1 arc-minute, which is about 1.85 km. Tiles above zoom level 8 do not contain additional detail.

The following table lists the requirements for one theme. The values for levels 7 and 8 are estimates based on 45 sample tiles per level. The rendering times are estimates for 4 processes on an Apple M3 Max.

| `--top` | Tiles | Size, light | Size, dark | Rendering time |
| --- | --- | --- | --- | --- |
| `5` | 988 | 35 MB | 21 MB | 10 minutes |
| `6` | 3,282 | 121 MB | 66 MB | 30 minutes |
| `7` | 11,300 | 420 MB | 190 MB | 1.5 hours |
| `8` | 40,400 | 1.4 GB | 510 MB | 6 hours |

## Command reference

```sh
uv run --project relief python relief/tiles.py <style> <output> [options]
```

| Argument | Default | Description |
| --- | --- | --- |
| `<style>` | | Drawing style: `pencil`, or the name of a [custom style](#custom-drawing-styles). |
| `<output>` | | Output directory. |
| `--top` | `6` | Highest zoom level. |
| `--dark` | | Renders the dark theme. |
| `--procs` | `4` | Number of processes. |
| `--box` | `-180,-90,180,90` | Area in degrees: west, south, east, north. If the first value is negative, an equals sign is required, for example `--box=-10,35,30,60`. |

## Custom drawing styles

Each file in `relief/styles/` defines one drawing style. A style must provide the function `paint` and the constants `PAD` and `REACH`. For an example, see `relief/styles/pencil.py`. Pass the file name without the `.py` extension as `<style>`.
