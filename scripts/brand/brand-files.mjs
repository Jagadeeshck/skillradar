// Shared list of generated brand files, used by sync-brand.mjs and check-brand.mjs.
import path from "node:path";
import { fileURLToPath } from "node:url";

export const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");

export const svgCopies = [
  ["brand/skillradar-logo-light.svg", "apps/web/public/brand/skillradar-logo-light.svg"],
  ["brand/skillradar-logo-dark.svg", "apps/web/public/brand/skillradar-logo-dark.svg"],
  ["brand/skillradar-mark.svg", "apps/web/public/brand/skillradar-mark.svg"],
  ["brand/skillradar-app-icon.svg", "apps/web/public/brand/skillradar-app-icon.svg"],
  ["brand/skillradar-mark.svg", "apps/web/app/icon.svg"],
];

// [output, size in px]
export const pngs = [
  ["apps/web/app/apple-icon.png", 180],
  ["apps/mobile/assets/icon.png", 1024],
  ["apps/mobile/assets/adaptive-icon.png", 1024],
  ["apps/mobile/assets/splash-icon.png", 1024],
  ["apps/mobile/assets/favicon.png", 48],
];

export const ico = { file: "apps/web/app/favicon.ico", sizes: [16, 32, 48] };
