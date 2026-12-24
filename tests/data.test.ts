import { execFileSync } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";
import { feature } from "topojson-client";
import { expect, test } from "vitest";
import topo from "world-atlas/land-10m.json";
import cities from "../assets/cities.json";
import { STEPS } from "../src/room.js";
import { LAND, PLACES, SEA } from "../src/spots.js";
import { land, mend, unroll } from "../src/world.js";

const world = land(topo as never);

test("跨过 180 度的接着数，不跳回去", () => {
  expect(unroll([[179, 0], [-179, 0], [-179, 5], [179, 5], [179, 0]])).toEqual([[179, 0], [181, 0], [181, 5], [179, 5], [179, 0]]);
  expect(unroll([[1, 1], [2, 1], [2, 2], [1, 1]])).toEqual([[1, 1], [2, 1], [2, 2], [1, 1]]);
});

test("陆地和 world-atlas 的一样，还原出来的坐标也和 topojson-client 的一样", () => {
  expect(readFileSync("assets/land-10m.json").equals(readFileSync("node_modules/world-atlas/land-10m.json"))).toBe(true);
  expect(world).toEqual(mend(feature(topo as never, (topo as never as { objects: { land: never } }).objects.land) as never));
});

test("附带的陆地数据修过后没有横贯全图的线", () => {
  const rings = world.features.flatMap(f => (f.geometry as { coordinates: number[][][][] }).coordinates.flat());
  expect(rings.length).toBeGreaterThan(1000);
  // 只有南极洲沿极点合上的那一段例外
  expect(rings.filter(r => r.some((p, i) => i && Math.abs(p[0]! - r[i - 1]![0]!) > 180 && p[1]! > -90))).toEqual([]);
  expect(rings.every(r => r[0]![0] === r.at(-1)![0] && r[0]![1] === r.at(-1)![1])).toBe(true);
});

test("里海是水，不会被填成陆地", () => {
  const span = (r: number[][]) => [Math.min(...r.map(p => p[0]!)), Math.max(...r.map(p => p[0]!))] as const;
  const lakes = world.features.flatMap(f => (f.geometry as { coordinates: number[][][][] }).coordinates).filter(p => p.length > 1);
  expect(lakes.length).toBeGreaterThan(0);
  for (const [outer, ...holes] of lakes) for (const h of holes) {
    expect(span(h)[0]).toBeGreaterThanOrEqual(span(outer!)[0]);
    expect(span(h)[1]).toBeLessThanOrEqual(span(outer!)[1]);
  }
});

test("底图只有整片陆地和城市名，不带国界和国名", () => {
  expect(Object.keys((topo as never as { objects: object }).objects)).toEqual(["land"]);
  expect(readdirSync("assets").sort()).toEqual(["cities.json", "land-10m.json", "land.webp", "places.webp", "sea.webp"]);
  const source = readdirSync("src").filter(f => f.endsWith(".ts")).map(f => readFileSync(join("src", f), "utf8")).join("");
  expect(source).not.toMatch(/countries-|borders/);
  expect(source.match(/https?:[^"]*/g)).toEqual(["https://www.geonames.org", "https://creativecommons.org/licenses/by/4.0/"]); // 只是署名的链接，不从那里取东西
  const names = new Set((cities as unknown as string[][]).map(c => c[3]));
  for (const n of ["北京", "台北", "香港"]) expect(names).toContain(n);
  for (const n of ["中国", "日本", "辛菲罗波尔", "塞瓦斯托波尔", "耶路撒冷", "斯利那加", "普里什蒂纳"]) expect(names).not.toContain(n); // 国家名和有争议的地方
});

const towns = cities as unknown as [number, number, number, string, string?][];

test("该出现的地方都标了，位置没错，放大到该出现的时候就出现", () => {
  // 名字、经度、纬度、最晚放大到第几级要出现
  const wanted = `拉萨 91.13 29.65 3，乌鲁木齐 87.58 43.81 3，西安 108.9 34.27 3，成都 104.07 30.67 3，昆明 102.7 25.04 3，北京 116.4 39.9 3，上海 121.43 31.22 3，广州 113.26 23.12 3，重庆 106.55 29.57 3，
    西宁 101.77 36.62 4，兰州 103.79 36.06 4，银川 106.27 38.47 4，呼和浩特 111.66 40.82 4，哈尔滨 126.65 45.75 3，长春 125.34 43.87 4，沈阳 123.45 41.8 4，石家庄 114.48 38.05 4，太原 112.54 37.88 4，济南 117 36.67 4，
    郑州 113.66 34.76 4，南京 118.78 32.05 4，合肥 117.28 31.85 4，杭州 120.17 30.25 4，福州 119.3 26.08 4，南昌 115.88 28.68 4，武汉 114.27 30.58 4，长沙 112.97 28.2 4，南宁 108.32 22.82 4，海口 110.35 20.05 4，贵阳 106.72 26.58 4，
    台北 121.54 25.04 4，香港 114.17 22.3 4，澳门 113.55 22.19 4，天津 117.2 39.13 3，苏州 120.62 31.3 4，日喀则 88.88 29.27 5，林芝 94.36 29.65 5，那曲 92.05 31.48 5，昌都 97.17 31.14 5，山南 91.77 29.24 5，狮泉河 80.1 32.5 5，玉树 97.01 33 5，格尔木 94.9 36.4 5，
    德令哈 97.37 37.37 5，酒泉 98.5 39.74 5，喀什 75.99 39.47 5，和田 79.92 37.11 5，哈密 93.51 42.83 5，伊宁 81.33 43.91 5，阿勒泰 88.14 47.85 5，锡林浩特 116.08 43.94 5，呼伦贝尔 119.75 49.21 5，康定 101.96 30.05 5，香格里拉 99.71 27.83 5，
    咸宁 114.32 29.84 6，恩施 109.48 30.28 6，襄阳 112.14 32.02 6，延安 109.49 36.59 6，宜昌 111.29 30.7 5，昆山 120.98 31.39 7，义乌 120.07 29.31 7，常熟 120.75 31.65 7，礼县 105.18 34.19 8，凤县 106.52 33.91 8，
    桂林 110.29 25.28 4，丽江 100.23 26.87 4，敦煌 94.66 40.14 4，三亚 109.5 18.25 4，张家界 110.48 29.13 5，黄山 118.33 29.71 5，凤凰 109.6 27.95 5，阳朔 110.49 24.78 5，平遥 112.18 37.19 5，景洪 100.8 22.01 5，稻城 100.3 29.04 5，
    江孜 89.6 28.91 6，定日 87.12 28.66 6，札达 79.8 31.48 6，都江堰 103.62 31 6，婺源 117.86 29.25 6，神农架 110.67 31.75 6，韩城 110.44 35.48 6，乌镇 120.49 30.75 7，周庄 120.85 31.12 7，宏村 117.98 30 7，
    花莲 121.6 23.98 5，台东 121.14 22.76 6，九份 121.84 25.11 6，垦丁 120.8 21.95 6，阿里山 120.8 23.51 6，京都 135.75 35.02 4，奈良 135.8 34.69 5，箱根 139.03 35.23 6，高山 137.25 36.14 6，白川乡 136.9 36.26 6，镰仓 139.55 35.32 7，轻井泽 138.63 36.35 7，
    罗马 12.48 41.9 3，柏林 13.4 52.52 3，雅典 23.73 37.98 3，巴黎 2.35 48.86 3，伦敦 -0.12 51.5 3，马德里 -3.7 40.4 3，纽约 -74 40.72 3，塔什干 69.27 41.3 3，卡萨布兰卡 -7.62 33.6 3，慕尼黑 11.57 48.13 4，
    曼谷 100.52 13.75 3，普吉 98.39 7.88 4，清迈 98.98 18.8 4，暹粒 103.85 13.37 4，万象 102.6 17.97 4，加德满都 85.31 27.72 4，廷布 89.64 27.47 4，博卡拉 83.99 28.2 4，瓦拉纳西 83 25.33 4，伊斯坦布尔 29.01 41.1 4，雷克雅未克 -21.95 64.15 4，
    威尼斯 12.33 45.44 4，采尔马特 7.75 46.02 6，因特拉肯 7.86 46.69 5，格林德瓦 8.04 46.62 6，锡耶纳 11.33 43.32 5，科尔蒂纳丹佩佐 12.14 46.54 7，韦尔纳扎 9.68 44.13 9，马拉喀什 -8 31.63 4，卢克索 32.65 25.7 4，开普敦 18.43 -33.92 4，
    库斯科 -71.97 -13.53 4，乌斯怀亚 -68.3 -54.8 5，班夫 -115.57 51.18 5，皇后镇 168.66 -45.03 4，奥克兰 174.76 -36.85 4`;
  const late = wanted.split("，").map(w => w.trim().split(" ")).filter(([name, x, y, zoom]) => {
    const least = STEPS.findLast(([from]) => from <= +zoom!)![1];
    return !towns.some(t => t[3] === name && Math.abs(t[0] - +x!) <= 0.15 && Math.abs(t[1] - +y!) <= 0.15 && t[2] >= least);
  });
  expect(late.map(w => w.join(" "))).toEqual([]);
  expect(towns.every((t, i) => t[2] >= 1 && (!i || t[2] <= towns[i - 1]![2]))).toBe(true); // 从大到小，0 留给要藏起来的
});

test("空的地方有名字，本来就密的地方没有更挤，大城市先占位置", () => {
  // 照地图的摆法粗算：从大到小放，碰到已经放下的就不放。范围是西、南、东、北
  const placed = (zoom: number, [w, s, e, n]: number[]) => {
    const size = 12 + 0.8 * (zoom - 3), least = STEPS.findLast(([from]) => from <= zoom)![1], taken: number[][] = [];
    return towns.filter(([x, y, people, name]) => {
      if (people < least || x < w! || x > e! || y < s! || y > n!) return false;
      const px = 512 * 2 ** zoom * x / 360, py = -512 * 2 ** zoom * Math.asinh(Math.tan(y * Math.PI / 180)) / 2 / Math.PI;
      const half = [...name].reduce((sum, c) => sum + (c > "\u2e80" ? size : size * 0.54), 0) / 2 + 6, box = [px - half, py - 6, px + half, py + size * 1.7 + 6];
      return !taken.some(t => t[0]! < box[2]! && t[2]! > box[0]! && t[1]! < box[3]! && t[3]! > box[1]!) && taken.push(box);
    }).map(t => t[3]);
  };
  // 第 4、5、6、7 级各最多几个。上限只比全按人口排的时候宽一点，再多就太挤了
  const crowded: [string, number[], number[]][] = [["华东", [115, 27, 122.5, 35], [7, 20, 43, 133]], ["关东", [138.3, 34.9, 141, 37], [2, 3, 7, 28]], ["莱茵-鲁尔", [5.8, 50.3, 8.8, 52], [2, 3, 4, 19]],
    ["北意大利", [7, 44, 13.8, 46.6], [2, 4, 10, 33]], ["爪哇", [105, -8.8, 114.6, -5.8], [3, 6, 11, 43]]];
  const counts = crowded.map(([name, box, most]) => [name, most.map((_, i) => placed(i + 4, box).length), most] as const);
  expect(counts.filter(([, now, most]) => now.some((n, i) => n > most[i]!))).toEqual([]);
  expect(placed(5, [79, 28, 102, 37.5]).length).toBeGreaterThanOrEqual(12); // 青藏高原
  expect(placed(5, [73.5, 36, 96, 49]).length).toBeGreaterThanOrEqual(12); // 新疆
  expect(placed(6, [97.5, 6, 106, 20.5]).length).toBeGreaterThanOrEqual(25); // 泰国和周边
  // 挤在一起时前一个先占位置
  const order = "香港 深圳，南京 苏州，慕尼黑 斯图加特，上海 杭州，上海 苏州，苏州 无锡，北京 天津，广州 佛山，东京 横滨，济南 淄博，厦门 漳州，武汉 咸宁，拉萨 山南，成都 都江堰，科隆 波恩，克拉科夫 卡托维兹，威尼斯 帕多瓦，雅加达 茂物".split("，").map(w => w.split(" "));
  const at = (name: string) => towns.findIndex(t => t[3] === name);
  expect(order.filter(([a, b]) => at(a!) < 0 || at(b!) < 0 || at(a!) > at(b!))).toEqual([]);
  // 首府只是小镇的，不跟着各国首都提前
  expect(towns.filter(t => ["瓦都兹", "圣彼得港", "圣赫利尔", "飞鱼湾", "居斯塔维亚", "马里戈"].includes(t[3]) && t[2] >= 70)).toEqual([]);
});

test("有争议的地方不标名字，原来就有的几座大城市除外", () => {
  // 西、南、东、北。画在争议地区里面，不碰到旁边没有争议的城市
  const areas: Record<string, number[][]> = {
    藏南: [[91.6, 27.1, 93, 27.8], [93.3, 27, 93.9, 27.3], [93.2, 27.35, 94.7, 28.6], [94.7, 27.8, 95.3, 28.6], [95.3, 27.75, 97.2, 28.4]], 克什米尔和阿克赛钦: [[73.6, 33.1, 78.9, 36.9], [74.65, 32.6, 76, 33.1], [78.9, 34.6, 80, 35.8]],
    南海诸岛: [[109.8, 7.5, 116.9, 17.8]], 钓鱼岛: [[123, 25, 125, 26.5]], 戈兰: [[35.66, 32.75, 35.9, 33.3]], 约旦河西岸和加沙: [[35.05, 31.4, 35.5, 32.3], [34.25, 31.25, 34.5, 31.55]],
    克里米亚: [[32.5, 44.3, 36.6, 46]], 乌克兰东部和南部: [[37.5, 47.9, 39.6, 48.95], [32.9, 46.1, 37.6, 47.15]], 西撒哈拉: [[-17, 21.4, -13.1, 26], [-15, 26, -8.7, 27.6]], 阿布哈兹和南奥塞梯: [[40.1, 42.7, 41.8, 43.5], [43.7, 42.15, 44.2, 42.6]],
    德涅斯特河左岸: [[29.6, 46.75, 29.8, 47.2], [29.12, 47.2, 29.3, 47.4]], 塞浦路斯北部: [[32.9, 35.2, 34, 35.6], [33.7, 35.08, 34, 35.2]], 科索沃: [[20.6, 42.25, 21.35, 42.95]], 纳戈尔诺卡拉巴赫: [[46.4, 39.4, 47, 40.1]],
    千岛群岛南部: [[145.7, 43.5, 149, 45.6]], 马尔维纳斯群岛: [[-62, -53, -57, -51]], 哈拉伊卜: [[35, 22, 37, 23.1]], 埃塞奎博: [[-60.5, 5.5, -58.6, 8]], 阿卜耶伊: [[28, 9.4, 28.9, 10]], 索马里兰: [[43.4, 9, 48.9, 11.2]] };
  const found = Object.entries(areas).map(([area, boxes]) => [area, new Set(towns.filter(([x, y]) => boxes.some(([w, s, e, n]) => x > w! && x < e! && y > s! && y < n!)).map(t => t[3]))] as const);
  expect(Object.fromEntries(found.filter(([, names]) => names.size))).toEqual({
    约旦河西岸和加沙: new Set(["加沙", "希伯伦", "纳布卢斯"]), 西撒哈拉: new Set(["阿尤恩"]), 德涅斯特河左岸: new Set(["蒂拉斯波尔"]),
    乌克兰东部和南部: new Set(["顿涅茨克", "马里乌波尔", "卢甘斯克", "戈尔洛夫卡", "马克耶夫卡", "克拉马托尔斯克", "梅利托波尔", "别尔江斯克", "利西昌斯克"]) });
});

test("中文名都是简体字，没有国家名", () => {
  const odd = /[縣區鎮鄉東國島灣廣臺門馬龍鳳麗陽陰關澤沢濱浜瀧滝豐豊齊斉黒黃橋鐵鉄爾蘭羅維聖貝倫亞亜為與義華楊開長張岡館場銀飛魚鳥塩塚辺蔵畑峠\u3040-\u30ff\uac00-\ud7af\u0400-\u04ff]/;
  expect(towns.map(t => t[3]).filter(n => odd.test(n))).toEqual([]);
  // 名字里没有数字、括号、斜线，也没有连着的空格和看不见的字符；中文名最长十二个字
  expect(towns.flatMap(t => t.slice(3) as string[]).filter(n => /[\d()[\]（）/|]| {2}|\p{Cf}|^\s|\s$/u.test(n))).toEqual(["6th of October City"]);
  expect(towns.map(t => t[3]).filter(n => /[\u4e00-\u9fff]/.test(n) && n.length > 12)).toEqual([]);
  const { names, areas } = JSON.parse(String(gunzipSync(readFileSync("tools/places.json.gz")))) as { names: string[][]; areas: [number][] };
  const countries = new Set(areas.filter(a => a[0] >= 0).flatMap(a => names[a[0]]!));
  // 只有这几座城市本来就和国家同名
  expect(new Set(towns.map(t => t[3]).filter(n => countries.has(n) || n === "台湾"))).toEqual(new Set(["新加坡", "突尼斯", "萨尔瓦多", "哥伦比亚", "卢森堡", "直布罗陀", "吉布提"]));
  expect(new Set(towns.map(t => t.at(-1)).filter(n => countries.has(n as string) || n === "Taiwan"))).toEqual(new Set(["Singapore", "Luxembourg", "Djibouti", "Gibraltar", "Armenia"]));
});

test("外国地名用大陆通行的译名，不用港台的", () => {
  const wanted = "吉布提 哈博罗内 姆巴巴内 达累斯萨拉姆 加沙 希伯伦 埃尔帕索 基洛纳 基奇纳 普罗沃 斯塔滕岛 安提瓜 新西伯利亚 悉尼 惠灵顿 内罗毕 罗马 迪拜 利雅得 亚的斯亚贝巴 基加利 索非亚 埃里温".split(" ");
  const names = new Set(towns.map(t => t[3]));
  expect(wanted.filter(n => !names.has(n))).toEqual([]);
  expect("吉布地 嘉柏隆里 墨巴本 三兰港 加萨 希伯仑 艾尔帕索 基隆拿 基秦拿 普若佛 史泰登岛 安地瓜 雪梨 威灵顿 奈洛比 杜拜 利雅德 阿迪斯阿贝巴 吉佳利 索菲亚 叶里温".split(" ").filter(n => names.has(n))).toEqual([]);
});

test("动物和风景画在陆地上，海里的画在海里，都避开有争议的地方", () => {
  const inside = (x: number, y: number, r: number[][]) => { let hit = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const [ax, ay] = r[i]!, [bx, by] = r[j]!; if (ay! > y !== by! > y && x < ((bx! - ax!) * (y - ay!)) / (by! - ay!) + ax!) hit = !hit; } return hit; };
  const shapes = world.features.flatMap(f => (f.geometry as { coordinates: number[][][][] }).coordinates);
  const onLand = (x: number, y: number) => [-360, 0, 360].some(turn => shapes.some(([outer, ...holes]) => inside(x + turn, y, outer!) && !holes.some(h => inside(x + turn, y, h))));
  const wild = LAND.flatMap(([name, at]) => at.map(([x, y]) => [name, x, y] as const));
  expect([...wild, ...PLACES].filter(([, x, y]) => !onLand(x, y))).toEqual([]);
  expect(SEA.filter(([name, x, y]) => name !== "balloon" && onLand(x, y))).toEqual([]);
  // 西、南、东、北：克什米尔和阿克赛钦、藏南、西撒哈拉、克里米亚、以色列和周边、高加索、科索沃、千岛群岛、马尔维纳斯群岛
  const disputed = [[72, 32, 80.5, 37], [91, 26.5, 97.5, 29.5], [-17.5, 20.5, -8.5, 28], [32, 44, 37, 46.5], [34, 29, 36.5, 34], [39, 40.5, 47, 43.7], [20, 41.8, 21.8, 43.3], [145, 43, 157, 51], [-62, -53, -57, -51]];
  expect([...wild, ...PLACES, ...SEA].filter(([, x, y]) => disputed.some(([w, s, e, n]) => x > w! && x < e! && y > s! && y < n!))).toEqual([]);
});

test("dist/ 是照现在的源码编译的", () => {
  const out = mkdtempSync(join(tmpdir(), "painted-atlas-"));
  try {
    execFileSync("node_modules/.bin/tsc", ["-p", "src", "--outDir", out]);
    const read = (dir: string) => Object.fromEntries(readdirSync(dir).sort().map(f => [f, readFileSync(join(dir, f), "utf8")]));
    expect(read("dist"), "改了 src/ 以后要运行 npm run dist").toEqual(read(out));
  } finally { rmSync(out, { recursive: true }); }
});
