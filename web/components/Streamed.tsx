import type { ReactNode } from "react";
import { Suspense } from "react";
import { LoadingState } from "@/components/ui";

// Pages that read the API while rendering put that work inside this boundary. Cache Components then streams the
// page instead of failing the static build. Pages with a dynamic id stay outside it, so their notFound() is a real 404.
export function Streamed({ children }: { children: ReactNode }) {
  return <Suspense fallback={<LoadingState label="Loading this page" />}>{children}</Suspense>;
}
