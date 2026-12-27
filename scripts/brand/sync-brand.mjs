// Copies brand/*.svg into the apps and renders the PNG and ICO files with sharp.
// brand/ stays the single source. Run with: pnpm brand:sync
import fs from "node:fs/promises";
import path from "node:path";
import sharp from "sharp";
import { root, svgCopies, ico } from "./brand-files.mjs";

const abs = (p) => path.join(root, p);
const read = (p) => fs.readFile(abs(p));
const write = async (p, data) => {
  await fs.mkdir(path.dirname(abs(p)), { recursive: true });
  await fs.writeFile(abs(p), data);
};

const render = (svg, size) => sharp(svg, { density: 384 }).resize(size, size, { fit: "contain", background: { r: 0, g: 0, b: 0, alpha: 0 } }).png().toBuffer();

// The mark scaled into a centred square of `inner` px on a transparent `size` canvas.
async function padded(svg, size, inner) {
  const mark = await render(svg, inner);
  return sharp({ create: { width: size, height: size, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 0 } } })
    .composite([{ input: mark, gravity: "centre" }])
    .png()
    .toBuffer();
}

// ICO container holding PNG images (supported by all current browsers).
function buildIco(images) {
  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0);
  header.writeUInt16LE(1, 2);
  header.writeUInt16LE(images.length, 4);
  let offset = 6 + 16 * images.length;
  const entries = images.map(({ size, data }) => {
    const e = Buffer.alloc(16);
    e.writeUInt8(size, 0);
    e.writeUInt8(size, 1);
    e.writeUInt16LE(1, 4);
    e.writeUInt16LE(32, 6);
    e.writeUInt32LE(data.length, 8);
    e.writeUInt32LE(offset, 12);
    offset += data.length;
    return e;
  });
  return Buffer.concat([header, ...entries, ...images.map((i) => i.data)]);
}

for (const [from, to] of svgCopies) await write(to, await read(from));

const mark = await read("brand/skillradar-mark.svg");
const appIcon = await read("brand/skillradar-app-icon.svg");

await write("apps/web/app/apple-icon.png", await render(appIcon, 180));
await write("apps/mobile/assets/icon.png", await render(appIcon, 1024));
await write("apps/mobile/assets/adaptive-icon.png", await padded(mark, 1024, Math.round(1024 * 0.66)));
await write("apps/mobile/assets/splash-icon.png", await padded(mark, 1024, 1024));
await write("apps/mobile/assets/favicon.png", await render(appIcon, 48));
await write(ico.file, buildIco(await Promise.all(ico.sizes.map(async (size) => ({ size, data: await render(mark, size) })))));

console.log("brand files synced");
