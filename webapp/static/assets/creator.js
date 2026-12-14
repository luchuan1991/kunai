/* 创作中心的模块适配。应用包始终由原有开放平台审核及授权。 */
'use strict';

const Creator = (() => {
  const kinds = {
    skill: ['技能市场', '任务提示词或技能包', '写下可复用的任务提示词，说明输入与预期输出。', 'market'],
    projects: ['研究方案', '研究设计与方案模板', '说明研究问题、纳排标准、变量、方法和预期产出。', 'projects'],
    datasets: ['数据集', '数据表与字段字典', '上传可公开的脱敏表格，说明来源、授权、字段和单位。', 'datasets'],
    stats: ['临床统计', '统计方法与分析流程', '说明适用条件、变量映射、分析步骤和结果解读。', 'stats'],
    figures: ['数据作图', '图表模板与示例数据', '说明数据列、图形参数、配色与导出设置。', 'figures'],
    figlab: ['插图排版', '可编辑插图与海报', '选取本机画布，或上传独立的图标、插图与海报文件。', 'figlab'],
  };
  const sceneFile = 'figure.kunai.json';
  const validColor = v => typeof v === 'string' && /^(?:#[a-f0-9]{3,4}|#[a-f0-9]{6}|#[a-f0-9]{8}|none|transparent)$/i.test(v);
  const finite = v => Number.isFinite(v) && Math.abs(v) <= 1000000;
  const numeric = 'x y w h x1 y1 x2 y2 z radius size width opacity rotate viaTop dashLen dashGap captionGap captionSize sides'.split(' ');
  const tokens = 'shape semantics anchor align arrowStart arrowEnd curve group bracket chart font'.split(' ');
  const flags = 'dash bold italic underline flipX flipY locked'.split(' ');
  const types = new Set(['icon', 'shape', 'rect', 'text', 'arrow', 'line', 'path', 'bracket', 'chart']);

  // 从外部作品重建编辑器可用的纯数据，仅接受内置素材和受限图元。
  function cleanScene(source) {
    const c = source?.canvas;
    if (!finite(c?.w) || !finite(c.h) || c.w < 1 || c.h < 1 || c.w > 20000 || c.h > 20000 ||
        !Array.isArray(source.objects) || !source.objects.length || source.objects.length > 1000) {
      throw Error('请选择含 1 到 1000 个对象的有效画布');
    }
    const result = DrawCore.blank();
    result.canvas = {w: c.w, h: c.h, bg: validColor(c.bg) ? c.bg : '#fff', preset: 'custom'};
    const ids = new Set();
    const idOK = v => typeof v === 'string' && /^[a-z0-9_-]{1,100}$/i.test(v) && !(v in Object.prototype);
    for (const obj of source.objects) {
      if (!types.has(obj.type) || obj.src || obj.hidden || obj.svg) {
        throw Error('含外部图片、隐藏图层或不支持的对象。请清理画布，或改用附件投稿。');
      }
      if (!idOK(obj.id) || ids.has(obj.id)) throw Error('画布对象编号无效');
      ids.add(obj.id);
      const item = {type: obj.type, id: obj.id};
      for (const k of numeric) if (finite(obj[k])) item[k] = obj[k];
      if (item.sides && (item.sides < 3 || item.sides > 100)) throw Error('多边形边数超出范围');
      for (const k of flags) if (obj[k] === true) item[k] = true;
      for (const k of tokens) {
        if (typeof obj[k] === 'string' && /^[\w .\u4e00-\u9fff-]{1,80}$/.test(obj[k])) item[k] = obj[k];
      }
      for (const k of ['fill', 'stroke', 'textColor', 'captionColor']) {
        if (validColor(obj[k])) item[k] = obj[k];
      }
      for (const k of ['text', 'caption']) if (typeof obj[k] === 'string') item[k] = obj[k];
      if (obj.type === 'icon') {
        if (!idOK(obj.asset) || !DrawAssets.byId(obj.asset)) throw Error('找不到图标，请改用附件投稿');
        item.asset = obj.asset;
      }
      if (obj.type === 'arrow') {
        if (!idOK(obj.from) || !idOK(obj.to)) throw Error('连接线缺少端点');
        item.from = obj.from;
        item.to = obj.to;
      } else if (obj.type === 'path') {
        if (!Array.isArray(obj.points) || !obj.points.length ||
            !obj.points.every(p => Array.isArray(p) && p.length === 2 && p.every(finite))) throw Error('路径无效');
        item.points = obj.points;
      } else if (obj.type === 'chart') {
        const cell = v => finite(v) || typeof v === 'string';
        if (!Array.isArray(obj.rows) || obj.rows.length > 5000 ||
            !obj.rows.every(r => Array.isArray(r) && r.length <= 64 && r.every(cell))) throw Error('图表数据无效');
        item.rows = obj.rows;
        if (Array.isArray(obj.header) && obj.header.every(cell)) item.header = obj.header;
        if (Array.isArray(obj.palette) && obj.palette.every(validColor)) item.palette = obj.palette;
      }
      result.objects.push(item);
    }
    if (result.objects.some(o => o.type === 'arrow' && (!ids.has(o.from) || !ids.has(o.to)))) throw Error('连接线端点已删除');
    return result;
  }

  async function readScene(id) {
    await EnsureRoute('figlab');
    const res = await fetch('/api/open/files/' + id);
    if (!res.ok) throw Error('画布不可用，请刷新应用列表');
    const file = await res.blob();
    if (file.size > 2097152) throw Error('超过 2 MB 的画布仅支持下载');
    return cleanScene(JSON.parse(await file.text()));
  }

  function preview(root) {
    if (!root.querySelector('[data-scene]')) return;
    if (!window.IntersectionObserver) return;
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        const el = entry.target;
        if (!entry.isIntersecting) continue;
        observer.unobserve(el);
        readScene(el.dataset.scene).then(scene => {
          const img = new Image();
          img.alt = '插图预览';
          img.src = el.classList.contains('large') ? DrawCore.thumbSvg(scene) : DrawCore.contentThumbSvg(scene);
          el.replaceChildren(img);
        }).catch(() => { el.textContent = '请下载附件查看'; });
      }
    });
    root.querySelectorAll('[data-scene]').forEach(el => observer.observe(el));
  }

  async function configure(form, kind, base, docId) {
    const host = form.querySelector('.ot-source');
    host.replaceChildren();
    const info = kinds[kind];
    const hint = form.querySelector('#ot-drop small');
    hint.textContent = info ? info[1] + '，可附说明和示例' : '支持工具包、脚本和使用说明';
    const readme = form.elements.readme;
    readme.placeholder = info?.[2] || '运行环境、依赖、输入和输出示例';
    form.querySelector('[data-text-label]').textContent = kind === 'skill' ? '任务提示词' :
      kind === 'projects' ? '方案正文' : '使用说明';
    if (!['figlab', 'stats', 'figures'].includes(kind)) return;
    const figure = kind === 'figlab';
    const label = figure ? '使用我的画布' : kind === 'stats' ? '关联统计方法' : '关联图表';
    host.innerHTML = '<label>' + label + '<select name="' + (figure ? 'canvas' : 'entry') +
      '"><option value="">加载中…</option></select></label><div class="ot-canvas"></div>';
    const select = host.querySelector('select');
    let options;
    if (figure) {
      await EnsureRoute('figlab');
      options = DrawStore.list().map(d => [d.id, d.name]);
    } else if (kind === 'stats') {
      const catalog = await api('/api/caps/catalog');
      options = catalog.caps.filter(c => c.line === 'stats').map(c => [c.entry, titleOf(c)]);
    } else {
      const catalog = await api('/api/charts/catalog');
      options = catalog.charts.map(c => [c.id, c.name]);
    }
    if (!select.isConnected) return;
    select.replaceChildren(new Option(figure ? '仅上传附件' : '请选择', ''));
    for (const [key, name] of options) select.add(new Option(name, key));
    select.value = (figure ? docId : base?.entry) || '';
    if (!figure) return;
    const canvas = host.querySelector('.ot-canvas');
    select.onchange = () => {
      const doc = DrawStore.get(select.value);
      canvas.replaceChildren();
      if (!doc) return;
      if (form.elements.namedItem('name')) form.elements.namedItem('name').value = doc.name;
      const img = new Image();
      img.src = DrawCore.contentThumbSvg(doc.scene);
      canvas.append(img, '将提交此画布的图层、文字及图表数据。请先核对公开内容。');
    };
    select.onchange();
  }

  function snapshot(id) {
    const scene = cleanScene(DrawStore.get(id)?.scene);
    const file = new File([JSON.stringify(scene)], sceneFile, {type: 'application/json'});
    if (file.size > 2097152) throw Error('可编辑画布限 2 MB，请精简图层或改用附件投稿');
    return file;
  }

  function action(t) {
    if (t.status !== 'published') return;
    const files = t.files || [];
    const canvas = files.find(f => f.name === sceneFile);
    const table = files.find(f => /\.(csv|xlsx?)$/i.test(f.name));
    if (t.kind === 'figlab' && canvas) return ['复制到我的画布', async () => {
      const scene = await readScene(canvas.id);
      const doc = DrawStore.create(t.name, scene);
      location.hash = '#/figlab/e/' + doc.id;
    }];
    if (t.kind === 'datasets' && table) return ['导入我的数据', async () => {
      const res = await fetch('/api/open/files/' + table.id);
      if (!res.ok) throw Error('数据文件不可用');
      const body = new FormData();
      body.append('file', await res.blob(), table.name);
      const upload = await fetch('/api/caps/upload', {method: 'POST', body});
      const data = await upload.json();
      if (!upload.ok || data.ok === false) throw Error(data.detail || data.error || '导入失败');
      if (typeof DS !== 'undefined') DS.uploads = null;
      location.hash = '#/datasets?sec=mine';
    }];
    if (t.kind === 'projects' && t.readme) return ['用此方案新建', async () => {
      const name = 'study_' + t.id + '_' + Date.now().toString(36);
      await api('/api/research', {method: 'POST', body: JSON.stringify({
        name, note: '模板：' + t.name, files: {'方案说明.md': t.readme},
      })});
      location.hash = '#/project/' + name;
    }];
    if (t.kind === 'skill' && t.readme) return ['带入科研工作台', () => {
      App.creatorPrompt = t.readme;
      location.hash = '#/studio?create=prompt';
    }];
    if (['stats', 'figures'].includes(t.kind) && t.entry) {
      const stats = t.kind === 'stats';
      return [stats ? '打开统计方法' : '打开图表', async () => {
        const data = await api(stats ? '/api/caps/catalog' : '/api/charts/catalog');
        const exists = stats ? data.caps.some(c => c.line === 'stats' && c.entry === t.entry) :
          data.charts.some(c => c.id === t.entry);
        if (!exists) throw Error('当前版本找不到关联项目');
        location.hash = (stats ? '#/stats/' : '#/figure/') + encodeURIComponent(t.entry);
      }];
    }
  }
  return {kinds, sceneFile, configure, snapshot, preview, action};
})();
