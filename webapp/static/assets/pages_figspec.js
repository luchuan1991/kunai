/* 投稿图表体检：尺寸换算、字号缩水、配色可辨性、导出图实测。
 *
 * 与 #/figures（模板库）、#/figlab（画布）分工明确：那两个负责「把图画出来」，
 * 这个负责「画完之后，投出去之前」——尺寸、pt、色盲、DPI 元数据。
 */

Pages.figSpec = function (view) {
  setTitle('投稿图表体检',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 图表体检', 'figures');

  const S = { journal: 'nature', column: 'single', colors: [], pal: null, aud: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">投稿图表体检</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · 尺寸 / 字号 / 配色</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:900px">'
    + '        两件事没人替你算：<b>画布该多大、12 pt 的字印出来还剩几 pt</b>，'
    + '        以及<b>这两条线色盲读者分不分得开</b>。图片文件的 dpi/像素批量体检在「投稿交付」线里，不重复。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="fs-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>① 尺寸与字号</b><span class="sub" id="fs-journal-hint"></span></div>'
    + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
    + '    <span class="sub">期刊</span><select class="fs-sel" id="fs-journal"></select>'
    + '    <span class="sub">栏宽</span><select class="fs-sel" id="fs-column">'
    + '      <option value="single">单栏</option><option value="double">双栏</option></select>'
    + '    <span class="sub">dpi</span><input class="fs-num" id="fs-dpi" value="300">'
    + '    <span class="sub">高度 mm</span><input class="fs-num" id="fs-h" placeholder="可选">'
    + '  </div>'
    + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
    + '    <span class="sub">画布宽 px</span><input class="fs-num" id="fs-canvas" placeholder="如 3000">'
    + '    <span class="sub">字号 pt</span><input class="fs-num" id="fs-font" placeholder="如 12">'
    + '    <span class="sub">线宽 pt</span><input class="fs-num" id="fs-line" placeholder="如 0.75">'
    + '  </div>'
    + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center;flex-wrap:wrap">'
    + '    <button class="btn" id="fs-run">检查规格</button>'
    + '    <button class="btn sm ghost" id="fs-demo">载入示例</button>'
    + '    <span class="sub" id="fs-st"></span>'
    + '  </div>'
    + '  <div id="fs-out"></div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>② 配色可辨性</b><span class="sub">色盲模拟 + CIELAB ΔE + 灰度亮度差</span></div>'
    + '  <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
    + '    <button class="btn sm ghost" data-pal="nature8">Nature 8 色</button>'
    + '    <button class="btn sm ghost" data-pal="viridis6">viridis 6 档</button>'
    + '    <button class="btn sm ghost" data-pal="gray5">灰度 5 档</button>'
    + '    <button class="btn sm ghost" data-pal="redgreen">红/绿（反面例子）</button>'
    + '  </div>'
    + '  <textarea id="fs-colors" class="fs-ta" rows="2" placeholder="#7F3C8D, #11A579, #3969AC"></textarea>'
    + '  <div class="row" style="gap:10px;margin-top:8px;align-items:center">'
    + '    <button class="btn" id="fs-check">检查配色</button><span class="sub" id="fs-cst"></span>'
    + '  </div>'
    + '  <div id="fs-pout"></div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>③ 已有能力：批量体检不在这里</b>'
    + '  <span class="sub">同一件事只做一处</span></div>'
    + '  <div class="sub" style="margin-top:8px;line-height:1.85;max-width:900px">'
    + '    平台里的「投稿交付 → 投稿素材体检」（命令 <b>precheck</b>）已经会扫描 runs/ 下全部产物：'
    + '    逐张读 dpi 与像素、比对单双栏、查文件名里的空格与中文、查附表列名里的直接标识符。'
    + '    本页刻意不做这些，避免两处结论打架 —— 它只补 precheck 不管的两件事：'
    + '    <b>字号缩小到栏宽后还剩几 pt</b>，以及<b>这组配色色盲读者分不分得开</b>。'
    + '  </div>'
    + '  <div class="row" style="gap:8px;margin-top:10px">'
    + '    <a class="btn sm ghost" href="#/line/serving">去看投稿交付线（含 precheck）→</a>'
    + '  </div>'
    + '</div>';

  const kpi = (cls, items) => '<div class="' + cls + '">' + items.map((x) => '<div><span>'
    + esc(x[0]) + '</span><b class="' + (x[2] || '') + '">' + x[1] + '</b></div>').join('') + '</div>';

  const checkList = (checks) => '<ul class="fs-checks">' + checks.map((c) =>
    '<li class="' + (c.ok ? 'ok' : 'bad') + '"><i>' + (c.ok ? '✓' : '!') + '</i>' + esc(c.msg) + '</li>').join('')
    + '</ul>';

  /* ---------------- ① 规格 ---------------- */
  const paintConvert = (r) => {
    const f = r.font || {};
    let html = '<div class="fs-sec">结果</div>'
      + kpi('fs-kpi', [
        ['目标栏宽', r.width_mm + ' mm'],
        ['按 ' + r.dpi + ' dpi 需要', r.need_px + ' px'],
        ['有效字号', f.eff_pt == null ? '—' : f.eff_pt + ' pt', f.eff_pt != null && f.eff_pt < 5 ? 'fs-bad' : 'fs-ok'],
        ['有效线宽', r.line ? r.line.eff_pt + ' pt' : '—', r.line && r.line.eff_pt < 0.25 ? 'fs-bad' : 'fs-ok'],
      ])
      + '<div class="fs-verdict ' + (r.passed ? 'ok' : 'bad') + '">' + esc(r.verdict) + '</div>'
      + checkList(r.checks);
    if (f.canvas_px) {
      html += '<div class="sub" style="margin-top:8px;line-height:1.75">'
        + '画布 ' + f.canvas_px + ' px 在 ' + r.dpi + ' dpi 下是 ' + f.canvas_mm + ' mm，'
        + '缩到 ' + r.width_mm + ' mm 的缩放因子 <b>' + f.scale + '</b>。'
        + (r.advice
          ? '若仍用这张画布，字号至少要 <b>' + r.advice.font_pt_at_canvas + ' pt</b>；'
            + '更省事的做法是按 <b>' + r.advice.redraw_px + ' px</b> 宽重画，用 7–9 pt。'
          : '')
        + '</div>';
    }
    $('#fs-out').innerHTML = html;
  };

  /* ---------------- ② 配色 ---------------- */
  const dot = (hex) => '<span class="fs-dot" style="background:' + esc(hex) + '"></span>';
  const pairTx = (r, p) => dot(r.colors[p[0] - 1]) + dot(r.colors[p[1] - 1])
    + esc(r.colors[p[0] - 1] + ' / ' + r.colors[p[1] - 1]);

  const swatches = (colors) => '<div class="fs-sw">' + colors.map((c) =>
    '<span style="background:' + esc(c) + '" title="' + esc(c) + '"></span>').join('') + '</div>';

  const paintPalette = (r) => {
    const worst = r.worst;
    const rows = r.pairs.slice().sort((a, b) => a.deutan - b.deutan).slice(0, 6).map((p) =>
      '<tr><td>' + dot(r.colors[p.a - 1]) + dot(r.colors[p.b - 1]) + p.a + '–' + p.b + '</td><td>' + p.dE + '</td>'
      + '<td class="' + (p.deutan < 10 ? 'fs-bad' : '') + '">' + p.deutan + '</td>'
      + '<td>' + p.protan + '</td><td>' + p.tritan + '</td>'
      + '<td class="' + (p.dlum < 8 ? 'fs-bad' : '') + '">' + p.dlum + '</td></tr>').join('');
    $('#fs-pout').innerHTML = '<div class="fs-sec">色板</div>'
      + '<div class="fs-pal"><div><span class="fs-pl-n">原始</span>' + swatches(r.colors) + '</div>'
      + '<div><span class="fs-pl-n">绿色盲</span>' + swatches(r.simulated.deutan) + '</div>'
      + '<div><span class="fs-pl-n">红色盲</span>' + swatches(r.simulated.protan) + '</div>'
      + '<div><span class="fs-pl-n">蓝色盲</span>' + swatches(r.simulated.tritan) + '</div></div>'
      + kpi('fs-kpi', [
        ['正常视觉最小 ΔE', String(r.min_de), r.min_de < 15 ? 'fs-bad' : 'fs-ok'],
        ['色盲后最小 ΔE', String(r.min_de_cvd), r.min_de_cvd < 10 ? 'fs-bad' : 'fs-ok'],
        ['灰度亮度差', String(r.min_dlum), r.min_dlum < 8 ? 'fs-bad' : 'fs-ok'],
        ['最该担心的一对', worst.deutan.pair ? pairTx(r, worst.deutan.pair) : '—'],
      ])
      + checkList(r.checks)
      + '<div class="fs-sec">最容易混的几对（按绿色盲 ΔE 升序）</div>'
      + '<table class="fs-tbl"><thead><tr><th>色号对</th><th>ΔE</th><th>绿色盲</th><th>红色盲</th>'
      + '<th>蓝色盲</th><th>灰度差</th></tr></thead><tbody>' + rows + '</tbody></table>'
      + '<div class="sub" style="margin-top:8px;line-height:1.75">' + esc(r.caveat) + '</div>';
  };

  /* ---------------- 绑定 ---------------- */
  const loadManifest = async () => {
    try {
      const m = await api('/api/tools/figspec/manifest');
      $('#fs-journal').innerHTML = m.journals.map((j) =>
        '<option value="' + j.key + '">' + esc(j.cn) + '（' + j.single + '/' + j.double + ' mm）</option>').join('');
      $('#fs-journal').value = S.journal;
      S.palettes = m.palettes || {};
    } catch (e) { toast(e.message, true); }
  };

  $('#fs-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#fs-run').onclick = async () => {
    if (S.busy) return;
    S.busy = true;
    $('#fs-st').textContent = '计算中…';
    try {
      const body = {
        journal: $('#fs-journal').value,
        column: $('#fs-column').value,
        dpi: parseFloat($('#fs-dpi').value) || 300,
      };
      const h = parseFloat($('#fs-h').value);
      if (!isNaN(h)) body.height_mm = h;
      const c = parseFloat($('#fs-canvas').value);
      if (!isNaN(c)) body.canvas_px = c;
      const f = parseFloat($('#fs-font').value);
      if (!isNaN(f)) body.font_pt = f;
      const l = parseFloat($('#fs-line').value);
      if (!isNaN(l)) body.line_pt = l;
      const d = await api('/api/tools/figspec/convert', { method: 'POST', body: JSON.stringify(body) });
      paintConvert(d);
      $('#fs-st').textContent = d.passed ? '通过' : '有需要改的项';
    } catch (e) {
      $('#fs-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  $('#fs-demo').onclick = async () => {
    try {
      const d = await api('/api/tools/figspec/demo?part=convert');
      $('#fs-journal').value = d.journal;
      $('#fs-column').value = d.column;
      $('#fs-dpi').value = d.dpi;
      $('#fs-canvas').value = d.canvas_px;
      $('#fs-font').value = d.font_pt;
      $('#fs-line').value = d.line_pt;
      $('#fs-h').value = d.height_mm;
      if (d.note) toast(d.note);
    } catch (e) { toast(e.message, true); }
  };

  view.querySelectorAll('[data-pal]').forEach((b) => {
    b.onclick = () => {
      const p = (S.palettes || {})[b.getAttribute('data-pal')];
      if (!p) return;
      $('#fs-colors').value = p.join(', ');
      $('#fs-check').click();
    };
  });
  $('#fs-check').onclick = async () => {
    const raw = ($('#fs-colors').value || '').trim();
    if (!raw) { toast('先填几个十六进制颜色', true); return; }
    $('#fs-cst').textContent = '计算中…';
    try {
      const d = await api('/api/tools/figspec/palette', {
        method: 'POST', body: JSON.stringify({ colors: raw.split(/[,，\s]+/).filter(Boolean) }),
      });
      paintPalette(d);
      $('#fs-cst').textContent = d.passed ? '通过' : '有几对需要处理';
    } catch (e) {
      $('#fs-cst').textContent = '失败';
      toast(e.message, true);
    }
  };

  loadManifest();
};
