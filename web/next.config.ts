import type { NextConfig } from "next";

// Statyczny eksport (PWA na GitHub Pages). Dane dociągane w przeglądarce z ./data/latest.json,
// który co 15 minut generuje backend w GitHub Actions.
const basePath = process.env.NEXT_PUBLIC_BASE_PATH || "";

const nextConfig: NextConfig = {
  output: "export",
  basePath,
  trailingSlash: true,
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
