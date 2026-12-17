(function () {
    "use strict";
    if (!window.tailwind) return;

    const accent = {
        100: "#E0F2FE", 200: "#BAE6FD", 300: "#7DD3FC", 400: "#38BDF8",
        500: "#0EA5E9", 600: "#0369A1", 700: "#075985", 800: "#0C4A6E", 900: "#082F49"
    };
    const semantic = {
        safe: "#34D399",
        caution: "#FBBF24",
        danger: "#F87171",
        info: "#7DD3FC"
    };
    window.tailwind.config = {
        theme: {
            extend: {
                fontFamily: {
                    sans: ["Inter", "system-ui", "-apple-system", "BlinkMacSystemFont", '"Segoe UI"', "Roboto", "sans-serif"]
                },
                colors: {
                    slate: {
                        50: "#F8FAFC", 100: "#F1F5F9", 200: "#CBD5E1", 300: "#CBD5E1",
                        400: "#94A3B8", 500: "#94A3B8", 600: "#64748B", 700: "#374151",
                        800: "#1A2234", 900: "#111827", 950: "#090D16"
                    },
                    ...semantic,
                    emerald: { 300: semantic.safe, 400: semantic.safe, 500: semantic.safe },
                    green: { 400: semantic.safe },
                    amber: { 300: semantic.caution, 400: semantic.caution },
                    red: { 300: semantic.danger, 400: semantic.danger },
                    rose: { 400: semantic.danger },
                    blue: accent,
                    cyan: accent,
                    sky: accent
                }
            }
        }
    };
})();
