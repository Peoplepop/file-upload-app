import os
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, send_from_directory
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50 MB

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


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
    return render_template("index.html", files=get_file_list())


@app.route("/upload", methods=["POST"])
def upload():
    uploaded_files = request.files.getlist("file")
    for f in uploaded_files:
        if f and f.filename:
            filename = secure_filename(f.filename)
            if filename:
                f.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
    return redirect(url_for("index"))


@app.route("/uploads/<path:filename>")
def download(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename, as_attachment=True)


@app.route("/delete/<path:filename>", methods=["POST"])
def delete(filename):
    filename = os.path.basename(filename)
    path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    if os.path.isfile(path):
        os.remove(path)
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
