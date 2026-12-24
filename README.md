# 世界绘卷 Painted Atlas

[English](README.en.md)

手绘画风的世界地图底图，配合 [MapLibre GL JS](https://maplibre.org/maplibre-gl-js/docs/) 使用。图上有中英文城市名和地标小插画，分浅色和深色，可以叠加由真实高程画成的彩铅地形。数据和图片都在包里，显示地图时不访问其他网站。

![东亚一带的地图，带彩铅地形、中文城市名和地标插画](docs/light.webp)

![同一处的深色主题](docs/dark.webp)

## 安装

```bash
npm install github:dancancer/painted-atlas maplibre-gl
```

需要 maplibre-gl 6，或 5.24.2 以上的 5.x。

npm 12 默认不装 GitHub 上的包，会报 `EALLOWGIT`。在项目的 `.npmrc` 里写一行 `allow-git=root` 就可以了。

## 使用

```js
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { paintedAtlas } from "painted-atlas";

const map = new maplibregl.Map({ container: "map", style: { version: 8, sources: {}, layers: [] }, center: [105, 32], zoom: 3, maxZoom: 14 });
const atlas = await paintedAtlas(map, { lang: "zh", theme: "light" });
```

Vite、webpack 5 和不打包的网页都能用。

用打包工具时，MapLibre 6 要在建地图之前指定它的 worker 文件，不写的话图上只有海。MapLibre 5 不用写。Vite 的写法：

```js
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
maplibregl.setWorkerUrl(workerUrl);
```

webpack 5 的写法：

```js
maplibregl.setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).href);
```

Vite 7 和更早的版本还要在 `vite.config.js` 里加一项，否则开发时找不到包里的图片和数据，`paintedAtlas` 会报错。Vite 8 不用加：

```js
export default { optimizeDeps: { exclude: ["painted-atlas"] } };
```

Vite 6 和更早的版本打包时不认最外层的 `await`。可以把上面的代码放进 async 函数，或者在同一个文件里再加 `build: { target: "es2022" }`。

不打包的网页可以照这样写，里面的地址换成文件实际放的位置：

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

  const map = new maplibregl.Map({ container: "map", style: { version: 8, sources: {}, layers: [] }, center: [105, 32], zoom: 3, maxZoom: 14 });
  await paintedAtlas(map, { lang: "zh" });
</script>
```

所有文件齐了才一次画上，浏览器要下载约 1.6 MB（服务器没有开压缩时是 4.3 MB）。下载失败时 `paintedAtlas` 会报错，地图上什么都不留。下载途中移除地图不会出错。

### 选项

| 选项 | 默认 | 说明 |
| --- | --- | --- |
| `lang` | `"zh"` | 名字写中文（`"zh"`）还是英文（`"en"`）。没有中文名的写原文 |
| `theme` | `"light"` | 浅色（`"light"`）或深色（`"dark"`） |
| `colors` | | 换掉一部分颜色，两种主题分开写，例如 `{ light: { sea: "#cde4ee" }, dark: { name: "white" } }` |
| `relief` | | 地形图块的地址，例如 `"/tiles/{theme}/{z}/{x}/{y}.webp"`。`{theme}` 会换成 `light` 或 `dark`，不写就两种主题用同一套。不给这个选项就没有地形 |
| `reliefTop` | `8` | 图块画到第几级。再放大一级开始变淡，放大两级后不显示 |

`colors` 可以改这几样：`sea` 海面、`shallow` 近岸浅水、`foam` 岸边的浪、`land` 陆地、`coast` 海岸线、`town` 城市圆点、`name` 名字。

### 方法

| 方法 | 说明 |
| --- | --- |
| `atlas.avoid(points)` | 页面自己在地图上画了圆圈时，让名字和插画避开。每次给全部的点 |
| `atlas.setLang(lang)` | 换语言 |
| `atlas.setTheme(theme)` | 换主题 |
| `atlas.remove()` | 从地图上拿掉。地图已经移除时不用调用 |

`avoid` 的每个点是 `{ lng, lat, size }`，`size` 是圆圈的直径（像素），不写按 40 算。也可以直接给 MapLibre 的坐标，例如 `marker.getLngLat()`。没有坐标或坐标不对的点会略过。点变了再调用一次就行，缩放和移动时会自动重排。

```js
atlas.avoid([{ lng: 114.3, lat: 30.6, size: 58 }, { lng: 139.7, lat: 35.7 }]);
```

### 注意

- 底图垫在地图已有的图层下面，样式里的 `background` 图层除外。
- 图层、数据源和图片的名字都以 `painted-atlas-` 开头。想把自己的图层放到城市名下面，可以写 `map.addLayer(layer, "painted-atlas-names")`。
- 名字用系统字体画，样式里不要写 `glyphs`，否则 MapLibre 会先去那个地址找字。
- `map.setStyle()` 会清空地图，换样式后要重新画。`diff: false` 不能省，否则新样式下载期间底图会画到旧样式上，随后一起被清掉：

  ```js
  atlas.remove();
  map.setStyle(style, { diff: false });
  atlas = await paintedAtlas(map, { lang: "zh" });
  ```

## 地形图块

包里没有地形图块，要用这个仓库里的工具自己画，再放到网站上。没有陆地的图块不会生成，服务器对它们回 404 就行，MapLibre 会照常显示。没有地形时，图上会多几处雪山和松树的插画。

需要 Node.js、[uv](https://docs.astral.sh/uv/) 和约 3 GB 硬盘空间（画到 5 级）。

```bash
git clone https://github.com/dancancer/painted-atlas.git
cd painted-atlas
npm install                                             # 海岸线数据
uv run --project relief python relief/data.py           # 下载约 540 MB，处理成网格
uv run --project relief python relief/tiles.py pencil tiles/light --top 5
uv run --project relief python relief/tiles.py pencil tiles/dark --top 5 --dark
```

把 `tiles/` 里的两个文件夹放到网站的 `/tiles/` 下面，然后这样用。`reliefTop` 要和 `--top` 一样：

```js
await paintedAtlas(map, { relief: "/tiles/{theme}/{z}/{x}/{y}.webp", reliefTop: 5 });
```

画到 5 级的地形从 6 级开始变淡，7 级以上不显示。想放大后还看得到，就要多画几级。高程数据每个点约 1.85 公里，画到 8 级还清楚，再细就糊了。下面是画一套图块大约要多少，浅色和深色各算一套。大小和时间是在 M3 Max 上用 4 个进程试画 170 多块后推算的：

| 画到 | 图块 | 大小 | 时间 |
| --- | --- | --- | --- |
| 5 级 | 1000 块 | 40 MB | 十几分钟 |
| 6 级 | 3400 块 | 130 MB | 40 分钟 |
| 7 级 | 1.2 万块 | 500 MB | 2 小时 |
| 8 级 | 4.3 万块 | 1.8 GB | 8 小时 |

`--procs` 是同时用几个进程，默认 4。`--box 西,南,东,北` 只画一块地方。中断后再运行会接着画。

画法放在 `relief/styles/`，一个文件一种。要加新的画法，照着 `pencil.py` 写一个 `paint` 函数，再把文件名传给 `tiles.py`。

## 地图上不画什么

与中国有关的地方按中国的口径处理，地名依照中国地图的写法。外国地名用大陆通行的译名，小城镇的译名大多取自 GeoNames，没有逐个核对。图上没有国界、省界和国家名。归属有争议的地方不放插画，也不标名字，只有不到二十座较大的城市例外。

## 署名

地名来自 [GeoNames](https://www.geonames.org)，许可是 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，用这个包的网页必须注明。MapLibre 的署名栏会自动写上。如果关掉了署名栏（`attributionControl: false`），请在页面上另外写明，例如“地名来自 GeoNames（CC BY 4.0），有改动”，并附上两处链接。

## 开发

```bash
npm install
npm run demo     # 演示页，可以切换地形、语言、深浅色和示例圆圈
npm run check    # 检查类型
npm test
npm run dist     # 改了 src/ 以后重新生成 dist/，一起提交
uv run --project relief pytest relief/tests   # 画地形的工具，要先运行过 relief/data.py，没有数据时全部跳过
```

`dist/` 放在仓库里，这样从 GitHub 安装时不用再编译。演示页从 `tiles/light` 和 `tiles/dark` 读地形图块，画到了第几级由程序自己看，没有时只显示平面底图。新画了图块要重新启动演示页。

### 地名

改地名用 `tools/` 里的三张表：`places.tsv` 是中国的县市和国内外有名的小地方，`names.tsv` 改外国地名的译名，`famous.txt` 定哪些地方早点出现。改完运行下面的命令，会重新生成 `assets/cities.json`。

```bash
python3 tools/cities.py
```

需要 macOS 和 Python 3.10 以上，繁体转简体用的是系统自带的功能。要用的数据都在仓库里：`tools/places.json.gz`（0.3 MB，整理自 Natural Earth）和 `tools/geonames.tsv.gz`（1.3 MB，摘自 GeoNames 2026 年 6 月 16 日的 `cities500`）。没有改动时，生成的文件和仓库里的逐字节相同。换用新版 GeoNames 的方法写在 `tools/cities.py` 开头。

### 插画

插画是为这个项目用图像生成工具画的。原图在 `tools/art/`，画在洋红底上，一格一个。`uv run tools/art.py` 去掉底色，排成 `assets/` 里的三张图。插画放在哪里写在 `src/spots.ts`。

## 许可

代码和插画用 [MIT 许可](LICENSE)。数据来源和各自的许可见 [THIRD_PARTY.md](THIRD_PARTY.md)。
