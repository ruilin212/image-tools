"""Flask test-client tests for image-tools (no server needed)."""
import io
import json
import os
import sys

import pytest
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as app_module


@pytest.fixture()
def client(tmp_path):
    app_module.DB_PATH = str(tmp_path / "test.db")
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as c:
        yield c


def make_image(fmt="JPEG", size=(800, 600), color=(200, 30, 30)):
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    buf.seek(0)
    return buf


def test_index_serves(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "图片工具合集" in r.get_data(as_text=True)


def test_health_and_presets(client):
    assert client.get("/api/health").get_json() == {"status": "ok"}
    presets = client.get("/api/presets").get_json()
    assert "wechat_avatar" in presets
    assert "xiaohongshu" in presets


def test_metadata(client):
    r = client.post("/api/metadata", data={"file": (make_image(), "test.jpg")},
                    content_type="multipart/form-data")
    assert r.status_code == 200
    d = r.get_json()
    assert d["width"] == 800 and d["height"] == 600
    assert d["format"] == "JPEG"


def test_metadata_rejects_non_image(client):
    r = client.post("/api/metadata",
                    data={"file": (io.BytesIO(b"not an image"), "x.txt")},
                    content_type="multipart/form-data")
    assert r.status_code == 400


def test_compress_records_history(client):
    r = client.post("/api/process",
                    data={"operation": "compress",
                          "params": json.dumps({"quality": 70, "max_size": 400,
                                                "format": "image/jpeg"}),
                          "files": (make_image(), "photo.jpg")},
                    content_type="multipart/form-data")
    assert r.status_code == 200
    assert r.mimetype == "image/jpeg"
    out = Image.open(io.BytesIO(r.data))
    assert max(out.size) <= 400

    rows = client.get("/api/history").get_json()
    assert len(rows) == 1
    assert rows[0]["filename"] == "photo.jpg"
    assert rows[0]["operation"] == "compress"
    assert rows[0]["processed_size"] == len(r.data)
    assert rows[0]["width"] == 400


def test_watermark_and_convert(client):
    r = client.post("/api/process",
                    data={"operation": "watermark",
                          "params": json.dumps({"watermark": "Terry",
                                                "wm_pos": "br", "wm_opacity": 0.6,
                                                "wm_size": 24, "wm_color": "#ffffff",
                                                "format": "image/jpeg", "quality": 90}),
                          "files": (make_image(), "pic.jpg")},
                    content_type="multipart/form-data")
    assert r.status_code == 200

    r = client.post("/api/process",
                    data={"operation": "convert",
                          "params": json.dumps({"format": "image/png"}),
                          "files": (make_image(), "pic.jpg")},
                    content_type="multipart/form-data")
    assert r.status_code == 200
    assert r.mimetype == "image/png"


def test_collage_and_batch_zip(client):
    files = [make_image(size=(400, 300), color=(i * 60, 30, 30))
             for i in range(2)]
    r = client.post("/api/process",
                    data={"operation": "collage",
                          "params": json.dumps({"layout": "h", "gap": 4, "cell": 200}),
                          "files": [(f, f"img{i}.jpg") for i, f in enumerate(files)]},
                    content_type="multipart/form-data")
    assert r.status_code == 200
    assert Image.open(io.BytesIO(r.data)).size[0] > 200

    files = [make_image() for _ in range(2)]
    r = client.post("/api/process",
                    data={"operation": "compress",
                          "params": json.dumps({"quality": 80, "max_size": 800,
                                                "format": "image/jpeg"}),
                          "files": [(f, f"b{i}.jpg") for i, f in enumerate(files)]},
                    content_type="multipart/form-data")
    assert r.status_code == 200
    assert r.mimetype == "application/zip"


def test_history_csv_and_delete(client):
    client.post("/api/process",
                data={"operation": "convert",
                      "params": json.dumps({"format": "image/png"}),
                      "files": (make_image(), "a.jpg")},
                content_type="multipart/form-data")
    csv_r = client.get("/api/history.csv")
    assert csv_r.status_code == 200
    assert "a.jpg" in csv_r.get_data(as_text=True)

    row_id = client.get("/api/history").get_json()[0]["id"]
    assert client.delete(f"/api/history/{row_id}").status_code == 200
    assert client.get("/api/history").get_json() == []
    assert client.delete("/api/history/9999").status_code == 404


def test_process_requires_file(client):
    r = client.post("/api/process", data={"operation": "compress"},
                    content_type="multipart/form-data")
    assert r.status_code == 400
