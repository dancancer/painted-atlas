# Contributing

English | [简体中文](CONTRIBUTING.zh-CN.md)

Bug reports and feature requests are managed in [GitHub Issues](https://github.com/dancancer/painted-atlas/issues).

## Development setup

The following tools are required:

- Git
- Node.js 22.12 or a later LTS version
- [uv](https://docs.astral.sh/uv/), for the relief scripts and for `tools/art.py`

```sh
git clone https://github.com/dancancer/painted-atlas.git
cd painted-atlas
npm install
npm run demo
```

The demo page provides controls for the language, the theme, and sample markers. If `tiles/light` and `tiles/dark` contain [relief tiles](docs/relief.md), the relief is displayed as well. After new zoom levels are rendered, restart `npm run demo`.

## Commands

| Command | Description |
| --- | --- |
| `npm run check` | Runs the type check. |
| `npm test` | Runs the tests of the map code and the data. |
| `npm run dist` | Builds `dist/` from `src/`. |
| `uv run --project relief pytest relief/tests` | Runs the tests of the relief scripts. The tests are skipped if the data from `relief/data.py` is not available. |

`dist/` is under version control. After a change to `src/`, run `npm run dist` and commit the updated files.

## Place names

Place names are defined in `tools/`. Select the file according to the type of change:

| File | Content | Format |
| --- | --- | --- |
| `places.tsv` | Chinese cities and counties, and well-known small places in all countries | Chinese name, English name, longitude, latitude, weight |
| `names.tsv` | Corrections to GeoNames names outside China | Country code, GeoNames name, Chinese name |
| `famous.txt` | Zoom level by which a place must be displayed | Zoom level, followed by Chinese names |
| `RENAMED` in `cities.py` | Corrections to the names of cities with 100,000 or more inhabitants | Python dictionary |

The columns of the `.tsv` files are separated by tabs. The comments at the top of each file describe the format in detail, in Chinese.

After the change, rebuild `assets/cities.json`:

```sh
python3 tools/cities.py
```

The script requires macOS and Python 3.10 or later. It uses a macOS function to convert traditional Chinese characters to simplified characters.

To update the GeoNames data, download and extract [`cities500.zip`](https://download.geonames.org/export/dump/cities500.zip), and pass the text file to the script. The script also updates `tools/geonames.tsv.gz`.

```sh
python3 tools/cities.py cities500.txt
```

## Illustrations

The source images are stored in `tools/art/`. Each image is a grid with one illustration per cell on a magenta background. After a change, rebuild the images in `assets/`:

```sh
uv run tools/art.py
```

The positions of the illustrations are defined in `src/spots.ts`. The order of the entries must match the order of the grid cells. An illustration in `PLACES` is displayed only if `assets/cities.json` contains a city within 0.1 degrees of its position.
