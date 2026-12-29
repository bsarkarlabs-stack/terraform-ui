"use client";

// Live dashboard updates (C.6). Opens one event stream for the selected project and refreshes the page when a new
// event arrives, so nobody has to reload by hand. While the browser is still retrying, it sends Last-Event-ID by
// itself. When the browser gives up (for example, the API was down and the proxy answered 503), the page opens a new
// stream with a backoff and passes the last handled id, so the events written during the outage are replayed.
// Changing project closes the old stream and opens a new one.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { LIVE_EVENT_TYPES, decideAfterError, isNewEvent, rememberHandled, streamUrl } from "@/lib/live-events";
import { selectedProjectId } from "@/lib/projects";

type Status = "connecting" | "live" | "reconnecting";

const REFRESH_DELAY_MS = 500;

const LABELS: Record<Status, string> = {
  connecting: "Connecting to live updates…",
  live: "Live updates on",
  reconnecting: "Reconnecting to live updates…",
};

export function LiveUpdates() {
  const pathname = usePathname();
  const query = useSearchParams();
  const router = useRouter();
  const slug = selectedProjectId(pathname, query.get("project"));
  // The status is kept with the project it belongs to, so a switch shows "connecting" until the new stream opens.
  const [state, setState] = useState<{ slug: string; status: Status }>({ slug: "", status: "connecting" });
  const status: Status = slug && state.slug === slug ? state.status : "connecting";

  useEffect(() => {
    if (!slug) return;
    // The ids this page has handled (the last 200), and the highest of them, which is the cursor for a new stream.
    const handled = new Set<number>();
    let highest = 0;
    let attempt = 0;
    let wasDisconnected = false;
    let closedByPage = false;
    let refreshTimer: ReturnType<typeof setTimeout> | undefined;
    let reopenTimer: ReturnType<typeof setTimeout> | undefined;
    let source: EventSource | undefined;
    const report = (next: Status) => setState({ slug, status: next });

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
      const current = new EventSource(streamUrl(slug, highest));
      source = current;
      current.onopen = () => {
        attempt = 0;
        report("live");
        if (wasDisconnected) {
          // Events written while the stream was down are not replayed to a page that has handled none of them
          // yet (a fresh stream starts at the head). One refresh reads the database, so the page catches up.
          wasDisconnected = false;
          refreshSoon();
        }
      };
      current.onerror = () => {
        if (closedByPage) return;
        wasDisconnected = true;
        const decision = decideAfterError(current.readyState, attempt);
        if (decision.kind === "reopen") {
          // The browser gave up. Close it and open a new stream after the backoff delay.
          current.close();
          source = undefined;
          attempt += 1;
          report("reconnecting");
          reopenTimer = setTimeout(open, decision.delayMs);
          return;
        }
        report("reconnecting");
      };
      for (const type of LIVE_EVENT_TYPES) current.addEventListener(type, onEvent as EventListener);
    };

    open();

    return () => {
      closedByPage = true;
      if (refreshTimer !== undefined) clearTimeout(refreshTimer);
      if (reopenTimer !== undefined) clearTimeout(reopenTimer);
      source?.close();
    };
  }, [slug, router]);

  if (!slug) return null;
  return (
    <p className="hint" role="status" aria-live="polite" style={{ margin: "8px 0" }}>
      {LABELS[status]}
    </p>
  );
}
