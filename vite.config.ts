import { existsSync, readdirSync } from "node:fs";
import { defineConfig } from "vitest/config";

// 演示页用的图块放在仓库的 tiles/，没有的回 404，不要回首页。画到了第几级，看有哪些文件夹
const tiles = new URL("tiles/light", import.meta.url), TOP = Math.max(0, ...existsSync(tiles) ? readdirSync(tiles).map(name => +name || 0) : []);
export default defineConfig({ appType: "mpa", publicDir: "../tiles", define: { TOP }, test: { include: ["tests/*.test.ts"] } });
