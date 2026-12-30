// C02: the live-update wiring itself, with a fake EventSource and fake timers. There is no DOM in this suite, so React's
// useEffect and useState are replaced: the effect is captured and run by hand, and the status changes are recorded.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

type Effect = () => void | (() => void);
const h = vi.hoisted(() => ({
  effects: [] as Effect[],
  setState: vi.fn(),
  refresh: vi.fn(),
  pathname: "/",
  query: "",
}));

vi.mock("react", async (original) => ({
  ...(await original<typeof import("react")>()),
  useEffect: (effect: Effect) => void h.effects.push(effect),
  useRef: (initial: unknown) => ({ current: initial }),
  useState: (initial: unknown) => [initial, h.setState],
}));
vi.mock("next/navigation", () => ({
  usePathname: () => h.pathname,
  useRouter: () => ({ refresh: h.refresh }),
  useSearchParams: () => new URLSearchParams(h.query),
}));
vi.mock("@/lib/live-events", async () => await import("../lib/live-events"));
vi.mock("@/lib/projects", async () => await import("../lib/projects"));

import { LiveUpdates, liveUpdatesStatusLabel } from "./LiveUpdates";

class FakeEventSource {
  static opened: FakeEventSource[] = [];
  readyState = 0;
  closed = false;
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  listeners = new Map<string, (message: { lastEventId: string }) => void>();
  constructor(readonly url: string) {
    FakeEventSource.opened.push(this);
  }
  addEventListener(type: string, listener: (message: { lastEventId: string }) => void) {
    this.listeners.set(type, listener);
  }
  close() {
    this.closed = true;
  }
  open() {
    this.readyState = 1;
    this.onopen?.();
  }
  fail(readyState: number) {
    this.readyState = readyState;
    this.onerror?.();
  }
  send(type: string, id: number) {
    this.listeners.get(type)?.({ lastEventId: String(id) });
  }
}

function mount(pathname: string, query = "") {
  h.pathname = pathname;
  h.query = query;
  h.effects.length = 0;
  const element = LiveUpdates();
  const [connect, onPage] = [...h.effects];
  const cleanup = connect?.();
  onPage?.();
  // goToPage: the reader opens another page with the same project selection, so only the page effect runs again.
  return { element, cleanup: cleanup ?? (() => undefined), goToPage: () => void onPage?.() };
}

// What the proxy answers when the page asks why its stream was closed. EventSource itself never shows the status.
function answer(status: number | "unreachable") {
  const fetched = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(async () => {
    if (status === "unreachable") throw new TypeError("fetch failed");
    return new Response(status === 200 ? "id: 1\n\n" : null, { status });
  });
  vi.stubGlobal("fetch", fetched);
  return fetched;
}

const streams = () => FakeEventSource.opened;
const statuses = () => h.setState.mock.calls.map(([next]) => (next as { status: string }).status);

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("EventSource", FakeEventSource);
  FakeEventSource.opened = [];
  h.setState.mockReset();
  h.refresh.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("LiveUpdates refresh (C02)", () => {
  it("refreshes once for a burst, and not again for an event it already handled", () => {
    mount("/", "project=alpha");
    streams()[0].open();
    streams()[0].send("request.created", 7);
    streams()[0].send("request.claimed", 8);
    vi.advanceTimersByTime(500);
    expect(h.refresh).toHaveBeenCalledTimes(1);

    streams()[0].send("request.claimed", 8);
    vi.advanceTimersByTime(5000);
    expect(h.refresh).toHaveBeenCalledTimes(1);

    streams()[0].send("request.diff_submitted", 9);
    vi.advanceTimersByTime(500);
    expect(h.refresh).toHaveBeenCalledTimes(2);
  });

  it("closes the old project's stream on a switch, so its late events do nothing", () => {
    const first = mount("/", "project=alpha");
    streams()[0].send("request.created", 7);
    first.cleanup();
    vi.advanceTimersByTime(5000);
    expect(streams()[0].closed).toBe(true);
    expect(h.refresh).not.toHaveBeenCalled();

    mount("/", "project=beta");
    expect(streams()[1].url).toBe("/api/events?project=beta"); // no cursor carried over from alpha
  });
});

describe("LiveUpdates with no project in the URL (C02)", () => {
  it.each(["/", "/requests", "/requests/req-1"])("follows the default project on %s", (pathname) => {
    const { element } = mount(pathname);
    expect(element).not.toBeNull();
    expect(streams().map((s) => s.url)).toEqual(["/api/events"]);
    streams()[0].open();
    expect(statuses()).toEqual(["live"]);
    streams()[0].send("request.created", 3);
    vi.advanceTimersByTime(500);
    expect(h.refresh).toHaveBeenCalledTimes(1);
  });

  it("opens no stream on the create-project page, which shows no project", () => {
    expect(mount("/projects/new").element).toBeNull();
    expect(streams()).toEqual([]);
  });
});

describe("LiveUpdates after an outage (C02)", () => {
  it("does not refresh on the first connection", () => {
    mount("/", "project=alpha");
    streams()[0].open();
    vi.advanceTimersByTime(5000);
    expect(h.refresh).not.toHaveBeenCalled();
  });

  it("refreshes after it reopens the stream, even when no event was missed", async () => {
    answer(503);
    mount("/", "project=alpha");
    streams()[0].open();
    streams()[0].send("request.created", 7);
    vi.advanceTimersByTime(500);
    h.refresh.mockReset();

    streams()[0].fail(2); // the browser gave up
    expect(statuses()).toEqual(["live", "reconnecting"]); // said at once, before the proxy answers
    await vi.advanceTimersByTimeAsync(1000);
    expect(streams()[1].url).toBe("/api/events?project=alpha&last_event_id=7");
    expect(h.refresh).not.toHaveBeenCalled();

    streams()[1].open();
    vi.advanceTimersByTime(500);
    expect(h.refresh).toHaveBeenCalledTimes(1);
    expect(statuses().filter((status, i, all) => status !== all[i - 1])).toEqual(["live", "reconnecting", "live"]);
  });

  it("refreshes once after the browser reconnects by itself, together with the replayed events", () => {
    mount("/", "project=alpha");
    streams()[0].open();
    streams()[0].fail(0); // the browser is retrying
    streams()[0].open();
    streams()[0].send("request.claimed", 9);
    vi.advanceTimersByTime(5000);
    expect(streams()).toHaveLength(1);
    expect(h.refresh).toHaveBeenCalledTimes(1);
  });
});

describe("LiveUpdates when the stream is refused (C02)", () => {
  it("shows the refused sentence, and does not call it a reconnect", () => {
    expect(liveUpdatesStatusLabel("refused")).toBe("Live updates are off. Reload the page to try again.");
    expect(liveUpdatesStatusLabel("refused")).not.toBe(liveUpdatesStatusLabel("reconnecting"));
  });

  it.each([
    ["the caller has no project", "", 404],
    ["the named project is not the caller's", "project=private", 404],
    ["the caller may not read it", "project=alpha", 403],
  ])("stops, and never says reconnecting, when %s", async (_name, query, status) => {
    const fetched = answer(status);
    mount("/", query);
    streams()[0].fail(2);
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    expect(streams()).toHaveLength(1);
    expect(fetched).toHaveBeenCalledTimes(1);
    expect(statuses()).toEqual(["refused"]);
    expect(h.refresh).not.toHaveBeenCalled();
  });

  it.each([503, "unreachable", 200] as const)("keeps retrying an outage (%s), with the reconnecting status", async (status) => {
    answer(status);
    mount("/");
    streams()[0].fail(2);
    await vi.advanceTimersByTimeAsync(1000);
    expect(statuses()).toEqual(["reconnecting"]);
    expect(streams()).toHaveLength(2);
  });

  it("tries again on the next page, so a caller who gained a project gets live updates", async () => {
    answer(404);
    const page = mount("/");
    streams()[0].fail(2);
    await vi.advanceTimersByTimeAsync(1000);
    page.goToPage();
    expect(streams()).toHaveLength(2);
    streams()[1].open();
    expect(statuses()).toEqual(["refused", "live"]);
    page.goToPage();
    expect(streams()).toHaveLength(2); // a working stream is left alone
  });

  it("does nothing more when the project changes while the proxy is being asked", async () => {
    const fetched = answer(503);
    const page = mount("/", "project=alpha");
    streams()[0].fail(2);
    page.cleanup();
    await vi.advanceTimersByTimeAsync(60_000);
    expect((fetched.mock.calls[0][1] as RequestInit).signal?.aborted).toBe(true);
    expect(streams()).toHaveLength(1);
    expect(statuses()).toEqual([]);
  });
});
