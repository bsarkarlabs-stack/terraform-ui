import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";
import { Nav } from "@/components/Nav";
import { ApiBanner, ProjectSwitcherLoader } from "@/components/LayoutData";
import { LiveUpdates } from "@/components/LiveUpdates";

export const metadata: Metadata = {
  title: "SBE Terraform Platform",
  description: "Infrastructure management portal. Projects, requests, diffs and audit come from the platform API.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>
        <header>
          <a className="skip-link" href="#main">
            Skip to content
          </a>
          <Suspense fallback={<div className="mock-banner" role="note" />}>
            <ApiBanner />
          </Suspense>
        </header>
        <div className="shell">
          <aside className="sidebar">
            <div className="brand">SBE Terraform</div>
            <Suspense fallback={<div className="project-switcher" />}>
              <ProjectSwitcherLoader />
            </Suspense>
            <Suspense fallback={null}>
              <LiveUpdates />
            </Suspense>
            <Suspense fallback={<nav className="nav" aria-label="Main" />}>
              <Nav />
            </Suspense>
          </aside>
          <main id="main" className="content" tabIndex={-1}>
            {children}
          </main>
        </div>
      </body>
    </html>
  );
}
