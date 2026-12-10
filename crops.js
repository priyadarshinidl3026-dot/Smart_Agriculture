document.addEventListener("DOMContentLoaded", () => {
    const tbody = document.getElementById("cropsTableBody");
    const countBadge = document.getElementById("cropCountBadge");
    const searchInput = document.getElementById("cropSearch");
    const statusFilter = document.getElementById("cropStatusFilter");
    const modal = document.getElementById("cropModal");
    const modalTitle = document.getElementById("cropModalTitle");
    const form = document.getElementById("cropForm");

    let allCrops = [];

    function openModal(crop = null) {
        document.getElementById("cropId").value = crop ? crop.id : "";
        document.getElementById("cropName").value = crop ? crop.name : "";
        document.getElementById("cropVariety").value = crop ? crop.variety : "";
        document.getElementById("cropZone").value = crop ? crop.field_zone : "Zone A";
        document.getElementById("cropArea").value = crop ? crop.area_acres : "1.5";
        document.getElementById("cropPlantedDate").value = crop
            ? crop.planted_date
            : new Date().toISOString().slice(0, 10);
        document.getElementById("cropStage").value = crop ? crop.growth_stage : "Seedling";
        document.getElementById("cropMoistMin").value = crop ? crop.target_moisture_min : "40";
        document.getElementById("cropMoistMax").value = crop ? crop.target_moisture_max : "70";
        document.getElementById("cropStatus").value = crop ? crop.status : "Healthy";
        document.getElementById("cropNotes").value = crop ? crop.notes : "";
        modalTitle.textContent = crop ? `Edit Crop: ${crop.name}` : "Add New Crop";
        modal.hidden = false;
    }

    function closeModal() {
        modal.hidden = true;
    }

    function statusBadge(status) {
        if (status === "Healthy") return "success";
        if (status === "Needs Attention") return "warning";
        return "info";
    }

    function renderCrops() {
        const query = (searchInput.value || "").toLowerCase().trim();
        const statusVal = statusFilter.value;
        const filtered = allCrops.filter((c) => {
            const matchesQuery =
                !query ||
                c.name.toLowerCase().includes(query) ||
                c.variety.toLowerCase().includes(query) ||
                c.field_zone.toLowerCase().includes(query);
            const matchesStatus = !statusVal || c.status === statusVal;
            return matchesQuery && matchesStatus;
        });

        countBadge.textContent = `${filtered.length} Crop${filtered.length === 1 ? "" : "s"}`;

        if (!filtered.length) {
            tbody.innerHTML = `<tr><td colspan="8" class="muted-text">No matching crops found.</td></tr>`;
            return;
        }

        tbody.innerHTML = filtered
            .map(
                (c) => `
            <tr>
                <td>
                    <strong>${AgroApp.escapeHtml(c.name)}</strong>
                    <div class="muted-text">${AgroApp.escapeHtml(c.variety || "Standard")}</div>
                </td>
                <td>${AgroApp.escapeHtml(c.field_zone)}</td>
                <td>${c.area_acres}</td>
                <td>${AgroApp.escapeHtml(c.planted_date)}</td>
                <td>${AgroApp.escapeHtml(c.growth_stage)}</td>
                <td>${c.target_moisture_min}% - ${c.target_moisture_max}%</td>
                <td><span class="badge badge-${statusBadge(c.status)}">${AgroApp.escapeHtml(c.status)}</span></td>
                <td>
                    <div class="btn-group">
                        <button type="button" class="btn btn-outline btn-sm edit-crop-btn" data-id="${c.id}">Edit</button>
                        <button type="button" class="btn btn-danger btn-sm delete-crop-btn" data-id="${c.id}">Delete</button>
                    </div>
                </td>
            </tr>`
            )
            .join("");

        tbody.querySelectorAll(".edit-crop-btn").forEach((btn) => {
            btn.addEventListener("click", () => {
                const target = allCrops.find((item) => String(item.id) === btn.dataset.id);
                if (target) openModal(target);
            });
        });

        tbody.querySelectorAll(".delete-crop-btn").forEach((btn) => {
            btn.addEventListener("click", async () => {
                if (!confirm("Delete this crop record from the database?")) return;
                try {
                    await AgroApp.apiFetch(`/api/crops/${btn.dataset.id}`, { method: "DELETE" });
                    AgroApp.showToast("Crop removed.");
                    loadCrops();
                } catch (err) {
                    AgroApp.showToast(err.message, true);
                }
            });
        });
    }

    async function loadCrops() {
        try {
            allCrops = await AgroApp.apiFetch("/api/crops");
            renderCrops();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    }

    document.getElementById("openCropModalBtn").addEventListener("click", () => openModal());
    document.getElementById("closeCropModal").addEventListener("click", closeModal);
    document.getElementById("cancelCropModal").addEventListener("click", closeModal);
    modal.addEventListener("click", (e) => {
        if (e.target === modal) closeModal();
    });
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && !modal.hidden) closeModal();
    });
    searchInput.addEventListener("input", renderCrops);
    statusFilter.addEventListener("change", renderCrops);

    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const cropId = document.getElementById("cropId").value;
        const payload = {
            name: document.getElementById("cropName").value.trim(),
            variety: document.getElementById("cropVariety").value.trim(),
            field_zone: document.getElementById("cropZone").value,
            area_acres: Number(document.getElementById("cropArea").value),
            planted_date: document.getElementById("cropPlantedDate").value,
            growth_stage: document.getElementById("cropStage").value,
            target_moisture_min: Number(document.getElementById("cropMoistMin").value),
            target_moisture_max: Number(document.getElementById("cropMoistMax").value),
            status: document.getElementById("cropStatus").value,
            notes: document.getElementById("cropNotes").value.trim(),
        };

        if (!payload.name) {
            AgroApp.showToast("Crop name is required.", true);
            return;
        }
        if (payload.target_moisture_min >= payload.target_moisture_max) {
            AgroApp.showToast("Target moisture min must be less than target moisture max.", true);
            return;
        }

        try {
            if (cropId) {
                await AgroApp.apiFetch(`/api/crops/${cropId}`, {
                    method: "PUT",
                    body: JSON.stringify(payload),
                });
                AgroApp.showToast("Crop updated successfully.");
            } else {
                await AgroApp.apiFetch("/api/crops", {
                    method: "POST",
                    body: JSON.stringify(payload),
                });
                AgroApp.showToast("Crop added to database.");
            }
            closeModal();
            loadCrops();
        } catch (err) {
            AgroApp.showToast(err.message, true);
        }
    });

    loadCrops();
});
