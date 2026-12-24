# 世界绘卷 Painted Atlas

手绘画风的世界地图底图，配合 MapLibre 使用。目前是彩铅画法，地形由真实高程数据画成，另有中英文城市名和地标小插画。

还在搭建，现在只有画地形的工具。地图组件和地名正在从[松鸦](https://github.com/dancancer/pinejay)搬过来。

## 画地形图块

需要 Node.js、[uv](https://docs.astral.sh/uv/) 和约 3 GB 硬盘空间。

```bash
npm install                                             # 海岸线数据
uv run --project relief python relief/data.py           # 下载约 540 MB，处理成网格
uv run --project relief python relief/tiles.py pencil tiles/light --top 5
```

`--top` 是画到第几级，`--box 西,南,东,北` 只画一块地方，`--dark` 画深色版。中断后再运行会接着画。

高程数据每个点约 1.85 公里，画到 8 级还清楚，再放大就糊了。

画法放在 `relief/styles/`，一个文件一种。要加新的画法，照着 `pencil.py` 写一个 `paint` 函数，再把文件名传给 `tiles.py`。

## 测试

```bash
uv run --project relief pytest relief/tests
```

## 许可

代码用 [MIT 许可](LICENSE)。数据来源和各自的许可见 [THIRD_PARTY.md](THIRD_PARTY.md)。
