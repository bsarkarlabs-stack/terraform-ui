import { describe, expect, it } from "vitest";
import {
  DEFAULT_PAGE_SIZE,
  executionLabel,
  isActiveSession,
  pageCount,
  pageSlice,
  parsePage,
  partitionSessions,
  sessionBadgeClass,
  sessionLabel,
} from "./agent-sessions";

type Row = {
  name: string;
  session_status: string;
  heartbeat_fresh: boolean;
  last_heartbeat_at: string;
};

const row = (name: string, session_status: string, heartbeat_fresh: boolean, at: string): Row => ({
  name,
  session_status,
  heartbeat_fresh,
  last_heartbeat_at: at,
});

describe("active versus history (owner decision: active first, history separate)", () => {
  it("treats only an active session with a fresh heartbeat as active", () => {
    expect(isActiveSession({ session_status: "active", heartbeat_fresh: true })).toBe(true);
    expect(isActiveSession({ session_status: "active", heartbeat_fresh: false })).toBe(false);
    expect(isActiveSession({ session_status: "lost", heartbeat_fresh: true })).toBe(false);
    expect(isActiveSession({ session_status: "closed", heartbeat_fresh: true })).toBe(false);
  });

  it("puts active sessions first and keeps every other session in history, none dropped", () => {
    const agents = [
      row("old-closed", "closed", true, "2026-12-01T10:00:00+00:00"),
      row("live", "active", true, "2026-12-29T10:00:00+00:00"),
      row("stale", "active", false, "2026-12-20T10:00:00+00:00"),
      row("lost", "lost", true, "2026-12-25T10:00:00+00:00"),
      row("live-2", "active", true, "2026-12-29T09:00:00+00:00"),
    ];
    const { active, history } = partitionSessions(agents);
    expect(active.map((a) => a.name)).toEqual(["live", "live-2"]);
    expect(history.map((a) => a.name)).toEqual(["lost", "stale", "old-closed"]);
    expect(active.length + history.length).toBe(agents.length);
  });

  it("sorts each section by last heartbeat, newest first, and puts an unreadable time last", () => {
    const agents = [
      row("a", "active", true, "2026-12-28T10:00:00+00:00"),
      row("b", "active", true, "not-a-time"),
      row("c", "active", true, "2026-12-29T10:00:00+00:00"),
    ];
    expect(partitionSessions(agents).active.map((a) => a.name)).toEqual(["c", "a", "b"]);
  });

  it("does not mutate the input list", () => {
    const agents = [row("x", "closed", true, "2026-12-01T00:00:00+00:00"), row("y", "active", true, "2026-12-02T00:00:00+00:00")];
    const before = agents.map((a) => a.name);
    partitionSessions(agents);
    expect(agents.map((a) => a.name)).toEqual(before);
  });
});

describe("accurate session labels", () => {
  it("shows Connected only for an active, fresh session", () => {
    expect(sessionLabel({ session_status: "active", heartbeat_fresh: true })).toBe("Connected");
  });

  it("shows No recent heartbeat for an active session whose heartbeat is stale", () => {
    expect(sessionLabel({ session_status: "active", heartbeat_fresh: false })).toBe("No recent heartbeat");
  });

  it("shows Lost and Closed as they are, never as Connected, even with a fresh heartbeat", () => {
    expect(sessionLabel({ session_status: "lost", heartbeat_fresh: true })).toBe("Lost");
    expect(sessionLabel({ session_status: "closed", heartbeat_fresh: true })).toBe("Closed");
  });

  it("maps each label to an existing badge style", () => {
    expect(sessionBadgeClass("Connected")).toBe("badge good");
    expect(sessionBadgeClass("Lost")).toBe("badge bad");
    expect(sessionBadgeClass("No recent heartbeat")).toBe("badge neutral");
    expect(sessionBadgeClass("Closed")).toBe("badge neutral");
  });
});

describe("execution label", () => {
  it("shows the stored manual_ide mode as Manual IDE, not the raw value", () => {
    expect(executionLabel("manual_ide")).toBe("Manual IDE");
    expect(executionLabel("manual")).toBe("Manual IDE");
  });

  it("shows background modes as Background Not Configured", () => {
    expect(executionLabel("background")).toBe("Background Not Configured");
  });
});

describe("paging (default 25 per page)", () => {
  it("uses 25 as the default page size", () => {
    expect(DEFAULT_PAGE_SIZE).toBe(25);
  });

  it("counts pages, with at least one page even when empty", () => {
    expect(pageCount(0)).toBe(1);
    expect(pageCount(25)).toBe(1);
    expect(pageCount(26)).toBe(2);
    expect(pageCount(51, 25)).toBe(3);
  });

  it("returns the requested page with 25 items, and the last page with the remainder", () => {
    const items = Array.from({ length: 53 }, (_, i) => i + 1);
    const first = pageSlice(items, 1);
    expect(first.items).toHaveLength(25);
    expect(first.items[0]).toBe(1);
    const last = pageSlice(items, 3);
    expect(last.page).toBe(3);
    expect(last.items).toEqual([51, 52, 53]);
    expect(last.pageCount).toBe(3);
  });

  it("clamps a page past the end to the last page, and a page below 1 to the first", () => {
    const items = Array.from({ length: 30 }, (_, i) => i);
    expect(pageSlice(items, 99).page).toBe(2);
    expect(pageSlice(items, 0).page).toBe(1);
    expect(pageSlice(items, -4).page).toBe(1);
  });

  it("reads the page from the URL, and anything that is not a positive whole number is page 1", () => {
    expect(parsePage("3")).toBe(3);
    expect(parsePage(undefined)).toBe(1);
    expect(parsePage("")).toBe(1);
    expect(parsePage("0")).toBe(1);
    expect(parsePage("-2")).toBe(1);
    expect(parsePage("2.5")).toBe(1);
    expect(parsePage("abc")).toBe(1);
  });
});
