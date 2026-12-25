# 生成地形瓦片

[English](relief.md) | 简体中文

本文介绍如何生成彩铅风格的地形瓦片，并将其添加到地图。瓦片根据 [ETOPO 2022](https://doi.org/10.25921/fd45-gt74) 高程数据，以及 [Natural Earth](https://www.naturalearthdata.com) 的植被、河流和湖泊数据渲染。

缩放级别 0 至 5 的瓦片可直接下载：[`relief-0-5.tar`](https://github.com/dancancer/painted-atlas/releases/download/relief-v1/relief-0-5.tar)。使用现成的瓦片时，可直接阅读[添加到地图](#添加到地图)。

## 前提条件

- Git
- Node.js 22.12 或更高的 LTS 版本
- [uv](https://docs.astral.sh/uv/)
- 3 GB 可用磁盘空间（缩放级别 0 至 5）

## 生成瓦片

1. 克隆仓库并安装依赖。脚本从 `world-atlas` 包读取海岸线数据。

	```sh
	git clone https://github.com/dancancer/painted-atlas.git
	cd painted-atlas
	npm install
	```

2. 下载并处理源数据。下载量为 520 MB，数据保存在 `.cache/relief`。如需使用其他目录，设置环境变量 `RELIEF_DATA`。

	```sh
	uv run --project relief python relief/data.py
	```

3. 分别渲染两种主题的瓦片。以下命令渲染缩放级别 0 至 5。如需选择其他范围，参见[缩放级别](#缩放级别)。

	```sh
	uv run --project relief python relief/tiles.py pencil tiles/light --top 5
	uv run --project relief python relief/tiles.py pencil tiles/dark --top 5 --dark
	```

	按 Ctrl+C 可中断渲染。再次运行相同的命令可继续渲染，已有的瓦片会被跳过。

4. 预览瓦片。演示页面显示 `tiles/light` 和 `tiles/dark` 中的瓦片。

	```sh
	npm run demo
	```

## 添加到地图

将 `tiles/light` 和 `tiles/dark` 复制到网站的 `/tiles/` 目录。将 `relief` 设为瓦片的 URL 模板，将 `reliefTop` 设为 `--top` 的值：

```js
await paintedAtlas(map, {
	relief: "/tiles/{theme}/{z}/{x}/{y}.webp",
	reliefTop: 5,
});
```

不含陆地的瓦片不会生成。对于这些瓦片的请求，服务器必须返回 404 状态码，不能返回 `index.html` 等回退页面。

如需两种主题共用一套瓦片，将 `{theme}` 替换为目录名，例如 `/tiles/light/{z}/{x}/{y}.webp`。

## 缩放级别

在缩放级别 `reliefTop + 1` 及以下，地形完整显示。从 `reliefTop + 2` 级起，地形不再显示。如需在更高的缩放级别显示地形，增大 `--top` 的值。

高程数据的分辨率为 1 角分，约 1.85 公里。高于 8 级的瓦片不包含更多细节。

下表列出单个主题的资源需求。7 级和 8 级的数值根据每级 45 块抽样瓦片估算。渲染时间为在 Apple M3 Max 上使用 4 个进程的估算值。

| `--top` | 瓦片数量 | 浅色主题大小 | 深色主题大小 | 渲染时间 |
| --- | --- | --- | --- | --- |
| `5` | 988 | 35 MB | 21 MB | 10 分钟 |
| `6` | 3,282 | 121 MB | 66 MB | 30 分钟 |
| `7` | 11,300 | 420 MB | 190 MB | 1.5 小时 |
| `8` | 40,400 | 1.4 GB | 510 MB | 6 小时 |

## 命令参考

```sh
uv run --project relief python relief/tiles.py <style> <output> [options]
```

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `<style>` | | 绘制样式：`pencil`，或[自定义样式](#自定义绘制样式)的名称。 |
| `<output>` | | 输出目录。 |
| `--top` | `6` | 最高缩放级别。 |
| `--dark` | | 渲染深色主题。 |
| `--procs` | `4` | 进程数。 |
| `--box` | `-180,-90,180,90` | 渲染范围，单位为度，依次为西、南、东、北。第一个值为负数时必须使用等号，例如 `--box=-10,35,30,60`。 |

## 自定义绘制样式

`relief/styles/` 中的每个文件定义一种绘制样式。样式必须提供函数 `paint` 以及常量 `PAD` 和 `REACH`，示例参见 `relief/styles/pencil.py`。将不含扩展名 `.py` 的文件名作为 `<style>` 传入。
