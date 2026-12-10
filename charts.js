window.AgroCharts = {
    drawLineChart(canvasId, labels, seriesList) {
        const canvas = document.getElementById(canvasId);
        if (!canvas) return;
        const parent = canvas.parentElement;
        const width = Math.max(220, parent ? parent.clientWidth : 480);
        const height = Number(canvas.getAttribute("height") || 240);
        const dpr = window.devicePixelRatio || 1;

        canvas.width = width * dpr;
        canvas.height = height * dpr;
        canvas.style.width = "100%";
        canvas.style.height = `${height}px`;

        const ctx = canvas.getContext("2d");
        ctx.scale(dpr, dpr);
        ctx.clearRect(0, 0, width, height);

        const pad = { top: 28, right: 18, bottom: 32, left: 42 };
        const plotW = width - pad.left - pad.right;
        const plotH = height - pad.top - pad.bottom;

        const allVals = seriesList.flatMap((s) => s.data).filter((v) => Number.isFinite(v));
        if (!labels.length || !allVals.length) {
            ctx.fillStyle = "#5b6d61";
            ctx.font = "13px system-ui, sans-serif";
            ctx.fillText("No chart data available", pad.left, height / 2);
            return;
        }

        let minVal = Math.min(...allVals);
        let maxVal = Math.max(...allVals);
        if (minVal === maxVal) {
            minVal -= 5;
            maxVal += 5;
        } else {
            const margin = (maxVal - minVal) * 0.12;
            minVal = Math.floor(minVal - margin);
            maxVal = Math.ceil(maxVal + margin);
        }

        // Gridlines & Y labels
        ctx.strokeStyle = "#e4ede7";
        ctx.fillStyle = "#5b6d61";
        ctx.font = "11px system-ui, sans-serif";
        ctx.lineWidth = 1;
        const steps = 4;
        for (let i = 0; i <= steps; i++) {
            const y = pad.top + (plotH * i) / steps;
            const val = maxVal - ((maxVal - minVal) * i) / steps;
            ctx.beginPath();
            ctx.moveTo(pad.left, y);
            ctx.lineTo(width - pad.right, y);
            ctx.stroke();
            ctx.fillText(val.toFixed(0), 6, y + 4);
        }

        // X labels
        const xStep = labels.length > 1 ? plotW / (labels.length - 1) : plotW;
        const labelSkip = Math.max(1, Math.ceil(labels.length / 6));
        labels.forEach((lbl, idx) => {
            if (idx % labelSkip === 0 || idx === labels.length - 1) {
                const x = pad.left + (labels.length > 1 ? idx * xStep : plotW / 2);
                ctx.fillText(lbl, Math.max(pad.left, x - 14), height - 10);
            }
        });

        // Legend
        let legendX = pad.left;
        seriesList.forEach((series) => {
            ctx.fillStyle = series.color;
            ctx.fillRect(legendX, 8, 10, 10);
            ctx.fillStyle = "#16241b";
            ctx.font = "11px system-ui, sans-serif";
            ctx.fillText(series.label, legendX + 14, 17);
            legendX += ctx.measureText(series.label).width + 30;
        });

        // Series lines & points
        seriesList.forEach((series) => {
            ctx.strokeStyle = series.color;
            ctx.lineWidth = 2.4;
            ctx.beginPath();
            series.data.forEach((val, idx) => {
                const x = pad.left + (labels.length > 1 ? idx * xStep : plotW / 2);
                const y = pad.top + plotH - ((val - minVal) / (maxVal - minVal)) * plotH;
                if (idx === 0) ctx.moveTo(x, y);
                else ctx.lineTo(x, y);
            });
            ctx.stroke();

            ctx.fillStyle = series.color;
            series.data.forEach((val, idx) => {
                const x = pad.left + (labels.length > 1 ? idx * xStep : plotW / 2);
                const y = pad.top + plotH - ((val - minVal) / (maxVal - minVal)) * plotH;
                ctx.beginPath();
                ctx.arc(x, y, 3.2, 0, Math.PI * 2);
                ctx.fill();
            });
        });
    },

    drawBarChart(canvasId, labels, values, color = "#1b7a43") {
        const canvas = document.getElementById(canvasId);
        if (!canvas) return;
        const parent = canvas.parentElement;
        const width = Math.max(220, parent ? parent.clientWidth : 480);
        const height = Number(canvas.getAttribute("height") || 260);
        const dpr = window.devicePixelRatio || 1;

        canvas.width = width * dpr;
        canvas.height = height * dpr;
        canvas.style.width = "100%";
        canvas.style.height = `${height}px`;

        const ctx = canvas.getContext("2d");
        ctx.scale(dpr, dpr);
        ctx.clearRect(0, 0, width, height);

        const pad = { top: 20, right: 16, bottom: 34, left: 48 };
        const plotW = width - pad.left - pad.right;
        const plotH = height - pad.top - pad.bottom;

        if (!labels.length || !values.length) {
            ctx.fillStyle = "#5b6d61";
            ctx.font = "13px system-ui, sans-serif";
            ctx.fillText("No water usage recorded yet", pad.left, height / 2);
            return;
        }

        const maxVal = Math.max(10, ...values) * 1.15;
        ctx.strokeStyle = "#e4ede7";
        ctx.fillStyle = "#5b6d61";
        ctx.font = "11px system-ui, sans-serif";
        for (let i = 0; i <= 4; i++) {
            const y = pad.top + (plotH * i) / 4;
            const val = maxVal - (maxVal * i) / 4;
            ctx.beginPath();
            ctx.moveTo(pad.left, y);
            ctx.lineTo(width - pad.right, y);
            ctx.stroke();
            ctx.fillText(val.toFixed(0), 6, y + 4);
        }

        const slotW = plotW / labels.length;
        const barW = Math.min(54, slotW * 0.56);
        labels.forEach((lbl, idx) => {
            const val = values[idx] || 0;
            const barH = (val / maxVal) * plotH;
            const x = pad.left + idx * slotW + (slotW - barW) / 2;
            const y = pad.top + plotH - barH;

            ctx.fillStyle = color;
            ctx.fillRect(x, y, barW, barH);

            ctx.fillStyle = "#16241b";
            ctx.font = "11px system-ui, sans-serif";
            ctx.fillText(`${val.toFixed(0)}L`, x, Math.max(12, y - 5));
            ctx.fillStyle = "#5b6d61";
            ctx.fillText(lbl, x, height - 10);
        });
    },
};
