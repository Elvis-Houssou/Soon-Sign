import { describe, expect, it } from "vitest";
import { formatDate, formatDateTime } from "./format";

describe("dates", () => {
  it("heure d'Abidjan, en français", () => {
    expect(formatDateTime("2026-12-09T14:05:00Z")).toBe("9 déc. 2026, 14:05");
    expect(formatDate("2026-12-09T23:30:00Z")).toBe("9 déc. 2026");
    expect(formatDate("2027-01-15")).toBe("15 janv. 2027");
  });
});
