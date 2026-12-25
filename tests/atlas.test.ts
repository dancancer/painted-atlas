import { featureFilter, type FilterSpecification } from "@maplibre/maplibre-gl-style-spec";
import type * as maplibregl from "maplibre-gl";
import { beforeEach, expect, test, vi } from "vitest";
import real from "../assets/cities.json";
import { paintedAtlas, type Atlas, type Lang, type Options, type Point } from "../src/index.js";
import { PLACES } from "../src/spots.js";

type Town = [number, number, number, string, string?];
// foot 是名字可以写的地方，一个方向跟着一对偏移；bare 是不画圆点的
type Props = { name: string; icon: string; kind: string; order: number; size: number; aside: [number, number]; bare?: boolean; foot?: [string, [number, number], ...unknown[]] };
type Drawn = Props & { x: number; y: number };

const W = 1000, H = 700;
// 坐标是真的，分量按现在的数据写死，改数据不影响这里
const TOWNS = ([[139.75, 35.69, 3568, "东京", "Tokyo"], [121.44, 31.22, 1499, "上海", "Shanghai"], [116.39, 39.9, 1111, "北京", "Beijing"], [113.26, 23.12, 883, "广州", "Guangzhou"], [114.06, 22.55, 758, "深圳", "Shenzhen"],
  [114.17, 22.3, 740, "香港", "Hong Kong"], [114.27, 30.58, 724, "武汉", "Wuhan"], [106.59, 29.57, 646, "重庆", "Chongqing"], [120.62, 31.3, 360, "苏州", "Suzhou"], [104.07, 30.67, 412, "成都", "Chengdu"], [108.89, 34.28, 401, "西安", "Xi'an"], [120.17, 30.25, 301, "杭州", "Hangzhou"],
  [174.76, -36.85, 120, "奥克兰", "Auckland"], [178.44, -18.13, 80, "苏瓦", "Suva"], [-171.76, -13.83, 75, "阿皮亚", "Apia"], [120.95, 31.38, 29, "昆山", "Kunshan"], [139.67, 35.7, 29, "中野区", "Nakano"], [87.6, 43.8, 20, "远处的小城", "Far"], [120.49, 30.75, 3, "乌镇", "Wuzhen"], [7.75, 46.02, 2, "Zermatt"]] as Town[]).sort((a, b) => b[2] - a[2]);

// 假图片，一格 224 见方，四周留白。每格里画着东西的范围（左、上、右、下）照真图量的，后面再加的随便给一个
const INK = [[23,38,200,220], [21,87,202,220], [51,31,173,220], [26,38,198,220], [31,38,193,220], [25,45,199,220], [17,56,206,220], [32,34,191,220], [21,68,202,220], [21,86,203,220], [26,63,197,220], [22,53,201,220], [45,40,178,220], [71,35,152,220], [20,115,204,220], [52,35,172,220], [21,40,202,220], [57,33,166,220]];
const ink = (cell: number) => INK[cell] ?? [22, 30, 202, 218];

type Layer = { id: string; type: string; source?: string; filter?: FilterSpecification; layout: Record<string, unknown>; paint: Record<string, unknown> };
type Source = { type: string; tiles?: string[]; data: { features: { properties: Props; geometry: { coordinates: [number, number] } }[] } };

/** 只会换算坐标的假地图，记下程序交给它的图层和内容。存的时候去掉名字的前缀，写起来短些；order 里是带前缀的原样。 */
class FakeMap {
  center = [0, 0]; zoom = 3; styled = true; gone = false; order: string[] = []; layers = new Map<string, Layer>(); sources = new Map<string, Source>(); images = new Map<string, number[]>(); told = new Map<string, Map<() => void, boolean>>();
  flat = (x: number, y: number) => [(x / 360) * 512 * 2 ** this.zoom, (-Math.asinh(Math.tan((y * Math.PI) / 180)) / 2 / Math.PI) * 512 * 2 ** this.zoom] as const;
  project = ([x, y]: [number, number]) => { if (Number.isNaN(x) || !(Math.abs(y) <= 90)) throw Error("坐标不对"); const [px, py] = this.flat(x, y), [cx, cy] = this.flat(this.center[0]!, this.center[1]!); return { x: px - cx + W / 2, y: py - cy + H / 2 }; };
  getZoom = () => this.zoom;
  getBounds = () => {
    const wide = (W / 512 / 2 ** this.zoom) * 360, cy = this.flat(0, this.center[1]!)[1], back = (py: number) => (Math.atan(Math.sinh((-py / 512 / 2 ** this.zoom) * 2 * Math.PI)) * 180) / Math.PI, [cx] = this.center as [number];
    return { getEast: () => cx + wide / 2, getWest: () => cx - wide / 2, getNorth: () => back(cy - H / 2), getSouth: () => back(cy + H / 2), getCenter: () => ({ lng: cx, lat: this.center[1] }) };
  };
  on = (name: string, run: () => void, once = false) => { this.told.set(name, (this.told.get(name) ?? new Map()).set(run, once)); };
  once = (name: string, run: () => void) => this.on(name, run, true);
  off = (name: string, run: () => void) => { this.told.get(name)?.delete(run); };
  fire = (name: string) => { for (const [run, once] of [...this.told.get(name) ?? []]) { if (once) this.off(name, run); run(); } };
  live = () => { if (this.gone) throw Error("地图已经移除"); return this; };
  hasImage = (id: string) => this.live().images.has(short(id)); listImages = () => [...this.images.keys()].map(long); removeImage = (id: string) => this.images.delete(short(id));
  addImage = (id: string, p: { width: number; height: number }) => this.images.set(short(id), [p.width, p.height]); updateImage = this.addImage;
  addLayer = (l: Layer, before?: string) => { this.layers.set(short(l.id), { ...l, paint: { ...l.paint } }); this.order.splice(before ? this.order.indexOf(before) : this.order.length, 0, l.id); };
  getLayer = (id: string) => this.live().layers.get(short(id)); removeLayer = (id: string) => { this.layers.delete(short(id)); this.order = this.order.filter(o => o !== id); };
  setPaintProperty = (id: string, key: string, value: unknown) => { this.layers.get(short(id))!.paint[key] = value; };
  addSource = (id: string, s: Source) => { this.sources.set(short(id), { ...s }); };
  getSource = (id: string) => { const s = this.live().sources.get(short(id)); return s && { setData: (d: never) => { s.data = d; }, setTiles: (t: string[]) => { s.tiles = t; } }; };
  removeSource = (id: string) => { if ([...this.layers.values()].some(l => l.source === id)) throw Error(`${id} 还有图层在用`); this.sources.delete(short(id)); };
  getStyle = () => this.styled ? { layers: this.order.map(id => this.layers.get(short(id))!), sources: Object.fromEntries([...this.sources].map(([id, s]) => [long(id), s])) } : undefined;
  remove = () => { this.gone = true; this.styled = false; for (const all of [this.layers, this.sources, this.images]) all.clear(); this.order = []; this.fire("remove"); };
}
const PREFIX = "painted-atlas-", short = (id: string) => id.startsWith(PREFIX) ? id.slice(PREFIX.length) : `页面的 ${id}`, long = (id: string) => id.startsWith("页面的 ") ? id.slice(4) : PREFIX + id;
const start = (map: FakeMap, options?: Options) => paintedAtlas(map as unknown as maplibregl.Map, options);

/** 换掉浏览器里才有的东西。返回城市圆点先后涂过的颜色。 */
function browser(towns: unknown = TOWNS, get = async (url: URL, _more: { signal: AbortSignal }): Promise<unknown> => ({ ok: true, json: async () => String(url).endsWith("cities.json") ? towns : NOWHERE })) {
  let cell = 0; const inks: string[] = [];
  const g = { fillStyle: "", clearRect() {}, drawImage: (_img: unknown, x: number, y: number, size: number) => { cell = y / size * 4 + x / size; }, beginPath() {}, arc() {}, fill() { inks.push(this.fillStyle); }, stroke() {}, measureText: (c: string) => ({ width: c > "\u2e80" ? 48 : 26 }), getImageData: (_x: number, _y: number, width: number, height: number) => {
    const data = new Uint8ClampedArray(width * height * 4), [w, n, e, s] = ink(cell) as [number, number, number, number];
    if (width === 224) for (const [x, y] of [[w, n], [e - 1, s - 1]] as const) data[(y * 224 + x) * 4 + 3] = 255;
    return { width, height, data };
  } };
  vi.stubGlobal("document", { createElement: () => ({ getContext: () => g }) });
  vi.stubGlobal("Image", class { naturalWidth = 896; decode = async () => {}; });
  vi.stubGlobal("fetch", get);
  return inks;
}
const NOWHERE = { transform: { scale: [1, 1], translate: [0, 0] }, arcs: [], objects: { land: { geometries: [] } } }; // 陆地很大，这里用不到

/** 看某处、某一级，按图层自己的条件有哪些名字和插画会交去摆放。 */
function look(map: FakeMap, atlas: Atlas, x: number, y: number, zoom: number, pins: Point[] = []) {
  map.center = [x, y]; map.zoom = zoom; atlas.avoid(pins);
  const shown = (source: string, layer: string): Drawn[] => {
    const { filter } = featureFilter(map.layers.get(layer)!.filter, "filter");
    return map.sources.get(source)!.data.features.filter(f => filter({ zoom: Math.floor(zoom) }, { type: 1, properties: f.properties } as never, undefined as never)).map(f => ({ ...f.properties, ...map.project(f.geometry.coordinates) }));
  };
  return { map, names: shown("cities", "names").sort((a, b) => a.order - b.order), art: shown("art", "place-art"), wild: shown("art", "land-art"), pins: shown("art", "pins"), given: map.sources.get("cities")!.data.features.map(f => f.properties.name) };
}

/** 用真的程序摆一遍，返回一个函数，用法同 look。 */
async function open(towns: unknown = TOWNS, lang: Lang = "zh") {
  browser(towns);
  const map = new FakeMap(), atlas = await start(map, { lang });
  return Object.assign((x: number, y: number, zoom: number, pins: Point[] = []) => look(map, atlas, x, y, zoom, pins), { map, atlas });
}
const icons = (list: Drawn[]) => list.map(a => a.icon);
const named = (list: Drawn[], name: string) => list.filter(t => t.name === name);
// 排得下的只给一个方向，排不下的几个方向都给，让地图自己试；圆圈附近不画圆点的例外
const fits = (list: Drawn[], ...names: string[]) => names.filter(n => named(list, n).some(t => t.foot?.length === 2));
const at = (lng: number, lat: number, count = 100) => ({ lng, lat, size: Math.round(40 + Math.min(26, Math.log10(count) * 9)) }); // 照片墙的用法：张数越多，圆圈越大

beforeEach(() => { vi.unstubAllGlobals(); });

test("上海和杭州只放得下一个时留上海，重庆和成都也一样，放得下了就都画", async () => {
  const see = await open();
  expect(icons(see(121, 31, 4).art)).toContain("pearl");
  expect(icons(see(121, 31, 4).art)).not.toContain("xihu");
  expect(icons(see(121, 31, 6).art)).toEqual(expect.arrayContaining(["pearl", "xihu"]));
  expect(icons(see(106, 30, 3).art)).toContain("hotpot");
  expect(icons(see(106, 30, 3).art)).not.toContain("panda");
  expect(icons(see(106, 30, 5).art)).toEqual(expect.arrayContaining(["hotpot", "panda"]));
});

test("插画不盖住更大的城市，也不盖住上一级就有、小不到一半的；小的不算", async () => {
  const near = (people: number) => [...TOWNS, [110.28, 25.28, 200, "桂林", "Guilin"], [110.4, 26, people, "邻居", "Next"]].sort((a, b) => (b[2] as number) - (a[2] as number));
  const guilin = async (people: number) => { const see = await open(near(people)); return [5, 6, 7, 8, 9].filter(z => icons(see(110, 25.5, z).art).includes("guilin")); };
  for (const people of [80, 150]) expect(await guilin(people)).toEqual([5, 6, 7, 8, 9]);
  for (const people of [190, 500]) {
    const [first] = await guilin(people);
    expect(first).toBeGreaterThan(5);
    expect(first).toBeLessThanOrEqual(8); // 放大到不挡了就画
  }
});

test("有插画的城市在每一级都正好有一个名字：画了插画写在脚下，没画就是普通圆点", async () => {
  const see = await open();
  for (const [name, icon, x, y, from] of [["上海", "pearl", 121.44, 31.22, 3], ["重庆", "hotpot", 106.59, 29.57, 3], ["杭州", "xihu", 120.17, 30.25, 4], ["成都", "panda", 104.07, 30.67, 3]] as const) for (let zoom = from; zoom <= 14; zoom += 0.5) {
    const { names, art } = see(x, y, zoom), own = named(names, name);
    expect([name, zoom, own.length, !!own[0]?.bare]).toEqual([name, zoom, 1, icons(art).includes(icon)]);
    // 比没有插画的城市先占位置
    if (own[0]!.bare) expect(names.findIndex(t => t.name === name)).toBeLessThan(names.findIndex(t => !t.bare) >>> 0);
  }
});

test("插画站在它代表的城市上，放大后不和名字分开", async () => {
  const see = await open(), { art, names } = see(108.89, 34.28, 12), [tower] = art.filter(a => a.icon === "dayanta"), [name] = named(names, "西安");
  expect(PLACES.find(p => p[0] === "dayanta")![1]).not.toBe(108.89); // 清单里写的位置和城市差一点
  expect([tower!.x, tower!.y]).toEqual([name!.x, name!.y]);
});

test("城市插画切下来时去掉四周的空白，空白处不挡别的名字", async () => {
  const { map } = (await open())(121, 31, 5);
  for (const [i, [icon]] of PLACES.entries()) { const [w, n, e, s] = ink(i) as [number, number, number, number]; expect([icon, map.images.get(icon)]).toEqual([icon, [e - w, s - n]]); }
});

test("现有的数据里，18 幅插画从 3 级起画到哪里都写得下名字", async () => {
  for (const language of ["zh", "en"] as const) {
    const see = await open(real, language), { map } = see(105, 32, 9);
    expect(map.sources.get("art")!.data.features.filter(f => f.properties.kind === "place").map(f => f.properties.icon).sort()).toEqual(PLACES.map(p => p[0]).sort());
    const bad: string[] = [];
    for (const [icon, x, y] of PLACES) for (let zoom = 3; zoom <= 10; zoom++) {
      const { names, art } = see(x, y, zoom), own = names.filter(t => t.bare && Math.hypot(t.x - W / 2, t.y - H / 2) < 0.1 * 512 * 2 ** zoom / 360);
      if (icons(art).includes(icon) && (own.length !== 1 || own[0]!.foot!.length !== 2)) bad.push(`${icon} ${zoom}`);
    }
    expect(bad).toEqual([]);
    expect(see(105, 35, 1.5).names.filter(t => t.bare && ["敦煌", "Dunhuang", "银川", "Yinchuan"].includes(t.name)).length).toBe(2); // 缩到最小，人口少的也有名字
    for (let zoom = 3; zoom <= 14; zoom++) for (const [name, x, y] of [[language === "zh" ? "上海" : "Shanghai", 121.44, 31.22], [language === "zh" ? "重庆" : "Chongqing", 106.59, 29.57]] as const) expect([zoom, named(see(x, y, zoom).names, name).length]).toEqual([zoom, 1]);
  }
}, 30_000);

test("现有的数据里，挤在一起的几处都写得下：京都、苏州、天津、香港", async () => {
  const see = await open(real);
  expect(fits(see(135.6, 34.8, 4).names, "大阪", "京都")).toEqual(["大阪", "京都"]);
  expect(fits(see(135.6, 34.8, 5).names, "大阪", "京都", "奈良")).toEqual(["大阪", "京都", "奈良"]);
  for (const zoom of [4, 5]) expect(fits(see(120, 31, zoom).names, "上海", "苏州", "杭州", "南京")).toEqual(["上海", "苏州", "杭州", "南京"]);
  for (const zoom of [3, 4, 5]) expect(fits(see(117, 39.5, zoom).names, "北京", "天津")).toEqual(["北京", "天津"]);
  for (const zoom of [3, 4, 5, 6]) expect(fits(see(114, 22.5, zoom).names, "广州", "香港")).toEqual(["广州", "香港"]);
  expect(fits(see(114, 22.5, 5).names, "深圳", "澳门")).toEqual(["深圳", "澳门"]);
  expect(fits(see(8, 46.7, 6).names, "因特拉肯", "格林德瓦", "采尔马特")).toEqual(["因特拉肯", "格林德瓦", "采尔马特"]);
  // 英文名长，也写得下
  const en = await open(real, "en");
  expect(fits(en(120, 31, 4).names, "Shanghai", "Suzhou", "Hangzhou", "Nanjing")).toEqual(["Shanghai", "Suzhou", "Hangzhou", "Nanjing"]);
  expect(fits(en(114, 22.5, 4).names, "Hong Kong", "Guangzhou")).toEqual(["Hong Kong", "Guangzhou"]);
});

test("排得下的在这一级里一直不变，放大时不消失也不换地方", async () => {
  const see = await open(real), pick = (zoom: number) => see(119, 32, zoom).names.filter(t => t.foot?.length === 2 && Math.abs(t.x - W / 2) < 200 && Math.abs(t.y - H / 2) < 150).map(t => [t.name, ...t.foot!]);
  for (const zoom of [4, 5, 6]) { const start = pick(zoom); expect(start.length).toBeGreaterThan(3); for (const later of [0.3, 0.6, 0.95]) for (const [name, way] of pick(zoom + later)) expect([name, way]).toEqual(start.find(t => t[0] === name)?.slice(0, 2)); }
  // 排不下的放在排得下的后面，有空了再补，不去挤它们
  const { names } = see(116, 32, 5), full = names.filter(t => t.foot).map(t => t.foot!.length === 2);
  expect(full).toContain(false);
  expect(full.lastIndexOf(true)).toBeLessThan(full.indexOf(false));
});

test("名字先写圆点下面，会盖住别的圆点就换地方，都不行才盖住小的", async () => {
  const way = async (...towns: Town[]) => { const see = await open([...towns, ...TOWNS].sort((a, b) => b[2] - a[2])); return (name: string) => named(see(60, 45, 5).names, name)[0]!.foot![0]; };
  const degree = 360 / 512 / 2 ** 5, big: Town = [60, 45, 300, "大城", "Big"], long: Town = [60, 45, 300, "名字很长的城", "Long"], small = (name: string, right: number, down: number): Town => [60 + right * degree, 45 - down * degree * Math.cos(Math.PI / 4), 100, name, name];
  expect((await way(big))("大城")).toBe("top");
  expect((await way(big, small("下", 0, 18)))("大城")).toBe("bottom"); // 下面有圆点，两边也不留空，写到上面
  expect((await way(big, small("右", 45, 0)))("大城")).toBe("top");
  expect((await way(big, small("上", 0, -18)))("大城")).toBe("top");
  expect((await way(big, small("斜下", 42, 18)))("大城")).toBe("top");
  expect((await way(long, small("斜下", 42, 18)))("名字很长的城")).not.toBe("top"); // 名字长，够得着旁边的
  const around = await way(big, small("下", 0, 18), small("左", -22, 0), small("右", 22, 0), small("上", 0, -18));
  expect(around("大城")).toBeTruthy(); // 四面都有也照样写
});

test("脚下是别的插画或圆圈时，名字写到旁边", async () => {
  const see = await open(), foot = (zoom: number, pins: Point[] = []) => named(see(108, 32, zoom, pins).names, "西安")[0]!.foot!;
  expect(foot(5)[0]).toBe("top");
  expect(foot(3)[0]).not.toBe("top"); // 3 级时脚下是重庆的火锅
  expect(Math.abs(foot(3)[1][0])).toBeGreaterThan(1); // 不压在自己的插画上
  expect(foot(6)[0]).toBe("top");
  expect(foot(6, [at(108.89, 33.9, 24)])[0]).toBe("left");
});

test("圆圈下面写的是旁边最大的城市，不是最近的小地方", async () => {
  const see = await open(), pin = at(139.67, 35.7); // 正好在中野区上，东京离它十几个像素
  const { names, map, pins } = see(139.7, 35.7, 8, [pin]), [tokyo] = named(names, "东京"), spot = map.project([pin.lng, pin.lat]);
  expect(named(names, "中野区")).toEqual([]);
  expect(named(names, "东京").length).toBe(1);
  // 名字横着对准圆圈，竖着在圆圈下面
  const em = 16, [way, [dx, dy]] = tokyo!.foot!;
  expect(way).toBe("top");
  expect(tokyo!.x + dx * em).toBeCloseTo(spot.x, 5);
  expect(tokyo!.y + dy * em - spot.y).toBeGreaterThan(29); // 一百张照片的圆圈半径
  expect(pins.map(p => [p.x, p.y, p.size * 48])).toEqual([[spot.x, spot.y, 58]]); // 圆圈自己也占一块位置，和画出来的一样大
  // 圆圈离得远了，两座都照常
  expect(named(see(139.7, 35.7, 11, [at(139.7, 35.9)]).names, "中野区").length).toBe(1);
});

test("圆圈下面被另一个圆圈挡着时，名字写到旁边", async () => {
  const see = await open(), one = at(121.44, 31.22, 24);
  expect(named(see(121.44, 31.22, 6, [one]).names, "上海")[0]!.foot![0]).toBe("top");
  expect(named(see(121.44, 31.22, 6, [one, at(121.44, 30.8, 24)]).names, "上海")[0]!.foot![0]).toBe("left");
});

test("杭州、台北上有照片圆圈时，上海的名字避开它们，还留着别的方向可以换", async () => {
  const see = await open(real), pins = [at(120.2, 30.2, 164), at(121.5, 25.05, 31), at(108.9, 34.3, 420), at(109.6, 27.95, 310)];
  for (const zoom of [3, 3.2, 3.6, 4, 4.5]) {
    const { names, map } = see(113, 31, zoom, pins), [shanghai] = named(names, "上海"), [way, [dx, dy]] = shanghai!.foot!, next = 12 + 0.8 * (Math.floor(zoom) - 2), wide = 2 * next, em = 12 + 0.8 * (zoom - 3);
    const x = shanghai!.x + dx * em - (way === "left" ? 0 : way === "right" ? wide : wide / 2), y = shanghai!.y + dy * em - (way === "top" ? 0 : way === "bottom" ? 1.2 * next : 0.6 * next);
    for (const p of pins) { const s = map.project([p.lng, p.lat]), r = p.size / 2; expect([zoom, p.lng, x < s.x + r && s.x - r < x + wide && y < s.y + r && s.y - r < y + 1.2 * next]).toEqual([zoom, p.lng, false]); }
    expect(shanghai!.foot!.length).toBeGreaterThan(2);
  }
});

test.each([["上海", "台北", 2.8, at(118.15, 30.1, 800)], ["武汉", "广州", 2.8, at(113.5, 29, 5)], ["上海", "天津", 2.4, at(118.15, 30.1, 5)]] as const)("%s的名字被圆圈挤开时，写在哪边都离自己比离%s近", async (name, other, zoom, pin) => {
  const see = await open(real), { names, map } = see(105, 32, zoom, [pin]), [own] = named(names, name), foot = (own?.foot ?? []) as (string | [number, number])[], em = 12, wide = name.length * em, tall = 1.2 * em;
  expect(foot.length).toBeGreaterThan(0); // 不能靠不写名字来躲开
  for (let i = 0; i < foot.length; i += 2) {
    const way = foot[i] as string, [dx, dy] = foot[i + 1] as [number, number], x = own!.x + dx * em - (way.endsWith("left") ? 0 : way.endsWith("right") ? wide : wide / 2), y = own!.y + dy * em - (way.startsWith("top") ? 0 : way.startsWith("bottom") ? tall : tall / 2);
    const far = (city: string) => { const [lng, lat] = (real as Town[]).find(t => t[3] === city)!, p = map.project([lng, lat]); return Math.round(Math.hypot(Math.max(0, x - p.x, p.x - x - wide), Math.max(0, y - p.y, p.y - y - tall))); };
    expect(far(name), `第 ${i / 2 + 1} 个位置（${way}）离${name} ${far(name)} 像素，离${other} ${far(other)} 像素`).toBeLessThan(far(other));
  }
});

test("圆圈只管它旁边的名字：西安脚下是重庆的火锅，上面是银川的长城，照样可以写到左边", async () => {
  const see = await open(real), ways = (pins: Point[]) => named(see(105, 32, 2.4, pins).names, "西安")[0]!.foot;
  expect(ways([])).toContain("right");
  expect(ways([at(118.15, 30.1, 5)])).toEqual(ways([]));
});

test("插画的城市上有照片圆圈时，插画让到左上边", async () => {
  const see = await open(), aside = (pins: Point[]) => see(121, 31, 6, pins).art.find(a => a.icon === "pearl")!.aside;
  expect(aside([])).toEqual([0, 0]);
  expect(aside([at(121.4, 31.2)]).every(v => v < 0)).toBe(true);
});

test("名字这一层：写的是名字，大的先占位置，碰上了不叠着画，圆点只给没有插画的", async () => {
  const see = await open(), { layout } = see(121, 31, 5).map.layers.get("names")!;
  expect([layout["text-field"], layout["symbol-sort-key"], layout["text-variable-anchor-offset"]]).toEqual([["get", "name"], ["get", "order"], ["case", ["has", "foot"], ["get", "foot"], expect.anything()]]);
  expect(layout["text-max-width"]).toBeGreaterThan(50); // 只写一行，宽度才估得准
  expect(layout["icon-image"]).toEqual(["case", ["has", "bare"], "", "painted-atlas-town"]);
  for (const key of ["text-overlap", "icon-overlap", "text-allow-overlap", "icon-allow-overlap", "text-optional", "icon-optional"]) expect([key, layout[key]]).toEqual([key, undefined]);
  expect(see.map.layers.get("place-art")!.layout["icon-overlap"]).toBe("cooperative");
  expect([...see.map.layers.keys()].slice(-3)).toEqual(["names", "place-art", "pins"]); // 越靠后越先占位置
});

test("一路缩放时每过一级重排一次，停下来也重排", async () => {
  const { map } = await open(), go = (event: string, zoom: number) => { const before = map.sources.get("cities")!.data; map.zoom = zoom; map.fire(event); return map.sources.get("cities")!.data === before ? 0 : 1; };
  go("zoom", 4.2);
  expect([go("zoom", 4.5), go("zoom", 4.9), go("zoom", 5), go("zoom", 5.4), go("zoom", 4.99), go("moveend", 4.99)]).toEqual([0, 0, 1, 0, 1, 1]);
});

test("放大到那一级才出现，小地方只交附近的，大城市一直都交", async () => {
  const see = await open(), has = (zoom: number, name: string) => named(see(120.7, 31, zoom).names, name).length;
  expect([has(6, "昆山"), has(7, "昆山"), has(8, "乌镇"), has(9, "乌镇")]).toEqual([0, 1, 0, 1]);
  const { given } = see(120.7, 31, 10);
  expect(given).toEqual(expect.arrayContaining(["昆山", "乌镇", "东京", "香港", "奥克兰"])); // 一路缩小时靠它们才一直有名字
  expect(given).not.toContain("远处的小城");
  expect(see(120.7, 31, 4).given).not.toContain("昆山"); // 离出现还早，不用交
  expect(see(120.7, 31, 5).given).toContain("昆山"); // 再放大两级就会出现，先交上
});

test("跨过 180 度时两边的小地方都在", async () => {
  const small = TOWNS.map((t): Town => ["苏瓦", "阿皮亚"].includes(t[3]) ? [t[0], t[1], 20, t[3], t[4]] : t).sort((a, b) => b[2] - a[2]), see = await open(small);
  for (const x of [179.9, -179.9]) expect(see(x, -16, 6).given).toEqual(expect.arrayContaining(["苏瓦", "阿皮亚"]));
});

test("中文名和英文名可以随时换，没有中文名的写原文", async () => {
  const see = await open(), list = () => see(121, 31, 6).names.map(t => t.name);
  expect(list()).toContain("上海"); expect(list()).not.toContain("Shanghai");
  see.atlas.setLang("en");
  expect(see.map.sources.get("cities")!.data.features.map(f => f.properties.name)).toContain("Shanghai"); // 不用等地图动一下
  expect(list()).toContain("Shanghai"); expect(list()).not.toContain("上海");
  for (const lang of ["zh", "en"] as const) { see.atlas.setLang(lang); expect(see(7.8, 46, 10).names.map(t => t.name)).toContain("Zermatt"); }
});

test("不写大小的点按 40 像素算，点拿掉以后名字回到原处", async () => {
  const see = await open(), shanghai = (pins: Point[]) => named(see(121.44, 31.22, 6, pins).names, "上海")[0]!.foot, before = shanghai([]);
  expect(see(121.44, 31.22, 6, [{ lng: 121.44, lat: 31.22 }]).pins.map(p => p.size * 48)).toEqual([40]);
  expect(shanghai([{ lng: 121.44, lat: 31.22 }])).not.toEqual(before);
  expect(shanghai([])).toEqual(before);
});

test("坐标不对的点略过，不出错，也不耽误以后移动地图", async () => {
  const see = await open(), good = at(121.44, 31.22), bad = [{ lng: NaN, lat: 31 }, { lng: 121, lat: NaN }, { lng: 121, lat: 95 }, { lon: 121, lat: 31 } as never];
  expect(see(121.44, 31.22, 6, [...bad, good]).pins.map(p => p.size * 48)).toEqual([good.size]);
  see.map.fire("moveend");
});

test("画好时名字和插画就都在，不用页面先做什么；要用的图片都已经交给地图", async () => {
  browser();
  const map = new FakeMap(), atlas = await start(map), drawn = () => map.sources.get("art")!.data.features.map(f => f.properties.icon);
  expect(map.sources.get("cities")!.data.features.map(f => f.properties.name)).toContain("上海");
  expect(drawn()).toEqual(expect.arrayContaining(["pearl", "whale", "yurt"]));
  atlas.avoid([at(120, 30)]);
  expect(drawn()).toContain("pin");
  // 图层按前缀加名字去找图片，两边要对得上
  for (const layer of ["sea-art", "land-art", "place-art", "pins"]) expect([layer, map.layers.get(layer)!.layout["icon-image"]]).toEqual([layer, ["concat", PREFIX, ["get", "icon"]]]);
  expect(drawn().filter(icon => !map.listImages().includes(PREFIX + icon))).toEqual([]);
});

test("换主题时颜色全都换掉，页面可以改其中几样", async () => {
  const inks = browser(), map = new FakeMap(), atlas = await start(map, { colors: { dark: { land: "#123456", town: "#654321" } } });
  const now = () => [map.layers.get("sea")!.paint["background-color"], map.layers.get("land")!.paint["fill-color"], map.layers.get("islets")!.paint["circle-color"], map.layers.get("names")!.paint["text-halo-color"], map.layers.get("names")!.paint["text-color"], inks.at(-1)];
  const colors = () => [...map.layers.values()].flatMap(l => Object.values(l.paint)).filter(v => String(v)[0] === "#"), light = now(), all = colors();
  expect(light).toEqual(["#bfe3f2", "#fdf3da", "#fdf3da", "#fdf3da", "#6b4a2b", "#e8734f"]);
  atlas.setTheme("dark");
  expect(now()).toEqual(["#14263a", "#123456", "#123456", "#123456", "#f0e2c8", "#654321"]);
  expect(all.length).toBe(9); expect(colors().length).toBe(9); expect(colors().filter(c => all.includes(c))).toEqual([]); // 一处也没落下
  atlas.setTheme("light");
  expect(now()).toEqual(light);
});

test("两张地图可以同时用不同的语言和主题，互不影响", async () => {
  browser();
  const [a, b] = [new FakeMap(), new FakeMap()], [zh, en] = await Promise.all([start(a, { lang: "zh", theme: "light" }), start(b, { lang: "en", theme: "dark", relief: "/t/{z}/{x}/{y}.webp" })]);
  const list = (map: FakeMap, atlas: Atlas, pins: Point[] = []) => look(map, atlas, 121, 31, 6, pins).names.map(t => t.name), sea = (map: FakeMap) => map.layers.get("sea")!.paint["background-color"];
  expect(list(a, zh)).toContain("上海"); expect(list(b, en)).toContain("Shanghai"); expect(list(a, zh)).toContain("上海");
  expect([sea(a), sea(b)]).toEqual(["#bfe3f2", "#14263a"]);
  expect([a.layers.has("relief"), b.layers.has("relief")]).toEqual([false, true]);
  zh.avoid([at(120.17, 30.25)]);
  expect(look(b, en, 121, 31, 6).pins).toEqual([]);
  en.setTheme("light"); en.setLang("zh");
  expect(sea(a)).toBe("#bfe3f2"); expect(list(b, en)).toContain("上海");
  en.remove();
  expect(b.layers.size).toBe(0); expect(list(a, zh)).toContain("上海");
});

test("地形画在岛礁上面、插画下面，过了最细的一级就淡出，山和树的插画不放", async () => {
  browser();
  const map = new FakeMap(), atlas = await start(map, { relief: "/tiles/{theme}/{z}/{x}/{y}.webp" }), order = [...map.layers.keys()], relief = map.layers.get("relief")!, wild = () => icons(look(map, atlas, 90, 45, 3).wild);
  expect(order.slice(order.indexOf("relief") - 1, order.indexOf("relief") + 2)).toEqual(["islets", "relief", "sea-art"]);
  expect(map.sources.get("relief")).toMatchObject({ type: "raster", tiles: ["/tiles/light/{z}/{x}/{y}.webp"], tileSize: 512, maxzoom: 8 });
  expect(relief).toMatchObject({ maxzoom: 10, paint: { "raster-opacity": ["interpolate", ["linear"], ["zoom"], 9, 1, 10, 0] } });
  expect(wild()).toContain("yurt"); expect(wild()).not.toContain("peaks"); expect(wild()).not.toContain("pines");
  atlas.setTheme("dark");
  expect(map.sources.get("relief")!.tiles).toEqual(["/tiles/dark/{z}/{x}/{y}.webp"]);
  const low = new FakeMap(); await start(low, { relief: "/t/{z}/{x}/{y}.webp", reliefTop: 5 });
  expect([low.sources.get("relief"), low.layers.get("relief")]).toMatchObject([{ maxzoom: 5 }, { maxzoom: 7 }]);
  const see = await open();
  expect(icons(see(90, 45, 3).wild)).toEqual(expect.arrayContaining(["yurt", "peaks", "pines"]));
});

test("名字带前缀，不和页面自己的撞上；页面的图层留在上面，拿掉时一样不少", async () => {
  browser();
  const map = new FakeMap();
  for (const id of ["paper", "land"]) map.addLayer({ id, type: id === "paper" ? "background" : "line", layout: {}, paint: {} });
  map.addSource("land", { type: "geojson", data: { features: [] } }); map.addImage("pin", { width: 1, height: 1 });
  const atlas = await start(map, { relief: "/t/{z}/{x}/{y}.webp" });
  expect([map.order[0], map.order.at(-1)]).toEqual(["paper", "land"]);
  expect(map.order.slice(1, -1).every(id => id.startsWith(PREFIX))).toBe(true);
  expect(map.order.length).toBe(14);
  atlas.remove(); atlas.remove();
  expect([map.order, [...map.sources.keys()], [...map.images.keys()]]).toEqual([["paper", "land"], ["页面的 land"], ["页面的 pin"]]);
  expect([...map.told.values()].every(runs => !runs.size)).toBe(true); // 不再听地图的动静
  atlas.avoid([at(120, 30)]); atlas.setTheme("dark"); atlas.setLang("en"); // 拿掉以后再调也不出错
  await start(map); // 还能再画上
  expect(map.order.length).toBe(13);
});

test("东西没齐以前什么都不画，样式还没载入就等它", async () => {
  let give = () => {};
  const ready = new Promise<void>(done => { give = done; });
  browser(TOWNS, async url => { await ready; return { ok: true, json: async () => String(url).endsWith("cities.json") ? TOWNS : NOWHERE }; });
  const map = new FakeMap(), wait = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); }, opening = start(map);
  map.styled = false; await wait();
  give(); await wait();
  expect([map.order.length, map.images.size, map.sources.size]).toEqual([0, 0, 0]);
  map.styled = true; map.fire("styledata"); await opening;
  expect(map.order.length).toBe(11);
});

test("载入途中地图被移除，不出错，也不再下载", async () => {
  let stopped = 0;
  browser(TOWNS, (_url, { signal }) => new Promise((_, no) => signal.addEventListener("abort", () => { stopped++; no(signal.reason); })));
  const map = new FakeMap(), opening = start(map);
  map.remove();
  const atlas = await opening;
  expect(() => map.getLayer("sea")).toThrow(); // 移除以后的地图什么都不能碰
  expect([stopped, map.order.length, map.images.size]).toEqual([2, 0, 0]);
  atlas.avoid([at(120, 30)]); atlas.setTheme("dark"); atlas.setLang("en"); atlas.remove();
  // 东西齐了，还在等样式的时候移除
  browser();
  const late = new FakeMap(); late.styled = false;
  const waiting = start(late);
  await new Promise(done => setTimeout(done, 10)); late.remove();
  (await waiting).remove();
  expect(late.order.length).toBe(0);
});

test("文件取不到时报错，说得出是哪个文件，地图上什么都不留", async () => {
  const map = new FakeMap(), fail = (why: string) => async () => { throw Error(why); };
  browser(TOWNS, async () => ({ ok: false, status: 404 }));
  await expect(start(map)).rejects.toThrow(/land-10m\.json 404$/);
  browser(TOWNS, async () => ({ ok: true, json: fail("不是 JSON") })); // 找不到文件却回了首页
  await expect(start(map)).rejects.toThrow(/land-10m\.json 不是 JSON$/);
  browser(); vi.stubGlobal("Image", class { decode = fail("不是图片"); });
  await expect(start(map)).rejects.toThrow(/places\.webp 不是图片$/);
  expect([map.order.length, map.images.size, map.sources.size]).toEqual([0, 0, 0]);
});

test("署名写着来源和许可，链接另开窗口，不把页面顶掉", async () => {
  browser(); const map = new FakeMap(); await start(map);
  const { attribution } = map.sources.get("cities") as unknown as { attribution: string };
  expect(attribution.match(/<a [^>]*>/g)).toEqual(["https://www.geonames.org", "https://creativecommons.org/licenses/by/4.0/"].map(url => `<a href="${url}" target="_blank" rel="noopener">`));
  expect(attribution.replace(/<[^>]*>/g, "")).toBe("GeoNames (CC BY 4.0), modified"); // 许可要求写明有改动
});
