import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import { paintedAtlas, type Atlas, type Point } from "../src/index.js";

declare const TOP: number; // 图块画到了第几级，没有图块是 0，见 vite.config.ts
maplibregl.setWorkerUrl(workerUrl);
const map = new maplibregl.Map({ container: "map", style: { version: 8, sources: {}, layers: [] }, center: [105, 32], zoom: 3.2, minZoom: 1, maxZoom: 14, dragRotate: false, pitchWithRotate: false, hash: true });
map.touchZoomRotate.disableRotation();

const form = document.forms[0]!, set = form.querySelector("fieldset")!, { relief, en, dark, pins } = form.elements as unknown as Record<string, HTMLInputElement>;
let atlas: Atlas;
const sample: Point[] = [[114.3, 30.6, 66], [120.2, 30.2, 58], [103.8, 36, 44], [139.7, 35.7, 62], [135.8, 35, 48], [2.3, 48.9, 60], [11.3, 43.8, 46], [-0.1, 51.5, 40]].map(([lng, lat, size]) => ({ lng: lng!, lat: lat!, size: size! }));
const marks = sample.map(({ lng, lat, size }) => { const e = document.createElement("div"); e.className = "pin"; e.style.width = e.style.height = `${size}px`; return new maplibregl.Marker({ element: e }).setLngLat([lng, lat]); });

const open = async () => {
  set.disabled = true; // 画好之前先不让点
  atlas = await paintedAtlas(map, { lang: en!.checked ? "en" : "zh", theme: dark!.checked ? "dark" : "light", ...(relief!.checked && { relief: "/{theme}/{z}/{x}/{y}.webp", reliefTop: TOP }) });
  set.disabled = false; mark();
};
const mark = () => { atlas.avoid(pins!.checked ? sample : []); for (const m of marks) if (pins!.checked) m.addTo(map); else m.remove(); };

relief!.checked = !(relief!.disabled = !TOP);
await open();
en!.onchange = () => atlas.setLang(en!.checked ? "en" : "zh");
dark!.onchange = () => { document.body.classList.toggle("dark", dark!.checked); atlas.setTheme(dark!.checked ? "dark" : "light"); };
pins!.onchange = mark;
relief!.onchange = () => { atlas.remove(); void open(); };
Object.assign(window, { map });
