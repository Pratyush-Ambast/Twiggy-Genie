import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./hooks/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#FFF4EE",
          100: "#FFE4D5",
          500: "#FF5A1F",
          600: "#E84810",
          700: "#C23809",
        },
        surface: "#FAF9F7",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
      },
      boxShadow: {
        card: "0 2px 12px -2px rgba(24,24,27,0.06), 0 1px 3px rgba(24,24,27,0.04)",
      },
    },
  },
  plugins: [],
};

export default config;
