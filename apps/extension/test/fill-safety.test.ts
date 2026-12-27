import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { runFill } from "../src/content";
import { fillForm } from "../src/engine/fill";
import { MAPPINGS, GENERIC_MAPPING } from "../src/mappings";
import { PACK, allElements, filledKeyOf, hasValue, loadFixture } from "./helpers";

afterEach(() => {
  document.body.innerHTML = "";
  vi.restoreAllMocks();
});

const baselines = [...MAPPINGS.map((m) => m.ats), "generic"];

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = path.join(dir, name);
    return statSync(full).isDirectory() ? sourceFiles(full) : /\.(ts|mjs|js|html)$/.test(name) ? [full] : [];
  });
}

describe("filling never submits", () => {
  it.each(baselines)("%s: no click, submit, requestSubmit or submit event", (ats) => {
    loadFixture(ats, "baseline");
    const click = vi.spyOn(HTMLElement.prototype, "click");
    const submit = vi.spyOn(HTMLFormElement.prototype, "submit").mockImplementation(() => undefined);
    const requestSubmit = vi.spyOn(HTMLFormElement.prototype, "requestSubmit").mockImplementation(() => undefined);
    const submitEvents: string[] = [];
    const clickEvents: string[] = [];
    document.addEventListener("submit", (e) => submitEvents.push(e.type), true);
    document.getElementById("application")!.addEventListener("submit", (e) => submitEvents.push(e.type));
    document.getElementById("submit-application")!.addEventListener("click", (e) => clickEvents.push(e.type));
    const host = ats === "generic" ? "careers.example.test" : MAPPINGS.find((m) => m.ats === ats)!.hosts[0].replace("*.", "acme.");
    const report = runFill(document, host, { type: "skillradar.fill", pack: PACK });
    expect(report.filled.length).toBeGreaterThan(3);
    expect(click).not.toHaveBeenCalled();
    expect(submit).not.toHaveBeenCalled();
    expect(requestSubmit).not.toHaveBeenCalled();
    expect(submitEvents).toEqual([]);
    expect(clickEvents).toEqual([]);
    expect(document.getElementById("skillradar-fill-report")).not.toBeNull();
  });

  it("never touches the submit button or the hidden field", () => {
    loadFixture("greenhouse", "baseline");
    const button = document.getElementById("submit-application") as HTMLButtonElement;
    const before = button.outerHTML;
    const hidden = document.querySelector<HTMLInputElement>("input[type='hidden']")!;
    fillForm(document, MAPPINGS[0], PACK);
    expect(button.outerHTML).toBe(before);
    expect(hidden.value).toBe("synthetic-token");
  });

  it("source never calls click(), submit() or requestSubmit", () => {
    const files = sourceFiles(path.join(__dirname, "..", "src"));
    expect(files.length).toBeGreaterThan(10);
    for (const file of files) {
      const text = readFileSync(file, "utf8");
      expect(text, file).not.toMatch(/\.click\(/);
      expect(text, file).not.toMatch(/\.submit\(/);
      expect(text, file).not.toMatch(/requestSubmit/);
    }
  });
});

describe("sensitive fields are never filled", () => {
  it.each(baselines)("%s: diversity, disability and consent fields stay empty", (ats) => {
    loadFixture(ats, "baseline");
    fillForm(document, ats === "generic" ? GENERIC_MAPPING : MAPPINGS.find((m) => m.ats === ats)!, PACK);
    const never = allElements().filter((el) => el.hasAttribute("data-never"));
    expect(never.length).toBe(3);
    for (const el of never) expect(hasValue(el)).toBe(false);
    expect(allElements().filter((el) => el.hasAttribute("data-expect") && !el.hasAttribute("data-never") && filledKeyOf(el)).length).toBeGreaterThan(3);
  });

  it("does not fill a sensitive control even when a selector or id points at it", () => {
    document.body.innerHTML = `
      <label for="first_name">Gender</label><select id="first_name"><option value="">-</option><option value="Alex">Alex</option></select>
      <label for="email">I agree to the privacy policy</label><input id="email" type="text">
      <label for="phone">Veteran status</label><input id="phone" type="text">`;
    const mapping = MAPPINGS.find((m) => m.ats === "greenhouse")!;
    const report = fillForm(document, mapping, PACK);
    expect(report.filled).toEqual([]);
    expect((document.getElementById("first_name") as HTMLSelectElement).value).toBe("");
    expect((document.getElementById("email") as HTMLInputElement).value).toBe("");
    expect((document.getElementById("phone") as HTMLInputElement).value).toBe("");
  });

  it("does not check consent checkboxes", () => {
    loadFixture("lever", "baseline");
    fillForm(document, MAPPINGS.find((m) => m.ats === "lever")!, PACK);
    for (const box of Array.from(document.querySelectorAll<HTMLInputElement>("input[type='checkbox']"))) expect(box.checked).toBe(false);
  });

  it("never writes to submit, button, image, reset, password or hidden inputs", () => {
    document.body.innerHTML = `<input type="submit" id="a" value="Go" name="email"><input type="button" id="b" name="email"><input type="password" id="c" name="email"><input type="hidden" id="d" name="email"><input type="image" id="e" name="email">`;
    fillForm(document, MAPPINGS.find((m) => m.ats === "greenhouse")!, PACK);
    expect((document.getElementById("a") as HTMLInputElement).value).toBe("Go");
    for (const id of ["b", "c", "d", "e"]) expect((document.getElementById(id) as HTMLInputElement).value).toBe("");
  });
});
