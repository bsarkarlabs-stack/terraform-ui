"use client";

// Live dashboard updates (C.6). Opens one event stream for the selected project and refreshes the page when a new
// event arrives, so nobody has to reload by hand. The browser reconnects by itself and sends Last-Event-ID, so no
// event is lost during a short drop. Changing project closes the old stream and opens a new one.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { LIVE_EVENT_TYPES, isNewEvent } from "@/lib/live-events";
import { selectedProjectId } from "@/lib/projects";

type Status = "connecting" | "live" | "reconnecting" | "stopped";

const REFRESH_DELAY_MS = 500;

const LABELS: Record<Status, string> = {
  connecting: "Connecting to live updates…",
  live: "Live updates on",
  reconnecting: "Reconnecting to live updates…",
  stopped: "Live updates are off for this project",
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
    let lastHandled = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const report = (next: Status) => setState({ slug, status: next });

    const source = new EventSource(`/api/events?project=${encodeURIComponent(slug)}`);

    // Many events in a short time give one refresh. The refresh reads the database when it runs, so it includes
    // every event that arrived before it.
    const refreshSoon = () => {
      if (timer !== undefined) return;
      timer = setTimeout(() => {
        timer = undefined;
        router.refresh();
      }, REFRESH_DELAY_MS);
    };

    const onEvent = (message: MessageEvent<string>) => {
      if (!isNewEvent(lastHandled, message.lastEventId)) return; // a duplicate or an older id
      lastHandled = Number(message.lastEventId);
      refreshSoon();
    };

    source.onopen = () => report("live");
    source.onerror = () => report(source.readyState === EventSource.CLOSED ? "stopped" : "reconnecting");
    for (const type of LIVE_EVENT_TYPES) source.addEventListener(type, onEvent as EventListener);

    return () => {
      if (timer !== undefined) clearTimeout(timer);
      source.close();
    };
  }, [slug, router]);

  if (!slug) return null;
  return (
    <p className="hint" role="status" aria-live="polite" style={{ margin: "8px 0" }}>
      {LABELS[status]}
    </p>
  );
}
