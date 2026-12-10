document.addEventListener("DOMContentLoaded", () => {
    const sidebar = document.getElementById("sidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const menuToggle = document.getElementById("menuToggle");
    const sidebarClose = document.getElementById("sidebarClose");

    const closeSidebar = () => {
        if (sidebar) sidebar.classList.remove("open");
        if (backdrop) backdrop.classList.remove("open");
        if (menuToggle) menuToggle.setAttribute("aria-expanded", "false");
    };

    if (menuToggle && sidebar) {
        menuToggle.addEventListener("click", () => {
            sidebar.classList.add("open");
            if (backdrop) backdrop.classList.add("open");
            menuToggle.setAttribute("aria-expanded", "true");
        });
    }
    if (sidebarClose) sidebarClose.addEventListener("click", closeSidebar);
    if (backdrop) backdrop.addEventListener("click", closeSidebar);
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") closeSidebar();
    });

    const toggleBtn = document.getElementById("togglePassword");
    const pwdInput = document.getElementById("password");
    if (toggleBtn && pwdInput && !toggleBtn.dataset.bound) {
        toggleBtn.dataset.bound = "true";
        toggleBtn.addEventListener("click", (event) => {
            event.stopImmediatePropagation();
            const isHidden = pwdInput.type === "password";
            pwdInput.type = isHidden ? "text" : "password";
            toggleBtn.textContent = isHidden ? "Hide" : "Show";
            toggleBtn.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
        });
    }

    const flashStack = document.getElementById("flashStack");
    if (flashStack) {
        setTimeout(() => {
            flashStack.style.opacity = "0";
            flashStack.style.transition = "opacity 0.4s ease";
            setTimeout(() => flashStack.remove(), 450);
        }, 4500);
    }

    const moduleRoutesByHeading = {
        "Unified Overview Dashboard": { url: "/dashboard", cta: "Open Dashboard" },
        "Crop Lifecycle Management": { url: "/crops", cta: "Open Crop Management" },
        "Soil Monitoring & Validation": { url: "/soil", cta: "Open Soil Monitoring" },
        "Temp & Humidity Analytics": { url: "/climate", cta: "Open Temp & Humidity" },
        "Smart Irrigation Control": { url: "/irrigation", cta: "Open Irrigation Control" },
        "Crop Recommendation Engine": { url: "/recommendations", cta: "Open Crop Recommendation" },
    };
    const fallbackRoutes = [
        { url: "/dashboard", cta: "Open Dashboard" },
        { url: "/crops", cta: "Open Crop Management" },
        { url: "/soil", cta: "Open Soil Monitoring" },
        { url: "/climate", cta: "Open Temp & Humidity" },
        { url: "/irrigation", cta: "Open Irrigation Control" },
        { url: "/recommendations", cta: "Open Crop Recommendation" },
    ];

    document.querySelectorAll(".feature-grid .feature-card").forEach((card, idx) => {
        const heading = card.querySelector("h3")?.textContent.trim() || "";
        const mapped = moduleRoutesByHeading[heading] || fallbackRoutes[idx];
        const targetUrl = card.getAttribute("href") || card.dataset.moduleUrl || (mapped && mapped.url);
        if (!targetUrl) return;

        card.dataset.moduleUrl = targetUrl;
        if (card.tagName !== "A") {
            card.setAttribute("role", "link");
            card.setAttribute("tabindex", "0");
            if (!card.querySelector(".feature-cta")) {
                const cta = document.createElement("span");
                cta.className = "feature-cta";
                cta.textContent = `${(mapped && mapped.cta) || "Open Module"} \u2192`;
                card.appendChild(cta);
            }
            card.addEventListener("keydown", (event) => {
                if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    window.location.assign(targetUrl);
                }
            });
        }

        card.addEventListener("click", (event) => {
            if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
                return;
            }
            if (card.tagName !== "A") {
                window.location.assign(targetUrl);
            }
        });
    });
});

window.AgroApp = {
    async apiFetch(url, options = {}) {
        const config = {
            headers: {
                "Content-Type": "application/json",
                ...(options.headers || {}),
            },
            ...options,
        };
        const response = await fetch(url, config);
        let data = null;
        try {
            data = await response.json();
        } catch (err) {
            data = null;
        }
        if (!response.ok) {
            const msg = (data && data.error) || `Request failed (${response.status})`;
            throw new Error(msg);
        }
        return data;
    },

    showToast(message, isError = false) {
        const container = document.getElementById("toastContainer");
        if (!container) return;
        const el = document.createElement("div");
        el.className = `toast${isError ? " toast-error" : ""}`;
        el.textContent = message;
        container.appendChild(el);
        setTimeout(() => el.remove(), 3500);
    },

    escapeHtml(value) {
        return String(value ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    },

    shortTime(timestamp) {
        if (!timestamp) return "--";
        const parts = String(timestamp).split(" ");
        return parts.length > 1 ? parts[1].slice(0, 5) : timestamp;
    },
};
