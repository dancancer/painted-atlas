import type { FeatureCollection, Position } from "geojson";
type Topology = {
    transform: {
        scale: number[];
        translate: number[];
    };
    arcs: number[][][];
    objects: {
        land: {
            geometries: {
                arcs: number[][][];
            }[];
        };
    };
};
/** 把 world-atlas 的陆地还原成一圈圈坐标。文件里相邻的点只存差值，两块陆地共用的边只存一次。 */
export declare function land({ transform: { scale: [kx, ky], translate: [tx, ty] }, arcs, objects }: Topology): FeatureCollection;
/**
 * 跨过 180 度经线的陆地（俄罗斯东端、南极洲）在原始数据里从 180 直接跳到 -180，照画会拉出横贯全图的一条。
 * 把经度接着往下数（181、182……），地图会自己绕回来。
 */
export declare function unroll(ring: Position[]): Position[];
export declare function mend(world: FeatureCollection): FeatureCollection;
export {};
