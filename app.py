import logging
import os
import re
from datetime import datetime
from logging.handlers import RotatingFileHandler

from flask import Flask, render_template, request, redirect, url_for, send_from_directory, flash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
MAX_FILE_SIZE = 10 * 1024 * 1024  # 單檔上限 10 MB
MAX_FILES = 5  # 一次最多上傳 5 個檔案
MAX_CONTENT_LENGTH = MAX_FILE_SIZE * MAX_FILES
ALLOWED_EXTENSIONS = {
    ".txt",
    ".zip", ".rar", ".7z", ".tar", ".gz",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".pdf",
}

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-secret-change-me")

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

LOG_FILE = os.path.join(BASE_DIR, "app.log")
logger = logging.getLogger("file_upload_app")
logger.setLevel(logging.INFO)
_handler = RotatingFileHandler(LOG_FILE, maxBytes=1 * 1024 * 1024, backupCount=3, encoding="utf-8")
_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger.addHandler(_handler)

LOG_LINE_RE = re.compile(r"^(?P<time>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) \[(?P<level>\w+)\] (?P<message>.*)$")
MAX_LOG_ENTRIES = 300


def read_log_entries(limit=MAX_LOG_ENTRIES):
    if not os.path.isfile(LOG_FILE):
        return []
    with open(LOG_FILE, "r", encoding="utf-8") as fp:
        lines = fp.readlines()[-limit:]
    entries = []
    for line in lines:
        line = line.rstrip("\n")
        if not line:
            continue
        m = LOG_LINE_RE.match(line)
        entries.append(m.groupdict() if m else {"time": "", "level": "", "message": line})
    entries.reverse()
    return entries


def get_file_size(file_storage):
    file_storage.stream.seek(0, os.SEEK_END)
    size = file_storage.stream.tell()
    file_storage.stream.seek(0)
    return size


def get_file_list():
    files = []
    for name in os.listdir(app.config["UPLOAD_FOLDER"]):
        path = os.path.join(app.config["UPLOAD_FOLDER"], name)
        if os.path.isfile(path):
            stat = os.stat(path)
            files.append({
                "name": name,
                "size": stat.st_size,
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            })
    files.sort(key=lambda f: f["modified"], reverse=True)
    return files


@app.route("/")
def index():
    return render_template(
        "index.html",
        files=get_file_list(),
        max_file_size_mb=MAX_FILE_SIZE // (1024 * 1024),
        max_files=MAX_FILES,
        max_file_size_bytes=MAX_FILE_SIZE,
        allowed_extensions=", ".join(sorted(ALLOWED_EXTENSIONS)),
        allowed_extensions_list=sorted(ALLOWED_EXTENSIONS),
        active_tab="files",
    )


@app.route("/logs")
def logs():
    return render_template("logs.html", log_entries=read_log_entries(), active_tab="logs")


@app.route("/upload", methods=["POST"])
def upload():
    uploaded_files = [f for f in request.files.getlist("file") if f and f.filename]

    if len(uploaded_files) > MAX_FILES:
        logger.warning("REJECT too many files (%d) from %s", len(uploaded_files), request.remote_addr)
        flash(f"一次最多只能上傳 {MAX_FILES} 個檔案（你選了 {len(uploaded_files)} 個）")
        return redirect(url_for("index"))

    for f in uploaded_files:
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            logger.warning("REJECT extension '%s' file=%s from %s", ext, f.filename, request.remote_addr)
            flash(f"「{f.filename}」不支援的副檔名，已略過")
            continue
        size = get_file_size(f)
        if size > MAX_FILE_SIZE:
            logger.warning("REJECT oversized (%d bytes) file=%s from %s", size, f.filename, request.remote_addr)
            flash(f"「{f.filename}」超過單檔 {MAX_FILE_SIZE // (1024 * 1024)} MB 上限，已略過")
            continue
        filename = secure_filename(f.filename)
        if filename:
            f.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            logger.info("UPLOAD file=%s size=%d from %s", filename, size, request.remote_addr)

    return redirect(url_for("index"))


@app.errorhandler(413)
def too_large(e):
    logger.warning("REJECT request too large from %s", request.remote_addr)
    flash(f"上傳內容過大，總大小不能超過 {MAX_CONTENT_LENGTH // (1024 * 1024)} MB")
    return redirect(url_for("index"))


@app.route("/uploads/<path:filename>")
def download(filename):
    safe_name = os.path.basename(filename)
    logger.info("DOWNLOAD file=%s from %s", safe_name, request.remote_addr)
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename, as_attachment=True)


@app.route("/delete/<path:filename>", methods=["POST"])
def delete(filename):
    filename = os.path.basename(filename)
    path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    if os.path.isfile(path):
        os.remove(path)
        logger.info("DELETE file=%s from %s", filename, request.remote_addr)
    return redirect(url_for("index"))


@app.route("/delete-bulk", methods=["POST"])
def delete_bulk():
    selected = request.form.getlist("selected")
    deleted = 0
    for filename in selected:
        filename = os.path.basename(filename)
        path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        if os.path.isfile(path):
            os.remove(path)
            deleted += 1
            logger.info("DELETE (bulk) file=%s from %s", filename, request.remote_addr)
    if deleted:
        flash(f"已刪除 {deleted} 個檔案")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
