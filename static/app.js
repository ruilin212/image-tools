// 图片工具合集 — 前端逻辑
// 所有图片处理都走后端 /api/process（Pillow），前端只负责上传、预览与下载。
// 历史记录、元数据、预设均由后端提供。
const drop = document.getElementById('drop');
const fileInput = document.getElementById('fileInput');
const thumbsEl = document.getElementById('thumbs');
const countNote = document.getElementById('countNote');
const collageList = document.getElementById('collageList');
const metaCard = document.getElementById('metaCard');
const metaInfo = document.getElementById('metaInfo');
let items = []; // {file, url, name}
let active = 0;

function fmt(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / 1024 / 1024).toFixed(2) + ' MB';
}
function bindRange(id, outId, suffix) {
  const el = document.getElementById(id), out = document.getElementById(outId);
  if (el && out) el.oninput = () => { out.textContent = el.value + (suffix || ''); };
}
bindRange('cQuality', 'cQualityVal');
bindRange('wOpacity', 'wOpacityVal', '%');
bindRange('vQuality', 'vQualityVal');
bindRange('crX', 'crXVal', '%');
bindRange('crY', 'crYVal', '%');

drop.onclick = () => fileInput.click();
drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); addFiles(e.dataTransfer.files); };
fileInput.onchange = () => addFiles(fileInput.files);

document.querySelectorAll('#tabs button').forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll('#tabs button').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById('tab-' + btn.dataset.tab).classList.add('active');
  };
});

function addFiles(list) {
  const files = [...list].filter(f => f.type.startsWith('image/'));
  for (const file of files) items.push({ file, url: URL.createObjectURL(file), name: file.name });
  if (items.length) active = 0;
  renderThumbs();
  if (items.length) showMetadata(items[active]);
}

function renderThumbs() {
  thumbsEl.innerHTML = '';
  items.forEach((it, i) => {
    const d = document.createElement('div');
    d.className = 'thumb' + (i === active ? ' active' : '');
    d.innerHTML = '<img src="' + it.url + '" alt=""><div>' + it.name + '</div>';
    d.onclick = () => { active = i; renderThumbs(); showMetadata(items[active]); };
    thumbsEl.appendChild(d);
  });
  countNote.textContent = items.length ? ('已选 ' + items.length + ' 张图片，点击缩略图切换当前图片。') : '尚未选择图片。';
  collageList.innerHTML = '';
  items.forEach((it, i) => {
    const d = document.createElement('label');
    d.className = 'collage-item';
    d.innerHTML = '<input type="checkbox" class="gPick" value="' + i + '"' + (i < 4 ? ' checked' : '') + '> ' + it.name;
    collageList.appendChild(d);
  });
}

function needImage() {
  if (!items.length) { alert('请先选择图片'); return null; }
  return items[active];
}

// ---- 元数据 ----
async function showMetadata(item) {
  metaCard.hidden = false;
  metaInfo.textContent = '读取中…';
  const fd = new FormData();
  fd.append('file', item.file);
  try {
    const res = await fetch('/api/metadata', { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) { metaInfo.textContent = data.error || '读取失败'; return; }
    const exif = Object.entries(data.exif || {}).map(([k, v]) => k + '：' + v).join('；');
    metaInfo.innerHTML = '文件：' + data.filename + '（' + fmt(data.size) + '）<br>' +
      '格式：' + (data.format || '未知') + '　尺寸：' + data.width + '×' + data.height +
      '　色彩模式：' + data.mode + (exif ? '<br>EXIF：' + exif : '<br>EXIF：无');
  } catch (e) {
    metaInfo.textContent = '读取失败：' + e.message;
  }
}

// ---- 通用：调后端处理 ----
async function callProcess(operation, params, files, resultEl, previewEl, label) {
  const fd = new FormData();
  fd.append('operation', operation);
  fd.append('params', JSON.stringify(params));
  files.forEach(f => fd.append('files', f));
  resultEl.textContent = '处理中…';
  let res;
  try {
    res = await fetch('/api/process', { method: 'POST', body: fd });
  } catch (e) {
    resultEl.textContent = '请求失败：' + e.message + '（后端是否在运行？）';
    return;
  }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    resultEl.textContent = '处理失败：' + (data.error || res.statusText);
    return;
  }
  const blob = await res.blob();
  const cd = res.headers.get('Content-Disposition') || '';
  const m = cd.match(/filename="?([^"]+)"?/);
  const name = (m && m[1]) || (label + '.jpg');
  const url = URL.createObjectURL(blob);
  if (blob.type === 'application/zip') {
    resultEl.innerHTML = label + '：已打包 ' + files.length + ' 张图片为 ZIP（' + fmt(blob.size) + '），开始下载。';
  } else {
    const orig = files[0] && items.find(it => it.file === files[0]);
    const saved = orig ? Math.max(0, Math.round((1 - blob.size / orig.file.size) * 100)) : 0;
    resultEl.innerHTML = label + '：' + (orig ? fmt(orig.file.size) + ' → ' : '') + fmt(blob.size) +
      (orig ? ' <span class="save">省 ' + saved + '%</span>' : '') + '（' + name + '）';
  }
  previewEl.innerHTML = '';
  if (blob.type.startsWith('image/')) {
    const fig = document.createElement('figure');
    fig.innerHTML = '<img src="' + url + '" alt=""><figcaption>处理后</figcaption>';
    previewEl.appendChild(fig);
  }
  const btn = document.createElement('button');
  btn.textContent = '下载结果'; btn.style.marginTop = '12px';
  btn.onclick = () => { const a = document.createElement('a'); a.href = url; a.download = name; a.click(); };
  previewEl.appendChild(btn);
  loadHistory();
}

function fmtMime(sel, fallback) {
  if (sel === 'auto') {
    return ['image/jpeg', 'image/webp', 'image/png'].includes(fallback) ? fallback : 'image/jpeg';
  }
  return sel;
}

// 压缩
document.getElementById('cBtn').onclick = () => {
  const orig = needImage(); if (!orig) return;
  callProcess('compress', {
    quality: parseInt(document.getElementById('cQuality').value) || 80,
    max_size: parseInt(document.getElementById('cMax').value) || 1920,
    format: fmtMime(document.getElementById('cFormat').value, orig.file.type),
    preset: document.getElementById('cPreset').value,
  }, [orig.file], document.getElementById('cResult'), document.getElementById('cPreview'), '压缩结果');
};
document.getElementById('cBatchBtn').onclick = () => {
  if (!items.length) { alert('请先选择图片'); return; }
  callProcess('compress', {
    quality: parseInt(document.getElementById('cQuality').value) || 80,
    max_size: parseInt(document.getElementById('cMax').value) || 1920,
    format: 'image/jpeg',
    preset: document.getElementById('cPreset').value,
  }, items.map(it => it.file), document.getElementById('cResult'), document.getElementById('cPreview'), '批量压缩结果');
};

// 水印
document.getElementById('wBtn').onclick = () => {
  const orig = needImage(); if (!orig) return;
  const text = document.getElementById('wText').value.trim();
  if (!text) { alert('请先填写水印文字'); return; }
  callProcess('watermark', {
    watermark: text,
    wm_pos: document.getElementById('wPos').value,
    wm_opacity: (parseInt(document.getElementById('wOpacity').value) || 60) / 100,
    wm_size: parseInt(document.getElementById('wSize').value) || 32,
    wm_color: document.getElementById('wColor').value,
    format: orig.file.type === 'image/png' ? 'image/png' : 'image/jpeg',
    quality: 92,
  }, [orig.file], document.getElementById('wResult'), document.getElementById('wPreview'), '水印结果');
};

// 裁剪
document.getElementById('crBtn').onclick = () => {
  const orig = needImage(); if (!orig) return;
  callProcess('crop', {
    ratio: document.getElementById('crRatio').value,
    ox: (parseInt(document.getElementById('crX').value) || 50) / 100,
    oy: (parseInt(document.getElementById('crY').value) || 50) / 100,
    format: orig.file.type === 'image/png' ? 'image/png' : 'image/jpeg',
    quality: 92,
  }, [orig.file], document.getElementById('crResult'), document.getElementById('crPreview'), '裁剪结果');
};

// 格式转换
document.getElementById('vBtn').onclick = () => {
  const orig = needImage(); if (!orig) return;
  callProcess('convert', {
    format: document.getElementById('vFormat').value,
    quality: parseInt(document.getElementById('vQuality').value) || 90,
  }, [orig.file], document.getElementById('vResult'), document.getElementById('vPreview'), '转换结果');
};
document.getElementById('vAllBtn').onclick = () => {
  if (!items.length) { alert('请先选择图片'); return; }
  callProcess('convert', {
    format: document.getElementById('vFormat').value,
    quality: parseInt(document.getElementById('vQuality').value) || 90,
  }, items.map(it => it.file), document.getElementById('vResult'), document.getElementById('vPreview'), '批量转换结果');
};

// 拼图
document.getElementById('gBtn').onclick = () => {
  const picks = [...document.querySelectorAll('.gPick:checked')].map(el => items[parseInt(el.value)]).filter(Boolean);
  if (picks.length < 2 || picks.length > 4) { alert('拼图请选择 2–4 张图片'); return; }
  callProcess('collage', {
    layout: document.getElementById('gLayout').value,
    gap: parseInt(document.getElementById('gGap').value) || 0,
    bg: document.getElementById('gBg').value,
    cell: parseInt(document.getElementById('gCell').value) || 600,
  }, picks.map(it => it.file), document.getElementById('gResult'), document.getElementById('gPreview'), '拼图结果');
};

// ---- 历史记录 ----
async function loadHistory() {
  const list = document.getElementById('historyList');
  const note = document.getElementById('hNote');
  try {
    const res = await fetch('/api/history?limit=50');
    const rows = await res.json();
    if (!rows.length) { list.textContent = '暂无记录。'; note.textContent = ''; return; }
    note.textContent = '共 ' + rows.length + ' 条';
    const table = document.createElement('table');
    table.style.cssText = 'width:100%;border-collapse:collapse;font-size:13px';
    table.innerHTML = '<tr><th align="left">文件名</th><th>操作</th><th>原大小</th><th>处理后</th><th>格式</th><th>尺寸</th><th>时间</th><th></th></tr>';
    rows.forEach(r => {
      const tr = document.createElement('tr');
      tr.innerHTML = '<td>' + r.filename + '</td><td>' + r.operation + '</td><td>' + fmt(r.original_size) +
        '</td><td>' + fmt(r.processed_size) + '</td><td>' + (r.format || '') + '</td><td>' +
        (r.width ? r.width + '×' + r.height : '') + '</td><td>' + (r.created_at || '').slice(0, 19).replace('T', ' ') + '</td>';
      const td = document.createElement('td');
      const del = document.createElement('button');
      del.textContent = '删除'; del.className = 'secondary'; del.style.padding = '4px 10px';
      del.onclick = async () => {
        await fetch('/api/history/' + r.id, { method: 'DELETE' });
        loadHistory();
      };
      td.appendChild(del); tr.appendChild(td);
      table.appendChild(tr);
    });
    list.innerHTML = '';
    list.appendChild(table);
  } catch (e) {
    list.textContent = '历史加载失败：' + e.message;
  }
}
document.getElementById('hRefreshBtn').onclick = loadHistory;
document.getElementById('hCsvBtn').onclick = () => { window.location = '/api/history.csv'; };
loadHistory();
