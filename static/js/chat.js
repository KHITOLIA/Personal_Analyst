document.addEventListener("DOMContentLoaded", function () {
    const form = document.getElementById("chatForm");
    const input = document.getElementById("userQuestion");
    const messages = document.getElementById("chatMessages");
    const sendButton = document.getElementById("sendButton");
    const clearButton = document.getElementById("clearChat");
    const csrf = document.querySelector('meta[name="csrf-token"]').content;

    let history = [];
    let busy = false;

    // ---- minimal, safe markdown: **bold**, `code`, "- " lists (built with DOM, never innerHTML)
    function inline(parent, text) {
        text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).forEach(part => {
            if (!part) return;
            let el = null;
            if (part.length > 4 && part.startsWith("**") && part.endsWith("**")) {
                el = document.createElement("strong");
                el.textContent = part.slice(2, -2);
            } else if (part.length > 2 && part.startsWith("`") && part.endsWith("`")) {
                el = document.createElement("code");
                el.textContent = part.slice(1, -1);
            }
            parent.appendChild(el || document.createTextNode(part));
        });
    }

    function renderText(container, text) {
        let list = null;
        text.split("\n").forEach(line => {
            const bullet = line.match(/^\s*[-*\u2022]\s+(.*)/);
            if (bullet) {
                if (!list) { list = document.createElement("ul"); container.appendChild(list); }
                const li = document.createElement("li");
                inline(li, bullet[1]);
                list.appendChild(li);
                return;
            }
            list = null;
            if (!line.trim()) return;
            const p = document.createElement("p");
            inline(p, line);
            container.appendChild(p);
        });
    }

    function addMessage(role, text, extraClass) {
        const row = document.createElement("div");
        row.className = `chat-message ${role}-message ${extraClass || ""}`.trim();

        const avatar = document.createElement("div");
        avatar.className = "message-avatar";
        avatar.textContent = role === "user" ? "You" : "AI";

        const content = document.createElement("div");
        content.className = "message-content";
        const name = document.createElement("strong");
        name.textContent = role === "user" ? "You" : "Analyst";
        content.appendChild(name);
        renderText(content, text);

        row.append(avatar, content);
        messages.appendChild(row);
        messages.scrollTop = messages.scrollHeight;
        return content;
    }

    function renderTable(container, records) {
        if (!Array.isArray(records) || !records.length) return;
        const wrap = document.createElement("div");
        wrap.className = "result-table-wrapper";
        const table = document.createElement("table");
        table.className = "table table-sm table-bordered";
        const columns = Object.keys(records[0]);

        const head = table.createTHead().insertRow();
        columns.forEach(c => { const th = document.createElement("th"); th.textContent = c; head.appendChild(th); });

        const body = table.createTBody();
        records.forEach(rec => {
            const tr = body.insertRow();
            columns.forEach(c => { tr.insertCell().textContent = rec[c] ?? ""; });
        });

        wrap.appendChild(table);
        container.appendChild(wrap);
    }

    function renderChart(container, chart) {
        if (!chart) return;
        const holder = document.createElement("div");
        holder.className = "chat-chart";
        container.appendChild(holder);
        Plotly.newPlot(holder, chart.data, chart.layout, { responsive: true, displaylogo: false });
    }

    function setBusy(state) {
        busy = state;
        sendButton.disabled = state;
        input.disabled = state;
        document.querySelectorAll(".suggestion-btn").forEach(b => { b.disabled = state; });
        if (!state) input.focus();
    }

    async function sendQuestion(question) {
        question = question.trim();
        if (!question || busy) return;

        addMessage("user", question);
        const previous = history.slice(-10);
        setBusy(true);
        const loading = addMessage("assistant", "Analyzing your question...");
        loading.closest(".chat-message").classList.add("loading-message");

        try {
            const response = await fetch("/api/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
                body: JSON.stringify({ question, history: previous })
            });
            const result = await response.json().catch(() => ({}));
            loading.closest(".chat-message").remove();

            if (!response.ok || !result.success) {
                addMessage("assistant", result.error || "Something went wrong. Try again.", "message-error");
                return;
            }

            history.push({ role: "user", content: question }, { role: "assistant", content: result.answer });
            const content = addMessage("assistant", result.answer);
            renderTable(content, result.table);
            renderChart(content, result.chart);
            messages.scrollTop = messages.scrollHeight;
        } catch (error) {
            console.error(error);
            loading.closest(".chat-message").remove();
            addMessage("assistant", "Could not reach the server. Check your connection and try again.", "message-error");
        } finally {
            setBusy(false);
        }
    }

    form.addEventListener("submit", e => {
        e.preventDefault();
        const question = input.value;
        if (!question.trim()) return;
        input.value = "";
        sendQuestion(question);
    });

    input.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
            e.preventDefault();
            form.requestSubmit();
        }
    });

    document.querySelector(".suggestion-area").addEventListener("click", e => {
        const button = e.target.closest(".suggestion-btn");
        if (button) sendQuestion(button.textContent);
    });

    clearButton.addEventListener("click", () => {
        history = [];
        messages.replaceChildren();
        addMessage("assistant", "Chat cleared. What would you like to analyze?");
    });
});
