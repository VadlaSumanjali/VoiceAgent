/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "Inter",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
      },
      colors: {
        canvas: "var(--bg-canvas)",
        surface: "var(--bg-surface)",
        subtle: "var(--bg-subtle)",
        ink: {
          DEFAULT: "var(--text-primary)",
          muted: "var(--text-secondary)",
        },
        accent: {
          DEFAULT: "#635BEB",
          hover: "#544CE0",
          subtle: "var(--accent-subtle)",
        },
        line: "var(--border-subtle)",
        status: {
          success: "#16A36A",
          warning: "#E9A23B",
          danger: "#E05252",
        },
      },
      boxShadow: {
        soft: "0 1px 2px rgba(23, 25, 35, 0.04)",
        panel: "0 2px 10px rgba(23, 25, 35, 0.04)",
        popover: "0 10px 30px rgba(23, 25, 35, 0.09)",
      },
    },
  },
  plugins: [],
};
