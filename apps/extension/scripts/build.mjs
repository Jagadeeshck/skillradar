// Builds the unpacked extension into dist/ (or EXTENSION_OUT_DIR).
// SKILLRADAR_API_URL (default http://localhost:8000) sets the one API origin the extension may call.
import { build } from "esbuild";
import { cp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const outdir = path.resolve(process.env.EXTENSION_OUT_DIR || path.join(root, "dist"));
const apiUrl = (process.env.SKILLRADAR_API_URL || "http://localhost:8000").trim();

let origin;
try {
  const parsed = new URL(apiUrl);
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") throw new Error("protocol");
  origin = parsed.origin;
} catch {
  console.error(`SKILLRADAR_API_URL must be an http(s) URL, got: ${apiUrl}`);
  process.exit(1);
}

await rm(outdir, { recursive: true, force: true });
await mkdir(outdir, { recursive: true });

const common = { bundle: true, target: "chrome160", sourcemap: false, logLevel: "warning", define: { __API_URL__: JSON.stringify(origin) } };
await build({ ...common, entryPoints: [path.join(root, "src/background.ts")], outfile: path.join(outdir, "background.js"), format: "esm" });
await build({ ...common, entryPoints: [path.join(root, "src/content.ts")], outfile: path.join(outdir, "content.js"), format: "iife" });
await build({ ...common, entryPoints: [path.join(root, "src/popup.ts")], outfile: path.join(outdir, "popup.js"), format: "iife" });

const manifest = (await readFile(path.join(root, "src/manifest.json"), "utf8")).replace("__API_HOST_PERMISSION__", `${origin}/*`);
await writeFile(path.join(outdir, "manifest.json"), manifest);
await cp(path.join(root, "src/popup.html"), path.join(outdir, "popup.html"));
await cp(path.join(root, "src/popup.css"), path.join(outdir, "popup.css"));
await cp(path.join(root, "icons"), path.join(outdir, "icons"), { recursive: true });
console.log(`Built ${outdir} (API origin ${origin})`);
