import { buildMailto, downloadFileName, fileSlug, MAILTO_MAX_LENGTH } from "../documents";

describe("document helpers", () => {
  it("makes safe file slugs", () => {
    expect(fileSlug("Łukasz Świątek – CV (Data Engineer)")).toBe("lukasz-swiatek-cv-data-engineer");
    expect(fileSlug("../../etc/passwd")).toBe("etc-passwd");
    expect(fileSlug("   ")).toBe("document");
    expect(downloadFileName("My CV", "pdf")).toBe("my-cv.pdf");
    expect(fileSlug("a".repeat(100)).length).toBe(60);
  });

  it("encodes subject and body in a mailto URL", () => {
    const url = buildMailto("Application: Data Engineer", "Hello & welcome\nLine 2");
    expect(url).toBe("mailto:?subject=Application%3A%20Data%20Engineer&body=Hello%20%26%20welcome%0ALine%202");
  });

  it("truncates a long body so the URL stays within the limit", () => {
    const body = "Dear hiring team, ".repeat(400);
    const url = buildMailto("Hello", body);
    expect(url.length).toBeLessThanOrEqual(MAILTO_MAX_LENGTH);
    expect(decodeURIComponent(url.split("body=")[1]).endsWith("…")).toBe(true);
  });

  it("does not split a multi-byte character when truncating", () => {
    const url = buildMailto("Hi", "é😀".repeat(500), "", 200);
    expect(url.length).toBeLessThanOrEqual(200);
    expect(() => decodeURIComponent(url)).not.toThrow();
  });
});
