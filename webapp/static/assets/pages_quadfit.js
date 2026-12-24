/* 数据作图卡片：二次回归分析矩阵
 *
 * 数据：第 1 列样本标签，第 2/3 列两个因变量，第 4 列起为各自变量。
 * 每个自变量一格：实心圆/空心圆=两个因变量，三角=两者比值；二次拟合并给 R²、p。
 */
'use strict';

(function () {
  if (typeof Pages === 'undefined') return;

  const SAMPLE = [
    'Sample\tFL\tFW\tELAT\tLON\tMAT\tMTW\tAP\tPWQ',
    'S1\t19.9\t16.2\t34.5\t112\t18.2\t30.5\t740\t520',
    'S2\t21.2\t15.8\t35.1\t118\t17.6\t31.2\t810\t540',
    'S3\t18.7\t16.3\t32.9\t108\t18.9\t29.7\t690\t500',
    'S4\t22.4\t15.1\t36.2\t121\t17.1\t32.0\t860\t560',
    'S5\t20.1\t16.4\t34.1\t114\t18.0\t30.8\t760\t530',
    'S6\t19.3\t15.9\t33.8\t110\t18.5\t29.9\t710\t505',
    'S7\t21.8\t15.5\t35.6\t119\t17.4\t31.6\t830\t550',
    'S8\t20.6\t16.0\t34.8\t116\t17.9\t30.9\t780\t535',
    'S9\t19.6\t16.1\t33.4\t109\t18.7\t30.1\t700\t510',
    'S10\t22.0\t15.3\t35.9\t120\t17.2\t31.8\t845\t555',
    'S11\t20.9\t15.7\t34.7\t115\t17.8\t31.0\t775\t528',
    'S12\t19.1\t16.5\t33.1\t107\t18.8\t29.6\t680\t498',
  ].join('\n');

  const state = { text: SAMPLE, title: '二次回归分析', digits: 2, ps: 2.2, lw: 1.4 };

  function buildSvg() {
    const t = dParseTable(state.text);
    if (!t || (t.header || []).length < 4) return null;
    const chart = {
      id: 'qf', type: 'chart', chart: 'quad', x: 24, y: 18, w: 900, h: 560,
      rows: t.rows, header: t.header, title: state.title,
      digits: state.digits, pointSize: state.ps, lineWidth: state.lw, stroke: '#333f4f',
    };
    return { chart, svg: DrawCore.sceneToSvg({ canvas: { w: 948, h: 596, bg: '#ffffff' }, objects: [chart] }) };
  }

  function download(name, blob) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 800);
  }

  Pages.tool_quadfit = function (view, chart) {
    setTitle('二次回归分析矩阵', '<a href="#/">概览</a> / <a href="#/figures">数据作图</a> / 二次回归分析矩阵', 'figures');
    view.innerHTML = ''
      + '<div class="card tight qf-head"><div class="row spread" style="gap:16px">'
      + '  <div><b style="font-size:14px">二次回归分析矩阵</b>'
      + '    <div class="sub">实心圆 / 空心圆 = 两个因变量，三角 = 两者比值；每格给 R² 与 p</div></div>'
      + '  <span class="badge">' + esc(chart && chart.badge || '新') + '</span>'
      + '</div></div>'
      + '<div class="qf-wrap">'
      + '  <aside class="card qf-side">'
      + '    <div class="qf-sec"><div class="qf-h">数据</div>'
      + '      <textarea id="qf-data" class="qf-ta" spellcheck="false"></textarea>'
      + '      <div class="row" style="gap:8px;margin-top:8px">'
      + '        <button class="btn sm" id="qf-file">上传 Excel / CSV</button>'
      + '        <button class="btn sm ghost" id="qf-sample">示例数据</button>'
      + '        <input id="qf-fileinput" type="file" accept=".xlsx,.xls,.csv,.tsv,.txt" hidden>'
      + '      </div>'
      + '      <div class="d-note">第 1 列样本标签，第 2/3 列两个因变量，第 4 列起为各自变量。</div>'
      + '    </div>'
      + '    <div class="qf-sec"><div class="qf-h">参数</div>'
      + '      <label class="qf-fl">标题<input id="qf-title" type="text" value="' + esc(state.title) + '"></label>'
      + '      <div class="qf-grid2">'
      + '        <label class="qf-fl">保留小数位<input id="qf-dg" type="number" min="0" max="5" step="1" value="' + state.digits + '"></label>'
      + '        <label class="qf-fl">点大小<input id="qf-ps" type="number" min="1" max="8" step="0.2" value="' + state.ps + '"></label>'
      + '        <label class="qf-fl">线宽<input id="qf-lw" type="number" min="0.5" max="5" step="0.2" value="' + state.lw + '"></label>'
      + '      </div>'
      + '    </div>'
      + '    <div class="qf-sec"><div class="qf-h">导出</div>'
      + '      <div class="row" style="gap:8px;flex-wrap:wrap">'
      + '        <button class="btn sm primary" id="qf-open">在 Figure 中打开</button>'
      + '        <button class="btn sm" id="qf-svg">下载 SVG</button>'
      + '        <button class="btn sm" id="qf-png">下载 PNG</button>'
      + '      </div>'
      + '    </div>'
      + '  </aside>'
      + '  <section class="card qf-preview"><div class="qf-prev" id="qf-prev"></div>'
      + '    <div class="qf-note" id="qf-note"></div></section>'
      + '</div>';

    const ta = view.querySelector('#qf-data');
    ta.value = state.text;
    const prev = view.querySelector('#qf-prev');
    const note = view.querySelector('#qf-note');
    let last = null;

    /* 示例数据放在 static/tools/quadfit/demo1.csv（120 例 × 6 个自变量）：
     * 内置 SAMPLE 只有 12 行，R² 全在 0.1 以下，矩阵看不出层次。
     * 首屏先用 SAMPLE 出图避免空白，取到文件后静默替换。 */
    let demoText = null;
    const loadDemo = async () => {
      if (!demoText) {
        try {
          const txt = await (await fetch('/static/tools/quadfit/demo1.csv', { cache: 'no-store' })).text();
          demoText = txt.replace(/^\ufeff/, '').replace(/\r/g, '');
        } catch (err) {
          demoText = SAMPLE;
        }
      }
      if (!view.querySelector('#qf-title')) return;   /* 异步返回时可能已切到别的卡片 */
      ta.value = demoText;
      paint();
    };

    const paint = () => {
      state.text = ta.value;
      state.title = view.querySelector('#qf-title').value.trim() || '二次回归分析';
      state.digits = Math.max(0, Math.min(5, parseInt(view.querySelector('#qf-dg').value, 10) || 0));
      state.ps = Math.max(1, parseFloat(view.querySelector('#qf-ps').value) || 2.2);
      state.lw = Math.max(0.5, parseFloat(view.querySelector('#qf-lw').value) || 1.4);
      const built = buildSvg();
      last = built;
      if (!built) {
        prev.innerHTML = '<div class="d-libnone">数据解析不出来：至少需要 4 列，首行表头，第 2/3 列必须是数值。</div>';
        note.textContent = '';
        return;
      }
      prev.innerHTML = '<img alt="二次回归分析矩阵" src="data:image/svg+xml;charset=utf-8,' +
        encodeURIComponent(built.svg) + '">';
      const n = built.chart.rows.length;
      const k = Math.max(1, built.chart.header.length - 3);
      note.textContent = n + ' 个样本 · ' + k + ' 个自变量 · 每格二次拟合（R² / p 已标注）';
    };

    let timer = null;
    ta.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(paint, 250); });
    ['#qf-title', '#qf-dg', '#qf-ps', '#qf-lw'].forEach((s) => {
      view.querySelector(s).addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(paint, 200); });
    });
    view.querySelector('#qf-sample').onclick = loadDemo;
    view.querySelector('#qf-file').onclick = () => view.querySelector('#qf-fileinput').click();
    view.querySelector('#qf-fileinput').onchange = async (e) => {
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
    view.querySelector('#qf-svg').onclick = () => {
      if (!last) return;
      download('二次回归分析矩阵.svg', new Blob([last.svg], { type: 'image/svg+xml;charset=utf-8' }));
    };
    view.querySelector('#qf-png').onclick = () => {
      if (!last) return;
      const img = new Image();
      img.onload = () => {
        const cv = document.createElement('canvas');
        cv.width = 1896; cv.height = 1192;
        const cx = cv.getContext('2d');
        cx.fillStyle = '#fff'; cx.fillRect(0, 0, cv.width, cv.height);
        cx.drawImage(img, 0, 0, cv.width, cv.height);
        cv.toBlob((b) => { if (b) download('二次回归分析矩阵.png', b); }, 'image/png');
      };
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(last.svg);
    };
    view.querySelector('#qf-open').onclick = () => {
      if (!last) return;
      const doc = DrawStore.create('二次回归分析', {
        canvas: { w: 948, h: 596, bg: '#ffffff' },
        objects: [Object.assign({}, last.chart, { id: DrawCore.uid() })],
      });
      location.hash = '#/figlab/e/' + doc.id;
    };

    paint();
    loadDemo();
  };
})();
