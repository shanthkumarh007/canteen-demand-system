import { describe, expect, it } from "vitest";
import { dateTime, longDate, rupees } from "./format";

describe("format", () => {
  it("formats rupees the Indian way", () => {
    expect(rupees(7159584)).toBe("₹71,59,584");
  });
  it("shows UTC times in India time", () => {
    expect(dateTime("2026-12-11T15:46:00Z")).toMatch(/9:16\s?pm/i);
  });
  it("keeps calendar dates on the same day", () => {
    expect(longDate("2026-12-12")).toMatch(/Sat.*12 Dec.*2026/);
  });
});
