document.addEventListener("DOMContentLoaded", () => {
    const climateForm = document.getElementById("climateForm");
    const simulateBtn = document.getElementById("simulateClimateBtn");
    let lastClimateData = null;

    async function loadClimate() {
        try {
            const data = await AgroApp.apiFetch("/api/climate");
            lastClimateData = data;
            renderClimate(data);
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    }

    function renderClimate(data) {
        const latest = data.latest;
        if (latest) {
            document.getElementById("climateTempVal").textContent = `${latest.temperature}°C`;
            document.getElementById("climateHeatIndex").textContent = `Heat Index: ${latest.heat_index}°C`;
            document.getElementById("climateHumVal").textContent = `${latest.humidity}%`;
            document.getElementById("climateDewPoint").textContent = `Dew Point: ${latest.dew_point}°C`;
            document.getElementById("climateRainVal").textContent = `${latest.rainfall_probability}%`;
            document.getElementById("climateWindVal").textContent = `Wind: ${latest.wind_speed} km/h`;
            document.getElementById("climateConditionVal").textContent = latest.condition;
            document.getElementById("climateAdvisoryVal").textContent = latest.advisory;
        }

        const reversed = [...data.readings].reverse();
        const labels = reversed.map((r) => AgroApp.shortTime(r.recorded_at));
        AgroCharts.drawLineChart("climateHistoryChart", labels, [
            { label: "Temp (°C)", data: reversed.map((r) => r.temperature), color: "#d97706" },
            { label: "Humidity (%)", data: reversed.map((r) => r.humidity), color: "#0284c7" },
            { label: "Rain Prob (%)", data: reversed.map((r) => r.rainfall_probability), color: "#1b7a43" },
        ]);

        const tbody = document.getElementById("climateTableBody");
        if (!data.readings.length) {
            tbody.innerHTML = `<tr><td colspan="8" class="muted-text">No climate readings recorded.</td></tr>`;
            return;
        }
        tbody.innerHTML = data.readings
            .map(
                (r) => `
            <tr>
                <td>${AgroApp.escapeHtml(r.zone)}</td>
                <td>${r.temperature}°C</td>
                <td>${r.humidity}%</td>
                <td>${r.heat_index}°C</td>
                <td>${r.dew_point}°C</td>
                <td>${r.rainfall_probability}%</td>
                <td><span class="badge badge-info">${AgroApp.escapeHtml(r.condition)}</span></td>
                <td>${AgroApp.escapeHtml(r.recorded_at)}</td>
            </tr>`
            )
            .join("");
    }

    climateForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const payload = {
            zone: document.getElementById("climateZone").value.trim(),
            temperature: Number(document.getElementById("climateTemp").value),
            humidity: Number(document.getElementById("climateHumidity").value),
            rainfall_probability: Number(document.getElementById("climateRain").value),
            wind_speed: Number(document.getElementById("climateWind").value),
        };
        try {
            await AgroApp.apiFetch("/api/climate", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            AgroApp.showToast("Climate reading recorded.");
            loadClimate();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    });

    simulateBtn.addEventListener("click", async () => {
        try {
            await AgroApp.apiFetch("/api/climate", {
                method: "POST",
                body: JSON.stringify({ simulate: true }),
            });
            AgroApp.showToast("Simulated weather reading stored.");
            loadClimate();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    });

    window.addEventListener("resize", () => {
        if (lastClimateData) renderClimate(lastClimateData);
    });

    loadClimate();
});
