// Fails when copied SVGs differ from brand/ or a generated image is missing or has the wrong size.
// PNG bytes are not compared because they can differ across libvips builds.
import fs from "node:fs";
import path from "node:path";
import { root, svgCopies, pngs, ico } from "./brand-files.mjs";

const abs = (p) => path.join(root, p);
const errors = [];

for (const [from, to] of svgCopies) {
  if (!fs.existsSync(abs(to))) errors.push(`missing ${to}`);
  else if (!fs.readFileSync(abs(from)).equals(fs.readFileSync(abs(to)))) errors.push(`${to} differs from ${from}`);
}

const PNG_SIG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
for (const [file, size] of pngs) {
  if (!fs.existsSync(abs(file))) { errors.push(`missing ${file}`); continue; }
  const b = fs.readFileSync(abs(file));
  if (b.length < 24 || !b.subarray(0, 8).equals(PNG_SIG) || b.toString("ascii", 12, 16) !== "IHDR") { errors.push(`${file} is not a PNG`); continue; }
  const w = b.readUInt32BE(16);
  const h = b.readUInt32BE(20);
  if (w !== size || h !== size) errors.push(`${file} is ${w}x${h}, expected ${size}x${size}`);
}

if (!fs.existsSync(abs(ico.file))) errors.push(`missing ${ico.file}`);
else {
  const b = fs.readFileSync(abs(ico.file));
  const count = b.length >= 6 && b.readUInt16LE(0) === 0 && b.readUInt16LE(2) === 1 ? b.readUInt16LE(4) : 0;
  const sizes = [];
  for (let i = 0; i < count; i++) sizes.push(b.readUInt8(6 + i * 16) || 256);
  if (sizes.join() !== ico.sizes.join()) errors.push(`${ico.file} sizes ${sizes.join("/") || "invalid"}, expected ${ico.sizes.join("/")}`);
}

if (errors.length) {
  console.error(errors.join("\n"));
  process.exit(1);
}
console.log("brand files ok");
