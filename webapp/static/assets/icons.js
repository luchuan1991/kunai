/* 图标集：统一用 24×24 线性 SVG，stroke 取 currentColor。
 *
 * 为什么不用字符当图标
 * --------------------
 * 之前侧栏用 ∑、⚒、◈ 这类符号，问题有三个：字体不同宽度不同，对齐永远差一点；
 * 有的字符在 Windows 字体里是彩色 emoji 或被替换成方框；「中医客观化」只能拿
 * 「中」字凑数，既不好看也不表意。SVG 没有这些毛病，还能随文字颜色走。
 *
 * 约定：24 网格、1.7 描边、圆头圆角、只描边不填充。调用 `ic(name, size)`。
 */
'use strict';

const ICON_PATHS = {
  // ---- 工作台 ----
  home: '<path d="M4 10.8 12 4l8 6.8"/><path d="M6.2 9.6V20h11.6V9.6"/>'
    + '<path d="M9.8 20v-5.4h4.4V20"/>',
  figures: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/>'
    + '<path d="M7.5 15.5v-3.2"/><path d="M12 15.5V8.5"/><path d="M16.5 15.5v-5.2"/>',
  studio: '<path d="M4.2 19c2.4-.6 3.7-3.8 5.6-5.6 2-1.8 4.9-2 7.5-4.4"/>'
    + '<circle cx="4.2" cy="19" r="1.5"/><circle cx="19.4" cy="6.6" r="1.8"/>'
    + '<path d="M8 5.6h6.4"/>',
  stats: '<path d="M4 4.5v13.8h16"/><path d="M7.6 18.3v-6.2"/><path d="M12 18.3v-9.6"/>'
    + '<path d="M16.4 18.3v-4"/>',
  wizard: '<rect x="3" y="9.5" width="5" height="5" rx="1.2"/>'
    + '<rect x="16" y="4" width="5" height="5" rx="1.2"/>'
    + '<rect x="16" y="15" width="5" height="5" rx="1.2"/>'
    + '<path d="M8 12h3.2v-5.5H16"/><path d="M11.2 12v5.5H16"/>',
  library: '<path d="M12 6.2C10.2 4.8 7.8 4.3 5 4.3v13.2c2.8 0 5.2.5 7 1.9'
    + ' 1.8-1.4 4.2-1.9 7-1.9V4.3c-2.8 0-5.2.5-7 1.9z"/><path d="M12 6.2v13.2"/>',
  // 公开数据集：带行列分隔的数据表，区别于「科研作图」的画框
  data: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/>'
    + '<path d="M3.5 9.4h17"/><path d="M3.5 14.6h17"/><path d="M9.6 9.4v10.1"/>',
  // 综述：装订成册的书脊 + 右侧条目，区别于「文献检索」用的翻开的书
  data: '<ellipse cx="12" cy="6" rx="7" ry="3"/>'
    + '<path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/>'
    + '<path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
  paper: '<path d="M6 3.6h7.2l4.8 4.8V20.4H6z"/><path d="M13.2 3.6v4.8H18"/>'
    + '<path d="M9.2 14.4l1.9 1.9 3.4-3.6"/>',
  review: '<rect x="3.6" y="5" width="6.6" height="14" rx="1.6"/>'
    + '<path d="M13 7.4h7.4"/><path d="M13 12h7.4"/><path d="M13 16.6h4.8"/>',
  tools: '<rect x="3" y="8" width="18" height="11.5" rx="2"/><path d="M9 8V5.5h6V8"/>'
    + '<path d="M3 13.5h18"/><path d="M10.4 13.5h3.2"/>',
  projects: '<path d="M3.5 17.9V6.8h5.5l1.9 2h8.9v9.1z"/><path d="M8 13h8"/>',
  assistant: '<path d="M12 3.6l2.2 5.4 5.4 2.2-5.4 2.2L12 18.8l-2.2-5.4L4.4 11.2l5.4-2.2z"/>',
  jobs: '<circle cx="12" cy="12" r="8.2"/><path d="M12 7.6V12l3.3 2"/>',

  // ---- 数据类型（能力线）----
  ml: '<rect x="9.5" y="3.5" width="5" height="4.5" rx="1.2"/>'
    + '<rect x="3" y="16" width="5" height="4.5" rx="1.2"/>'
    + '<rect x="16" y="16" width="5" height="4.5" rx="1.2"/>'
    + '<path d="M12 8v4"/><path d="M5.5 16v-4h13v4"/>',
  dl: '<circle cx="6" cy="8" r="1.9"/><circle cx="6" cy="16" r="1.9"/>'
    + '<circle cx="18" cy="8" r="1.9"/><circle cx="18" cy="16" r="1.9"/>'
    + '<path d="M7.9 8h8.2"/><path d="M7.9 16h8.2"/>'
    + '<path d="M7.4 9.5 16.6 14.5"/><path d="M7.4 14.5 16.6 9.5"/>',
  llm: '<rect x="3.5" y="4.5" width="17" height="11" rx="2.5"/>'
    + '<path d="M8.6 15.5 7 20l4.6-4.5"/><path d="M8 8.6h8"/><path d="M8 11.6h5"/>',
  radiomics: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/>'
    + '<path d="M3.5 12h17"/><path d="M12 4.5v15"/><circle cx="7.9" cy="8.3" r="1.2"/>',
  // 侧栏「组学分析」分组：三层堆叠（一组里放着多个模块），
  // 与组内子项（细胞、基因模型、光谱…）的图形不重复。
  layers: '<path d="M12 3.4 21 8l-9 4.6L3 8z"/><path d="M4.4 12.2 12 16l7.6-3.8"/>'
    + '<path d="M4.4 16.2 12 20l7.6-3.8"/>',
  omics: '<path d="M8.6 3.8c0 4.4 6.8 4.6 6.8 9s-6.8 4.6-6.8 9"/>'
    + '<path d="M15.4 3.8c0 4.4-6.8 4.6-6.8 9s6.8 4.6 6.8 9"/>'
    + '<path d="M9.4 6.8h5.2"/><path d="M11.2 12h1.6"/><path d="M9.4 17.2h5.2"/>',
  // 中医客观化：脉波曲线。用「中」字既不表意，也在字体替换时会变成方框
  tcm: '<path d="M3 13.4h3.2l1.9-5.8 2.6 10.2 2.4-7.4 1.7 3h5.2"/>',
  causal: '<circle cx="4.6" cy="12" r="1.9"/><circle cx="19.4" cy="12" r="1.9"/>'
    + '<path d="M6.8 12h8.2"/><path d="M13.4 9.3 16.6 12l-3.2 2.7"/>',
  uncertainty: '<path d="M3 19c3.7 0 3.9-11 9-11s5.3 11 9 11"/>'
    + '<path d="M10.2 14.2V19"/><path d="M13.8 14.2V19"/>',
  longitudinal: '<path d="M3.5 17.6 8 12l3.6 2.6L19.5 7"/>'
    + '<circle cx="8" cy="12" r="1.3"/><circle cx="16.6" cy="9.4" r="1.3"/>',
  dynamic: '<path d="M3.5 17.6 9 12l3.6 2.6 7.4-7.6"/><path d="M15.6 6.4H20v4.4"/>',
  spectra: '<path d="M3 19.5h18"/><path d="M6.5 19.5V9.5"/><path d="M10.5 19.5V5"/>'
    + '<path d="M14.5 19.5v-6.5"/><path d="M18.5 19.5v-3.5"/>',
  drug: '<circle cx="12" cy="12" r="2.2"/><circle cx="5.6" cy="6.8" r="1.8"/>'
    + '<circle cx="18.4" cy="6.8" r="1.8"/><circle cx="12" cy="19.5" r="1.8"/>'
    + '<path d="M6.9 8.4 10.3 10.7"/><path d="M17.1 8.4 13.7 10.7"/>'
    + '<path d="M12 14.2v3.5"/>',
  kg: '<circle cx="12" cy="5.6" r="2"/><circle cx="5.6" cy="17.4" r="2"/>'
    + '<circle cx="18.4" cy="17.4" r="2"/><path d="M10.7 7.4 6.9 15.6"/>'
    + '<path d="M13.3 7.4 17.1 15.6"/><path d="M7.6 17.4h8.8"/>',
  viz: '<rect x="3.5" y="4.5" width="7" height="7" rx="1.5"/>'
    + '<rect x="13.5" y="4.5" width="7" height="7" rx="1.5"/>'
    + '<rect x="3.5" y="13.5" width="17" height="6" rx="1.5"/>',
  solutions: '<path d="M4 6.5h9"/><path d="M4 12h9"/><path d="M4 17.5h5.5"/>'
    + '<path d="M14.8 17l2.2 2.2L21 13.4"/>',
  // ---- 工具箱分类 ----
  convert: '<path d="M4 8.5h11.5"/><path d="M12.5 5.5 15.5 8.5l-3 3"/>'
    + '<path d="M20 15.5H8.5"/><path d="M11.5 12.5 8.5 15.5l3 3"/>',
  preprocess: '<path d="M4 5h16l-6.2 7.2V20l-3.6-2v-5.8z"/>',
  generate: '<rect x="4" y="4" width="16" height="16" rx="3.2"/>'
    + '<path d="M12 8.6v6.8"/><path d="M8.6 12h6.8"/>',
  pathology: '<circle cx="12" cy="12" r="7.2"/><circle cx="12" cy="12" r="2.6"/>'
    + '<circle cx="16.3" cy="8.1" r="1.1"/>',
  privacy: '<path d="M12 3.6 19 6.1v5.6c0 4.2-2.9 7.5-7 8.7-4.1-1.2-7-4.5-7-8.7V6.1z"/>'
    + '<circle cx="12" cy="10.8" r="1.6"/><path d="M12 12.4v2.6"/>',
  data: '<ellipse cx="12" cy="6" rx="7" ry="3"/>'
    + '<path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/>'
    + '<path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
  paper: '<path d="M6 3.6h7.2l4.8 4.8V20.4H6z"/><path d="M13.2 3.6v4.8H18"/>'
    + '<path d="M9.2 14.4l1.9 1.9 3.4-3.6"/>',
  review: '<path d="M4.8 19.2l3.6-.9 8.8-8.8a2.05 2.05 0 0 0-2.9-2.9L5.5 15.4z"/>'
    + '<path d="M13.4 6.8l3.1 3.1"/><path d="M4.8 19.2l.8-3.6"/>',
  misc: '<path d="M6 3.6h7.2l5 5V20.4H6z"/><path d="M13.2 3.6v5h5"/>'
    + '<path d="M9 13h6"/><path d="M9 16.4h4"/>',
  // 智能体：机器人头（与「AI 助手对话」的星形区分）
  agent: '<rect x="4" y="7.6" width="16" height="11.4" rx="3"/>'
    + '<circle cx="9.2" cy="13" r="1.2"/><circle cx="14.8" cy="13" r="1.2"/>'
    + '<path d="M12 4v3.6"/><path d="M9.4 16.4h5.2"/>',
  // 本地服务：两段机架
  serving: '<rect x="4" y="4.6" width="16" height="5.8" rx="2"/>'
    + '<rect x="4" y="13.6" width="16" height="5.8" rx="2"/>'
    + '<circle cx="8" cy="7.5" r=".9"/><circle cx="8" cy="16.5" r=".9"/>',
  // 单细胞：一个细胞轮廓 + 核 + 两颗胞质颗粒，与「知识图谱」的连线图区分
  cell: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="2.6"/>'
    + '<circle cx="8.4" cy="8.6" r="1.2"/><circle cx="15.6" cy="15" r="1.2"/>',
  // 转录组：基因模型（两条链 + 外显子刻度），与单细胞的「细胞轮廓」区分
  rna: '<path d="M3.5 8.5h17"/><path d="M3.5 15.5h17"/>'
    + '<path d="M7 8.5v7"/><path d="M12 8.5v7"/><path d="M16.5 8.5v7"/>',
  dot: '<circle cx="12" cy="12" r="2.6"/>',
};

/** 取图标 SVG 字符串。未知名字退回一个圆点，不抛错。 */
function ic(name, size) {
  const p = ICON_PATHS[name] || ICON_PATHS.dot;
  const s = size || 16;
  return '<svg class="ic" viewBox="0 0 24 24" width="' + s + '" height="' + s
    + '" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"'
    + ' stroke-linejoin="round" aria-hidden="true" focusable="false">' + p + '</svg>';
}

/** 把 HTML 里的 <span class="ico" data-ico="xxx"> 填成图标（静态导航用）。 */
function fillIcons(root) {
  (root || document).querySelectorAll('[data-ico]').forEach((el) => {
    const name = el.getAttribute('data-ico');
    if (name && !el.firstChild) el.innerHTML = ic(name, 17);
  });
}

// 脚本放在 body 末尾，DOM 已就绪；仍兜一次 DOMContentLoaded 以防调换顺序
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => fillIcons());
else fillIcons();
