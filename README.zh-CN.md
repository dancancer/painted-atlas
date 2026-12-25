# Painted Atlas 世界绘卷

[English](README.md) | 简体中文

Painted Atlas 是用于 [MapLibre GL JS](https://maplibre.org/maplibre-gl-js/docs/) 的手绘风格世界底图，包含陆地、中英文地名，以及地标和动物插画。所有数据和图片均包含在包内，无需 API 密钥、瓦片服务器或字体服务器。

![浅色主题，叠加地形瓦片](docs/light.zh-CN.webp)

| 深色主题，叠加地形瓦片 | 浅色主题，无地形瓦片 |
| --- | --- |
| ![深色主题，叠加地形瓦片](docs/dark.zh-CN.webp) | ![浅色主题，无地形瓦片](docs/plain.zh-CN.webp) |

地形瓦片为可选内容，不包含在包内，参见[地形瓦片](#地形瓦片)。

## 特性

- 约 24,000 个地名，其中约 15,500 个提供中文名称
- 浅色和深色主题，颜色可配置
- 可选的彩铅风格地形，使用栅格瓦片
- 地名和插画自动避让圆形标记
- 提供 TypeScript 类型定义

海岸线采用 1:10,000,000 数据。底图适用于世界、大洲和国家范围的展示，不适用于街道级地图。

## 环境要求

`maplibre-gl` 6.x，或 5.24.2 及以上的 5.x 版本。

## 安装

从 GitHub 安装：

```sh
npm install github:dancancer/painted-atlas maplibre-gl
```

npm 12 默认禁止安装来自 GitHub 的包，并报告错误 `EALLOWGIT`。如需允许安装，在项目的 `.npmrc` 文件中添加以下配置：

```ini
allow-git=root
```

## 使用

以下示例基于 Vite 8 和 MapLibre GL JS 6。其他环境参见[环境配置](#环境配置)。

添加地图容器，并设置高度：

```html
<div id="map" style="height: 100vh"></div>
```

使用空样式创建地图，并传入 `paintedAtlas()`：

```js
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import { paintedAtlas } from "painted-atlas";

maplibregl.setWorkerUrl(workerUrl);

const map = new maplibregl.Map({
	container: "map",
	style: { version: 8, sources: {}, layers: [] },
	center: [105, 32],
	zoom: 3,
	maxZoom: 14,
});

const atlas = await paintedAtlas(map, { lang: "zh" });
```

MapLibre GL JS 6 从单独的文件加载 worker。如果地图仅显示海面，表示 worker 加载失败。请检查传入 `setWorkerUrl()` 的地址，并确认服务器返回 `.mjs` 文件时使用 `text/javascript` 类型。nginx 的默认配置不满足该要求。

包内文件共 4.3 MB，经 gzip 压缩后为 1.6 MB。所有文件加载完成后显示底图。

## 环境配置

### webpack 5

将 `workerUrl` 的导入语句和 `setWorkerUrl()` 调用替换为以下代码：

```js
maplibregl.setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).href);
```

### MapLibre GL JS 5

安装 `maplibre-gl@5`，并移除 `workerUrl` 的导入语句和 `setWorkerUrl()` 调用。MapLibre GL JS 5 无需设置 worker 地址。

### Vite 7 及更早版本

在 `vite.config.js` 中将该包排除在依赖预构建之外。否则开发服务器无法解析包内文件，`paintedAtlas()` 返回的 Promise 将被拒绝。

```js
export default {
	optimizeDeps: { exclude: ["painted-atlas"] },
	build: { target: "es2022" }, // Vite 6 及更早版本：启用顶层 await
};
```

### 不使用打包工具

以下页面需要 MapLibre GL JS 6。请根据包在服务器上的位置调整路径。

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
		center: [105, 32],
		zoom: 3,
		maxZoom: 14,
	});
	await paintedAtlas(map, { lang: "zh" });
</script>
```

如需将文件复制到其他目录，须保持以下结构：

- `painted-atlas` 的 `dist` 和 `assets` 目录位于同一父目录下。
- `maplibre-gl-worker.mjs` 与 `maplibre-gl.mjs` 位于同一目录。

## API 参考

### `paintedAtlas(map, options?)`

```ts
function paintedAtlas(map: maplibregl.Map, options?: Options): Promise<Atlas>;
```

将底图添加到 `map`。该函数可在地图样式加载完成前调用。如果文件加载失败，Promise 将被拒绝，地图内容不变。

#### 选项

| 选项 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `lang` | `"zh" \| "en"` | `"zh"` | 地名语言。设为 `"zh"` 时，无中文名称的地点显示原名。 |
| `theme` | `"light" \| "dark"` | `"light"` | 颜色主题。 |
| `colors` | `{ light?, dark? }` | | 各主题的自定义颜色，参见[颜色](#颜色)。 |
| `relief` | `string` | | 地形瓦片的 URL 模板，例如 `"/tiles/{theme}/{z}/{x}/{y}.webp"`。`{theme}` 会替换为 `light` 或 `dark`。未设置时不显示地形。 |
| `reliefTop` | `number` | `8` | 地形瓦片的最高缩放级别。地形从 `reliefTop + 1` 级开始淡出，从 `reliefTop + 2` 级起不再显示。 |

#### 颜色

| 键 | 对应元素 |
| --- | --- |
| `sea` | 海面 |
| `shallow` | 近岸浅水 |
| `foam` | 沿岸浪花 |
| `land` | 陆地和地名描边 |
| `coast` | 海岸线 |
| `town` | 城市圆点 |
| `name` | 地名 |

颜色值支持 CSS 颜色名称、十六进制、`rgb()` 和 `hsl()`，不支持 `var()` 等其他格式。未设置的键使用默认值。

```js
await paintedAtlas(map, {
	colors: {
		light: { sea: "#cde4ee" },
		dark: { name: "white" },
	},
});
```

### `atlas.avoid(points)`

避免地名和插画与页面绘制在地图上的圆形元素（例如标记）重叠。无法移动的地名和插画将被隐藏。

```js
atlas.avoid([
	{ lng: 114.3, lat: 30.6, size: 58 },
	{ lng: 139.7, lat: 35.7 },
]);
```

| 属性 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `lng`、`lat` | `number` | | 圆心坐标。坐标缺失或无效的点将被忽略。 |
| `size` | `number` | `40` | 圆的直径，单位为像素。 |

支持传入 MapLibre 的 `LngLat` 对象。每次调用都会替换之前传入的点。移动或缩放地图时，布局自动更新。

### `atlas.setLang(lang)`

设置地名语言，可选值为 `"zh"` 和 `"en"`。

### `atlas.setTheme(theme)`

设置颜色主题，可选值为 `"light"` 和 `"dark"`。

### `atlas.remove()`

从地图中移除底图的全部图层、数据源和图片，不影响其他图层。调用 `map.remove()` 后无需再调用 `atlas.remove()`。

### 类型

该包导出以下类型：`Atlas`、`Options`、`Colors`、`Point`、`Lang` 和 `Theme`。

## 与其他图层配合使用

### 图层顺序

底图插入到地图已有图层的下方。位于样式底部的 `background` 和 `custom` 图层会被底图覆盖。之后添加的图层位于底图上方。

如需将图层置于陆地之上、地名之下，将 `beforeId` 参数设为 `painted-atlas-names`：

```js
map.addLayer(layer, "painted-atlas-names");
```

底图的所有图层、数据源和图片的 ID 均以 `painted-atlas-` 开头。

### 更换样式

`map.setStyle()` 会移除底图。请使用 `let` 声明 `atlas`，并在更换样式后重新添加底图：

```js
atlas.remove();
map.setStyle(style, { diff: false });
atlas = await paintedAtlas(map, { lang: "zh" });
```

当 `style` 为 URL 时，必须设置 `diff: false`。否则，底图可能在新样式加载期间被添加到旧样式中，并随旧样式一起移除。

### 字体

地名使用系统字体渲染。请勿在地图样式中设置 `glyphs`，否则 MapLibre 会先请求字体文件，再使用系统字体。

## 地形瓦片

山脉、植被、河流和湖泊由栅格瓦片呈现。缩放级别 0 至 5 的瓦片可直接下载：[`relief-0-5.tar`](https://github.com/dancancer/painted-atlas/releases/download/relief-v1/relief-0-5.tar)（57 MB），其中浅色主题 35 MB，深色主题 21 MB。将压缩包解压到网站的 `/tiles/` 目录，然后[添加到地图](docs/relief.zh-CN.md#添加到地图)。

如需生成其他缩放级别或其他样式的瓦片，参见[生成地形瓦片](docs/relief.zh-CN.md)。

## 署名

大部分地名来源于 [GeoNames](https://www.geonames.org) 数据，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 许可。使用该包的应用必须显示署名。MapLibre 的 `AttributionControl` 默认显示该署名。

如果通过 `attributionControl: false` 禁用了该控件，需在页面其他位置添加署名：

```html
地名数据：<a href="https://www.geonames.org">GeoNames</a>（<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>），有修改
```

## 参与贡献

参见[贡献指南](CONTRIBUTING.zh-CN.md)。

## 许可证

代码和插画采用 [MIT 许可证](LICENSE)。数据来源及其许可证参见 [THIRD_PARTY.md](THIRD_PARTY.md)。
