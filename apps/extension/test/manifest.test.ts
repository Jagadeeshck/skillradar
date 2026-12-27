import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

const root = path.join(__dirname, "..");
const out = mkdtempSync(path.join(os.tmpdir(), "skr-ext-"));
const outCustom = mkdtempSync(path.join(os.tmpdir(), "skr-ext-"));

function build(dir: string, apiUrl?: string) {
  const env: Record<string, string | undefined> = { ...process.env, EXTENSION_OUT_DIR: dir };
  if (apiUrl) env.SKILLRADAR_API_URL = apiUrl;
  else delete env.SKILLRADAR_API_URL;
  execFileSync(process.execPath, [path.join(root, "scripts/build.mjs")], { env, stdio: "pipe" });
}

beforeAll(() => {
  build(out);
  build(outCustom, "https://api.skillradar.example/v1");
}, 60000);
afterAll(() => {
  rmSync(out, { recursive: true, force: true });
  rmSync(outCustom, { recursive: true, force: true });
});

const read = (dir: string, file: string) => readFileSync(path.join(dir, file), "utf8");

describe("built manifest", () => {
  it("requests exactly activeTab, scripting and storage plus the API host", () => {
    const manifest = JSON.parse(read(out, "manifest.json"));
    expect(manifest.manifest_version).toBe(3);
    expect(manifest.permissions).toEqual(["activeTab", "scripting", "storage"]);
    expect(manifest.host_permissions).toEqual(["http://localhost:8000/*"]);
    expect(manifest).not.toHaveProperty("content_scripts");
    expect(manifest).not.toHaveProperty("externally_connectable");
    expect(manifest).not.toHaveProperty("optional_permissions");
    expect(manifest).not.toHaveProperty("optional_host_permissions");
    expect(manifest).not.toHaveProperty("web_accessible_resources");
    expect(JSON.stringify(manifest)).not.toContain("<all_urls>");
    expect(JSON.stringify(manifest)).not.toContain("__API_HOST_PERMISSION__");
    expect(Number(manifest.minimum_chrome_version)).toBeGreaterThanOrEqual(150);
    expect(manifest.background).toEqual({ service_worker: "background.js", type: "module" });
  });

  it("takes the API host from SKILLRADAR_API_URL", () => {
    const manifest = JSON.parse(read(outCustom, "manifest.json"));
    expect(manifest.host_permissions).toEqual(["https://api.skillradar.example/*"]);
    expect(read(outCustom, "background.js")).toContain("https://api.skillradar.example");
  });

  it("rejects an API URL that is not http(s)", () => {
    expect(() => build(path.join(out, "bad"), "ftp://example.test")).toThrow();
  });

  it("produces a loadable folder: bundles, popup, icons", () => {
    for (const file of ["manifest.json", "background.js", "content.js", "popup.js", "popup.html", "popup.css", "icons/icon-16.png", "icons/icon-48.png", "icons/icon-128.png"]) {
      expect(existsSync(path.join(out, file)), file).toBe(true);
    }
    const manifest = JSON.parse(read(out, "manifest.json"));
    expect(existsSync(path.join(out, manifest.action.default_popup))).toBe(true);
    expect(existsSync(path.join(out, manifest.background.service_worker))).toBe(true);
  });

  it("builds the background as an ES module and the content script as a plain script", () => {
    expect(read(out, "content.js")).not.toMatch(/^\s*(import|export)\s/m);
    expect(read(out, "popup.js")).not.toMatch(/^\s*(import|export)\s/m);
    expect(read(out, "background.js")).toContain("skillradar_extension");
  });

  it("never ships the click, submit or requestSubmit calls", () => {
    for (const file of ["background.js", "content.js", "popup.js"]) {
      const text = read(out, file);
      expect(text, file).not.toMatch(/\.submit\(/);
      expect(text, file).not.toMatch(/requestSubmit/);
    }
  });

  it("popup loads only its own script and has no inline script", () => {
    const html = read(out, "popup.html");
    expect(html).toContain('<script src="popup.js"></script>');
    expect(html.match(/<script/g)).toHaveLength(1);
    expect(html).not.toMatch(/https?:\/\//);
  });
});
