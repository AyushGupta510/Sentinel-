import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        bg: "#090b10",
        surface: "#11151d",
        surfaceHover: "#171c27",
        border: "#222938",
        accent: "#38bdf8",
      },
    },
  },
  plugins: [],
};
export default config;
