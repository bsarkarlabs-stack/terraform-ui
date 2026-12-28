import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // Minimal server bundle for the Docker image (no node_modules copy).
  output: "standalone",
};

export default nextConfig;
