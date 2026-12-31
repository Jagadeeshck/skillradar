import { afterEach, describe, expect, it, vi } from "vitest";
import { valueFor } from "../src/engine/fill";
import { normalise } from "../src/engine/sensitive";
import { GENERIC_MAPPING, MAPPINGS, atsForUrl, mappingForHost } from "../src/mappings";
import { ATS_NAMES, FIELD_KEYS, MappingError, validateMapping } from "../src/mappings/validate";
import type { AtsMapping } from "../src/types";
import { PACK, allElements, expectedKeys, fillFixture, filledKeyOf, hasValue, loadFixture } from "./helpers";

const FIXTURES: Record<string, string[]> = {
  greenhouse: ["baseline", "renamed-ids", "no-ids"],
  lever: ["baseline", "renamed-ids", "no-ids"],
  ashby: ["baseline", "renamed-ids", "no-ids"],
  smartrecruiters: ["baseline", "renamed-ids", "no-ids", "light-dom"],
  workable: ["baseline", "renamed-ids", "no-ids"],
  workday: ["baseline", "renamed-ids", "no-ids"],
  oracle: ["baseline", "renamed-ids", "no-ids", "shadow-dom"],
  generic: ["baseline", "no-ids"],
};
const mappingOf = (ats: string): AtsMapping => (ats === "generic" ? GENERIC_MAPPING : MAPPINGS.find((m) => m.ats === ats)!);
const cases = Object.entries(FIXTURES).flatMap(([ats, names]) => names.map((name) => [ats, name] as const));
const degraded = Object.keys(FIXTURES).map((ats) => [ats, "degraded"] as const);

afterEach(() => {
  document.body.innerHTML = "";
  vi.restoreAllMocks();
});

describe("mapping files", () => {
  it("has a valid mapping for every supported ATS and the generic fallback", () => {
    expect(MAPPINGS.map((m) => m.ats).sort()).toEqual(["ashby", "greenhouse", "lever", "oracle", "smartrecruiters", "workable", "workday"]);
    expect(GENERIC_MAPPING.ats).toBe("generic");
    for (const mapping of [...MAPPINGS, GENERIC_MAPPING]) {
      expect(() => validateMapping(mapping)).not.toThrow();
      expect(mapping.fields.every((f) => (FIELD_KEYS as readonly string[]).includes(f.key))).toBe(true);
    }
  });

  it("matches hosts, including wildcard hosts, and nothing else", () => {
    expect(mappingForHost("boards.greenhouse.io")?.ats).toBe("greenhouse");
    expect(mappingForHost("jobs.lever.co")?.ats).toBe("lever");
    expect(mappingForHost("acme.wd3.myworkdayjobs.com")?.ats).toBe("workday");
    expect(mappingForHost("eipx.fa.em2.oraclecloud.com")?.ats).toBe("oracle");
    expect(mappingForHost("myworkdayjobs.com")).toBeNull();
    expect(mappingForHost("evilmyworkdayjobs.com")).toBeNull();
    expect(mappingForHost("boards.greenhouse.io.evil.test")).toBeNull();
    expect(atsForUrl("https://apply.workable.com/acme/j/ABC/")).toBe("workable");
    expect(atsForUrl("javascript:alert(1)")).toBeNull();
    expect(atsForUrl(undefined)).toBeNull();
  });
});

describe("validator", () => {
  const good = () => JSON.parse(JSON.stringify(MAPPINGS[0])) as AtsMapping;
  const reject = (mutate: (m: Record<string, any>) => void, text: RegExp) => {
    const mapping = good() as unknown as Record<string, any>;
    mutate(mapping);
    expect(() => validateMapping(mapping)).toThrowError(MappingError);
    expect(() => validateMapping(mapping)).toThrowError(text);
  };
  it("rejects malformed mapping files", () => {
    expect(() => validateMapping(null)).toThrowError(MappingError);
    expect(() => validateMapping("greenhouse")).toThrowError(MappingError);
    reject((m) => (m.version = 2), /version/);
    reject((m) => (m.ats = "taleo"), /ats must be/);
    reject((m) => (m.hosts = []), /hosts must not be empty/);
    reject((m) => (m.hosts = ["https://boards.greenhouse.io"]), /bad host/);
    reject((m) => (m.fields = []), /fields/);
    reject((m) => (m.fields[0].kind = "button"), /kind/);
    reject((m) => (m.fields[0].key = "salary_history"), /not a fillable key/);
    reject((m) => (m.fields[1].key = m.fields[0].key), /duplicated/);
    reject((m) => (m.fields[0].selectors = "#a"), /selectors/);
    reject((m) => (m.fields[0].selectors = ["[[bad"]), /not a valid selector/);
    reject((m) => (m.fields[0].minScore = 0), /minScore/);
    reject((m) => (m.fields[0].labels = [""]), /labels/);
    reject((m) => {
      m.fields[0].selectors = [];
      m.fields[0].labels = [];
      m.fields[0].names = [];
      delete m.fields[0].autocomplete;
    }, /no selector, label/);
  });
  it("rejects mappings that target submit controls or sensitive fields", () => {
    reject((m) => (m.fields[0].selectors = ["button[type='submit']"]), /submit or button/);
    reject((m) => (m.fields[0].selectors = ["input[type=submit]"]), /submit or button/);
    for (const label of ["gender", "Do you have a disability?", "I agree to the terms and conditions", "veteran status", "criminal record"]) {
      reject((m) => (m.fields[0].labels = [label]), /sensitive/);
    }
    for (const key of ["gender", "consent", "diversity", "disability"]) reject((m) => (m.fields[0].key = key), /not a fillable key/);
  });
  it("lists the fixed ATS names", () => {
    expect([...ATS_NAMES].sort()).toEqual(["ashby", "generic", "greenhouse", "lever", "oracle", "smartrecruiters", "workable", "workday"]);
  });
});

describe("fixtures: every known field resolves to the right element", () => {
  it.each(cases)("%s %s", (ats, name) => {
    loadFixture(ats, name);
    const expected = expectedKeys();
    const report = fillFixture(mappingOf(ats));
    const filled = report.filled.map((f) => f.key);
    // jsdom has no DataTransfer, so the CV is reported as needs_input and the user attaches it by hand.
    const fileKey = expected.filter((k) => k === "resume");
    expect([...filled, ...report.needs_input.filter((n) => n.reason === "attach_manually").map((n) => n.key)].sort()).toEqual(expected);
    expect(report.needs_input.map((n) => n.key)).toEqual(fileKey);
    expect(report.skipped.filter((s) => s.reason !== "not_found")).toEqual([]);
    for (const el of allElements()) {
      if (el instanceof HTMLInputElement && el.type === "hidden") continue;
      const key = filledKeyOf(el);
      if (el.hasAttribute("data-never") || !key) {
        if (!(el instanceof HTMLFieldSetElement)) expect(hasValue(el), `${el.outerHTML} must stay empty`).toBe(false);
        continue;
      }
      if (key === "resume" || (el instanceof HTMLInputElement && el.type === "radio")) continue; // radios are checked through their fieldset
      const want = valueFor(key, PACK)!;
      if (el instanceof HTMLSelectElement) expect(normalise(el.selectedOptions[0].text)).toBe(normalise(want));
      else if (el instanceof HTMLFieldSetElement) expect(el.querySelector<HTMLInputElement>("input:checked")?.value).toBe(want.toLowerCase());
      else if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) expect(el.value).toBe(want);
    }
  });
});

describe("fixtures: DOM changes degrade to unfilled, never to the wrong field", () => {
  it.each(degraded)("%s %s", (ats, name) => {
    loadFixture(ats, name);
    const report = fillFixture(mappingOf(ats));
    expect(report.filled).toEqual([]);
    for (const el of allElements()) {
      if (el instanceof HTMLInputElement && el.type === "hidden") continue;
      expect(hasValue(el), `${el.outerHTML} must stay empty`).toBe(false);
    }
  });
});

describe("resolver rules", () => {
  const first = (): AtsMapping => validateMapping({ ats: "generic", version: 1, hosts: [], fields: [{ key: "first_name", kind: "text", selectors: [], labels: ["first name"], names: ["first_name"] }, { key: "email", kind: "text", selectors: [], labels: ["email"], names: [], exclude: ["confirm"] }] });

  it("claims an element once and gives ties to document order", () => {
    document.body.innerHTML = `<label>Email <input id="a" type="email"></label><label>Email <input id="b" type="email"></label>`;
    fillFixtureWith(first());
    expect((document.getElementById("a") as HTMLInputElement).value).toBe(PACK.profile.email);
    expect((document.getElementById("b") as HTMLInputElement).value).toBe("");
  });

  it("skips hidden, disabled and read-only controls", () => {
    document.body.innerHTML = `
      <label for="a">First name</label><input id="a" hidden>
      <label for="b">First name</label><input id="b" disabled>
      <label for="c">First name</label><input id="c" readonly>
      <div style="display:none"><label for="d">First name</label><input id="d"></div>
      <label for="e">First name</label><input id="e" type="text">`;
    fillFixtureWith(first());
    const values = ["a", "b", "c", "d", "e"].map((id) => (document.getElementById(id) as HTMLInputElement).value);
    expect(values).toEqual(["", "", "", "", "Alex"]);
  });

  it("does not overwrite what the user already typed", () => {
    document.body.innerHTML = `<label for="a">First name</label><input id="a" value="Sam">`;
    const report = fillFixtureWith(first());
    expect((document.getElementById("a") as HTMLInputElement).value).toBe("Sam");
    expect(report.skipped).toContainEqual({ key: "first_name", reason: "has_value" });
  });

  it("scores a placeholder below the default threshold", () => {
    document.body.innerHTML = `<input id="a" placeholder="First name">`;
    expect(fillFixtureWith(first()).filled).toEqual([]);
    document.body.innerHTML = `<input id="a" placeholder="First name">`;
    const loose = first();
    loose.fields[0].minScore = 0.5;
    expect(fillFixtureWith(loose).filled).toEqual([{ key: "first_name" }]);
  });

  it("uses autocomplete tokens, aria-label and aria-labelledby", () => {
    document.body.innerHTML = `<input id="a" autocomplete="given-name"><span id="l">Email</span><input id="b" aria-labelledby="l">`;
    const mapping = first();
    mapping.fields[0].autocomplete = ["given-name"];
    fillFixtureWith(mapping);
    expect((document.getElementById("a") as HTMLInputElement).value).toBe("Alex");
    expect((document.getElementById("b") as HTMLInputElement).value).toBe(PACK.profile.email);
  });

  it("walks open shadow roots and same-origin iframes", () => {
    document.body.innerHTML = `<div id="host"></div><iframe id="frame"></iframe>`;
    document.getElementById("host")!.attachShadow({ mode: "open" }).innerHTML = `<label>First name <input id="in-shadow"></label>`;
    const inner = (document.getElementById("frame") as HTMLIFrameElement).contentDocument!;
    inner.body.innerHTML = `<label>Email <input id="in-frame" type="email"></label>`;
    fillFixtureWith(first());
    expect((document.getElementById("host")!.shadowRoot!.getElementById("in-shadow") as HTMLInputElement).value).toBe("Alex");
    expect((inner.getElementById("in-frame") as HTMLInputElement).value).toBe(PACK.profile.email);
  });

  it("reports needs_input when the pack has no value and not_found when the field is absent", () => {
    document.body.innerHTML = `<label>Email <input id="a" type="email"></label>`;
    const report = fillFixtureWith(first(), { ...PACK, profile: { ...PACK.profile, email: null } });
    expect(report.needs_input).toEqual([{ key: "email", reason: "no_value_in_pack" }]);
    expect(report.skipped).toContainEqual({ key: "first_name", reason: "not_found" });
  });

  it("does not type a suggested answer until it is approved, then fills it", () => {
    document.body.innerHTML = `<label>Why do you want to work here? <textarea id="w"></textarea></label>`;
    const area = document.getElementById("w") as HTMLTextAreaElement;
    const draft = { key: "why_this_role", label: "Why this role", answer: "I am interested in the role.", suggested: true, approved: false };
    const withAnswer = (answer: typeof draft): typeof PACK => ({ ...PACK, answers: [...PACK.answers.filter((a) => a.key !== "why_this_role"), answer] });
    const why = validateMapping({ ats: "generic", version: 1, hosts: [], fields: [{ key: "why_this_role", kind: "textarea", selectors: [], labels: ["why do you want"], names: [] }] });
    const report = fillFixtureWith(why, withAnswer(draft));
    expect(area.value).toBe("");
    expect(report.needs_input).toContainEqual({ key: "why_this_role", reason: "awaiting_approval" });
    expect(report.filled.map((f) => f.key)).not.toContain("why_this_role");
    fillFixtureWith(why, withAnswer({ ...draft, approved: true }));
    expect(area.value).toBe("I am interested in the role.");
  });
  it("sets values through the native setter and dispatches input then change", () => {
    document.body.innerHTML = `<label>First name <input id="a"></label>`;
    const input = document.getElementById("a") as HTMLInputElement;
    const setter = vi.spyOn(HTMLInputElement.prototype, "value", "set");
    const events: string[] = [];
    for (const type of ["input", "change"]) input.addEventListener(type, (e) => events.push(`${e.type}:${e.bubbles}`));
    fillFixtureWith(first());
    expect(setter).toHaveBeenCalledWith("Alex");
    expect(events).toEqual(["input:true", "change:true"]);
    expect(input.style.outline).toContain("solid");
  });

  it("attaches the CV through DataTransfer when the browser supports it", () => {
    document.body.innerHTML = `<label>Resume <input id="f" type="file"></label>`;
    const input = document.getElementById("f") as HTMLInputElement;
    Object.defineProperty(input, "files", { value: [], writable: true, configurable: true });
    class FakeTransfer {
      items = { add: (file: File) => this.list.push(file) };
      list: File[] = [];
      get files() {
        return this.list;
      }
    }
    vi.stubGlobal("DataTransfer", FakeTransfer);
    (window as any).DataTransfer = FakeTransfer;
    const mapping = validateMapping({ ats: "generic", version: 1, hosts: [], fields: [{ key: "resume", kind: "file", selectors: [], labels: ["resume"], names: [] }] });
    const report = fillFixtureWith(mapping);
    expect(report.filled).toEqual([{ key: "resume" }]);
    expect((input.files as unknown as File[])[0].name).toBe("skillradar-cv-1.pdf");
    delete (window as any).DataTransfer;
    vi.unstubAllGlobals();
  });

  it("falls back to attach_manually when the CV cannot be attached", () => {
    document.body.innerHTML = `<label>Resume <input id="f" type="file"></label>`;
    const mapping = validateMapping({ ats: "generic", version: 1, hosts: [], fields: [{ key: "resume", kind: "file", selectors: [], labels: ["resume"], names: [] }] });
    expect(fillFixtureWith(mapping).needs_input).toEqual([{ key: "resume", reason: "attach_manually" }]);
  });

  it("selects the matching option and leaves a select alone when no option fits", () => {
    document.body.innerHTML = `<label for="s">Right to work</label><select id="s"><option value="">Choose</option><option value="y">Yes, I am authorised</option><option value="n">No</option></select>`;
    const mapping = validateMapping({ ats: "generic", version: 1, hosts: [], fields: [{ key: "right_to_work", kind: "select", selectors: [], labels: ["right to work"], names: [] }] });
    fillFixtureWith(mapping, { ...PACK, answers: [{ key: "right_to_work", label: "x", answer: "Yes" }] });
    expect((document.getElementById("s") as HTMLSelectElement).value).toBe("y");
    document.getElementById("s")!.remove();
    document.body.innerHTML = `<label for="s">Right to work</label><select id="s"><option value="">Choose</option><option value="a">Maybe</option></select>`;
    const report = fillFixtureWith(mapping, { ...PACK, answers: [{ key: "right_to_work", label: "x", answer: "Yes" }] });
    expect((document.getElementById("s") as HTMLSelectElement).value).toBe("");
    expect(report.skipped).toContainEqual({ key: "right_to_work", reason: "no_option" });
  });
});

import { fillForm } from "../src/engine/fill";
import type { FillPack } from "../src/types";
function fillFixtureWith(mapping: AtsMapping, pack: FillPack = PACK) {
  return fillForm(document, mapping, pack);
}
