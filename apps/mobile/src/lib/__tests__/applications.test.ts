import type { ApplicationRead } from "@skillradar/shared";
import { groupByStatus, nextStatus } from "../applications";
const make = (id: number, status: ApplicationRead["status"]) => ({ id, status }) as ApplicationRead;
describe("applications helpers", () => {
  it("moves through the pipeline and stops at the end", () => {
    expect(nextStatus("saved")).toBe("applied");
    expect(nextStatus("applied")).toBe("interviewing");
    expect(nextStatus("interviewing")).toBe("offer");
    expect(nextStatus("offer")).toBeNull();
    expect(nextStatus("rejected")).toBeNull();
  });
  it("groups in pipeline order and omits empty groups", () => {
    const groups = groupByStatus([make(1, "offer"), make(2, "saved"), make(3, "saved")]);
    expect(groups.map((g) => g.status)).toEqual(["saved", "offer"]);
    expect(groups[0].items.map((i) => i.id)).toEqual([2, 3]);
  });
});
