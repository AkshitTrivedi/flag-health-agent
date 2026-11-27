import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    if (!process.env.VERCEL && process.env.NODE_ENV === "development") {
      return [
        {
          source: "/svc/api/:path*",
          destination: "http://127.0.0.1:8000/svc/api/:path*",
        },
      ];
    }
    return [];
  },
};

export default nextConfig;
