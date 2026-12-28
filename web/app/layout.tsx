import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";
import { Nav } from "@/components/Nav";
import { MOCK_BANNER, project } from "@/lib/mock-data";

export const metadata: Metadata = {
  title: "SBE Terraform Platform (mock)",
  description: "Dashboard-first prototype. Mock data only.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>
        <div className="mock-banner" role="status">
          {MOCK_BANNER}
        </div>
        <div className="shell">
          <aside className="sidebar">
            <div className="brand">SBE Terraform</div>
            <div className="project-name">{project.name}</div>
            <Suspense fallback={<nav className="nav" />}>
              <Nav />
            </Suspense>
          </aside>
          <main className="content">{children}</main>
        </div>
      </body>
    </html>
  );
}
