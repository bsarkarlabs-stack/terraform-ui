import { describe, expect, it } from "vitest";
import { auditFilterParams, isCalendarDate, parseAuditFilters } from "./audit-filters";

describe("audit outcome filter uses the stored values (BUG-3)", () => {
  it("accepts allowed, denied and error, the values the API stores", () => {
    expect(parseAuditFilters({ outcome: "allowed" }).outcome).toBe("allowed");
    expect(parseAuditFilters({ outcome: "denied" }).outcome).toBe("denied");
    expect(parseAuditFilters({ outcome: "error" }).outcome).toBe("error");
    expect(auditFilterParams(parseAuditFilters({ outcome: "error" })).get("outcome")).toBe("error");
  });

  it("drops the old ok and refused values and 'all' (no filter)", () => {
    expect(parseAuditFilters({ outcome: "ok" }).outcome).toBeUndefined();
    expect(parseAuditFilters({ outcome: "refused" }).outcome).toBeUndefined();
    expect(parseAuditFilters({ outcome: "all" }).outcome).toBeUndefined();
    expect(auditFilterParams(parseAuditFilters({ outcome: "all" })).has("outcome")).toBe(false);
  });

  it("still refuses an unknown outcome, even one that looks like error", () => {
    expect(parseAuditFilters({ outcome: "Error" }).outcome).toBeUndefined();
    expect(parseAuditFilters({ outcome: "errors" }).outcome).toBeUndefined();
    expect(parseAuditFilters({ outcome: "error; drop" }).outcome).toBeUndefined();
  });
});

describe("audit action filter (C7-3)", () => {
  it("sends an exact action name as action=", () => {
    const params = auditFilterParams(parseAuditFilters({ action: " access.denied " }));
    expect(params.get("action")).toBe("access.denied");
  });

  it("drops an action that is not a dotted name, or is too long", () => {
    expect(parseAuditFilters({ action: "Access Denied" }).action).toBeUndefined();
    expect(parseAuditFilters({ action: "a; drop" }).action).toBeUndefined();
    expect(parseAuditFilters({ action: "a".repeat(65) }).action).toBeUndefined();
    expect(parseAuditFilters({ action: "" }).action).toBeUndefined();
  });
});

describe("audit request code filter (C7-3)", () => {
  it("sends a request code as request_code=", () => {
    const params = auditFilterParams(parseAuditFilters({ request: "req-0101" }));
    expect(params.get("request_code")).toBe("req-0101");
  });

  it("drops a value that is not a request code", () => {
    expect(parseAuditFilters({ request: "req-0101 or 1=1" }).requestCode).toBeUndefined();
    expect(parseAuditFilters({ request: "aws_subnet.web" }).requestCode).toBeUndefined();
    expect(parseAuditFilters({ request: "req-" }).requestCode).toBeUndefined();
  });
});

describe("audit date range filter (C7-3)", () => {
  it("covers the whole From and To days in UTC", () => {
    const params = auditFilterParams(parseAuditFilters({ from: "2026-12-01", to: "2026-12-29" }));
    expect(params.get("since")).toBe("2026-12-01T00:00:00.000Z");
    expect(params.get("until")).toBe("2026-12-29T23:59:59.999Z");
  });

  it("accepts a real calendar date only", () => {
    expect(isCalendarDate("2026-12-29")).toBe(true);
    expect(isCalendarDate("2026-02-29")).toBe(false); // 2026 is not a leap year
    expect(isCalendarDate("2026-13-01")).toBe(false);
    expect(isCalendarDate("29/12/2026")).toBe(false);
    expect(isCalendarDate("2026-12-01T00:00")).toBe(false);
  });

  it("drops an invalid date, so no bad value reaches the API", () => {
    const filters = parseAuditFilters({ from: "2026-02-30", to: "tomorrow" });
    expect(filters.since).toBeUndefined();
    expect(filters.until).toBeUndefined();
  });
});

describe("combined audit filters", () => {
  it("sends every filter together and nothing when none is set", () => {
    const params = auditFilterParams(
      parseAuditFilters({ outcome: "denied", action: "access.denied", request: "req-0303", from: "2026-12-01", to: "2026-12-29" }),
    );
    expect(Object.fromEntries(params)).toEqual({
      outcome: "denied",
      action: "access.denied",
      request_code: "req-0303",
      since: "2026-12-01T00:00:00.000Z",
      until: "2026-12-29T23:59:59.999Z",
    });
    expect([...auditFilterParams(parseAuditFilters({}))]).toEqual([]);
  });
});
