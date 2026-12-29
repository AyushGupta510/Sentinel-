import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#F8FAF7",
        subtle: "#F0F2ED",
        surface: "#FFFFFF",
        hairline: "#DEDCD6",
        "hairline-strong": "#C8C5BE",
        ink: {
          DEFAULT: "#211C1D",
          body: "#564F51",
          muted: "#746D70",
        },
        brand: {
          yellow: "#FAE261",
          "yellow-soft": "#FDF3B6",
          "yellow-deep": "#8F6A00",
          mint: "#B9E7D5",
          "mint-soft": "#E3F6EE",
          "mint-accent": "#0F8E62",
          "mint-deep": "#0A583D",
          pink: "#F2A8B8",
          "pink-soft": "#FCE6EB",
          "pink-accent": "#CA4468",
          "pink-deep": "#6C1630",
          sky: "#C5E7F5",
          "sky-soft": "#E8F6FC",
          "sky-accent": "#1E78A3",
          "sky-deep": "#0D415A",
          peach: "#F9C9B2",
          "peach-soft": "#FDECE4",
          "peach-accent": "#C85625",
          "peach-deep": "#6B2608",
          lavender: "#DCD1FA",
          "lavender-soft": "#F1ECFE",
          "lavender-accent": "#6242C4",
          "lavender-deep": "#311C6E",
        },
      },
      fontFamily: {
        display: ["var(--font-display)", "Bricolage Grotesque", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        sans: ["var(--font-sans)", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        tactile: "-3px 3px 0px #211C1D",
        "tactile-sm": "-2px 2px 0px #211C1D",
        "tactile-soft": "0 8px 24px -10px rgba(33, 28, 29, 0.14)",
        float: "0 18px 42px -18px rgba(33, 28, 29, 0.2), 0 2px 6px rgba(33, 28, 29, 0.05)",
      },
    },
  },
  plugins: [],
};
export default config;
