# 贡献指南

[English](CONTRIBUTING.md) | 简体中文

问题反馈和功能建议请提交至 [GitHub Issues](https://github.com/dancancer/painted-atlas/issues)。

## 开发环境

需要安装以下工具：

- Git
- Node.js 22.12 或更高的 LTS 版本
- [uv](https://docs.astral.sh/uv/)，用于地形脚本和 `tools/art.py`

```sh
git clone https://github.com/dancancer/painted-atlas.git
cd painted-atlas
npm install
npm run demo
```

演示页面提供语言、主题和示例标记的切换选项。如果 `tiles/light` 和 `tiles/dark` 中包含[地形瓦片](docs/relief.zh-CN.md)，页面会同时显示地形。渲染新的缩放级别后，需重新运行 `npm run demo`。

## 命令

| 命令 | 说明 |
| --- | --- |
| `npm run check` | 执行类型检查。 |
| `npm test` | 执行地图代码和数据的测试。 |
| `npm run dist` | 将 `src/` 构建到 `dist/`。 |
| `uv run --project relief pytest relief/tests` | 执行地形脚本的测试。如果没有 `relief/data.py` 生成的数据，测试会被跳过。 |

`dist/` 纳入版本控制。修改 `src/` 后，需运行 `npm run dist` 并提交更新后的文件。

## 地名

地名在 `tools/` 中定义。请根据修改内容选择文件：

| 文件 | 内容 | 格式 |
| --- | --- | --- |
| `places.tsv` | 中国的县市，以及各国知名的小型地点 | 中文名、英文名、经度、纬度、权重 |
| `names.tsv` | 对 GeoNames 中国外地名的更正 | 国家代码、GeoNames 名称、中文名 |
| `famous.txt` | 地点最晚开始显示的缩放级别 | 缩放级别，后接中文名 |
| `cities.py` 中的 `RENAMED` | 对 10 万人口及以上城市名称的更正 | Python 字典 |

`.tsv` 文件的各列以制表符分隔。详细格式参见各文件开头的注释。

修改后重新生成 `assets/cities.json`：

```sh
python3 tools/cities.py
```

该脚本需要 macOS 和 Python 3.10 及以上版本，并使用 macOS 的系统功能将繁体中文转换为简体中文。

如需更新 GeoNames 数据，下载并解压 [`cities500.zip`](https://download.geonames.org/export/dump/cities500.zip)，然后将文本文件传入脚本。脚本会同时更新 `tools/geonames.tsv.gz`。

```sh
python3 tools/cities.py cities500.txt
```

## 插画

源图存放在 `tools/art/`。每张源图为网格排列，背景为洋红色，每格一幅插画。修改后重新生成 `assets/` 中的图片：

```sh
uv run tools/art.py
```

插画的位置在 `src/spots.ts` 中定义，条目顺序必须与网格顺序一致。`PLACES` 中的插画仅在 `assets/cities.json` 中存在距其位置 0.1 度以内的城市时显示。
