// SPDX-License-Identifier: AGPL-3.0-or-later
// The browser talks to /api/*. In development and `scripts/start.sh`, Next forwards it
// to the FastAPI service. For the desktop app (JYOTISHNET_STATIC=1) the page is built
// as static files into out/, and the desktop server serves them and the API itself.
const API_URL = process.env.JYOTISHNET_API_URL || "http://127.0.0.1:8000";
const STATIC = process.env.JYOTISHNET_STATIC === "1";

/** @type {import('next').NextConfig} */
export default STATIC
  ? { reactStrictMode: true, output: "export", distDir: "out" }
  : {
      reactStrictMode: true,
      // The classical reading waits on a local language model (about a minute).
      experimental: { proxyTimeout: 10 * 60 * 1000 },
      async rewrites() {
        return [{ source: "/api/:path*", destination: `${API_URL}/:path*` }];
      },
    };
