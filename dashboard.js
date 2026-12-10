document.addEventListener("DOMContentLoaded", () => {
    const refreshBtn = document.getElementById("refreshDashboardBtn");
    const quickPumpOn = document.getElementById("quickPumpOn");
    const quickPumpOff = document.getElementById("quickPumpOff");

    let lastData = null;

    async function loadDashboard() {
        try {
            const data = await AgroApp.apiFetch("/api/dashboard/summary");
            lastData = data;
            renderDashboard(data);
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    }

    function renderDashboard(data) {
        const k = data.kpis;
        document.getElementById("kpiCrops").textContent = k.active_crops;
        document.getElementById("kpiAcres").textContent = `${k.total_acres} acres cultivated`;
        document.getElementById("kpiMoisture").textContent = `${k.avg_moisture}%`;
        document.getElementById("kpiAccuracy").textContent = `Sensor accuracy: ${k.sensor_accuracy}%`;

        if (k.latest_climate) {
            document.getElementById("kpiClimate").textContent =
                `${k.latest_climate.temperature}°C / ${k.latest_climate.humidity}%`;
            document.getElementById("kpiCondition").textContent =
                `Condition: ${k.latest_climate.condition}`;
        }

        document.getElementById("kpiPump").textContent = k.pump_status;
        document.getElementById("kpiWater").textContent = `Total water: ${k.total_water_liters} L`;
        document.getElementById("pumpModeBadge").textContent = k.irrigation_mode;

        const soilLabels = data.soil_trend.map((r) => AgroApp.shortTime(r.recorded_at));
        AgroCharts.drawLineChart("dashSoilChart", soilLabels, [
            { label: "Moisture (%)", data: data.soil_trend.map((r) => r.moisture), color: "#1b7a43" },
            { label: "Accuracy (%)", data: data.soil_trend.map((r) => r.accuracy_score), color: "#0e7490" },
        ]);

        const climLabels = data.climate_trend.map((r) => AgroApp.shortTime(r.recorded_at));
        AgroCharts.drawLineChart("dashClimateChart", climLabels, [
            { label: "Temp (°C)", data: data.climate_trend.map((r) => r.temperature), color: "#d97706" },
            { label: "Humidity (%)", data: data.climate_trend.map((r) => r.humidity), color: "#0284c7" },
        ]);

        const alertsEl = document.getElementById("dashAlerts");
        if (!data.alerts.length) {
            alertsEl.innerHTML = `<p class="muted-text">All systems healthy. No active alerts.</p>`;
        } else {
            alertsEl.innerHTML = data.alerts
                .map(
                    (a) => `
                <div class="alert-row">
                    <div>
                        <span class="badge badge-${a.severity === "warning" ? "warning" : "info"}">${AgroApp.escapeHtml(a.category)}</span>
                        <span>${AgroApp.escapeHtml(a.message)}</span>
                    </div>
                    <button type="button" class="btn btn-outline btn-sm resolve-alert-btn" data-id="${a.id}">Resolve</button>
                </div>`
                )
                .join("");

            alertsEl.querySelectorAll(".resolve-alert-btn").forEach((btn) => {
                btn.addEventListener("click", async () => {
                    try {
                        await AgroApp.apiFetch(`/api/alerts/${btn.dataset.id}/resolve`, { method: "POST" });
                        AgroApp.showToast("Alert marked as resolved.");
                        loadDashboard();
                    } catch (err) {
                        AgroApp.showToast(err.message, true);
                    }
                });
            });
        }

        const logsBody = document.getElementById("dashLogsBody");
        if (!data.recent_logs.length) {
            logsBody.innerHTML = `<tr><td colspan="5" class="muted-text">No irrigation logs recorded.</td></tr>`;
        } else {
            logsBody.innerHTML = data.recent_logs
                .map(
                    (l) => `
                <tr>
                    <td>${AgroApp.escapeHtml(l.zone)}</td>
                    <td><span class="badge badge-${l.action === "PUMP_ON" ? "success" : "info"}">${AgroApp.escapeHtml(l.action)}</span></td>
                    <td>${AgroApp.escapeHtml(l.trigger_type)}</td>
                    <td>${l.water_used_liters}</td>
                    <td>${AgroApp.escapeHtml(AgroApp.shortTime(l.created_at))}</td>
                </tr>`
                )
                .join("");
        }
    }

    async function togglePump(status) {
        try {
            await AgroApp.apiFetch("/api/irrigation/pump", {
                method: "POST",
                body: JSON.stringify({ status }),
            });
            AgroApp.showToast(`Pump turned ${status}.`);
            loadDashboard();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    }

    if (refreshBtn) refreshBtn.addEventListener("click", loadDashboard);
    if (quickPumpOn) quickPumpOn.addEventListener("click", () => togglePump("ON"));
    if (quickPumpOff) quickPumpOff.addEventListener("click", () => togglePump("OFF"));
    window.addEventListener("resize", () => {
        if (lastData) renderDashboard(lastData);
    });

    loadDashboard();
});
