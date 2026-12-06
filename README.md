# 图片工具合集

图片处理全栈小应用：压缩、水印、裁剪、格式转换、拼图，带后端与数据库。

## 技术栈

- **后端**：Python 3 + Flask + Pillow（服务端处理图片）+ SQLite（标准库 `sqlite3`，无需额外数据库服务）
- **前端**：HTML + CSS + 原生 JavaScript（`static/`），无框架
- **测试**：pytest + Flask test client（`tests/`）

## 功能

- **压缩**：画质滑块、最长边限制、输出格式（JPEG / WebP / PNG），显示压缩前后大小和节省比例；支持批量压缩全部图片（打包 ZIP 下载）
- **水印**：自定义文字、位置（四角 / 中间）、不透明度、字号、颜色
- **裁剪**：按比例裁剪（自由 / 1:1 / 4:3 / 3:4 / 16:9 / 9:16），水平、垂直偏移可调
- **格式转换**：JPEG / WebP / PNG 互转，可单张转换，也可批量转换全部图片
- **拼图**：2–4 张图片拼成一张，支持网格、横向、纵向布局，间距、背景色、单张宽度可调
- **社交媒体尺寸预设**：微信头像 640×640、小红书封面 1080×1440、朋友圈 1080×1080、X 头图 1500×500、通用头像 400×400、手机壁纸 1080×1920
- **图片元数据**：上传后显示格式、尺寸、色彩模式与 EXIF 信息（相机品牌 / 型号 / 拍摄时间等，如有）
- **处理历史**：每次处理自动记入 SQLite（文件名、操作、原大小、处理后大小、格式、水印、尺寸、时间），前端可查看、删除单条、下载 CSV
- **批量任务**：多图同种操作一次提交，批量压缩 / 转换打包成 ZIP 返回
- 支持拖入 / 多选图片，点击缩略图切换当前图片

## 处理方式

图片处理在**服务端**完成（Pillow），不再是纯前端：浏览器把原图上传到本机 Flask 服务，服务端处理后返回结果图并记录历史。图片不会发到任何第三方服务。

## 运行

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
# 打开 http://127.0.0.1:5000
```

数据库文件在 `data/history.db`，首次运行时自动创建（已加入 `.gitignore`，不会提交）。

## 测试

```bash
.venv/bin/pip install pytest
.venv/bin/python -m pytest tests/ -q
```

## API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 前端页面 |
| GET | `/api/health` | 健康检查 |
| GET | `/api/presets` | 预设尺寸列表 |
| POST | `/api/metadata` | 上传一张图，返回格式 / 尺寸 / EXIF |
| POST | `/api/process` | 处理图片（`operation` + `params` JSON + `files`），单张返回图片、多张返回 ZIP |
| GET | `/api/history?limit=100` | 处理历史（倒序） |
| GET | `/api/history.csv` | 历史导出 CSV |
| DELETE | `/api/history/<id>` | 删除一条历史 |

## 项目结构

```
app.py              # Flask 后端：路由、Pillow 处理、SQLite 历史
requirements.txt    # Flask、Pillow
static/
  index.html        # 页面结构
  style.css         # 样式
  app.js            # 前端逻辑（调用后端 API）
data/               # SQLite 数据库（gitignored）
tests/
  test_app.py       # Flask test client 测试
```

## 隐私

图片只上传到你自己运行的本机服务，不会发到第三方；处理记录只保存在本地 `data/history.db`。

## 作者

Terry — X: [@skyxxzam](https://x.com/skyxxzam) — skyxxzam@gmail.com
