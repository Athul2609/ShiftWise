/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: { sans: ["Atkinson Hyperlegible Next Variable", "system-ui", "sans-serif"] },
      // One job each. Yellow and indigo only ever mean day and night.
      colors: {
        page: "#F2F6F6",
        line: "#D5DFDF",
        ink: "#14262B",
        muted: "#4A5F65",
        brand: { DEFAULT: "#0B6B6B", dark: "#075050", light: "#7DBDB8", soft: "#DCEFED" }, // things to press, and all is well
        day: { DEFAULT: "#FFD34E", soft: "#FFF5D1", ink: "#3D2C00" },
        night: { DEFAULT: "#312E6B", soft: "#E7E7F7" },
        warn: { soft: "#FFEBDD", line: "#F3BE9A", ink: "#8A3A0A" }, // worth a look
        bad: { DEFAULT: "#B3261E", soft: "#FDE9E7", line: "#F0B9B4", ink: "#8C1D18" }, // must be fixed
      },
    },
  },
  plugins: [],
}

