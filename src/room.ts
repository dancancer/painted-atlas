import type { Map as Maplibre } from "maplibre-gl";
import type { Lang, Point } from "./index.js";
import { LAND, PLACES, SEA, TERRAIN } from "./spots.js";

// 放得越大，标的城市越多：从第几级起，分量（大致是人口，万）至少多少。只能写整数级。tools/cities.py 也读这一行
export const STEPS = [[3, 400], [4, 180], [5, 70], [6, 30], [7, 10], [8, 5], [9, 3], [10, 1]] as const;
const least = (zoom: number) => STEPS.findLast(([from]) => from <= zoom)?.[1] ?? 600;
// 插画的倍数和名字的字号，都随级别均匀变大
export const ART = [[1, 0.3], [4, 0.5], [7, 0.85]] as const, TEXT = [[3, 12], [8, 16]] as const, DOT = [[3, 0.6], [8, 1]] as const;
export type Stops = readonly (readonly [number, number])[];
const grown = (stops: Stops, zoom: number) => { const i = Math.max(0, stops.findLastIndex(([from]) => from <= zoom)), [from, a] = stops[i]!, [to, b] = stops[i + 1] ?? [from + 1, a]; return a + (b - a) * Math.max(0, zoom - from) / (to - from); };

// 经度、纬度、分量、中文、英文，从大到小；没有中文名的只有一个原文名字
export type Town = [number, number, number, string, string?];
// 每幅插画站在哪座城市上（towns 里的第几个），宽和高，从第几级起画
export type Stand = { icon: string; x: number; y: number; order: number; w: number; h: number; from: number };
export type Row = [number, number, Record<string, unknown>];

type Spot = { x: number; y: number };
type Way = [string, number, number]; // 名字的哪一边或哪个角对着圆点（MapLibre 的叫法，top 是写在下面），离圆点横竖各几个字高
type Box = [number, number, number, number]; // 左、上、右、下
const within = (a: Spot, b: Spot, far: number) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2 < far * far;
const meet = (a: Box, b: Box) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
const gap = (a: Box, b: Box) => Math.hypot(Math.max(0, a[0] - b[2], b[0] - a[2]), Math.max(0, a[1] - b[3], b[1] - a[3]));
// 名字先放圆点下面，再试左边、右边、上面、左上、右上
export const AROUND: Way[] = [["top", 0, 0.5], ["right", -0.6, 0], ["left", 0.6, 0], ["bottom", 0, -0.5], ["bottom-right", -0.4, -0.3], ["bottom-left", 0.4, -0.3]];
// 插画按下一级的大小占位置，比画出来的大一圈，所以边上让出几个像素，不去挡紧挨着的圆点
export const SLIM = 3;
const body = (s: Stand, at: Spot, size: number): Box => [at.x - s.w / 2 * size + SLIM, at.y - s.h * size + SLIM, at.x + s.w / 2 * size - SLIM, at.y - SLIM];

/** 插画对准它代表的城市。太挤时让给更大的：会压到大城市的插画，盖住明显更大的城市，或者盖住上一级就有、比它小不到一半的城市（5 级时杭州的会盖住苏州），都等放大到放得下再画。 */
export function settle(towns: Town[], sizes: Map<string, [number, number]>): Stand[] {
  const stands = PLACES.flatMap(([icon, px, py]) => {
    const order = towns.findIndex(([x, y]) => Math.hypot(x - px, y - py) <= 0.1), at = towns[order], [w, h] = sizes.get(icon)!;
    return at ? [{ icon, x: at[0], y: at[1], order, w, h, from: 0 }] : [];
  }).sort((a, b) => a.order - b.order);
  const flat = (x: number, y: number, zoom: number) => ({ x: x / 360 * 512 * 2 ** zoom, y: -Math.asinh(Math.tan(y * Math.PI / 180)) / 2 / Math.PI * 512 * 2 ** zoom });
  for (const [i, s] of stands.entries()) {
    const before = stands.slice(0, i), own = towns[s.order]![2], big = towns.filter((t, order) => t[2] >= own / 2 && order !== s.order);
    const clash = (zoom: number) => {
      const box = body(s, flat(s.x, s.y, zoom), grown(ART, zoom));
      return before.some(o => o.from <= zoom && meet(box, body(o, flat(o.x, o.y, zoom), grown(ART, zoom))))
        || big.some(t => { const at = flat(t[0], t[1], zoom); return (t[2] >= own * 1.5 ? t[2] >= least(zoom) : zoom > 2 && t[2] >= least(zoom - 1)) && meet(box, [at.x - 8, at.y - 8, at.x + 8, at.y + 8]); });
    };
    for (s.from = 15; s.from && !clash(s.from - 1);) s.from--;
  }
  return stands;
}

/**
 * 排名字和插画的位置。每次移动地图都要重算，所以小地方只管四周各多一屏以内、再放大两级会出现的；大城市全都交给地图，一路缩小时才一直有名字。
 * 按这一级刚开始时的距离来排，那时最挤，排得下的一直放大到下一级都不会消失，也不换地方；那时排不下的放在后面，放大些有空了再补上。名字都只写一行，估出来的大小才和地图用的一样。
 * span 量一行字有多宽，按字高算。
 */
export function room(m: Maplibre, { towns, stands, lang, relief, points, span }: { towns: Town[]; stands: Stand[]; lang: Lang; relief: boolean; points: Point[]; span(text: string): number }): { art: Row[]; cities: Row[] } {
  const zoom = m.getZoom(), b = m.getBounds(), mid = b.getCenter(), core = m.project([mid.lng, mid.lat]), squeeze = 2 ** (Math.floor(zoom) - zoom);
  const wrap = (x: number) => mid.lng + ((x - mid.lng + 540) % 360 + 360) % 360 - 180;
  const flat = (x: number, y: number): Spot => { const p = m.project([wrap(x), y]); return { x: core.x + (p.x - core.x) * squeeze, y: core.y + (p.y - core.y) * squeeze }; };
  const pins = points.map(({ lng, lat, size = 40 }) => ({ lng, lat, size }));
  const spots = pins.map(p => ({ ...flat(p.lng, p.lat), r: p.size / 2 })), touched = (at: Spot, far: number) => spots.some(s => within(s, at, (s.r + far) * squeeze));
  // 圆圈和插画先占位置。地图判断相碰时用的是下一级的大小，这里也一样
  const next = Math.floor(zoom) + 1, em = grown(TEXT, zoom), size = grown(ART, next), seen = grown(ART, zoom), glyph = grown(TEXT, next), half = 6 * grown(DOT, next), full = new Map<Spot | Stand, Box>(spots.map(s => [s, [s.x - s.r, s.y - s.r, s.x + s.r, s.y + s.r]]));
  const feet = new Map<Stand, Spot>(); // 画出来的插画，脚站在哪里
  const art = [...pins.map(({ lng, lat, size }): Row => [lng, lat, { icon: "pin", kind: "pin", size: size / 48 }]),
    ...stands.map((s): Row => {
      // 城市上有圆圈时，插画挪到圆圈左上边站着，不被盖住
      const at = flat(s.x, s.y), aside = touched(at, 10) ? [-62, -30] as const : [0, 0] as const, foot = { x: at.x + aside[0] * size, y: at.y + aside[1] * size };
      if (s.from < next) { feet.set(s, foot); full.set(s, body(s, foot, size)); }
      return [s.x, s.y, { icon: s.icon, kind: "place", from: s.from, aside }];
    }),
    ...SEA.map(([icon, x, y]): Row => [x, y, { icon, kind: "sea" }]),
    ...LAND.flatMap(([icon, at]) => relief && TERRAIN.includes(icon) ? [] : at.map(([x, y]): Row => [x, y, { icon, kind: touched(flat(x, y), 32) ? "hidden" : "land" }]))];

  const across = (b.getEast() - b.getWest()) * 1.5, tall = (b.getNorth() - b.getSouth()) * 1.5, few = least(zoom + 2), last = stands.at(-1)?.order ?? 0, corner = m.project([b.getEast(), b.getSouth()]);
  // 要排位置的名字，和它可以写在哪些地方：围着 at 写，at 离城市有 off 像素
  const cities: Row[] = [], taken = new Set<Spot>(), dots = new Map<Row[2], Box>(), held = [...full.values()], waiting: { row: Row[2]; order: number; places: { way: Way; at: Spot; off: Spot }[]; city: Spot; stand?: Stand | undefined; pin?: Spot & { r: number } | undefined }[] = [];
  const round = (at: Spot, off: Spot, ways: Way[]) => ways.map(way => ({ way, at, off }));
  for (const [order, [x, y, people, zh, en = zh]] of towns.entries()) {
    if (people < few && order > last) break;
    if (people < 30 && (Math.abs(y - mid.lat) > tall || Math.abs(wrap(x) - mid.lng) > across)) continue;
    const at = flat(x, y), near = spots.filter(s => within(s, at, (s.r + 10) * squeeze)), name = lang === "zh" ? zh : en, stand = stands.find(s => s.order === order), foot = stand && feet.get(stand);
    // 圆圈旁边最大的那座城市，名字写在圆圈下面；被圆圈盖住的别的城市不写，免得看成圆圈是小地方的
    const [pin] = near.filter(s => !taken.has(s)).sort((p, q) => Math.hypot(p.x - at.x, p.y - at.y) - Math.hypot(q.x - at.x, q.y - at.y));
    for (const s of near) taken.add(s);
    // 自己有插画的城市，画出插画后不画圆点，名字写在脚下，不论大小都有，也比别的先占位置
    if (pin || foot) {
      const row: Row[2] = { name, people, order: order - towns.length, bare: true, ...(foot && { from: stand!.from }) }, far = ((pin?.r ?? 0) + 4) / glyph, side = foot ? (stand!.w / 2 * size + 5) / glyph : 0;
      cities.push([x, y, row]);
      waiting.push({ row, order: order - towns.length, city: at, stand: foot && stand, pin, places: [
        ...(pin ? round(pin, { x: (pin.x - at.x) / squeeze, y: (pin.y - at.y) / squeeze }, [["top", 0, far + 0.3], ["left", far, 0], ["right", -far, 0], ["bottom", 0, -far - 0.3]]) : []),
        ...(foot ? round(foot, { x: foot.x - at.x, y: foot.y - at.y }, [["top", 0, 0.6], ["left", side, -0.8], ["right", -side, -0.8], ["bottom", 0, -(stand!.h * size + 4) / glyph - 0.3]]) : [])] });
    }
    if (near.length) continue;
    const row: Row[2] = { name, people, order, ...(stand && { to: stand.from }) };
    cities.push([x, y, row]);
    if (foot || people < least(zoom) || at.x < -100 || at.y < -100 || at.x > corner.x + 100 || at.y > corner.y + 100) continue;
    const dot: Box = [at.x - half, at.y - half, at.x + half, at.y + half];
    if (!held.some(o => meet(dot, o))) { held.push(dot); dots.set(row, dot); }
    waiting.push({ row, order, city: at, places: round(at, { x: 0, y: 0 }, AROUND) });
  }
  // 从最要紧的排起，尽量不盖住后面的圆点，也不挤得它们写不下名字。排得下的只给一个方向，不然地图会沿用上一级的方向，把别的名字挤掉
  const solid = [...full.values()], marks = waiting.filter(w => !w.row.bare);
  for (const { row, order, places, city, stand, pin } of waiting.sort((p, q) => p.order - q.order)) {
    const own = dots.get(row), { at } = places[0]!, long = span(row.name as string) * glyph, tall = 1.2 * glyph;
    const close = (o: Box) => o[0] < at.x + long + 80 && o[2] > at.x - long - 80 && o[1] < at.y + 130 && o[3] > at.y - 130;
    dots.delete(row);
    // 插画和圆圈的名字尽量写在下面，只给差不太多的城市让位，比如第 4 级时北京让天津
    const hard = solid.filter(close), soft = [...dots].flatMap(([r, o]) => close(o) && (!row.bare || (r.people as number) * 5 >= (row.people as number)) ? [o] : []);
    // 名字挪到圆圈边上以后，可能到了别的城市跟前，看着像是那座城市的；小得多的不会看错，不管。按现在画出来的大小和远近来看，不按下一级的，都从这座城市量起
    const from = (p: Spot, more: Box = [0, 0, 0, 0]): Box => { const x = (p.x - city.x) / squeeze, y = (p.y - city.y) / squeeze; return [x + more[0], y + more[1], x + more[2], y + more[3]]; };
    const drawn = (s: Stand) => { const spot = flat(s.x, s.y), foot = feet.get(s)!, x = (foot.x - spot.x) / size * seen, y = (foot.y - spot.y) / size * seen, half = s.w / 2 * seen; return from(spot, [x - half, y - s.h * seen, x + half, y]); };
    const mine = [from(city), ...stand ? [drawn(stand)] : []], others = pin ? [...marks.filter(m => (m.row.people as number) * 5 >= (row.people as number) && Math.abs(m.city.x - city.x) < 200 && Math.abs(m.city.y - city.y) < 200).map(m => from(m.city)), ...[...feet.keys()].filter(s => s !== stand).map(drawn)] : [];
    const outside = !!pin && !within(pin, city, (pin.r + half) * squeeze);
    const all = places.map(({ way: [way, x, y], at, off }) => {
      const left = at.x + x * glyph - (way.endsWith("left") ? -4 : way.endsWith("right") ? long + 4 : long / 2), top = at.y + y * glyph - (way.startsWith("top") ? 0 : way.startsWith("bottom") ? tall : tall / 2);
      const box: Box = [left - 4.5, top - 4.5, left + long + 4.5, top + tall + 4.5], hit = (o: Box) => meet(box, o), tight = ([w, n, e, s]: Box) => hit([w - 16, n - 8, e + 16, s + 8]);
      const now: Box = [left - at.x + off.x, top - at.y + off.y, left - at.x + off.x + long, top - at.y + off.y + tall], away = Math.min(...mine.map(b => gap(now, b))), lost = away > 12 && others.some(b => gap(now, b) < away);
      // 城市在圆圈外面时，写在离它近的那边
      return { foot: [way, [x + off.x / em, y + off.y / em]], box, lost, bad: hard.some(hit) ? 99 : soft.filter(hit).length + (row.bare ? 0 : soft.filter(tight).length * 0.3) + (outside ? away / 100 : 0) };
    }), tried = all.filter(t => !t.lost).sort((p, q) => p.bad - q.bad);
    if (!tried.length) { cities.splice(cities.findIndex(c => c[2] === row), 1); continue; } // 写在哪边都会看错，先不写，放大些再出现
    const fits = tried[0]!.bad < 99 && (row.bare || own && !hard.some(o => meet(own, o)));
    if (fits) solid.push(tried[0]!.box, ...own ? [own] : []); else if (!row.bare) row.order = order + towns.length;
    // 圆圈附近的多给几个方向：一路放大时圆圈会离开城市，原来的地方可能不再空着
    row.foot = (fits && !(row.bare && spots.some(s => within(s, at, 160))) ? tried.slice(0, 1) : tried).flatMap(t => t.foot);
  }
  return { art, cities };
}
