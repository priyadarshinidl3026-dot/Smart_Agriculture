document.addEventListener("DOMContentLoaded", () => {
    const soilForm = document.getElementById("soilForm");
    const simulateBtn = document.getElementById("simulateSoilBtn");
    const filterZone = document.getElementById("soilFilterZone");
    let lastSoilData = null;

    async function loadSoil() {
        const zone = filterZone.value;
        const url = zone ? `/api/soil?zone=${encodeURIComponent(zone)}` : "/api/soil";
        try {
            const data = await AgroApp.apiFetch(url);
            lastSoilData = data;
            renderSoil(data);
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    }

    function renderSoil(data) {
        const latest = data.latest;
        const health = data.health;
        if (latest && health) {
            document.getElementById("soilMoistureVal").textContent = `${latest.moisture}%`;
            document.getElementById("soilMoistureStatus").textContent = health.moisture_status;
            document.getElementById("soilPhVal").textContent = latest.ph;
            document.getElementById("soilPhStatus").textContent = health.ph_status;
            document.getElementById("soilNpkVal").textContent =
                `${latest.nitrogen} / ${latest.phosphorus} / ${latest.potassium}`;
            document.getElementById("soilNutrientStatus").textContent = health.nutrient_status;
            document.getElementById("soilAccuracyVal").textContent = `${latest.accuracy_score}%`;
            document.getElementById("soilZoneVal").textContent = `Zone: ${latest.zone}`;
        }

        const reversed = [...data.readings].reverse();
        const labels = reversed.map((r) => AgroApp.shortTime(r.recorded_at));
        AgroCharts.drawLineChart("soilHistoryChart", labels, [
            { label: "Moisture (%)", data: reversed.map((r) => r.moisture), color: "#1b7a43" },
            { label: "Nitrogen", data: reversed.map((r) => r.nitrogen), color: "#0e7490" },
        ]);

        const tbody = document.getElementById("soilTableBody");
        if (!data.readings.length) {
            tbody.innerHTML = `<tr><td colspan="8" class="muted-text">No soil readings recorded.</td></tr>`;
            return;
        }
        tbody.innerHTML = data.readings
            .map(
                (r) => `
            <tr>
                <td>${AgroApp.escapeHtml(r.zone)}</td>
                <td>${r.moisture}%</td>
                <td>${r.ph}</td>
                <td>${r.nitrogen} / ${r.phosphorus} / ${r.potassium}</td>
                <td>${r.ec} dS/m</td>
                <td>${r.accuracy_score}%</td>
                <td><span class="badge badge-${r.is_anomaly ? "warning" : "success"}">${AgroApp.escapeHtml(r.validation_note)}</span></td>
                <td>${AgroApp.escapeHtml(r.recorded_at)}</td>
            </tr>`
            )
            .join("");
    }

    soilForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const payload = {
            zone: document.getElementById("soilZone").value,
            moisture: Number(document.getElementById("soilMoisture").value),
            ph: Number(document.getElementById("soilPh").value),
            ec: Number(document.getElementById("soilEc").value),
            nitrogen: Number(document.getElementById("soilN").value),
            phosphorus: Number(document.getElementById("soilP").value),
            potassium: Number(document.getElementById("soilK").value),
        };
        try {
            await AgroApp.apiFetch("/api/soil", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            AgroApp.showToast("Soil sensor reading recorded & validated.");
            loadSoil();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    });

    simulateBtn.addEventListener("click", async () => {
        try {
            await AgroApp.apiFetch("/api/soil", {
                method: "POST",
                body: JSON.stringify({ simulate: true, zone: document.getElementById("soilZone").value }),
            });
            AgroApp.showToast("Simulated soil sensor packet ingested.");
            loadSoil();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    });

    filterZone.addEventListener("change", loadSoil);
    window.addEventListener("resize", () => {
        if (lastSoilData) renderSoil(lastSoilData);
    });

    loadSoil();
});
