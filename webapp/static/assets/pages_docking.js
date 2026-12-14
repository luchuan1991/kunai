/* 分子对接：上传受体 PDB + 配体 SMILES，本地 AutoDock Vina 真跑。
 *
 * 与 TCMSP 面板的差别：那边「自动估算口袋」是黑盒，
 * 这里把口袋来源说清楚——取自 PDB 里最大的非水配体（显示残基名与原子数），
 * 没有配体时退回全蛋白质心并标注「盲对接」，用户可以开高级模式自己改。
 */
Pages.docking = function (view) {
  setTitle('分子对接', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 分子对接', 'tools');

  const S = { pdb: '', name: '', center: null, size: 22, exh: 8, adv: false, res: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">分子对接</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">AutoDock Vina 本地执行</span></div>'
    + '    <button class="btn sm ghost" id="dk-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    受体经 Meeko 补氢、分配 Gasteiger 电荷后转为 PDBQT；配体由 RDKit 生成 3D 构象再转 PDBQT；'
    + '    结合能由 <span id="dk-engine">AutoDock Vina</span> 计算。'
    + '    <b>口袋默认取 PDB 中最大的非水配体质心</b>，没有配体时退回全蛋白质心（盲对接，结果可靠性低）。'
    + '    单次最多 <span id="dk-max">8</span> 个配体，每个配体约 10 秒。'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <b>受体蛋白</b>'
    + '  <div class="sub">支持 PDB 格式；文件里带原配体时，口袋会自动定位到它的位置</div>'
    + '  <label class="dk-drop" id="dk-drop">'
    + '    <input type="file" id="dk-file" accept=".pdb,.ent,.txt" hidden>'
    + '    <span id="dk-file-txt">点击上传 PDB</span>'
    + '  </label>'
    + '  <div class="sub" id="dk-pdb-info" style="margin-top:8px"></div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>配体分子</b><span class="sub" id="dk-count">0 / 8</span></div>'
    + '  <div class="sub">每行一个 SMILES，或用逗号分隔</div>'
    + '  <textarea id="dk-lig" class="am-ta" spellcheck="false" style="min-height:96px"'
    + '    placeholder="COc1cc2c(Nc3ccc(N4CCOCC4)cc3)ncnc2cc1O"></textarea>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>高级对接模式</b>'
    + '    <label class="dk-sw"><input type="checkbox" id="dk-adv"><i></i></label></div>'
    + '  <div class="sub">默认关闭，由系统自动估算对接中心与盒子；开启后可自定义中心与搜索空间</div>'
    + '  <div id="dk-adv-box" class="hid" style="margin-top:10px">'
    + '    <div class="dk-grid3">'
    + '      <div><div class="dt-lb">center X</div><input class="dt-in" id="dk-cx" placeholder="自动"></div>'
    + '      <div><div class="dt-lb">center Y</div><input class="dt-in" id="dk-cy" placeholder="自动"></div>'
    + '      <div><div class="dt-lb">center Z</div><input class="dt-in" id="dk-cz" placeholder="自动"></div>'
    + '    </div>'
    + '    <div class="dk-grid3" style="margin-top:8px">'
    + '      <div><div class="dt-lb">盒子边长 (Å)</div><input class="dt-in" id="dk-size" value="22"></div>'
    + '      <div><div class="dt-lb">精度 exhaustiveness</div>'
    + '        <select class="dt-in" id="dk-exh">'
    + '          <option value="4">4（快）</option><option value="8" selected>8（默认）</option>'
    + '          <option value="16">16（准，慢）</option></select></div>'
    + '    </div>'
    + '  </div>'
    + '</div>'

    + '<div class="row spread" style="margin:14px 2px">'
    + '  <span class="sub" id="dk-hint"></span>'
    + '  <button class="btn" id="dk-go" disabled>立即开始</button>'
    + '</div>'
    + '<div id="dk-result"></div>';

  const parseLigands = () => (($('#dk-lig').value || '')
    .split(/[\n\r,;，；\t]+/).map((x) => x.trim()).filter(Boolean))
    .filter((v, i, a) => a.indexOf(v) === i);

  const sync = () => {
    const n = parseLigands().length;
    const max = S.max || 8;
    $('#dk-count').textContent = n + ' / ' + max;
    $('#dk-count').style.color = n > max ? '#E5484D' : '';
    const ready = S.engineReady && !!S.pdb && n > 0 && n <= max;
    $('#dk-go').disabled = !ready || S.busy;
    $('#dk-hint').textContent = !S.engineReady ? '等待本地对接引擎就绪' : !S.pdb ? '先上传受体 PDB'
      : (n === 0 ? '填入至少一个配体 SMILES'
        : (n > max ? '配体超过上限' : n + ' 个配体，预计约 ' + (n * 10 + 20) + ' 秒'));
  };

  const loadReceptor = (text, name) => {
    const atoms = (text.match(/^ATOM/gm) || []).length;
    if (!atoms) throw new Error('PDB 未包含蛋白原子记录');
    S.pdb = text;
    S.name = name;
    $('#dk-file-txt').textContent = name;
    $('#dk-pdb-info').textContent = '已读入 ' + atoms + ' 个蛋白原子';
    sync();
  };
  $('#dk-file').onchange = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    S.pdb = '';
    $('#dk-file-txt').textContent = '点击上传 PDB';
    $('#dk-pdb-info').textContent = '';
    sync();
    if (file.size > 8 * 1024 * 1024) return toast('PDB 超过 8 MB，请先删减', true);
    try {
      loadReceptor(await file.text(), file.name);
    } catch (error) { toast(error.message, true); }
  };
  analysisExample('dk', 'docking', (data) => {
    $('#dk-file').value = '';
    if (S.adv) $('#dk-adv').click();
    loadReceptor(data.pdb, '3PTB.pdb');
    setAnalysisInput('dk-lig', data.ligand);
  });

  $('#dk-adv').onchange = (e) => {
    S.adv = e.target.checked;
    $('#dk-adv-box').classList.toggle('hid', !S.adv);
  };
  $('#dk-lig').addEventListener('input', sync);

  const fmt = (v) => (v === null || v === undefined ? '—'
    : (typeof v === 'number' ? String(+v.toFixed(3)) : String(v)));

  const paintResult = (r) => {
    const bestRows = r.best || [];
    const srcTxt = r.pocket.source === 'ligand'
      ? '取自 PDB 内配体 <b>' + esc(r.pocket.resname) + '</b>（' + r.pocket.n_atoms + ' 原子）'
      : (r.pocket.source === 'blind' ? '<b>盲对接</b>：未找到内源配体，用全蛋白质心，结果可靠性低'
        : '未定位口袋');
    const bestHead = '<tr><th><b>ligand</b><small>配体</small></th>'
      + '<th><b>affinity kcal/mol</b><small>最佳结合能</small></th>'
      + '<th><b>mode</b><small>排名</small></th>'
      + '<th><b>rmsd l.b.</b><small>下界</small></th>'
      + '<th><b>rmsd u.b.</b><small>上界</small></th></tr>';
    const bestBody = bestRows.map((x) => '<tr>'
      + '<td class="am-sticky">' + esc(x.ligand) + '</td>'
      + '<td><b>' + fmt(x.affinity) + '</b></td><td>' + fmt(x.mode) + '</td>'
      + '<td>' + fmt(x.rmsd_lb) + '</td><td>' + fmt(x.rmsd_ub) + '</td></tr>').join('');

    const fail = (r.rows || []).filter((x) => x.error);
    const fails = fail.length
      ? '<div class="am-warn">' + fail.map((x) => esc(x.ligand) + '：' + esc(x.error)).join('<br>')
        + '</div>' : '';

    $('#dk-result').innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="row spread" style="margin-bottom:8px">'
      + '    <b>对接结果 <span class="sub">' + r.n_success + ' / ' + r.n_ligands
      + ' 个配体成功 · ' + r.elapsed + ' s</span></b>'
      + '    <button class="btn sm ghost" id="dk-csv">下载明细 CSV</button></div>'
      + '  <div class="am-note">口袋中心 (' + r.pocket.center_used.map((v) => v.toFixed(2)).join(', ')
      + ')，盒子 ' + r.pocket.size_used[0] + ' Å；' + srcTxt
      + '。受体准备 ' + r.receptor_sec + ' s。</div>'
      + fails
      + '  <div class="am-wrap"><table class="am-tab-tbl"><thead>' + bestHead + '</thead><tbody>'
      + bestBody + '</tbody></table></div>'
      + '  <div class="am-src">结合能为 AutoDock Vina 打分（kcal/mol，越负越强），'
      + '未做 MM-GBSA 重打分；同一配体的多个 pose 见 CSV 明细。'
      + '受体准备：Meeko mk_prepare_receptor（加氢 + Gasteiger 电荷）；配体：RDKit ETKDG + MMFF。</div>'
      + '</div>';

    $('#dk-csv').onclick = () => {
      const cols = ['ligand', 'mode', 'affinity_kcal_mol', 'rmsd_lb', 'rmsd_ub', 'error'];
      const lines = [cols.join(',')];
      (r.rows || []).forEach((row) => {
        lines.push(cols.map((c) => {
          const v = fmt(row[c]).replace(/"/g, '""');
          return /[,"\n]/.test(v) ? '"' + v + '"' : v;
        }).join(','));
      });
      const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = '分子对接_' + new Date().toISOString().slice(0, 10) + '.csv';
      a.click();
      URL.revokeObjectURL(a.href);
    };
  };

  $('#dk-go').onclick = async () => {
    const ligs = parseLigands();
    if (!S.pdb || !ligs.length) { toast('请先上传受体并填入配体', true); return; }
    const body = { pdb: S.pdb, ligands: ligs, exhaustiveness: +($('#dk-exh').value || 8) };
    if (S.adv) {
      const cx = parseFloat($('#dk-cx').value), cy = parseFloat($('#dk-cy').value);
      const cz = parseFloat($('#dk-cz').value);
      if (Number.isFinite(cx) && Number.isFinite(cy) && Number.isFinite(cz)) {
        body.center = [cx, cy, cz];
      }
      const sz = parseFloat($('#dk-size').value);
      if (Number.isFinite(sz) && sz > 0) body.size = sz;
    }
    const btn = $('#dk-go');
    S.busy = true; btn.disabled = true; btn.textContent = '对接中…（约 ' + (ligs.length * 10 + 20) + ' 秒）';
    try {
      const r = await api('/api/tools/docking', { method: 'POST', body: JSON.stringify(body) });
      S.res = r;
      paintResult(r);
      $('#dk-result').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      toast(err.message, true);
    } finally {
      S.busy = false; btn.textContent = '立即开始'; sync();
    }
  };

  $('#dk-back').onclick = () => { location.hash = '#/market?sec=analysis'; };

  api('/api/tools/docking/fields').then((m) => {
    S.engineReady = m.engine.ok;
    S.max = m.max_ligands;
    $('#dk-max').textContent = m.max_ligands;
    $('#dk-engine').textContent = m.engine.ok
      ? (m.engine.version || 'AutoDock Vina') : '引擎未安装';
    if (!m.engine.ok) {
      view.insertAdjacentHTML('afterbegin',
        '<div class="card tight" style="margin-bottom:12px;border-color:#F3D6A8">'
        + '<b style="color:#8A5A00">对接引擎未就绪</b>'
        + '<div class="sub" style="margin-top:6px">' + esc(m.engine.hint) + '</div></div>');
      $('#dk-go').disabled = true;
    }
    sync();
  }).catch((e) => { toast('读取引擎状态失败：' + e.message, true); sync(); });
};
