(function () {
    const MAX_BYTES = 20 * 1024 * 1024;
    const ALLOWED = ["csv", "xlsx", "xls"];

    const input = document.getElementById("dataset");
    const area = document.getElementById("dropArea");
    const label = document.getElementById("fileName");
    const button = document.getElementById("uploadButton");
    const form = document.getElementById("uploadForm");

    function setStatus(message, isError) {
        label.textContent = message;
        label.classList.toggle("error", Boolean(isError));
        button.disabled = Boolean(isError) || !message;
    }

    function check() {
        const file = input.files[0];
        if (!file) return setStatus("", false);
        const ext = file.name.split(".").pop().toLowerCase();
        if (!ALLOWED.includes(ext)) return setStatus("Use a CSV, XLSX or XLS file.", true);
        if (file.size > MAX_BYTES) return setStatus("That file is larger than 20 MB.", true);
        setStatus(`${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`, false);
    }

    if (input && area) {
        input.addEventListener("change", check);

        ["dragenter", "dragover"].forEach(name =>
            area.addEventListener(name, e => { e.preventDefault(); area.classList.add("drag-active"); }));
        ["dragleave", "drop"].forEach(name =>
            area.addEventListener(name, e => { e.preventDefault(); area.classList.remove("drag-active"); }));

        area.addEventListener("drop", e => {
            if (e.dataTransfer.files.length) {
                input.files = e.dataTransfer.files;
                check();
            }
        });

        form.addEventListener("submit", () => {
            button.disabled = true;
            button.textContent = "Uploading and analyzing...";
        });
    }

    document.querySelectorAll(".flash-container .alert").forEach(el =>
        setTimeout(() => bootstrap.Alert.getOrCreateInstance(el).close(), 7000));
})();
