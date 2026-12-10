document.addEventListener("DOMContentLoaded", () => {
    const pumpOnBtn = document.getElementById("pumpOnBtn");
    const pumpOffBtn = document.getElementById("pumpOffBtn");
    const runAutoBtn = document.getElementById("runAutoCheckBtn");
    const settingsForm = document.getElementById("irrSettingsForm");
    let lastIrrData = null;

    async function loadIrrigation() {
        try {
            const data = await AgroApp.apiFetch("/api/irrigation");
            lastIrrData = data;
            renderIrrigation(data);
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    }

    function renderIrrigation(data) {
        const s = data.settings;
        document.getElementById("irrPumpStatus").textContent = s.pump_status;
        document.getElementById("irrActiveZone").textContent = `Active Zone: ${s.active_zone}`;
        document.getElementById("irrMode").textContent = s.mode;
        document.getElementById("irrThresholdSub").textContent = `Moisture Threshold: ${s.moisture_threshold}%`;
        document.getElementById("irrWaterTotal").textContent = `${data.total_water_liters} L`;
        document.getElementById("irrFlowRate").textContent = `Flow Rate: ${s.flow_rate_lpm} L/min`;

        document.getElementById("irrMoistureNow").textContent = data.latest_soil
            ? `${data.latest_soil.moisture}%`
            : "--%";
        document.getElementById("irrRainNow").textContent = data.latest_climate
            ? `Rain Probability: ${data.latest_climate.rainfall_probability}%`
            : "Rain Probability: --%";

        document.getElementById("pumpZoneSelect").value = s.active_zone;
        document.getElementById("pumpDurationInput").value = s.default_duration_min;
        document.getElementById("settingMode").value = s.mode;
        document.getElementById("settingThreshold").value = s.moisture_threshold;
        document.getElementById("settingRainCutoff").value = s.rain_cutoff_probability;
        document.getElementById("settingFlowRate").value = s.flow_rate_lpm;

        const zoneLabels = data.zone_water.map((z) => z.zone);
        const zoneVals = data.zone_water.map((z) => z.total_liters);
        AgroCharts.drawBarChart("waterUsageChart", zoneLabels, zoneVals);

        const tbody = document.getElementById("irrigationLogsBody");
        if (!data.logs.length) {
            tbody.innerHTML = `<tr><td colspan="8" class="muted-text">No irrigation events yet.</td></tr>`;
            return;
        }

        tbody.innerHTML = data.logs
            .map(
                (l) => `
            <tr>
                <td>${AgroApp.escapeHtml(l.zone)}</td>
                <td><span class="badge badge-${l.action === "PUMP_ON" ? "success" : "info"}">${AgroApp.escapeHtml(l.action)}</span></td>
                <td>${AgroApp.escapeHtml(l.trigger_type)}</td>
                <td>${l.duration_min} min</td>
                <td>${l.water_used_liters} L</td>
                <td>${l.moisture_before ?? "--"}% &rarr; ${l.moisture_after ?? "--"}%</td>
                <td>${AgroApp.escapeHtml(l.reason)}</td>
                <td>${AgroApp.escapeHtml(l.created_at)}</td>
            </tr>`
            )
            .join("");
    }

    async function controlPump(status) {
        try {
            const payload = {
                status,
                zone: document.getElementById("pumpZoneSelect").value,
                duration_min: Number(document.getElementById("pumpDurationInput").value),
            };
            await AgroApp.apiFetch("/api/irrigation/pump", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            AgroApp.showToast(`Pump switched ${status}.`);
            loadIrrigation();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    }

    pumpOnBtn.addEventListener("click", () => controlPump("ON"));
    pumpOffBtn.addEventListener("click", () => controlPump("OFF"));

    runAutoBtn.addEventListener("click", async () => {
        try {
            const res = await AgroApp.apiFetch("/api/irrigation/auto-check", { method: "POST" });
            AgroApp.showToast(res.decision.reason);
            loadIrrigation();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    });

    settingsForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const payload = {
            mode: document.getElementById("settingMode").value,
            moisture_threshold: Number(document.getElementById("settingThreshold").value),
            rain_cutoff_probability: Number(document.getElementById("settingRainCutoff").value),
            flow_rate_lpm: Number(document.getElementById("settingFlowRate").value),
            active_zone: document.getElementById("pumpZoneSelect").value,
        };
        try {
            await AgroApp.apiFetch("/api/irrigation/settings", {
                method: "PUT",
                body: JSON.stringify(payload),
            });
            AgroApp.showToast("Automation settings saved.");
            loadIrrigation();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    });

    window.addEventListener("resize", () => {
        if (lastIrrData) renderIrrigation(lastIrrData);
    });

    loadIrrigation();
});
