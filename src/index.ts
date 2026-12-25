import type { FeatureCollection } from "geojson";
import type { AddLayerObject, GeoJSONSource, Map as Maplibre, RasterTileSource, SourceSpecification } from "maplibre-gl";
import { AROUND, ART, DOT, room, settle, SLIM, STEPS, TEXT, type Row, type Stand, type Stops, type Town } from "./room.js";
import { ISLETS, LAND, PLACES, SEA } from "./spots.js";
import { land } from "./world.js";

export type Lang = "zh" | "en";
export type Theme = "light" | "dark";
/** Color names, hex, rgb() or hsl(). shallow is the water near the coast, foam the waves along it, town the city dots. */
export type Colors = { sea: string; shallow: string; foam: string; land: string; coast: string; town: string; name: string };
/** A circle that the page draws on the map. size is its diameter in pixels, 40 by default. A MapLibre LngLat works too. */
export type Point = { lng: number; lat: number; size?: number };

export type Options = {
  /** Language of the place names, zh by default. A place that has no Chinese name keeps its original name. */
  lang?: Lang;
  /** Color theme, light by default. */
  theme?: Theme;
  /** Colors that replace the defaults, set separately for each theme. */
  colors?: Partial<Record<Theme, Partial<Colors>>>;
  /** URL template of the relief tiles, for example /tiles/{theme}/{z}/{x}/{y}.webp. {theme} becomes light or dark. Without it, the map has no relief. */
  relief?: string;
  /** Highest zoom level that the relief tiles cover, 8 by default. Relief starts to fade one level above it and disappears two levels above it. */
  reliefTop?: number;
};

export type Atlas = {
  /** Moves or hides place names and drawings that would overlap these circles. Pass the full list every time it changes. Points with invalid coordinates are ignored. */
  avoid(points: Point[]): void;
  setLang(lang: Lang): void;
  setTheme(theme: Theme): void;
  /** Removes the atlas and keeps the page's own layers. Not needed after map.remove(). */
  remove(): void;
};

const COLORS: Record<Theme, Colors> = {
  light: { sea: "#bfe3f2", shallow: "#cfecf6", foam: "#e4f6fa", land: "#fdf3da", coast: "#c79a63", town: "#e8734f", name: "#6b4a2b" },
  dark: { sea: "#14263a", shallow: "#193049", foam: "#213d59", land: "#3a4350", coast: "#8a7352", town: "#f08a66", name: "#f0e2c8" } };
const ink = (c: Colors) => ({
  sea: { "background-color": c.sea }, shallow: { "line-color": c.shallow }, foam: { "line-color": c.foam }, land: { "fill-color": c.land }, coast: { "line-color": c.coast },
  islets: { "circle-color": c.land, "circle-stroke-color": c.coast }, names: { "text-color": c.name, "text-halo-color": c.land } });

// 图层、数据源和图片的名字都带上前缀，不和页面自己的撞上
const PREFIX = "painted-atlas-", id = (name: string) => PREFIX + name;
// 系统的西文字体排在前面：苹方缺不少带符号的字母，画出来符号会掉到旁边
const FONTS = ["system-ui", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", "sans-serif"];
const SHOWN = ["step", ["zoom"], 600, ...STEPS.flat()] as unknown as number;
const smooth = (stops: Stops) => ["interpolate", ["linear"], ["zoom"], ...stops.flat()] as unknown as number;
const points = (rows: Row[]): FeatureCollection =>
  ({ type: "FeatureCollection", features: rows.map(([x, y, properties]) => ({ type: "Feature", properties, geometry: { type: "Point", coordinates: [x, y] } })) });

/** 一行字有多宽，按字高算。和地图一样一个字一个字量。 */
function ruler() {
  const pen = document.createElement("canvas").getContext("2d")!, widths = new Map<string, number>();
  pen.font = `48px ${FONTS.join(",")}`;
  return (text: string) => [...text].reduce((sum, c) => {
    if (!widths.has(c)) widths.set(c, pen.measureText(c).width / 48);
    return sum + widths.get(c)!;
  }, 0);
}

/** 城市的小圆点。和名字放在同一层，名字放不下时圆点也不画。 */
function town(m: Maplibre, color: string) {
  const c = document.createElement("canvas"); c.width = c.height = 24;
  const g = c.getContext("2d")!;
  g.beginPath(); g.arc(12, 12, 9, 0, 7); g.fillStyle = color; g.fill(); g.lineWidth = 3; g.strokeStyle = "#fff"; g.stroke();
  const picture = g.getImageData(0, 0, 24, 24);
  if (m.hasImage(id("town"))) m.updateImage(id("town"), picture); else m.addImage(id("town"), picture, { pixelRatio: 2 });
}

/** 图片是一格一格排好的，按格切开给地图用。snug 时去掉四周的空白，免得空白也挡住旁边的名字。返回每张的宽和高。 */
function cut(m: Maplibre, img: HTMLImageElement, columns: number, names: string[], snug = false) {
  const size = img.naturalWidth / columns, c = document.createElement("canvas"); c.width = c.height = size;
  const g = c.getContext("2d", { willReadFrequently: true })!;
  return new Map(names.map((name, i) => {
    g.clearRect(0, 0, size, size); g.drawImage(img, i % columns * size, Math.floor(i / columns) * size, size, size, 0, 0, size, size);
    let whole = g.getImageData(0, 0, size, size);
    if (snug) {
      let [w, n, e, s] = [size, size, 0, 0];
      for (let k = 3; k < whole.data.length; k += 4) if (whole.data[k]! > 40) { const x = (k >> 2) % size, y = Math.floor((k >> 2) / size); w = Math.min(w, x); n = Math.min(n, y); e = Math.max(e, x + 1); s = Math.max(s, y + 1); }
      whole = g.getImageData(w, n, Math.max(1, e - w), Math.max(1, s - n));
    }
    m.addImage(id(name), whole, { pixelRatio: 2 });
    return [name, [whole.width / 2, whole.height / 2]] as [string, [number, number]];
  }));
}

/** Adds the hand-drawn base map to a map. Rejects and leaves the map unchanged if a file can't be downloaded. */
export async function paintedAtlas(map: Maplibre, { lang = "zh", theme = "light", colors, relief, reliefTop = 8 }: Options = {}): Promise<Atlas> {
  const gone = new AbortController(), { signal } = gone, leave = () => gone.abort();
  map.once("remove", leave);
  // 报错时带上地址：有的服务器找不到文件也回首页，只看原来的报错猜不出是哪里不对
  const named = <T>(url: URL, file: Promise<T>) => file.catch(e => { throw new Error(`${url} ${e.message}`, { cause: e }); });
  const json = (url: URL) => named(url, fetch(url, { signal }).then(r => { if (!r.ok) throw new Error(`${r.status}`); return r.json(); }));
  const picture = (url: URL) => { const img = new Image(); img.crossOrigin = "anonymous"; img.src = url.href; return named(url, img.decode().then(() => img)); };
  // 地址要照这样写全，打包工具才认得出来
  const files = await Promise.all([json(new URL("../assets/land-10m.json", import.meta.url)), json(new URL("../assets/cities.json", import.meta.url)),
    picture(new URL("../assets/places.webp", import.meta.url)), picture(new URL("../assets/sea.webp", import.meta.url)), picture(new URL("../assets/land.webp", import.meta.url))]).catch(e => { if (!signal.aborted) throw e; });
  // 样式还没载入时 getStyle 是空的，这时什么都加不上去
  if (!signal.aborted && !map.getStyle()) await new Promise<unknown>(done => { map.once("styledata", done); signal.addEventListener("abort", done); });

  const palette = () => ({ ...COLORS[theme], ...colors?.[theme] }), tiles = () => [relief!.replaceAll("{theme}", theme)];
  const fill = (name: string, rows: Row[]) => map.getSource<GeoJSONSource>(id(name))?.setData(points(rows));
  let towns: Town[], stands: Stand[], span: (text: string) => number, busy: Point[] = [], level = 0;
  const arrange = () => {
    if (signal.aborted) return;
    const { art, cities } = room(map, { towns, stands, lang, relief: !!relief, points: busy, span });
    fill("art", art); fill("cities", cities);
  };
  // 停下来重排一次；一路缩放时每过一级也重排一次，这一级的名字不用等手停下才出来
  const zoomed = () => { if (level !== (level = Math.floor(map.getZoom()))) arrange(); };

  if (files && !signal.aborted) {
    const [topo, cities, places, sea, wild] = files;
    towns = cities; span = ruler(); level = Math.floor(map.getZoom());
    stands = settle(towns, cut(map, places, 4, PLACES.map(p => p[0]), true)); cut(map, sea, 3, SEA.map(p => p[0])); cut(map, wild, 4, LAND.map(p => p[0]));
    town(map, palette().town); map.addImage(id("pin"), { width: 48, height: 48, data: new Uint8Array(48 * 48 * 4) });

    const sources: Record<string, SourceSpecification> = {
      land: { type: "geojson", data: land(topo), tolerance: 0.7 },
      islets: { type: "geojson", data: points(ISLETS.map(([x, y]) => [x, y, {}])) },
      cities: { type: "geojson", data: points([]), attribution: '<a href="https://www.geonames.org" target="_blank" rel="noopener">GeoNames</a> (<a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>), modified' },
      art: { type: "geojson", data: points([]) },
      ...(relief && { relief: { type: "raster", tiles: tiles(), tileSize: 512, maxzoom: reliefTop } }) };
    for (const [name, source] of Object.entries(sources)) map.addSource(id(name), source);

    const c = ink(palette()), round = { "line-join": "round", "line-cap": "round" } as const;
    // 从第几级起画、画到第几级为止
    const open = ["all", [">=", ["zoom"], ["coalesce", ["get", "from"], 0]], ["<", ["zoom"], ["coalesce", ["get", "to"], 99]]], icon = ["concat", PREFIX, ["get", "icon"]] as never;
    const layers: AddLayerObject[] = [
      { id: "sea", type: "background", paint: c.sea },
      { id: "shallow", type: "line", source: "land", layout: round, paint: { ...c.shallow, "line-width": ["interpolate", ["linear"], ["zoom"], 1, 7, 6, 26] } },
      { id: "foam", type: "line", source: "land", layout: round, paint: { ...c.foam, "line-width": ["interpolate", ["linear"], ["zoom"], 1, 3.5, 6, 13] } },
      { id: "land", type: "fill", source: "land", paint: c.land },
      { id: "coast", type: "line", source: "land", layout: round, paint: { ...c.coast, "line-width": ["interpolate", ["linear"], ["zoom"], 1, 1.2, 6, 3] } },
      { id: "islets", type: "circle", source: "islets", minzoom: 1.5, paint: { ...c.islets, "circle-radius": ["interpolate", ["linear"], ["zoom"], 3, 1, 8, 5], "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 3, 0.8, 8, 2.5] } },
      ...(relief ? [{ id: "relief", type: "raster", source: "relief", maxzoom: reliefTop + 2,
        paint: { "raster-fade-duration": 120, "raster-opacity": ["interpolate", ["linear"], ["zoom"], reliefTop + 1, 1, reliefTop + 2, 0] } }] as AddLayerObject[] : []),
      { id: "sea-art", type: "symbol", source: "art", filter: ["==", ["get", "kind"], "sea"], maxzoom: 5.5, layout: { "icon-image": icon, "icon-size": ["interpolate", ["linear"], ["zoom"], 1, 0.3, 5, 0.75] } },
      // 地图从上往下摆放，这层在最下面，城市名和地标先占位置
      { id: "land-art", type: "symbol", source: "art", filter: ["==", ["get", "kind"], "land"], maxzoom: 7, layout: { "icon-image": icon, "icon-size": ["interpolate", ["linear"], ["zoom"], 1, 0.24, 4, 0.46, 7, 0.8], "icon-padding": 0 }, paint: { "icon-opacity": 0.92 } },
      // 名字往哪边写由 room 排好先后，地图从前往后试；画了插画的城市不论大小都有名字
      { id: "names", type: "symbol", source: "cities", minzoom: 1.4, filter: ["all", ["any", ["has", "from"], [">=", ["get", "people"], SHOWN]], open] as never,
        layout: { "icon-image": ["case", ["has", "bare"], "", id("town")], "icon-size": smooth(DOT), "icon-padding": 0, "text-field": ["get", "name"], "text-font": FONTS, "text-size": smooth(TEXT), "text-max-width": 99,
          "text-variable-anchor-offset": ["case", ["has", "foot"], ["get", "foot"], ["literal", AROUND.flatMap(([way, x, y]) => [way, [x, y]])]] as never, "text-justify": "auto", "symbol-sort-key": ["get", "order"], "text-padding": 4 },
        paint: { ...c.names, "text-halo-width": 2 } },
      { id: "place-art", type: "symbol", source: "art", filter: ["all", ["==", ["get", "kind"], "place"], open] as never, layout: { "icon-image": icon, "icon-anchor": "bottom", "icon-size": smooth(ART), "icon-offset": ["get", "aside"], "icon-padding": -SLIM, "icon-overlap": "cooperative" } },
      // 圆圈是页面画的，在它下面垫一张看不见的图占住位置，名字才会绕开
      { id: "pins", type: "symbol", source: "art", filter: ["==", ["get", "kind"], "pin"], layout: { "icon-image": icon, "icon-size": ["get", "size"], "icon-padding": 0, "icon-overlap": "always" } }];
    // 页面自己已经加上的图层留在上面，样式里的底色除外
    const above = map.getStyle().layers.find(l => l.type !== "background")?.id;
    for (const l of layers) map.addLayer({ ...l, id: id(l.id), ..."source" in l && { source: id(l.source as string) } } as AddLayerObject, above);
    arrange();
    map.on("zoom", zoomed); map.on("moveend", arrange);
  }

  return {
    // 坐标不对的点先去掉：地图换算时会报错，留着它，以后每次移动地图都要再错一次
    avoid(next) { busy = next.filter(p => Number.isFinite(p.lng) && Math.abs(p.lat) <= 90); arrange(); },
    setLang(next) { lang = next; arrange(); },
    setTheme(next) {
      theme = next;
      if (signal.aborted) return;
      if (map.hasImage(id("town"))) town(map, palette().town);
      for (const [layer, paint] of Object.entries(ink(palette()))) if (map.getLayer(id(layer))) for (const [key, color] of Object.entries(paint)) map.setPaintProperty(id(layer), key as never, color as never);
      if (relief?.includes("{theme}")) map.getSource<RasterTileSource>(id("relief"))?.setTiles(tiles());
    },
    remove() {
      if (signal.aborted) return;
      map.off("remove", leave); map.off("zoom", zoomed); map.off("moveend", arrange); leave();
      const { layers = [], sources = {} } = map.getStyle() ?? {}, ours = (name: string) => name.startsWith(PREFIX);
      for (const l of layers) if (ours(l.id)) map.removeLayer(l.id);
      for (const name of Object.keys(sources).filter(ours)) map.removeSource(name);
      for (const name of map.listImages().filter(ours)) map.removeImage(name);
    },
  };
}
