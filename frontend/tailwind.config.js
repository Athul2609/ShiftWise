/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: { sans: ["Outfit", "system-ui", "sans-serif"] },
      colors: {
        page: "#F7F3F1",
        line: "#E2DAD6",
        ink: "#26344A",
        muted: "#5B6880",
        brand: { DEFAULT: "#4A6489", dark: "#3B5273", light: "#7FA1C3", soft: "#E6EDF6" },
      },
    },
  },
  plugins: [],
}

