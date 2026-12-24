import type { Map as Maplibre } from "maplibre-gl";
export type Lang = "zh" | "en";
export type Theme = "light" | "dark";
/** 海面、近岸浅水、岸边的浪、陆地、海岸线、城市圆点、名字，写成 CSS 颜色。 */
export type Colors = {
    sea: string;
    shallow: string;
    foam: string;
    land: string;
    coast: string;
    town: string;
    name: string;
};
/** 页面自己画在地图上的一个圆圈，size 是直径（像素），不写按 40 算。也可以直接给 MapLibre 的 LngLat。 */
export type Point = {
    lng: number;
    lat: number;
    size?: number;
};
export type Options = {
    /** 名字写中文还是英文，默认 zh。没有中文名的写原文。 */
    lang?: Lang;
    /** 浅色还是深色，默认 light。 */
    theme?: Theme;
    /** 换掉一部分颜色，两种主题分开写，没写的用默认。 */
    colors?: Partial<Record<Theme, Partial<Colors>>>;
    /** 地形图块的地址，例如 /tiles/{theme}/{z}/{x}/{y}.webp，{theme} 会换成 light 或 dark。不写就没有地形。 */
    relief?: string;
    /** 地形图块画到第几级，默认 8。再放大一级开始变淡，放大两级后不画。 */
    reliefTop?: number;
};
export type Atlas = {
    /** 告诉地图哪些地方已经画了东西，名字和插画会让开。每次都给全部的点，点变了才要再调。坐标不对的点会略过。 */
    avoid(points: Point[]): void;
    setLang(lang: Lang): void;
    setTheme(theme: Theme): void;
    /** 从地图上拿掉。地图本身已经移除时不用调。 */
    remove(): void;
};
/** 在地图上画手绘底图：陆地、岛礁、城市名和插画。不画任何边界，也不写国家名。 */
export declare function paintedAtlas(map: Maplibre, { lang, theme, colors, relief, reliefTop }?: Options): Promise<Atlas>;
