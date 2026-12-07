import os
import threading
import time
import uuid
from collections import OrderedDict
from datetime import datetime
from functools import wraps

from flask import (Flask, Response, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

from config import Config
from modules.data_loader import DataLoader
from modules.eda_engine import EDAEngine
from modules.llm_service import LLMConfigError, LLMService
from modules.preprocessing import DataPreprocessor
from modules.profiling import DataProfiler

app = Flask(__name__)
app.config.from_object(Config)
CSRFProtect(app)
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

PAGE_SIZE = 50


class LRUCache:
    """Small thread-safe cache so each page does not re-read and re-analyse the file."""

    def __init__(self, size):
        self.size, self.data, self.lock = size, OrderedDict(), threading.Lock()

    def get_or_create(self, key, factory):
        with self.lock:
            if key in self.data:
                self.data.move_to_end(key)
                return self.data[key]
        value = factory()
        with self.lock:
            self.data[key] = value
            while len(self.data) > self.size:
                self.data.popitem(last=False)
        return value


DF_CACHE = LRUCache(6)    # treat cached DataFrames as read-only
EDA_CACHE = LRUCache(6)


# ---------------------------------------------------------------- helpers

def remove_file(path):
    try:
        os.remove(path)
    except OSError:
        pass


def cleanup_old_uploads():
    cutoff = time.time() - Config.UPLOAD_TTL_HOURS * 3600
    folder = app.config["UPLOAD_FOLDER"]
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if name != ".gitkeep" and os.path.isfile(path) and os.path.getmtime(path) < cutoff:
            remove_file(path)


def get_current_dataset():
    filename = session.get("dataset_filename")
    if not filename:
        return None, None

    try:  # only accept server-generated UUID filenames
        file_id, extension = filename.rsplit(".", 1)
        uuid.UUID(hex=file_id)
        if extension.lower() not in Config.ALLOWED_EXTENSIONS:
            return None, None
    except (ValueError, AttributeError):
        return None, None

    path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    return (filename, path) if os.path.isfile(path) else (None, None)


def load_current_df():
    """Cleaned DataFrame for the session's dataset (same view on every page)."""
    _, path = get_current_dataset()
    if not path:
        return None, None
    key = (path, os.path.getmtime(path))
    df = DF_CACHE.get_or_create(
        key, lambda: DataPreprocessor.prepare(DataLoader.load_dataset(path)))
    return df, path


def dataset_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not get_current_dataset()[1]:
            flash("Upload a dataset first.", "warning")
            return redirect(url_for("home"))
        return view(*args, **kwargs)
    return wrapper


def build_suggestions(df):
    types = DataPreprocessor.identify_column_types(df)
    num, cat = types["numerical"], types["categorical"]
    items = ["Explain my dataset", "Which columns have missing values?"]
    if num:
        items += [f"Show a histogram of {num[0]}", f"Find the top 5 records by {num[0]}"]
    if num and cat:
        items.append(f"Show average {num[0]} by {cat[0]}")
    if len(num) >= 2:
        items.append(f"Is {num[0]} correlated with {num[1]}?")
    return items[:6]


@app.context_processor
def inject_dataset():
    _, path = get_current_dataset()
    return {"current_dataset_name": session.get("original_filename") if path else None}


# ----------------------------------------------------------------- pages

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/upload", methods=["POST"])
def upload_file():
    file = request.files.get("dataset")
    if not file or not file.filename:
        flash("Choose a CSV or Excel file first.", "warning")
        return redirect(url_for("home"))

    original = secure_filename(file.filename)
    extension = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    if extension not in Config.ALLOWED_EXTENSIONS:
        flash("Upload a CSV, XLSX or XLS file.", "danger")
        return redirect(url_for("home"))

    cleanup_old_uploads()
    previous = get_current_dataset()[1]
    unique_name = f"{uuid.uuid4().hex}.{extension}"
    path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)

    try:
        file.save(path)
        df = DataPreprocessor.prepare(DataLoader.load_dataset(path))  # validates contents
    except Exception as error:
        remove_file(path)
        app.logger.exception("Upload validation failed")
        flash(f"Unable to process this dataset: {error}", "danger")
        return redirect(url_for("home"))

    session["dataset_filename"] = unique_name
    session["original_filename"] = original
    if previous and previous != path:
        remove_file(previous)  # don't leave replaced uploads behind

    flash(f"Loaded {len(df):,} rows and {len(df.columns)} columns.", "success")
    return redirect(url_for("dashboard"))


@app.route("/dashboard")
def dashboard():
    try:
        df, _ = load_current_df()
        if df is None:
            return render_template("dashboard.html", profile=None)
        return render_template("dashboard.html",
                               profile=DataProfiler.generate_profile(df),
                               original_filename=session.get("original_filename", "Dataset"))
    except Exception as error:
        app.logger.exception("Dataset profiling failed")
        flash(f"Could not profile this dataset: {error}", "danger")
        return render_template("dashboard.html", profile=None)


@app.route("/data-explorer")
@dataset_required
def data_explorer():
    try:
        df, _ = load_current_df()
        total = len(df)
        pages = max(1, -(-total // PAGE_SIZE))
        page = min(max(1, request.args.get("page", 1, type=int)), pages)
        start = (page - 1) * PAGE_SIZE
        return render_template(
            "data_explorer.html", columns=list(df.columns),
            records=DataProfiler.to_records(df.iloc[start:start + PAGE_SIZE]),
            total_rows=total, page=page, pages=pages, start=start)
    except Exception:
        app.logger.exception("Data explorer failed")
        flash("Unable to display the dataset.", "danger")
        return redirect(url_for("dashboard"))


@app.route("/eda")
@dataset_required
def eda_page():
    return render_template("eda.html")


@app.route("/api/eda")
def api_eda():
    df, path = load_current_df()
    if df is None:
        return jsonify(success=False, error="No dataset uploaded."), 400
    try:
        key = (path, os.path.getmtime(path), True)
        return jsonify(success=True, data=EDA_CACHE.get_or_create(key, lambda: EDAEngine.analyze(df)))
    except Exception:
        app.logger.exception("EDA analysis failed")
        return jsonify(success=False, error="Unable to run the analysis. Check the dataset and server logs."), 500


@app.route("/ai-analyst")
@dataset_required
def ai_analyst_page():
    df, _ = load_current_df()
    return render_template("ai_analyst.html", suggestions=build_suggestions(df))


@app.route("/api/chat", methods=["POST"])
def ai_analyst_chat():
    df, _ = load_current_df()
    if df is None:
        return jsonify(success=False, error="Upload a dataset first."), 400

    data = request.get_json(silent=True) or {}
    question = data.get("question", "")
    history = data.get("history", [])

    if not isinstance(question, str) or not question.strip():
        return jsonify(success=False, error="Enter a question."), 400
    if len(question) > 2000:
        return jsonify(success=False, error="Question is too long (2,000 characters maximum)."), 400
    if not isinstance(history, list):
        history = []

    try:
        result = LLMService.ask_question(df=df, question=question.strip(),
                                         history=history, output_store={})
        return jsonify(success=True, **result)
    except LLMConfigError as error:
        return jsonify(success=False, error=str(error)), 503
    except Exception:
        app.logger.exception("AI Analyst request failed")
        return jsonify(success=False,
                       error="The analysis could not be completed. Check your API key, model name and server logs."), 500


@app.route("/reports")
@dataset_required
def reports_page():
    df, path = load_current_df()
    eda = EDA_CACHE.get_or_create((path, os.path.getmtime(path), False),
                                  lambda: EDAEngine.analyze(df, include_charts=False))
    return render_template("reports.html", profile=DataProfiler.generate_profile(df), eda=eda,
                           original_filename=session.get("original_filename", "Dataset"),
                           generated_at=datetime.now().strftime("%d %b %Y, %H:%M"))


@app.route("/download/cleaned.csv")
@dataset_required
def download_cleaned():
    df, _ = load_current_df()
    cleaned, _removed = DataPreprocessor.remove_duplicates(df)
    base = os.path.splitext(session.get("original_filename", "dataset"))[0]
    return Response(cleaned.to_csv(index=False), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{base}_cleaned.csv"'})


@app.route("/clear-dataset", methods=["POST"])
def clear_dataset():
    path = get_current_dataset()[1]
    if path:
        remove_file(path)
    session.pop("dataset_filename", None)
    session.pop("original_filename", None)
    flash("Dataset removed.", "success")
    return redirect(url_for("home"))


# -------------------------------------------------------- error handlers

@app.errorhandler(RequestEntityTooLarge)
def handle_large_file(error):
    flash("That file is larger than the 20 MB limit.", "danger")
    return redirect(url_for("home"))


@app.errorhandler(CSRFError)
def handle_csrf(error):
    if request.path.startswith("/api/"):
        return jsonify(success=False, error="Your session expired. Refresh the page and try again."), 400
    flash("Your session expired. Please try again.", "warning")
    return redirect(url_for("home"))


@app.errorhandler(404)
def page_not_found(error):
    if request.path.startswith("/api/"):
        return jsonify(success=False, error="Not found."), 404
    return render_template("index.html"), 404


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=Config.DEBUG)
