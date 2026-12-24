import type { Map as Maplibre } from "maplibre-gl";
import type { Lang, Point } from "./index.js";
export declare const STEPS: readonly [readonly [3, 400], readonly [4, 180], readonly [5, 70], readonly [6, 30], readonly [7, 10], readonly [8, 5], readonly [9, 3], readonly [10, 1]];
export declare const ART: readonly [readonly [1, 0.3], readonly [4, 0.5], readonly [7, 0.85]], TEXT: readonly [readonly [3, 12], readonly [8, 16]], DOT: readonly [readonly [3, 0.6], readonly [8, 1]];
export type Stops = readonly (readonly [number, number])[];
export type Town = [number, number, number, string, string?];
export type Stand = {
    icon: string;
    x: number;
    y: number;
    order: number;
    w: number;
    h: number;
    from: number;
};
export type Row = [number, number, Record<string, unknown>];
type Way = [string, number, number];
export declare const AROUND: Way[];
export declare const SLIM = 3;
/** 插画对准它代表的城市。太挤时让给更大的：会压到大城市的插画，盖住明显更大的城市，或者盖住上一级就有、比它小不到一半的城市（5 级时杭州的会盖住苏州），都等放大到放得下再画。 */
export declare function settle(towns: Town[], sizes: Map<string, [number, number]>): Stand[];
/**
 * 排名字和插画的位置。每次移动地图都要重算，所以小地方只管四周各多一屏以内、再放大两级会出现的；大城市全都交给地图，一路缩小时才一直有名字。
 * 按这一级刚开始时的距离来排，那时最挤，排得下的一直放大到下一级都不会消失，也不换地方；那时排不下的放在后面，放大些有空了再补上。名字都只写一行，估出来的大小才和地图用的一样。
 * span 量一行字有多宽，按字高算。
 */
export declare function room(m: Maplibre, { towns, stands, lang, relief, points, span }: {
    towns: Town[];
    stands: Stand[];
    lang: Lang;
    relief: boolean;
    points: Point[];
    span(text: string): number;
}): {
    art: Row[];
    cities: Row[];
};
export {};
