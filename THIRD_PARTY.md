# 用到的数据 Data sources

[English](#english)

| 用途 | 来源 | 许可 |
| --- | --- | --- |
| 城市和县镇名（`assets/cities.json`、`tools/geonames.tsv.gz`、`tools/places.tsv` 里的位置），挑选了一部分，改过名字、合并过来源 | [GeoNames](https://www.geonames.org) `cities500`，2026 年 6 月 16 日版 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，使用时必须注明来源 |
| 大城市的名字和人口、有争议地方的范围（`assets/cities.json`、`tools/places.json.gz`），经简化并调整归属 | [Natural Earth](https://www.naturalearthdata.com) v5.1.2 | 公有领域 |
| 海岸线（`assets/land-10m.json`） | [topojson/world-atlas](https://github.com/topojson/world-atlas) 2.0.2，数据来自 Natural Earth | ISC，全文见下；数据为公有领域 |
| 高程，用来渲染地形瓦片 | [ETOPO 2022](https://doi.org/10.25921/fd45-gt74)，1 角分，NOAA National Centers for Environmental Information | CC0 1.0，不能用于导航 |
| 植被颜色、河流、湖泊，用来渲染地形瓦片 | [Natural Earth](https://www.naturalearthdata.com) v5.1.2 | 公有领域 |

NOAA 建议这样引用高程数据：NOAA National Centers for Environmental Information. 2022: ETOPO 2022 15 Arc-Second Global Relief Model. https://doi.org/10.25921/fd45-gt74

## English

| Used for | Source | License |
| --- | --- | --- |
| Names of cities, counties and towns (`assets/cities.json`, `tools/geonames.tsv.gz`, positions in `tools/places.tsv`); a selection, with names changed and sources merged | [GeoNames](https://www.geonames.org) `cities500`, version of 16 June 2026 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), the source must be credited |
| Names and population of large cities, outlines of disputed areas (`assets/cities.json`, `tools/places.json.gz`), simplified and with changes to which country places belong to | [Natural Earth](https://www.naturalearthdata.com) v5.1.2 | Public domain |
| Coastline (`assets/land-10m.json`) | [topojson/world-atlas](https://github.com/topojson/world-atlas) 2.0.2, made from Natural Earth data | ISC, full text below; the data is in the public domain |
| Elevation, used to draw the relief tiles | [ETOPO 2022](https://doi.org/10.25921/fd45-gt74), 1 arc-minute, NOAA National Centers for Environmental Information | CC0 1.0, not to be used for navigation |
| Vegetation colours, rivers and lakes, used to draw the relief tiles | [Natural Earth](https://www.naturalearthdata.com) v5.1.2 | Public domain |

NOAA asks for this citation of the elevation data: NOAA National Centers for Environmental Information. 2022: ETOPO 2022 15 Arc-Second Global Relief Model. https://doi.org/10.25921/fd45-gt74

## world-atlas 的许可 License of world-atlas

```text
Copyright 2013-2019 Michael Bostock

Permission to use, copy, modify, and/or distribute this software for any purpose
with or without fee is hereby granted, provided that the above copyright notice
and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH
REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND
FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT,
INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS
OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER
TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF
THIS SOFTWARE.
```
