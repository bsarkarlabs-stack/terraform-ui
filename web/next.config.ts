import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // No "X-Powered-By: Next.js" header (web security review, low item 4). Next sends it by default.
  poweredByHeader: false,
  // Minimal server bundle for the Docker image (no node_modules copy).
  output: "standalone",
  async redirects() {
    // The old single settings page is now the project settings page of the default project.
    return [{ source: "/settings", destination: "/projects/sbe/settings", permanent: false }];
  },
  async headers() {
    // Baseline security headers. CSP is not set yet: inline style attributes in the pages would need a nonce plan first.
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default nextConfig;
