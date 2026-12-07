document.addEventListener("DOMContentLoaded", async function () {
    const $ = id => document.getElementById(id);
    const loading = $("edaLoading"), content = $("edaContent"), errorBox = $("edaError");

    const fmt = v => v === null || v === undefined ? "-"
        : typeof v === "number" ? v.toLocaleString(undefined, { maximumFractionDigits: 3 }) : v;

    function fillTable(id, rows, columns, emptyText) {
        const body = $(id);
        body.replaceChildren();

        if (!rows.length) {
            const td = document.createElement("td");
            td.colSpan = columns;
            td.textContent = emptyText;
            body.appendChild(document.createElement("tr")).appendChild(td);
            return;
        }

        rows.forEach(values => {
            const tr = document.createElement("tr");
            values.forEach(v => {
                const td = document.createElement("td");
                td.textContent = fmt(v);
                tr.appendChild(td);
            });
            body.appendChild(tr);
        });
    }

    function plot(chart, containerId) {
        const holder = document.createElement("div");
        holder.className = "eda-chart";
        $(containerId).appendChild(holder);
        Plotly.newPlot(holder, chart.data, chart.layout, { responsive: true, displaylogo: false });
    }

    function plotGroup(charts, containerId, prefix, emptyText) {
        const keys = Object.keys(charts).filter(k => k.startsWith(prefix));
        if (!keys.length) {
            const box = $(containerId);
            box.classList.remove("eda-chart-grid");
            box.className = "text-secondary";
            box.textContent = emptyText;
            return;
        }
        keys.forEach(k => plot(charts[k], containerId));
    }

    function renderInsights(insights) {
        const box = $("insightsContainer");
        box.replaceChildren();
        insights.forEach(item => {
            const card = document.createElement("div");
            card.className = "insight-card insight-" + item.type;
            const h = document.createElement("h6");
            h.textContent = item.title;
            const p = document.createElement("p");
            p.className = "mb-0";
            p.textContent = item.description;
            card.append(h, p);
            box.appendChild(card);
        });
    }

    function renderCorrelations(list) {
        const box = $("correlationList");
        box.replaceChildren();
        if (!list.length) {
            box.className = "text-secondary";
            box.textContent = "At least two numerical columns with variation are needed.";
            return;
        }
        list.slice(0, 10).forEach(item => {
            const p = document.createElement("p");
            const name = document.createElement("span");
            name.textContent = `${item.column1} and ${item.column2}`;
            const value = document.createElement("strong");
            value.textContent = item.correlation;
            p.append(name, value);
            box.appendChild(p);
        });
    }

    try {
        const response = await fetch("/api/eda");
        const result = await response.json();
        if (!response.ok || !result.success) throw new Error(result.error || "The analysis failed.");

        const data = result.data;

        // Show the content first: Plotly measures its container, which is 0 wide while hidden.
        loading.style.display = "none";
        content.style.display = "block";

        if (data.meta && data.meta.sampled) {
            const note = $("sampleNote");
            note.hidden = false;
            note.textContent = `Charts use a random sample of ${data.meta.sample_size.toLocaleString()} of ${data.meta.rows.toLocaleString()} rows. Statistics and outliers use every row.`;
        }

        renderInsights(data.insights);

        fillTable("statisticsTable",
            Object.entries(data.statistics).map(([c, s]) =>
                [c, s.mean, s.median, s.std, s.min, s.max, s.skewness, s.kurtosis]),
            8, "No numerical columns found.");

        fillTable("outlierTable",
            Object.entries(data.outliers).map(([c, o]) =>
                [c, o.lower_bound, o.upper_bound, o.outlier_count, o.outlier_percentage + "%"]),
            5, "No numerical columns with enough values.");

        renderCorrelations(data.correlations);

        plotGroup(data.charts, "histogramContainer", "hist_", "No numerical columns to chart.");
        plotGroup(data.charts, "boxplotContainer", "box_", "No numerical columns to chart.");
        plotGroup(data.charts, "categoricalContainer", "bar_", "No categorical columns with 50 or fewer distinct values.");
        plotGroup(data.charts, "scatterContainer", "scatter_", "At least two numerical columns are needed.");

        if (data.charts.correlation_heatmap) {
            plot(data.charts.correlation_heatmap, "correlationChart");
        } else {
            $("correlationChart").textContent = "At least two numerical columns are needed.";
        }

        if (data.charts.missing_values) {
            $("missingPanel").hidden = false;
            plot(data.charts.missing_values, "missingContainer");
        }
    } catch (error) {
        console.error("EDA error:", error);
        loading.style.display = "none";
        errorBox.textContent = error.message;
        errorBox.style.display = "block";
    }
});
