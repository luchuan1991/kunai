/* 数据作图卡片：分组拟合曲线散点图
 *
 * 数据：X / Y / group 三列。按组着色画散点，二次多项式拟合曲线。
 * 只在这个卡片页里渲染，不进 插图排版。
 */
'use strict';

(function () {
  if (typeof Pages === 'undefined') return;

  const SAMPLE = [
    'MSC\tMyeloid\tgroup',
    '0.30\t0.06\tA', '0.80\t0.36\tA', '1.30\t0.47\tA', '2.90\t1.29\tA',
    '4.10\t2.40\tB', '6.20\t2.70\tB', '8.00\t2.70\tB', '11.10\t1.90\tB',
  ].join('\n');
  const state = { text: SAMPLE, title: '分组拟合曲线散点图', ps: 3, lw: 1.8 };

  function parse(text) {
    const lines = String(text || '').trim().split(/\r?\n/).filter((l) => l.trim() && !l.startsWith('##'));
    if (lines.length < 3) return null;
    const sep = lines[0].indexOf('\t') >= 0 ? '\t' : (lines[0].indexOf(',') >= 0 ? ',' : /\s+/);
    const cells = lines.map((l) => l.split(sep).map((s) => s.trim().replace(/^"|"$/g, '')));
    const header = cells[0];
    const rows = [];
    cells.slice(1).forEach((r) => {
      const x = Number(r[0]), y = Number(r[1]);
      if (Number.isFinite(x) && Number.isFinite(y)) rows.push([x, y, r[2] || 'All']);
    });
    return rows.length ? { header, rows } : null;
  }

  function download(name, blob) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 800);
  }

  Pages.tool_fitscatter = function (view, chart) {
    setTitle('分组拟合曲线散点图', '<a href="#/">概览</a> / <a href="#/figures">数据作图</a> / 分组拟合曲线散点图', 'figures');
    view.innerHTML = ''
      + '<div class="card tight qf-head"><div class="row spread" style="gap:16px">'
      + '  <div><b style="font-size:14px">分组拟合曲线散点图</b>'
      + '    <div class="sub">散点=原始数据；曲线=二次多项式拟合，按分组着色</div></div>'
      + '  <span class="badge">' + esc(chart && chart.badge || '') + '</span>'
      + '</div></div>'
      + '<div class="qf-wrap">'
      + '  <aside class="card qf-side">'
      + '    <div class="qf-sec"><div class="qf-h">数据</div>'
      + '      <textarea id="fs-data" class="qf-ta" spellcheck="false"></textarea>'
      + '      <div class="row" style="gap:8px;margin-top:8px">'
      + '        <button class="btn sm" id="fs-file">上传 Excel / CSV</button>'
      + '        <button class="btn sm ghost" id="fs-sample">示例数据</button>'
      + '        <input id="fs-fileinput" type="file" accept=".xlsx,.xls,.csv,.tsv,.txt" hidden>'
      + '      </div>'
      + '      <div class="d-note">第一列 X、第二列 Y、第三列分组；分组可为文字。</div>'
      + '    </div>'
      + '    <div class="qf-sec"><div class="qf-h">参数</div>'
      + '      <label class="qf-fl">标题<input id="fs-title" type="text" value="' + esc(state.title) + '"></label>'
      + '      <div class="qf-grid2">'
      + '        <label class="qf-fl">点大小<input id="fs-ps" type="number" min="1" max="12" step="0.5" value="' + state.ps + '"></label>'
      + '        <label class="qf-fl">线宽<input id="fs-lw" type="number" min="0.5" max="8" step="0.5" value="' + state.lw + '"></label>'
      + '      </div>'
      + '    </div>'
      + '    <div class="qf-sec"><div class="qf-h">导出</div>'
      + '      <div class="row" style="gap:8px">'
      + '        <button class="btn sm" id="fs-svg">下载 SVG</button>'
      + '        <button class="btn sm" id="fs-png">下载 PNG</button>'
      + '      </div>'
      + '    </div>'
      + '  </aside>'
      + '  <section class="card qf-preview"><div class="qf-prev" id="fs-prev"></div>'
      + '    <div class="qf-note" id="fs-note"></div></section>'
      + '</div>';

    const ta = view.querySelector('#fs-data');
    ta.value = state.text;
    const prev = view.querySelector('#fs-prev');
    const note = view.querySelector('#fs-note');
    let last = null;

    /* 示例数据放在 static/tools/fitscatter/demo1.csv（144 例 / 3 组）：
     * 内置 SAMPLE 只有 8 行，画出来是几根稀疏的折线，看不出拟合形状。
     * 首屏先用 SAMPLE 出图避免空白，取到文件后静默替换。 */
    let demoText = null;
    const loadDemo = async () => {
      if (!demoText) {
        try {
          const txt = await (await fetch('/static/tools/fitscatter/demo1.csv', { cache: 'no-store' })).text();
          demoText = txt.replace(/^\ufeff/, '').replace(/\r/g, '');
        } catch (err) {
          demoText = SAMPLE;
        }
      }
      if (!view.querySelector('#fs-title')) return;   /* 异步返回时可能已切到别的卡片 */
      ta.value = demoText;
      paint();
    };

    const paint = () => {
      state.text = ta.value;
      state.title = view.querySelector('#fs-title').value.trim() || '分组拟合曲线散点图';
      state.ps = Math.max(1, parseFloat(view.querySelector('#fs-ps').value) || 3);
      state.lw = Math.max(0.5, parseFloat(view.querySelector('#fs-lw').value) || 1.8);
      const t = parse(ta.value);
      if (!t) {
        prev.innerHTML = '<div class="d-libnone">数据解析不出来：至少 3 列、首行表头、前两列数值。</div>';
        note.textContent = '';
        last = null;
        return;
      }
      const chartObj = {
        id: 'fs', type: 'chart', chart: 'fit', x: 24, y: 18, w: 760, h: 500,
        rows: t.rows, header: t.header, title: state.title,
        pointSize: state.ps, lineWidth: state.lw, stroke: '#333f4f',
      };
      const svg = DrawCore.sceneToSvg({ canvas: { w: 808, h: 536, bg: '#ffffff' }, objects: [chartObj] });
      last = svg;
      prev.innerHTML = '<img alt="分组拟合曲线散点图" src="data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg) + '">';
      const groups = {};
      t.rows.forEach((r) => { groups[r[2]] = (groups[r[2]] || 0) + 1; });
      note.textContent = t.rows.length + ' 个点 · ' + Object.keys(groups).map((g) => g + ' ' + groups[g]).join(' / ');
    };

    let timer = null;
    ta.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(paint, 250); });
    ['#fs-title', '#fs-ps', '#fs-lw'].forEach((s) => {
      view.querySelector(s).addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(paint, 200); });
    });
    view.querySelector('#fs-sample').onclick = loadDemo;
    view.querySelector('#fs-file').onclick = () => view.querySelector('#fs-fileinput').click();
    view.querySelector('#fs-fileinput').onchange = async (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      try {
        if (/\.(xlsx|xls)$/i.test(f.name)) {
          const fd = new FormData();
          fd.append('file', f);
          const res = await fetch('/api/draw/table', { method: 'POST', body: fd });
          const d = await res.json();
          if (!res.ok || d.ok === false) throw new Error(d.detail || d.error || '读取失败');
          ta.value = [d.header.join('\t')].concat((d.rows || []).map((r) => r.join('\t'))).join('\n');
        } else {
          ta.value = await f.text();
        }
        paint();
        toast('已读取：' + f.name);
      } catch (err) { toast('表格读取失败：' + err.message, true); }
      e.target.value = '';
    };
    view.querySelector('#fs-svg').onclick = () => {
      if (!last) return;
      download('分组拟合曲线散点图.svg', new Blob([last], { type: 'image/svg+xml;charset=utf-8' }));
    };
    view.querySelector('#fs-png').onclick = () => {
      if (!last) return;
      const img = new Image();
      img.onload = () => {
        const cv = document.createElement('canvas');
        cv.width = 1616; cv.height = 1072;
        const cx = cv.getContext('2d');
        cx.fillStyle = '#fff'; cx.fillRect(0, 0, cv.width, cv.height);
        cx.drawImage(img, 0, 0, cv.width, cv.height);
        cv.toBlob((b) => { if (b) download('分组拟合曲线散点图.png', b); }, 'image/png');
      };
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(last);
    };
    paint();
    loadDemo();
  };
})();
