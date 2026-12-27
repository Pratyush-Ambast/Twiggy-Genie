import type { NextConfig } from "next";

const API_PROXY_TARGET = (
  process.env.API_PROXY_TARGET || "https://twiggy-genie-api-dqoj.onrender.com"
).replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [
      {
        source: "/mcp",
        destination: `${API_PROXY_TARGET}/mcp`,
      },
      {
        source: "/api/health",
        destination: `${API_PROXY_TARGET}/health`,
      },
      {
        source: "/api/:path*",
        destination: `${API_PROXY_TARGET}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
