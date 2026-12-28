import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";
import { Nav } from "@/components/Nav";
import { ProjectSwitcher } from "@/components/ProjectSwitcher";
import { MOCK_BANNER } from "@/lib/mock-data";

export const metadata: Metadata = {
  title: "SBE Terraform Platform (mock)",
  description: "Infrastructure management portal. Mock data only until the backend is connected.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>
        <header>
          <a className="skip-link" href="#main">
            Skip to content
          </a>
          <div className="mock-banner" role="note">
            {MOCK_BANNER}
          </div>
        </header>
        <div className="shell">
          <aside className="sidebar">
            <div className="brand">SBE Terraform</div>
            <Suspense fallback={<div className="project-switcher" />}>
              <ProjectSwitcher />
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
