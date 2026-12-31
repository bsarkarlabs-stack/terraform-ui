import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // No "X-Powered-By: Next.js" header (web security review, low item 4). Next sends it by default.
  poweredByHeader: false,
  // Minimal server bundle for the Docker image (no node_modules copy).
  output: "standalone",
  async headers() {
    // Baseline security headers on every response. The page and route responses also get the per-request
    // Content-Security-Policy from proxy.ts (nonce plan in lib/csp.ts). Build assets are not documents, so they get
    // a fixed policy here. Keep this string in step with STATIC_ASSET_CSP in lib/csp.ts.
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
      {
        source: "/_next/static/:path*",
        headers: [{ key: "Content-Security-Policy", value: "default-src 'none'; frame-ancestors 'none'" }],
      },
    ];
  },
};

export default nextConfig;
