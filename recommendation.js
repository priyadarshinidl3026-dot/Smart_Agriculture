document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("recommendForm");
    const autoFillBtn = document.getElementById("autoFillSensorsBtn");
    const resultsEl = document.getElementById("recommendationResults");
    const countBadge = document.getElementById("recCountBadge");

    async function loadSensorDefaults(showNotification = false) {
        try {
            const data = await AgroApp.apiFetch("/api/recommendations");
            const d = data.sensor_defaults;
            document.getElementById("recN").value = d.nitrogen;
            document.getElementById("recP").value = d.phosphorus;
            document.getElementById("recK").value = d.potassium;
            document.getElementById("recPh").value = d.ph;
            document.getElementById("recTemp").value = d.temperature;
            document.getElementById("recHumidity").value = d.humidity;
            document.getElementById("recMoisture").value = d.moisture;
            if (showNotification) {
                AgroApp.showToast("Loaded latest SQLite soil & climate sensor readings.");
            }
            runRecommendation();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    }

    async function runRecommendation() {
        const payload = {
            nitrogen: Number(document.getElementById("recN").value),
            phosphorus: Number(document.getElementById("recP").value),
            potassium: Number(document.getElementById("recK").value),
            ph: Number(document.getElementById("recPh").value),
            temperature: Number(document.getElementById("recTemp").value),
            humidity: Number(document.getElementById("recHumidity").value),
            moisture: Number(document.getElementById("recMoisture").value),
        };

        try {
            const data = await AgroApp.apiFetch("/api/recommendations", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            renderResults(data.recommendations);
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    }

    function renderResults(items) {
        countBadge.textContent = `Top ${items.length} Matches`;
        if (!items.length) {
            resultsEl.innerHTML = `<p class="muted-text">No crop profiles available.</p>`;
            return;
        }

        resultsEl.innerHTML = items
            .map(
                (item, idx) => `
            <div class="rec-card">
                <div class="rec-top">
                    <div>
                        <h4 class="rec-title">#${idx + 1} ${AgroApp.escapeHtml(item.crop_name)}</h4>
                        <span class="muted-text">${AgroApp.escapeHtml(item.season)} &bull; Water Need: ${AgroApp.escapeHtml(item.water_need)}</span>
                    </div>
                    <span class="badge badge-${item.match_percent >= 80 ? "success" : "info"}">
                        ${item.match_percent}% Match (${AgroApp.escapeHtml(item.suitability)})
                    </span>
                </div>
                <div class="progress-track">
                    <div class="progress-fill" style="width: ${Math.min(100, item.match_percent)}%"></div>
                </div>
                <p class="muted-text">${AgroApp.escapeHtml(item.description)}</p>
                <div class="factor-chips mt-sm">
                    ${item.factors
                        .map(
                            (f) => `
                        <span class="factor-chip">
                            <strong>${AgroApp.escapeHtml(f.factor)}:</strong> ${AgroApp.escapeHtml(f.status)}
                        </span>`
                        )
                        .join("")}
                </div>
                <button
                    type="button"
                    class="btn btn-outline btn-sm add-recommended-btn"
                    data-name="${AgroApp.escapeHtml(item.crop_name)}"
                    data-min="${item.ideal_moisture_min}"
                    data-max="${item.ideal_moisture_max}"
                >
                    + Add ${AgroApp.escapeHtml(item.crop_name)} to Crop Management
                </button>
            </div>`
            )
            .join("");

        resultsEl.querySelectorAll(".add-recommended-btn").forEach((btn) => {
            btn.addEventListener("click", async () => {
                try {
                    await AgroApp.apiFetch("/api/crops", {
                        method: "POST",
                        body: JSON.stringify({
                            name: btn.dataset.name,
                            variety: "Recommended",
                            field_zone: "Zone A",
                            area_acres: 1.5,
                            growth_stage: "Seedling",
                            target_moisture_min: Number(btn.dataset.min),
                            target_moisture_max: Number(btn.dataset.max),
                            status: "Healthy",
                            notes: "Added from Crop Recommendation engine",
                        }),
                    });
                    AgroApp.showToast(`${btn.dataset.name} added to Crop Management.`);
                } catch (err) {
                    AgroApp.showToast(err.message, true);
                }
            });
        });
    }

    autoFillBtn.addEventListener("click", () => loadSensorDefaults(true));
    form.addEventListener("submit", (e) => {
        e.preventDefault();
        runRecommendation();
    });

    loadSensorDefaults(false);
});
