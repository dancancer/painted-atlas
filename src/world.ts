import type { FeatureCollection, Position } from "geojson";

type Topology = { transform: { scale: number[]; translate: number[] }; arcs: number[][][]; objects: { land: { geometries: { arcs: number[][][] }[] } } };

/** 把 world-atlas 的陆地还原成一圈圈坐标。文件里相邻的点只存差值，两块陆地共用的边只存一次。 */
export function land({ transform: { scale: [kx, ky], translate: [tx, ty] }, arcs, objects }: Topology): FeatureCollection {
  const lines = arcs.map(arc => { let x = 0, y = 0; return arc.map(([dx, dy]) => [(x += dx!) * kx! + tx!, (y += dy!) * ky! + ty!]); });
  const ring = (ids: number[]) => {
    const out = ids.flatMap((id, i) => { const line = id < 0 ? lines[~id]!.toReversed() : lines[id]!; return i ? line.slice(1) : line; });
    while (out.length < 4) out.push(out[0]!); // 有几个小岛只剩一条线，GeoJSON 要求一圈至少四个点
    return out;
  };
  return mend({ type: "FeatureCollection", features: objects.land.geometries.map(g => ({ type: "Feature", properties: {}, geometry: { type: "MultiPolygon", coordinates: g.arcs.map(p => p.map(ring)) } })) });
}

/**
 * 跨过 180 度经线的陆地（俄罗斯东端、南极洲）在原始数据里从 180 直接跳到 -180，照画会拉出横贯全图的一条。
 * 把经度接着往下数（181、182……），地图会自己绕回来。
 */
export function unroll(ring: Position[]): Position[] {
  const out: Position[] = [];
  let shift = 0;
  ring.forEach((p, i) => {
    if (i) { const jump = p[0]! - ring[i - 1]![0]!; if (jump > 180) shift -= 360; else if (jump < -180) shift += 360; }
    out.push([p[0]! + shift, p[1]!]);
  });
  const a = out[0]!, b = out.at(-1)!;
  if (Math.abs(b[0]! - a[0]!) > 180) { const pole = a[1]! < 0 ? -90 : 90; out.push([b[0]!, pole], [a[0]!, pole], a); } // 绕了极点一圈，从极点那边合上
  return out;
}

const flat = (ring: Position[]) => ring.every(p => p[1] === ring[0]![1]);

/** 外圈接着数经度时可能整个挪了一圈，里面的湖（里海）要跟着挪，不然会被当成陆地填上。 */
function follow([outer, ...holes]: Position[][]): Position[][] {
  if (!outer) return [];
  const west = outer.reduce((least, p) => Math.min(least, p[0]!), Infinity);
  return [outer, ...holes.map(h => { const shift = Math.ceil((west - Math.min(...h.map(p => p[0]!))) / 360) * 360; return shift ? h.map(p => [p[0]! + shift, p[1]!]) : h; })];
}

export function mend(world: FeatureCollection): FeatureCollection {
  return { ...world, features: world.features.map(f => {
    const g = f.geometry, polygons = g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
    return { ...f, geometry: { type: "MultiPolygon", coordinates: polygons.map(p => follow(p.filter(r => !flat(r)).map(unroll))).filter(p => p.length) } };
  }) };
}
