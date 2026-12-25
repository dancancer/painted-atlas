import type { Map as Maplibre } from "maplibre-gl";
export type Lang = "zh" | "en";
export type Theme = "light" | "dark";
/** Color names, hex, rgb() or hsl(). shallow is the water near the coast, foam the waves along it, town the city dots. */
export type Colors = {
    sea: string;
    shallow: string;
    foam: string;
    land: string;
    coast: string;
    town: string;
    name: string;
};
/** A circle that the page draws on the map. size is its diameter in pixels, 40 by default. A MapLibre LngLat works too. */
export type Point = {
    lng: number;
    lat: number;
    size?: number;
};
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
/** Adds the hand-drawn base map to a map. Rejects and leaves the map unchanged if a file can't be downloaded. */
export declare function paintedAtlas(map: Maplibre, { lang, theme, colors, relief, reliefTop }?: Options): Promise<Atlas>;
