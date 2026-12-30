"use client";

// Live dashboard updates (C.6). Opens one event stream for the selected project and refreshes the page when a new
// event arrives, so nobody has to reload by hand. While the browser is still retrying, it sends Last-Event-ID by
// itself. When the browser gives up (for example, the API was down and the proxy answered 503), the page opens a new
// stream with a backoff and passes the last handled id, so the events written during the outage are replayed. The page
// is also refreshed once after a reconnect: it may have rendered an error during the outage, and no event would fix it.
// Changing project closes the old stream and opens a new one. A page with no project in its URL shows the default
// project, so it follows that project's stream.
// A refused stream (no project, or one the caller may not read) is not an outage: the page says so and stops retrying.
// It tries once more when the reader opens another page, so a caller who has gained a project gets live updates.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  LIVE_EVENT_TYPES,
  decideAfterError,
  isNewEvent,
  rememberHandled,
  streamIsRefused,
  streamUrl,
} from "@/lib/live-events";
import { selectedProjectId } from "@/lib/projects";

export type LiveUpdatesStatus = "connecting" | "live" | "reconnecting" | "refused";

const REFRESH_DELAY_MS = 500;

const LABELS: Record<LiveUpdatesStatus, string> = {
  connecting: "Connecting to live updates…",
  live: "Live updates on",
  reconnecting: "Reconnecting to live updates…",
  refused: "Live updates are off. Reload the page to try again.",
};

// The sentence the live-update status line shows. Exported so a test can check the wording without a DOM.
export function liveUpdatesStatusLabel(status: LiveUpdatesStatus): string {
  return LABELS[status];
}

export function LiveUpdates() {
  const pathname = usePathname();
  const query = useSearchParams();
  const router = useRouter();
  const slug = selectedProjectId(pathname, query.get("project"));
  // The status is kept with the project it belongs to, so a switch shows "connecting" until the new stream opens.
  const [state, setState] = useState<{ slug: string | null; status: LiveUpdatesStatus }>({
    slug: null,
    status: "connecting",
  });
  const status: LiveUpdatesStatus = state.slug === slug ? state.status : "connecting";
  // The create-project page shows no project, so there is nothing to follow.
  const off = slug === null && pathname === "/projects/new";
  // Opens a refused stream again. Null while no stream is refused.
  const retry = useRef<(() => void) | null>(null);

  useEffect(() => {
    if (off) return;
    // The ids this page has handled (the last 200), and the highest of them, which is the cursor for a new stream.
    const handled = new Set<number>();
    let highest = 0;
    let attempt = 0;
    let closedByPage = false;
    let lost = false;
    let opened = false;
    const asking = new AbortController();
    let refreshTimer: ReturnType<typeof setTimeout> | undefined;
    let reopenTimer: ReturnType<typeof setTimeout> | undefined;
    let source: EventSource | undefined;
    const report = (next: LiveUpdatesStatus) => setState({ slug, status: next });

    // Many events in a short time give one refresh. The refresh reads the database when it runs, so it includes
    // every event that arrived before it.
    const refreshSoon = () => {
      if (refreshTimer !== undefined) return;
      refreshTimer = setTimeout(() => {
        refreshTimer = undefined;
        router.refresh();
      }, REFRESH_DELAY_MS);
    };

    const onEvent = (message: MessageEvent<string>) => {
      if (!isNewEvent(handled, message.lastEventId)) return; // already handled (a re-read after a reconnect)
      const id = Number(message.lastEventId);
      rememberHandled(handled, id);
      highest = Math.max(highest, id);
      attempt = 0;
      refreshSoon();
    };

    const open = () => {
      const url = streamUrl(slug, highest);
      const current = new EventSource(url);
      source = current;
      current.onopen = () => {
        attempt = 0;
        opened = true;
        report("live");
        if (lost) refreshSoon();
        lost = false;
      };
      current.onerror = () => {
        if (closedByPage) return;
        lost = true;
        const decision = decideAfterError(current.readyState, attempt);
        if (decision.kind === "reopen") {
          // The browser gave up. Close it, and open a new stream after the backoff delay unless this one was refused.
          // A stream that never opened stays "connecting" until the reason is known.
          current.close();
          source = undefined;
          attempt += 1;
          if (opened) report("reconnecting");
          void streamIsRefused(url, asking.signal).then((refused) => {
            if (closedByPage) return;
            report(refused ? "refused" : "reconnecting");
            if (refused) {
              attempt = 0;
              retry.current = open;
            } else {
              reopenTimer = setTimeout(open, decision.delayMs);
            }
          });
          return;
        }
        report("reconnecting");
      };
      for (const type of LIVE_EVENT_TYPES) current.addEventListener(type, onEvent as EventListener);
    };

    open();

    return () => {
      closedByPage = true;
      retry.current = null;
      asking.abort();
      if (refreshTimer !== undefined) clearTimeout(refreshTimer);
      if (reopenTimer !== undefined) clearTimeout(reopenTimer);
      source?.close();
    };
  }, [slug, off, router]);

  useEffect(() => {
    const open = retry.current;
    retry.current = null;
    open?.();
  }, [pathname]);

  if (off) return null;
  return (
    <p className="hint" role="status" aria-live="polite" style={{ margin: "8px 0" }}>
      {liveUpdatesStatusLabel(status)}
    </p>
  );
}
