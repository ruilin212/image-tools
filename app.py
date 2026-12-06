"""图片工具合集 — Flask 后端 + SQLite 历史记录。

处理方式：服务端处理（Pillow）。浏览器上传原图到 /api/process，
后端压缩 / 加水印 / 裁剪 / 转换 / 拼图后返回结果图，
并把每条处理记录写入 SQLite（data/history.db）。

运行：
    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python app.py        # http://127.0.0.1:5000
测试：
    .venv/bin/python -m pytest tests/ -q
"""
import csv
import io
import os
import sqlite3
import zipfile
from datetime import datetime, timezone

from flask import Flask, g, jsonify, request, send_file, send_from_directory
from PIL import Image, ImageDraw, ImageFont, ImageOps

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.environ.get("IMAGE_TOOLS_DB", os.path.join(DATA_DIR, "history.db"))
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 单次请求最多 100 MB

# 社交媒体尺寸预设：名字 -> (宽, 高)，高为 None 表示只限最长边
PRESETS = {
    "none": {"label": "不使用预设", "width": None, "height": None},
    "wechat_avatar": {"label": "微信头像 640×640", "width": 640, "height": 640},
    "xiaohongshu": {"label": "小红书封面 1080×1440", "width": 1080, "height": 1440},
    "moments": {"label": "朋友圈图片 1080×1080", "width": 1080, "height": 1080},
    "x_header": {"label": "X 头图 1500×500", "width": 1500, "height": 500},
    "avatar": {"label": "通用头像 400×400", "width": 400, "height": 400},
    "wallpaper": {"label": "手机壁纸 1080×1920", "width": 1080, "height": 1920},
}


def get_db():
    if "db" not in g:
        os.makedirs(DATA_DIR, exist_ok=True)
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute(
            """CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                operation TEXT NOT NULL,
                original_size INTEGER NOT NULL,
                processed_size INTEGER NOT NULL,
                format TEXT,
                watermark TEXT,
                width INTEGER,
                height INTEGER,
                created_at TEXT NOT NULL
            )"""
        )
        g.db.commit()
    return g.db


def init_db():
    get_db()


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def record_history(filename, operation, original_size, processed_size,
                   fmt, watermark, width, height):
    db = get_db()
    db.execute(
        "INSERT INTO history (filename, operation, original_size, processed_size,"
        " format, watermark, width, height, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (filename, operation, original_size, processed_size, fmt, watermark,
         width, height, datetime.now(timezone.utc).isoformat()),
    )
    db.commit()


def load_image(file_storage):
    """读取上传文件为 Pillow 图像（自动按 EXIF 旋转），返回 (img, raw_bytes)。"""
    raw = file_storage.read()
    img = Image.open(io.BytesIO(raw))
    fmt = img.format  # exif_transpose 会丢掉 format，先保存
    img = ImageOps.exif_transpose(img)
    img.format = fmt
    return img, raw


def ext_for(fmt):
    return {"JPEG": "jpg", "WEBP": "webp", "PNG": "png"}.get(fmt, "jpg")


def mime_for(fmt):
    return {"JPEG": "image/jpeg", "WEBP": "image/webp",
            "PNG": "image/png"}.get(fmt, "image/jpeg")


def save_image(img, fmt, quality):
    """把图像编码为字节。JPEG/WebP 用 quality，PNG 忽略 quality。"""
    if fmt == "JPEG" and img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    kw = {"format": fmt}
    if fmt in ("JPEG", "WEBP"):
        kw["quality"] = max(1, min(100, quality))
    img.save(buf, **kw)
    return buf.getvalue()


def parse_params():
    try:
        import json
        return json.loads(request.form.get("params", "{}"))
    except Exception:
        return {}


def resize_max_edge(img, max_size):
    if max_size and max(img.size) > max_size:
        img = img.copy()
        img.thumbnail((max_size, max_size), Image.LANCZOS)
    return img


def apply_preset(img, preset_key):
    """预设：按目标宽高居中裁剪后缩放到目标尺寸；返回处理后的图。"""
    p = PRESETS.get(preset_key)
    if not p or not p["width"]:
        return img
    tw, th = p["width"], p["height"]
    w, h = img.size
    target = tw / th
    if w / h > target:
        ch, cw = h, round(h * target)
    else:
        cw, ch = w, round(w / target)
    x, y = (w - cw) // 2, (h - ch) // 2
    img = img.crop((x, y, x + cw, y + ch))
    return img.resize((tw, th), Image.LANCZOS)


def draw_watermark(img, text, pos="br", opacity=0.6, size=32, color="#ffffff"):
    if not text:
        return img
    base = img.convert("RGBA") if img.mode != "RGBA" else img.copy()
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    try:
        font = ImageFont.truetype(FONT_PATH, size)
    except Exception:
        font = ImageFont.load_default()
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad = 16
    x, y = base.width - tw - pad, base.height - th - pad
    if pos == "bl":
        x, y = pad, base.height - th - pad
    elif pos == "tr":
        x, y = base.width - tw - pad, pad
    elif pos == "tl":
        x, y = pad, pad
    elif pos == "center":
        x, y = (base.width - tw) // 2, (base.height - th) // 2
    alpha = max(0, min(255, round(opacity * 255)))
    rgb = tuple(int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    d.text((x, y), text, font=font, fill=rgb + (alpha,))
    out = Image.alpha_composite(base, overlay)
    return out.convert("RGB") if img.mode != "RGBA" else out


def crop_to_ratio(img, ratio, ox=0.5, oy=0.5):
    if ratio == "free":
        return img
    a, b = (int(v) for v in ratio.split(":"))
    target = a / b
    w, h = img.size
    if w / h > target:
        ch, cw = h, round(h * target)
    else:
        cw, ch = w, round(w / target)
    sx = round((w - cw) * max(0.0, min(1.0, ox)))
    sy = round((h - ch) * max(0.0, min(1.0, oy)))
    return img.crop((sx, sy, sx + cw, sy + ch))


def normalize_format(fmt):
    """接受 "PNG" 或 "image/png" 两种写法，统一成 Pillow 用的短名。"""
    if not fmt:
        return "JPEG"
    fmt = fmt.strip().upper()
    if fmt.startswith("IMAGE/"):
        fmt = fmt[6:]
    if fmt == "JPG":
        fmt = "JPEG"
    return fmt if fmt in ("JPEG", "WEBP", "PNG") else "JPEG"


def process_one(img, operation, params):
    """对单张图执行一种操作，返回 (bytes, format, width, height)。"""
    fmt = normalize_format(params.get("format"))
    quality = int(params.get("quality", 85))

    if operation == "compress":
        img = resize_max_edge(img, int(params.get("max_size", 1920)))
        img = apply_preset(img, params.get("preset", "none"))
        if params.get("watermark"):
            img = draw_watermark(img, params["watermark"],
                                 params.get("wm_pos", "br"),
                                 float(params.get("wm_opacity", 0.6)),
                                 int(params.get("wm_size", 32)),
                                 params.get("wm_color", "#ffffff"))
    elif operation == "watermark":
        img = draw_watermark(img, params.get("watermark", ""),
                             params.get("wm_pos", "br"),
                             float(params.get("wm_opacity", 0.6)),
                             int(params.get("wm_size", 32)),
                             params.get("wm_color", "#ffffff"))
    elif operation == "crop":
        img = crop_to_ratio(img, params.get("ratio", "free"),
                            float(params.get("ox", 0.5)),
                            float(params.get("oy", 0.5)))
    elif operation == "convert":
        pass  # 只改格式
    else:
        raise ValueError(f"未知操作: {operation}")
    out = save_image(img, fmt, quality)
    return out, fmt, img.width, img.height


def make_collage(images, layout="grid", gap=8, bg="#ffffff", cell=600):
    n = len(images)
    cols, rows = 2, 2
    if layout == "h":
        cols, rows = n, 1
    elif layout == "v":
        cols, rows = 1, n
    elif n == 2:
        cols, rows = 2, 1
    elif n == 3:
        cols, rows = 2, 2
    width = cols * cell + gap * (cols + 1)
    height = rows * cell + gap * (rows + 1)
    canvas = Image.new("RGB", (width, height), bg)
    for i, img in enumerate(images):
        col, row = i % cols, i // cols
        x = gap + col * (cell + gap)
        y = gap + row * (cell + gap)
        thumb = img.copy()
        thumb.thumbnail((cell, cell), Image.LANCZOS)
        canvas.paste(thumb, (x + (cell - thumb.width) // 2,
                             y + (cell - thumb.height) // 2))
    return canvas


# ---------------- 路由 ----------------

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/api/presets")
def presets():
    return jsonify({k: v["label"] for k, v in PRESETS.items()})


@app.route("/api/metadata", methods=["POST"])
def metadata():
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "请上传图片文件"}), 400
    try:
        img, raw = load_image(f)
    except Exception as e:
        return jsonify({"error": f"无法读取图片: {e}"}), 400
    exif = {}
    try:
        raw_exif = img.getexif()
        tags = {271: "相机品牌", 272: "相机型号", 306: "拍摄时间",
                274: "方向", 282: "X 分辨率", 283: "Y 分辨率"}
        for tag_id, label in tags.items():
            if tag_id in raw_exif:
                exif[label] = str(raw_exif[tag_id])
    except Exception:
        pass
    return jsonify({
        "filename": f.filename,
        "format": img.format,
        "width": img.width,
        "height": img.height,
        "mode": img.mode,
        "size": len(raw),
        "exif": exif,
    })


@app.route("/api/process", methods=["POST"])
def process():
    operation = request.form.get("operation", "compress")
    params = parse_params()
    files = request.files.getlist("files")
    if not files:
        return jsonify({"error": "请上传至少一张图片"}), 400

    if operation == "collage":
        if not 2 <= len(files) <= 4:
            return jsonify({"error": "拼图需要 2–4 张图片"}), 400
        try:
            loaded = [load_image(f) for f in files]
            images = [img for img, _ in loaded]
            total = sum(len(raw) for _, raw in loaded)
            canvas = make_collage(images, params.get("layout", "grid"),
                                  int(params.get("gap", 8)),
                                  params.get("bg", "#ffffff"),
                                  int(params.get("cell", 600)))
            out = save_image(canvas, "JPEG", 92)
        except Exception as e:
            return jsonify({"error": f"拼图失败: {e}"}), 400
        total = 0
        record_history("collage.jpg", "collage", total, len(out), "JPEG", "",
                       canvas.width, canvas.height)
        return send_file(io.BytesIO(out), mimetype="image/jpeg",
                         as_attachment=True, download_name="collage.jpg")

    results = []
    for f in files:
        try:
            img, raw = load_image(f)
        except Exception as e:
            return jsonify({"error": f"无法读取 {f.filename}: {e}"}), 400
        try:
            out, fmt, w, h = process_one(img, operation, params)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except Exception as e:
            return jsonify({"error": f"处理失败: {e}"}), 500
        record_history(f.filename, operation, len(raw), len(out), fmt,
                       params.get("watermark", ""), w, h)
        results.append((f.filename, out, fmt))

    if len(results) == 1:
        name, out, fmt = results[0]
        stem = os.path.splitext(name)[0]
        return send_file(io.BytesIO(out), mimetype=mime_for(fmt),
                         as_attachment=True,
                         download_name=f"{stem}-{operation}.{ext_for(fmt)}")

    # 批量：打包成 zip 返回
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, out, fmt in results:
            stem = os.path.splitext(name)[0]
            z.writestr(f"{stem}-{operation}.{ext_for(fmt)}", out)
    buf.seek(0)
    return send_file(buf, mimetype="application/zip",
                     as_attachment=True, download_name=f"{operation}-batch.zip")


@app.route("/api/history")
def history():
    limit = min(int(request.args.get("limit", 100)), 500)
    db = get_db()
    rows = db.execute(
        "SELECT * FROM history ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/history.csv")
def history_csv():
    db = get_db()
    rows = db.execute("SELECT * FROM history ORDER BY id DESC").fetchall()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "文件名", "操作", "原大小(B)", "处理后大小(B)",
                "格式", "水印", "宽", "高", "时间"])
    w.writerows([tuple(r) for r in rows])
    return send_file(io.BytesIO(buf.getvalue().encode("utf-8-sig")),
                     mimetype="text/csv", as_attachment=True,
                     download_name="history.csv")


@app.route("/api/history/<int:row_id>", methods=["DELETE"])
def delete_history(row_id):
    db = get_db()
    cur = db.execute("DELETE FROM history WHERE id = ?", (row_id,))
    db.commit()
    if cur.rowcount == 0:
        return jsonify({"error": "记录不存在"}), 404
    return jsonify({"deleted": row_id})


if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)
