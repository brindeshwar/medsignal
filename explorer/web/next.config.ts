import type { NextConfig } from "next";

// Static export: the Rust server (explorer/server) serves `out/` and the JSON API from one origin.
// Cache Components and Partial Prefetching are not supported with `output: "export"`.
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true, // out/drug/index.html, served by ServeDir as /drug/
  images: { unoptimized: true },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
