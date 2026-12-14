/* 插图排版 · 场景内核 v2
 *
 * 与 v1 的差别
 * ------------
 * v1 只有 icon / block / text / rect / arrow，缩放锁死等比。
 * v2 补上矢量基础图形（线段、形状、括号、自由手绘、本地图片），
 * 所有对象都支持八向自由拉伸，并加了旋转、透明度、锁定、分组字段。
 *
 * 渲染原则没变：全部输出 SVG 字符串，每次全量重绘（对象 < 300）。
 * 位图一律不用：素材库只放矢量，换色、无损放大、导出 PDF 都靠这一点。
 */
'use strict';

const DrawCore = (function () {
  /* 编辑态：为每个对象补一块透明命中区。线稿图标内部是 fill:none，
   * 点空白处会落到 <svg> 上导致「点不中、还把已选的取消了」——多选失败的主因。
   * 只在编辑时加，导出不带。 */
  let _editor = false;
  const W = 840, H = 630;

  const uid = () => 'o' + Math.random().toString(36).slice(2, 8);

  function blank(preset) {
    return {
      version: 2,
      canvas: { w: W, h: H, preset: preset || 'custom', bg: '#ffffff' },
      objects: [],
      meta: { created: new Date().toISOString().slice(0, 10), author: '', journal: '' },
    };
  }

  function clone(o) { return JSON.parse(JSON.stringify(o)); }

  /* ------------------------------ 素材 ------------------------------ */

  function iconMarkup(o) {
    /* 带 src 的走位图：本地图片、以及用户导入的矢量素材（SVG 也按 image 引用，
     * 保留它自己的颜色与渐变；想改色就在 AI 里改源文件再导入） */
    if (o.src) {
      const w = o.w || 200, h = o.h || 140;
      const op = o.opacity == null ? 1 : o.opacity;
      /* 裁剪：crop 是归一化的 [x0,y0,x1,y1]。做法是把整图放大到「可见块 = 对象框」的尺寸，
       * 再用 clipPath 把超出的部分切掉——原图数据不动，随时能还原。 */
      if (!o.crop) {
        return '<image href="' + o.src + '" x="' + o.x + '" y="' + o.y + '" width="' + w + '" height="' + h +
          '" preserveAspectRatio="none" opacity="' + op + '"/>';
      }
      const [x0, y0, x1, y1] = o.crop;
      const cw = Math.max(0.02, x1 - x0), chh = Math.max(0.02, y1 - y0);
      const fw = w / cw, fh = h / chh;
      const fx = o.x - x0 * fw, fy = o.y - y0 * fh;
      const cid = 'crop-' + String(o.id).replace(/[^\w-]/g, '');
      return '<defs><clipPath id="' + cid + '"><rect x="' + o.x + '" y="' + o.y + '" width="' + w +
        '" height="' + h + '"/></clipPath></defs><image href="' + o.src + '" x="' + fx + '" y="' + fy +
        '" width="' + fw + '" height="' + fh + '" preserveAspectRatio="none" opacity="' + op +
        '" clip-path="url(#' + cid + ')"/>';
    }
    const a = DrawAssets.byId(o.asset);
    if (!a) {
      return '<rect x="' + o.x + '" y="' + o.y + '" width="' + (o.w || 80) + '" height="' + (o.h || 80) +
        '" fill="#f6f7f9" stroke="#c7ccd6" stroke-dasharray="4 3"/>';
    }
    const w = o.w || 100, h = o.h || 100;
    /* 位图（远程包）走 image；矢量走 path。scale 用 w/100、h/100 分别算，
     * 这样「任意拉长」成立——变形由用户负责，工具不替他锁比例。 */
    if (a.file) {
      /* AI 重绘素材是单文件 SVG，通过 <image> 引用。默认保留原配色；
       * 用户点配色预设时置 o.tint=1，用双色调 filter 把明暗映射到 fill/stroke，
       * 既真正变色，又不把结构细节压成一块死色。 */
      let defs = '';
      let filt = '';
      if (o.tint) {
        const fid = 'tint-' + String(o.id).replace(/[^\w-]/g, '');
        const rgb = (h) => {
          const s = String(h || '#888888').replace('#', '');
          const n = s.length === 3 ? s.split('').map((c) => c + c).join('') : s;
          const v = parseInt(n.slice(0, 6), 16);
          return [((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255];
        };
        /* 把明暗拉到更宽的区间，否则浅彩素材换色后会糊成一块。
         * 暗端压到 35%，亮端往白提 55%，脑回/纹理才留得住。 */
        const lo = rgb(o.stroke || '#2b3245').map((v) => v * 0.35);
        const hi = rgb(o.fill || '#ffffff').map((v) => v + (1 - v) * 0.55);
        defs = '<defs><filter id="' + fid + '" color-interpolation-filters="sRGB">' +
          '<feColorMatrix type="matrix" values="0.33 0.33 0.33 0 0 0.33 0.33 0.33 0 0 0.33 0.33 0.33 0 0 0 0 0 1 0"/>' +
          '<feComponentTransfer>' +
          '<feFuncR type="table" tableValues="' + lo[0].toFixed(3) + ' ' + hi[0].toFixed(3) + '"/>' +
          '<feFuncG type="table" tableValues="' + lo[1].toFixed(3) + ' ' + hi[1].toFixed(3) + '"/>' +
          '<feFuncB type="table" tableValues="' + lo[2].toFixed(3) + ' ' + hi[2].toFixed(3) + '"/>' +
          '</feComponentTransfer></filter></defs>';
        filt = ' filter="url(#' + fid + ')"';
      }
      return defs + '<g transform="translate(' + o.x + ',' + o.y + ') rotate(' + (o.rotate || 0) + ',' + w / 2 + ',' + h / 2 + ')">' +
        '<image href="/static/' + a.file + '" x="0" y="0" width="' + w + '" height="' + h + '"' +
        ' preserveAspectRatio="none"' + filt + '/></g>';
    }
    const ink = o.stroke || '#2b3245';
    const fill = o.fill || '#ffffff';
    /* 把 class="s"/"f" 展开成内联属性：导出的 SVG 不再依赖 <style> 与 CSS 变量，
     * 换到 Illustrator / Inkscape / 其他渲染器里颜色才不会丢。 */
    const body = DrawAssets.paint ? DrawAssets.paint(a, o.fill, o.stroke) : a.svg
      .replace(/class="s"/g, 'fill="none" stroke="' + ink + '" stroke-width="1.7"')
      .replace(/class="f"/g, 'fill="' + fill + '" stroke="' + ink + '" stroke-width="1.7"');
    return '<g transform="translate(' + o.x + ',' + o.y + ') rotate(' + (o.rotate || 0) + ',' + w / 2 + ',' + h / 2 +
      ') scale(' + (w / 100) + ',' + (h / 100) + ')">' + body + '</g>';
  }

  /* 内嵌 SVG：从 #/figures 的 84+ 种统计图缩略图拼版过来时用。
   * 仍然是真矢量——只是把图当成一个整体对象，拖动缩放都按包围盒处理。 */
  function svgMarkup(o) {
    const raw = String(o.svg || '');
    const m = raw.match(/<svg[^>]*>([\s\S]*?)<\/svg>/i);
    const body = m ? m[1] : raw;
    if (!body.trim()) return '';
    const w = o.w || 160, h = o.h || 100;
    return '<svg x="' + o.x + '" y="' + o.y + '" width="' + w + '" height="' + h +
      '" viewBox="' + (o.viewBox || '0 0 160 100') + '" preserveAspectRatio="none">' + body + '</svg>';
  }

  /* ------------------------------ 文字 ------------------------------ */

  function textMarkup(o) {
    const fs = o.size || 14;
    const ink = o.stroke || '#1c2230';
    const lines = String(o.text == null ? '' : o.text).split('\n');
    const anchor = o.anchor || 'middle';
    const lh = fs * 1.38;
    const startY = o.y - ((lines.length - 1) * lh) / 2;
    let s = '';
    lines.forEach((ln, i) => {
      s += '<text x="' + o.x + '" y="' + (startY + i * lh) + '" text-anchor="' + anchor +
        '" dominant-baseline="central" font-size="' + fs + '" font-family="' + (o.font || 'Arial') +
        ',sans-serif" fill="' + ink + '"' + (o.bold ? ' font-weight="700"' : '') +
        (o.italic ? ' font-style="italic"' : '') + '>' + esc(ln) + '</text>';
    });
    return s;
  }

  /* ------------------------------ 形状 ------------------------------ */

  /* 支持：rect / round / ellipse / circle / diamond / triangle /
   * parallelogram / trapezoid / hexagon / cylinder /
   * star 星形 / polygon 多边形 / semicircle 半圆 / sector 扇形 / ring 环形 / fatArrow 箭头块 */
  function shapePath(o) {
    const x = o.x, y = o.y, w = o.w || 100, h = o.h || 80;
    const k = o.shape || 'rect';
    const r = Math.min(o.radius == null ? 10 : o.radius, Math.min(w, h) / 2);
    const cx = x + w / 2, cy = y + h / 2;

    /* 正多边形的内外接圆算法，星形与多边形共用 */
    const poly = (n, R, rot, innerRatio) => {
      const pts = [];
      for (let i = 0; i < n * (innerRatio ? 2 : 1); i++) {
        const ang = rot + (Math.PI * 2 * i) / (n * (innerRatio ? 2 : 1));
        const rr = innerRatio && i % 2 ? R * innerRatio : R;
        pts.push((cx + Math.cos(ang) * rr * (w / Math.min(w, h))).toFixed(2) + ',' +
          (cy + Math.sin(ang) * rr * (h / Math.min(w, h))).toFixed(2));
      }
      return 'M' + pts.join(' L') + ' Z';
    };

    switch (k) {
      case 'ellipse':
        return '<ellipse cx="' + cx + '" cy="' + cy + '" rx="' + (w / 2) + '" ry="' + (h / 2) + '"';
      case 'circle':
        return '<circle cx="' + cx + '" cy="' + cy + '" r="' + (Math.min(w, h) / 2) + '"';
      case 'diamond':
        return '<path d="M' + cx + ',' + y + ' L' + (x + w) + ',' + cy + ' L' + cx + ',' + (y + h) +
          ' L' + x + ',' + cy + ' Z"';
      case 'triangle':
        return '<path d="M' + cx + ',' + y + ' L' + (x + w) + ',' + (y + h) + ' L' + x + ',' + (y + h) + ' Z"';
      case 'parallelogram':
        return '<path d="M' + (x + w * 0.22) + ',' + y + ' L' + (x + w) + ',' + y + ' L' + (x + w * 0.78) + ',' +
          (y + h) + ' L' + x + ',' + (y + h) + ' Z"';
      case 'trapezoid':
        return '<path d="M' + (x + w * 0.2) + ',' + y + ' L' + (x + w * 0.8) + ',' + y + ' L' + (x + w) + ',' +
          (y + h) + ' L' + x + ',' + (y + h) + ' Z"';
      case 'hexagon':
        return '<path d="M' + (x + w * 0.25) + ',' + y + ' L' + (x + w * 0.75) + ',' + y + ' L' + (x + w) + ',' +
          (y + h / 2) + ' L' + (x + w * 0.75) + ',' + (y + h) + ' L' + (x + w * 0.25) + ',' + (y + h) +
          ' L' + x + ',' + (y + h / 2) + ' Z"';
      case 'star':
        return '<path d="' + poly(o.points || 5, Math.min(w, h) / 2, -Math.PI / 2, 0.45) + '"';
      case 'polygon':
        return '<path d="' + poly(o.sides || 6, Math.min(w, h) / 2, -Math.PI / 2) + '"';
      case 'semicircle':
        return '<path d="M' + x + ',' + (y + h) + ' A' + (w / 2) + ',' + h + ' 0 0 1 ' + (x + w) + ',' + (y + h) + ' Z"';
      case 'sector': {
        const rr = Math.min(w, h) / 2;
        return '<path d="M' + cx + ',' + cy + ' L' + cx + ',' + (cy - rr) +
          ' A' + rr + ',' + rr + ' 0 0 1 ' + (cx + rr * 0.71) + ',' + (cy - rr * 0.71) + ' Z"';
      }
      case 'ring': {
        const ro = Math.min(w, h) / 2, ri = ro * 0.55;
        return '<path fill-rule="evenodd" d="M' + cx + ',' + (cy - ro) + ' A' + ro + ',' + ro + ' 0 1 1 ' +
          (cx - 0.01) + ',' + (cy - ro) + ' Z M' + cx + ',' + (cy - ri) + ' A' + ri + ',' + ri +
          ' 0 1 0 ' + (cx + 0.01) + ',' + (cy - ri) + ' Z"';
      }
      case 'fatArrow': {
        const bh = h * 0.46, hh = h * 0.22;
        return '<path d="M' + x + ',' + (cy - bh / 2) + ' L' + (x + w * 0.62) + ',' + (cy - bh / 2) +
          ' L' + (x + w * 0.62) + ',' + (cy - hh) + ' L' + (x + w) + ',' + cy +
          ' L' + (x + w * 0.62) + ',' + (cy + hh) + ' L' + (x + w * 0.62) + ',' + (cy + bh / 2) +
          ' L' + x + ',' + (cy + bh / 2) + ' Z"';
      }
      case 'cylinder': {
        const ry = Math.min(h * 0.16, 22);
        return '<path d="M' + x + ',' + (y + ry) + ' Q' + cx + ',' + (y - ry) + ' ' + (x + w) + ',' + (y + ry) +
          ' L' + (x + w) + ',' + (y + h - ry) + ' Q' + cx + ',' + (y + h + ry) + ' ' + x + ',' + (y + h - ry) + ' Z"';
      }
      default:
        return '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="' + (k === 'round' ? r : 0) + '"';
    }
  }

  function shapeMarkup(o) {
    const fill = o.fill || 'none';
    const stroke = o.stroke || '#2b3245';
    const sw = o.width == null ? 1.5 : o.width;
    const dash = o.dash ? ' stroke-dasharray="' + (o.dashLen || 6) + ' ' + (o.dashGap || 4) + '"' : '';
    const op = o.opacity == null ? 1 : o.opacity;
    let s = shapePath(o) + ' fill="' + fill + '" stroke="' + stroke + '" stroke-width="' + sw + '"' + dash +
      ' opacity="' + op + '"/>';
    /* 形状里可以直接写字（BioRender 的 Shape 面板就有 Text 区）。
     * 比"形状 + 单独文本框"好维护：拖动形状时字跟着走，不会错位。 */
    if (o.text) {
      const fs = o.size || 14;
      const lines = String(o.text).split('\n');
      const lh = fs * 1.35;
      const startY = o.y + (o.h || 80) / 2 - ((lines.length - 1) * lh) / 2;
      const al = o.align || 'center';
      const tx = al === 'left' ? o.x + 8 : al === 'right' ? o.x + (o.w || 100) - 8 : o.x + (o.w || 100) / 2;
      const anchor = al === 'left' ? 'start' : al === 'right' ? 'end' : 'middle';
      lines.forEach((ln, i) => {
        s += '<text x="' + tx + '" y="' + (startY + i * lh) + '" text-anchor="' + anchor +
          '" dominant-baseline="central" font-size="' + fs + '" font-family="' +
          (o.font || 'Arial') + ',sans-serif" fill="' + (o.textColor || '#1c2230') + '"' +
          (o.bold ? ' font-weight="700"' : '') + (o.italic ? ' font-style="italic"' : '') +
          (o.underline ? ' text-decoration="underline"' : '') + '>' + esc(ln) + '</text>';
      });
    }
    return s;
  }

  function bracketMarkup(o) {
    const x = o.x, y = o.y, w = o.w || 40, h = o.h || 120;
    const sw = o.width == null ? 1.6 : o.width;
    const col = o.stroke || '#2b3245';
    let d;
    if (o.shape === 'brace') {
      const mx = x + w / 2;
      /* 基准必须是左大括号「{」：上端起于右、收向中线、中腰指向左；
       * flipX 后才得到「}」。之前基准画成了「}」，左右按钮自然对调。 */
      d = 'M' + (x + w) + ',' + y + ' Q' + mx + ',' + y + ' ' + mx + ',' + (y + h * 0.22) +
        ' L' + mx + ',' + (y + h * 0.44) + ' Q' + mx + ',' + (y + h / 2) + ' ' + x + ',' + (y + h / 2) +
        ' Q' + mx + ',' + (y + h / 2) + ' ' + mx + ',' + (y + h * 0.56) +
        ' L' + mx + ',' + (y + h * 0.78) + ' Q' + mx + ',' + (y + h) + ' ' + (x + w) + ',' + (y + h);
    } else {
      d = 'M' + (x + w) + ',' + y + ' L' + x + ',' + y + ' L' + x + ',' + (y + h) + ' L' + (x + w) + ',' + (y + h);
    }
    return '<path d="' + d + '" fill="none" stroke="' + col + '" stroke-width="' + sw +
      '" stroke-linecap="round" stroke-linejoin="round" opacity="' + (o.opacity == null ? 1 : o.opacity) + '"/>';
  }

  /* ------------------------------ 线段 ------------------------------ */

  const MARKERS = { none: null, arrow: 'ar-act', open: 'ar-open', dot: 'ar-dot', bar: 'ar-inh' };

  function lineMarkup(o) {
    const x1 = o.x1 == null ? o.x : o.x1, y1 = o.y1 == null ? o.y : o.y1;
    const x2 = o.x2 == null ? o.x + (o.w || 0) : o.x2, y2 = o.y2 == null ? o.y + (o.h || 0) : o.y2;
    const col = o.stroke || '#262626';
    const sw = o.width == null ? 2 : o.width;
    const dash = o.dash ? ' stroke-dasharray="' + (o.dashLen || 6) + ' ' + (o.dashGap || 4) + '"' : '';
    const op = o.opacity == null ? 1 : o.opacity;
    let d;
    if (o.curve === 'arc') {
      const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
      const dx = x2 - x1, dy = y2 - y1;
      const len = Math.hypot(dx, dy) || 1;
      const bulge = (o.bulge == null ? 0.22 : o.bulge) * len;
      d = 'M' + x1 + ',' + y1 + ' Q' + (mx - dy / len * bulge) + ',' + (my + dx / len * bulge) + ' ' + x2 + ',' + y2;
    } else if (o.curve === 'step') {
      const mx = (x1 + x2) / 2;
      d = 'M' + x1 + ',' + y1 + ' L' + mx + ',' + y1 + ' L' + mx + ',' + y2 + ' L' + x2 + ',' + y2;
    } else if (o.curve === 'elbow') {
      d = 'M' + x1 + ',' + y1 + ' L' + x2 + ',' + y1 + ' L' + x2 + ',' + y2;
    } else {
      d = 'M' + x1 + ',' + y1 + ' L' + x2 + ',' + y2;
    }
    const ms = MARKERS[o.arrowStart] ? ' marker-start="url(#' + MARKERS[o.arrowStart] + ')"' : '';
    const me = MARKERS[o.arrowEnd] ? ' marker-end="url(#' + MARKERS[o.arrowEnd] + ')"' : '';
    return '<path d="' + d + '" fill="none" stroke="' + col + '" stroke-width="' + sw + '"' + dash +
      ' stroke-linecap="round" stroke-linejoin="round" opacity="' + op + '"' + ms + me + '/>';
  }

  function pathMarkup(o) {
    const pts = o.points || [];
    if (pts.length < 2) return '';
    const d = pts.map((p, i) => (i ? 'L' : 'M') + p[0] + ',' + p[1]).join(' ');
    return '<path d="' + d + '" fill="none" stroke="' + (o.stroke || '#262626') + '" stroke-width="' +
      (o.width == null ? 2 : o.width) + '" stroke-linecap="round" stroke-linejoin="round" opacity="' +
      (o.opacity == null ? 1 : o.opacity) + '"/>';
  }

  /* ------------------------------ 包围盒 ------------------------------ */

  function bboxOf(o) {
    if (!o) return null;
    if (o.type === 'text') {
      const fs = o.size || 14;
      const wid = (l) => Array.from(l).reduce((s, ch) =>
        s + (/[\u4e00-\u9fa5\uff00-\uffef]/.test(ch) ? 1.0 : 0.58), 0) * fs;
      const w = Math.max(1, ...String(o.text || '').split('\n').map(wid));
      const h = String(o.text || '').split('\n').length * fs * 1.38;
      const ax = o.anchor === 'start' ? o.x + w / 2 : (o.anchor === 'end' ? o.x - w / 2 : o.x);
      return { x: ax - w / 2, y: o.y - h / 2, w, h, cx: ax, cy: o.y };
    }
    if (o.type === 'line') {
      const x1 = o.x1 == null ? o.x : o.x1, y1 = o.y1 == null ? o.y : o.y1;
      const x2 = o.x2 == null ? o.x + (o.w || 0) : o.x2, y2 = o.y2 == null ? o.y + (o.h || 0) : o.y2;
      const x = Math.min(x1, x2), y = Math.min(y1, y2);
      return { x, y, w: Math.abs(x2 - x1) || 1, h: Math.abs(y2 - y1) || 1, cx: (x1 + x2) / 2, cy: (y1 + y2) / 2 };
    }
    if (o.type === 'path') {
      const pts = o.points || [[0, 0]];
      const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
      const x = Math.min(...xs), y = Math.min(...ys);
      return { x, y, w: (Math.max(...xs) - x) || 1, h: (Math.max(...ys) - y) || 1,
        cx: (x + Math.max(...xs)) / 2, cy: (y + Math.max(...ys)) / 2 };
    }
    if (o.type === 'arrow') return null;
    if (o.type === 'chart' || o.type === 'table') {
      const cw = o.w || 320, chh = o.h || 220;
      return { x: o.x, y: o.y, w: cw, h: chh, cx: o.x + cw / 2, cy: o.y + chh / 2 };
    }
    const w = o.w || 100, h = o.h || 80;
    return { x: o.x, y: o.y, w, h, cx: o.x + w / 2, cy: o.y + h / 2 };
  }

  function unionBox(objs) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    objs.forEach((o) => {
      const b = bboxOf(o);
      if (!b) return;
      x0 = Math.min(x0, b.x); y0 = Math.min(y0, b.y);
      x1 = Math.max(x1, b.x + b.w); y1 = Math.max(y1, b.y + b.h);
    });
    if (!isFinite(x0)) return null;
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 };
  }

  /* ------------------------------ 连接箭头 ------------------------------ */

  function edgePoints(a, b) {
    const A = bboxOf(a), B = bboxOf(b);
    if (!A || !B) return null;
    const dx = B.cx - A.cx, dy = B.cy - A.cy;
    const cut = (box, sign) => {
      const hw = box.w / 2 + 2, hh = box.h / 2 + 2;
      const ax = Math.abs(dx) || 1e-6, ay = Math.abs(dy) || 1e-6;
      const t = Math.min(hw / ax, hh / ay);
      return { x: box.cx + sign * dx * t, y: box.cy + sign * dy * t };
    };
    return { a: cut(A, 1), b: cut(B, -1) };
  }

  function arrowMarkup(o, byId) {
    const from = byId[o.from], to = byId[o.to];
    if (!from || !to) return '';
    const p = edgePoints(from, to);
    if (!p) return '';
    const sem = o.semantics || 'stimulate';
    const dash = sem === 'indirect' ? ' stroke-dasharray="6 4"' : '';
    const marker = { stimulate: 'ar-act', inhibit: 'ar-inh', indirect: 'ar-ind', translocate: 'ar-tr' }[sem] || 'ar-act';
    const ink = o.stroke || '#2b3245';
    let route = 'M' + p.a.x.toFixed(1) + ',' + p.a.y.toFixed(1) + ' L' + p.b.x.toFixed(1) + ',' + p.b.y.toFixed(1);
    if (o.viaTop) {
      const a = bboxOf(from), b = bboxOf(to);
      const y = Math.min(a.y, b.y) - o.viaTop;
      route = 'M' + a.cx + ' ' + a.y + 'V' + y + 'H' + b.cx + 'V' + (b.y - 2);
    }
    let s = '<path d="' + route + '" fill="none" stroke="' + ink + '" stroke-width="' + (o.width || 1.6) + '"' + dash +
      ' marker-end="url(#' + marker + ')"/>';
    if (o.text) {
      s += '<text x="' + ((p.a.x + p.b.x) / 2) + '" y="' + ((p.a.y + p.b.y) / 2 - 7) +
        '" text-anchor="middle" font-size="11" fill="' + ink + '" font-family="Arial,sans-serif">' + esc(o.text) + '</text>';
    }
    return s;
  }

  /* ------------------------------ 数据图 ------------------------------ */

  /* 为什么在前端画而不是调 matplotlib
   * ---------------------------------
   * 插图里的图必须是矢量、能跟着画布缩放、能和示意图拼在同一张版面上。
   * 后端出图是位图，贴进画布放大就糊。这里手画四种常用图（柱/折线/散点/饼），
   * 复杂统计图仍然走 #/figures 那 84 种模板，两者分工明确。
   */
  const CHART_PAL = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860', '#DA8BC3', '#8C8C8C'];

  /* 最小二乘多项式拟合：正规方程 + 高斯消元。2 阶足够覆盖截图里的平滑曲线，
   * 高阶容易在两端翘起；需要精确统计仍回 #/figures 的回归模型。 */
  function polyfit(xs, ys, deg) {
    const n = deg + 1;
    const A = Array.from({ length: n }, () => new Array(n + 1).fill(0));
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        A[i][j] = xs.reduce((s, x) => s + Math.pow(x, i + j), 0);
      }
      A[i][n] = xs.reduce((s, x, k) => s + ys[k] * Math.pow(x, i), 0);
    }
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(A[r][c]) > Math.abs(A[p][c])) p = r;
      if (Math.abs(A[p][c]) < 1e-12) return null;
      [A[c], A[p]] = [A[p], A[c]];
      const piv = A[c][c];
      for (let j = c; j <= n; j++) A[c][j] /= piv;
      for (let r = 0; r < n; r++) {
        if (r === c) continue;
        const f = A[r][c];
        for (let j = c; j <= n; j++) A[r][j] -= f * A[c][j];
      }
    }
    return A.map((row) => row[n]);
  }

  /* F 分布上尾概率，用于二次回归模型的 p 值。Numerical Recipes 的 betacf。 */
  function _lgamma(x) {
    const c = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = x, tmp = x + 5.5;
    tmp -= (x + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) ser += c[j] / ++y;
    return -tmp + Math.log(2.5066282746310005 * ser / x);
  }
  function _betacf(a, b, x) {
    const MAXIT = 100, EPS = 3e-7, FPMIN = 1e-30;
    const qab = a + b, qap = a + 1, qam = a - 1;
    let c = 1, d = 1 - qab * x / qap;
    if (Math.abs(d) < FPMIN) d = FPMIN;
    d = 1 / d;
    let h = d;
    for (let m = 1; m <= MAXIT; m++) {
      const m2 = 2 * m;
      let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d; h *= d * c;
      aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d;
      const del = d * c; h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    return h;
  }
  function _betai(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(_lgamma(a + b) - _lgamma(a) - _lgamma(b) + a * Math.log(x) + b * Math.log(1 - x));
    return x < (a + 1) / (a + b + 2) ? bt * _betacf(a, b, x) / a
      : 1 - bt * _betacf(b, a, 1 - x) / b;
  }
  function _fP(f, d1, d2) {
    if (!(f > 0)) return 1;
    return _betai(d2 / 2, d1 / 2, d2 / (d2 + d1 * f));
  }

  /* 二次回归：中心化 + 标准化后再解正规方程，避免 AP 这类上千量纲把矩阵条件数拉爆。 */
  function quadModel(xs, ys) {
    const n = xs.length;
    if (n < 4) return null;
    const mx = xs.reduce((a, b) => a + b, 0) / n;
    const sd = Math.sqrt(xs.reduce((a, b) => a + (b - mx) * (b - mx), 0) / n) || 1;
    const zs = xs.map((x) => (x - mx) / sd);
    const co = polyfit(zs, ys, 2);
    if (!co) return null;
    const pred = (x) => {
      const z = (x - mx) / sd;
      return co[0] + co[1] * z + co[2] * z * z;
    };
    const my = ys.reduce((a, b) => a + b, 0) / n;
    const ssTot = ys.reduce((a, b) => a + (b - my) * (b - my), 0) || 1;
    const ssRes = ys.reduce((a, b, i) => a + (b - pred(xs[i])) * (b - pred(xs[i])), 0);
    const r2 = Math.max(0, Math.min(1, 1 - ssRes / ssTot));
    const f = r2 >= 1 ? 1e9 : (r2 / 2) / ((1 - r2) / Math.max(1, n - 3));
    return { pred, r2, p: r2 >= 1 ? 0 : _fP(f, 2, Math.max(1, n - 3)), n };
  }

  function fmtP(p) {
    if (!Number.isFinite(p)) return '—';
    if (p < 0.001) return '&lt;.001';
    return p.toFixed(3).replace(/^0/, '');
  }
  function fmtNum(v, d) {
    if (!Number.isFinite(v)) return '—';
    return (Math.abs(v) >= 1000 ? v.toFixed(0) : v.toFixed(d == null ? 2 : d));
  }

  /* 二次回归矩阵：每个自变量一格；实心圆=因变量1，空心圆=因变量2，三角=两者比值。
   * 二次拟合：两个因变量实线，比值虚线。 */
  function quadMatrixMarkup(o) {
    const w = o.w || 760, h = o.h || 460;
    const rows = (o.rows || []).filter((r) => r && r.length >= 4);
    if (!rows.length) return chartMarkup(Object.assign({}, o, { chart: 'scatter' }));
    const header = o.header || [];
    const depN = 2;
    const indepN = Math.max(1, (header.length || rows[0].length) - 1 - depN);
    const cols = Math.min(3, indepN);
    const totalRows = Math.ceil(indepN / cols);
    const legendH = 30;
    const gapX = 24, gapY = 34;
    const padL = 36, padR = 12, padT = legendH + 22, padB = 18;
    const pw = Math.max(120, (w - padL - padR - gapX * (cols - 1)) / cols);
    const ph = Math.max(90, (h - padT - padB - gapY * (totalRows - 1)) / totalRows);
    const ink = o.stroke || '#333f4f';
    const dg = o.digits == null ? 2 : o.digits;
    const c1 = '#C89A70', c2 = '#8A8F98', c3 = '#7E57A8';
    let s = '<g transform="translate(' + o.x + ',' + o.y + ')">';
    s += '<text x="' + (padL + 4) + '" y="18" font-size="12" font-weight="600" fill="' + ink +
      '" font-family="Arial,sans-serif">' + esc(o.title || '二次回归分析') + '</text>';
    const lx = padL + 4;
    let lx2 = lx;
    const leg = [['●', c1, header[1] || 'Y1'], ['○', c2, header[2] || 'Y2'], ['▲', c3, 'Ratio']];
    leg.forEach((g) => {
      s += '<text x="' + lx2 + '" y="' + (legendH + 4) + '" font-size="10" fill="' + g[1] +
        '" font-family="Arial,sans-serif">' + g[0] + '</text>';
      s += '<text x="' + (lx2 + 11) + '" y="' + (legendH + 4) + '" font-size="9" fill="#5b6577" font-family="Arial,sans-serif">' +
        esc(g[2]) + '</text>';
      lx2 += 18 + Math.max(26, String(g[2]).length * 6);
    });
    for (let k = 0; k < indepN; k++) {
      const ci = k % cols, ri = Math.floor(k / cols);
      const px = padL + ci * (pw + gapX), py = padT + ri * (ph + gapY);
      /* 图区高度要给「x 刻度 + 两行统计」留位：文字压在散点上会直接读不出来 */
      const ax = px + 34, ay = py + 18, aw = pw - 42, ah = ph - 66;
      const xvals = rows.map((r) => Number(r[3 + k]));
      const y1 = rows.map((r) => Number(r[1]));
      const y2 = rows.map((r) => Number(r[2]));
      const ratio = rows.map((r) => (Number(r[2]) ? Number(r[1]) / Number(r[2]) : NaN));
      const vals = y1.concat(y2, ratio).filter(Number.isFinite);
      const xmin = Math.min.apply(null, xvals), xmax = Math.max.apply(null, xvals);
      const ymax = Math.max.apply(null, vals.concat([1]));
      const ymin = Math.min(0, Math.min.apply(null, vals));
      const X = (v) => ax + ((v - xmin) / (xmax - xmin || 1)) * aw;
      const Y = (v) => ay + ah - ((v - ymin) / (ymax - ymin || 1)) * ah;
      s += '<rect x="' + px + '" y="' + py + '" width="' + pw + '" height="' + ph +
        '" fill="none" stroke="#eef1f5" rx="4"/>';
      const clipId = 'qclip-' + (o.id || 'q') + '-' + k;
      s += '<defs><clipPath id="' + clipId + '"><rect x="' + ax + '" y="' + ay +
        '" width="' + aw + '" height="' + ah + '"/></clipPath></defs>';
      s += '<text x="' + (px + pw / 2) + '" y="' + (py + 11) + '" text-anchor="middle" font-size="9.5" font-weight="600" fill="' +
        ink + '" font-family="Arial,sans-serif">' + esc(header[3 + k] || ('X' + (k + 1))) + '</text>';
      for (let t = 0; t <= 3; t++) {
        const yy = ay + (ah * t) / 3;
        s += '<line x1="' + ax + '" y1="' + yy + '" x2="' + (ax + aw) + '" y2="' + yy + '" stroke="#f4f6f9"/>';
        const yv = ymax - ((ymax - ymin) * t) / 3;
        s += '<text x="' + (ax - 4) + '" y="' + (yy + 2.6) + '" text-anchor="end" font-size="6.6" fill="#6b7484" font-family="Arial,sans-serif">' +
          fmtNum(yv, dg) + '</text>';
      }
      for (let t = 0; t <= 3; t++) {
        const xx = ax + (aw * t) / 3;
        const xv = xmin + ((xmax - xmin) * t) / 3;
        s += '<text x="' + xx + '" y="' + (ay + ah + 9) + '" text-anchor="middle" font-size="6.6" fill="#6b7484" font-family="Arial,sans-serif">' +
          fmtNum(xv, dg) + '</text>';
      }
      s += '<line x1="' + ax + '" y1="' + ay + '" x2="' + ax + '" y2="' + (ay + ah) + '" stroke="' + ink + '" stroke-width="1"/>';
      s += '<line x1="' + ax + '" y1="' + (ay + ah) + '" x2="' + (ax + aw) + '" y2="' + (ay + ah) + '" stroke="' + ink + '" stroke-width="1"/>';
      [y1, y2, ratio].forEach((arr, gi) => {
        const model = quadModel(xvals, arr);
        if (model && gi < 2) {
          let d = '';
          for (let q = 0; q <= 40; q++) {
            const xv = xmin + ((xmax - xmin) * q) / 40;
            d += (q ? 'L' : 'M') + X(xv).toFixed(1) + ',' + Y(model.pred(xv)).toFixed(1);
          }
          s += '<path d="' + d + '" fill="none" stroke="' + (gi ? c2 : c1) + '" stroke-width="' +
            (o.lineWidth || 1.4) + '" clip-path="url(#' + clipId + ')"/>';
        }
        if (model && gi === 2) {
          let d = '';
          for (let q = 0; q <= 40; q++) {
            const xv = xmin + ((xmax - xmin) * q) / 40;
            d += (q ? 'L' : 'M') + X(xv).toFixed(1) + ',' + Y(model.pred(xv)).toFixed(1);
          }
          s += '<path d="' + d + '" fill="none" stroke="' + c3 + '" stroke-width="1.2" stroke-dasharray="4 3"' +
            ' clip-path="url(#' + clipId + ')"/>';
        }
      });
      rows.forEach((r, i) => {
        const xv = Number(r[3 + k]);
        if (!Number.isFinite(xv)) return;
        if (Number.isFinite(y1[i])) s += '<circle cx="' + X(xv).toFixed(1) + '" cy="' + Y(y1[i]).toFixed(1) +
          '" r="' + (o.pointSize || 2.2) + '" fill="' + c1 + '" fill-opacity="0.75"/>';
        if (Number.isFinite(y2[i])) s += '<circle cx="' + X(xv).toFixed(1) + '" cy="' + Y(y2[i]).toFixed(1) +
          '" r="' + (o.pointSize || 2.2) + '" fill="#fff" stroke="' + c2 + '" stroke-width="0.8"/>';
        if (Number.isFinite(ratio[i])) s += '<path d="M' + (X(xv) - 3).toFixed(1) + ',' + (Y(ratio[i]) + 3).toFixed(1) +
          ' L' + X(xv).toFixed(1) + ',' + (Y(ratio[i]) - 3).toFixed(1) + ' L' + (X(xv) + 3).toFixed(1) + ',' +
          (Y(ratio[i]) + 3).toFixed(1) + ' Z" fill="' + c3 + '" fill-opacity="0.75"/>';
      });
      const m1 = quadModel(xvals, y1), m2 = quadModel(xvals, y2), m3 = quadModel(xvals, ratio);
      /* 统计文字放在图区下方、按三个系列分列：原来压在左上角的散点上，
       * 一密集就完全看不清；分列后 R² 与 p 各自成行，也不与刻度打架。 */
      const statY = ay + ah + 22;
      const colW = aw / 3;
      [m1, m2, m3].forEach((m, gi) => {
        const cx = ax + colW * gi;
        const col = [c1, c2, c3][gi];
        const r2 = m && Number.isFinite(m.r2) ? m.r2.toFixed(dg) : '—';
        const pv = m && Number.isFinite(m.p)
          ? (m.p < 0.001 ? '&lt;.001' : '=' + m.p.toFixed(3).replace(/^0/, ''))
          : '=—';
        s += '<text x="' + cx.toFixed(1) + '" y="' + statY.toFixed(1) + '" font-size="6.4" fill="' + col +
          '" font-family="Arial,sans-serif">R²=' + r2 + '</text>';
        s += '<text x="' + cx.toFixed(1) + '" y="' + (statY + 9).toFixed(1) + '" font-size="6.0" fill="#8a8f98"' +
          ' font-family="Arial,sans-serif">p' + pv + '</text>';
      });
    }
    s += '</g>';
    return s;
  }

  function fitScatterMarkup(o) {
    const w = o.w || 360, h = o.h || 260;
    const rows = (o.rows || []).filter((r) => Number.isFinite(Number(r[0])) && Number.isFinite(Number(r[1])));
    if (!rows.length) return chartMarkup(Object.assign({}, o, { chart: 'scatter' }));
    const L = 58, R = 74, T = o.title ? 34 : 18, B = 48;
    const pw = Math.max(10, w - L - R), ph = Math.max(10, h - T - B);
    const ink = o.stroke || '#333f4f';
    const groups = [];
    rows.forEach((r) => { const g = String(r[2] == null || r[2] === '' ? 'All' : r[2]); if (groups.indexOf(g) < 0) groups.push(g); });
    const xsAll = rows.map((r) => Number(r[0])), ysAll = rows.map((r) => Number(r[1]));
    const xmax = Math.max.apply(null, xsAll) * 1.05 || 1;
    const ymax = Math.max.apply(null, ysAll) * 1.08 || 1;
    const xmin = Math.min(0, Math.min.apply(null, xsAll));
    const ymin = Math.min(0, Math.min.apply(null, ysAll));
    const X = (v) => L + ((v - xmin) / (xmax - xmin || 1)) * pw;
    const Y = (v) => T + ph - ((v - ymin) / (ymax - ymin || 1)) * ph;
    const fs = Math.max(8, Math.min(11, w / 44));
    let s = '<g transform="translate(' + o.x + ',' + o.y + ')">';
    for (let i = 0; i <= 4; i++) {
      const v = ymin + ((ymax - ymin) * i) / 4, y = Y(v);
      s += '<line x1="' + L + '" y1="' + y.toFixed(1) + '" x2="' + (L + pw) + '" y2="' + y.toFixed(1) +
        '" stroke="#eef1f5" stroke-width="1"/>';
      s += '<text x="' + (L - 7) + '" y="' + (y + 3).toFixed(1) + '" text-anchor="end" font-size="' + fs +
        '" fill="#6b7484" font-family="Arial,sans-serif">' + (Math.abs(v) >= 100 ? Math.round(v) : v.toFixed(1)) + '</text>';
    }
    for (let i = 0; i <= 5; i++) {
      const v = xmin + ((xmax - xmin) * i) / 5, x = X(v);
      s += '<line x1="' + x.toFixed(1) + '" y1="' + T + '" x2="' + x.toFixed(1) + '" y2="' + (T + ph) +
        '" stroke="#f6f7f9" stroke-width="1"/>';
      s += '<text x="' + x.toFixed(1) + '" y="' + (T + ph + fs + 5) + '" text-anchor="middle" font-size="' + fs +
        '" fill="#6b7484" font-family="Arial,sans-serif">' + (Math.abs(v) >= 100 ? Math.round(v) : v.toFixed(1)) + '</text>';
    }
    s += '<line x1="' + L + '" y1="' + T + '" x2="' + L + '" y2="' + (T + ph) + '" stroke="' + ink + '" stroke-width="1.4"/>';
    s += '<line x1="' + L + '" y1="' + (T + ph) + '" x2="' + (L + pw) + '" y2="' + (T + ph) + '" stroke="' + ink + '" stroke-width="1.4"/>';
    groups.forEach((g, gi) => {
      const color = CHART_PAL[gi % CHART_PAL.length];
      const pts = rows.filter((r) => String(r[2] == null || r[2] === '' ? 'All' : r[2]) === g);
      pts.forEach((r) => {
        s += '<circle cx="' + X(Number(r[0])).toFixed(1) + '" cy="' + Y(Number(r[1])).toFixed(1) +
          '" r="' + (o.pointSize || 3) + '" fill="' + color + '" fill-opacity="0.78" stroke="#fff" stroke-width="0.5"/>';
      });
      if (pts.length >= 3) {
        const xs = pts.map((r) => Number(r[0])), ys = pts.map((r) => Number(r[1]));
        const co = polyfit(xs, ys, 2);
        if (co) {
          const a = Math.min.apply(null, xs), b = Math.max.apply(null, xs);
          const steps = 70;
          let d = '';
          for (let i = 0; i <= steps; i++) {
            const x = a + ((b - a) * i) / steps;
            const y = co[0] + co[1] * x + co[2] * x * x;
            d += (i ? 'L' : 'M') + X(x).toFixed(1) + ',' + Y(y).toFixed(1);
          }
          s += '<path d="' + d + '" fill="none" stroke="' + color + '" stroke-width="' +
            (o.lineWidth || 1.8) + '" stroke-linecap="round"/>';
        }
      }
      const ly = T + 8 + gi * 17;
      s += '<circle cx="' + (L + pw + 18) + '" cy="' + ly + '" r="4" fill="' + color + '"/>';
      s += '<text x="' + (L + pw + 27) + '" y="' + (ly + 3.5) + '" font-size="' + fs +
        '" fill="#4a5468" font-family="Arial,sans-serif">' + esc(g) + '</text>';
    });
    if (o.title) s += '<text x="' + (w / 2) + '" y="19" text-anchor="middle" font-size="' + (fs + 2) +
      '" font-weight="600" fill="' + ink + '" font-family="Arial,sans-serif">' + esc(o.title) + '</text>';
    const xl = (o.header && o.header[0]) || o.xlabel || '';
    const yl = (o.header && o.header[1]) || o.ylabel || '';
    if (xl) s += '<text x="' + (L + pw / 2) + '" y="' + (h - 8) + '" text-anchor="middle" font-size="' + (fs + 1) +
      '" fill="' + ink + '" font-family="Arial,sans-serif">' + esc(xl) + '</text>';
    if (yl) s += '<text x="14" y="' + (T + ph / 2) + '" text-anchor="middle" font-size="' + (fs + 1) +
      '" fill="' + ink + '" font-family="Arial,sans-serif" transform="rotate(-90 14 ' + (T + ph / 2) + ')">' + esc(yl) + '</text>';
    s += '</g>';
    return s;
  }

  function chartMarkup(o) {
    if (o.chart === 'fit') return fitScatterMarkup(o);
    if (o.chart === 'quad') return quadMatrixMarkup(o);
    const w = o.w || 320, h = o.h || 220;
    const rows = o.rows || [];
    if (!rows.length) {
      return '<rect x="' + o.x + '" y="' + o.y + '" width="' + w + '" height="' + h +
        '" fill="#fafbfc" stroke="#c7ccd6" stroke-dasharray="5 4"/>' +
        '<text x="' + (o.x + w / 2) + '" y="' + (o.y + h / 2) + '" text-anchor="middle" font-size="12" fill="#8b94a5">no data</text>';
    }
    const L = Math.max(38, Math.min(64, w * 0.16));
    const T = o.title ? 30 : 16;
    const B = 40, R = 14;
    const pw = Math.max(10, w - L - R), ph = Math.max(10, h - T - B);
    const fs = Math.max(7, Math.min(11, w / 42));
    const ink = o.stroke || '#333f4f';

    const series = [];
    const nCol = rows[0].length;
    for (let c = 1; c < nCol; c++) series.push(rows.map((r) => Number(r[c]) || 0));
    const labels = rows.map((r) => String(r[0] == null ? '' : r[0]));

    const allVals = [].concat.apply([], series);
    const maxV = Math.max.apply(null, allVals.concat([1]));
    const minV = Math.min.apply(null, allVals.concat([0]));
    const top = maxV > 0 ? maxV * 1.08 : maxV * 0.9;
    const bottom = minV < 0 ? minV * 1.08 : 0;
    const Y = (v) => T + ph - ((v - bottom) / (top - bottom || 1)) * ph;
    const X0 = L;

    let s = '<g transform="translate(' + o.x + ',' + o.y + ')">';

    if (o.chart === 'pie') {
      const vals = series[0] || [];
      const total = vals.reduce((a, b) => a + Math.abs(b), 0) || 1;
      const cx = w / 2, cy = h / 2 + 4, rr = Math.min(w, h) * 0.34;
      let ang = -Math.PI / 2;
      vals.forEach((v, i) => {
        const a2 = ang + (Math.abs(v) / total) * Math.PI * 2;
        const x1 = cx + Math.cos(ang) * rr, y1 = cy + Math.sin(ang) * rr;
        const x2 = cx + Math.cos(a2) * rr, y2 = cy + Math.sin(a2) * rr;
        const large = a2 - ang > Math.PI ? 1 : 0;
        s += '<path d="M' + cx + ',' + cy + ' L' + x1.toFixed(1) + ',' + y1.toFixed(1) +
          ' A' + rr + ',' + rr + ' 0 ' + large + ' 1 ' + x2.toFixed(1) + ',' + y2.toFixed(1) +
          ' Z" fill="' + CHART_PAL[i % CHART_PAL.length] + '" stroke="#fff" stroke-width="1"/>';
        const mid = (ang + a2) / 2;
        const lx = cx + Math.cos(mid) * rr * 0.62, ly = cy + Math.sin(mid) * rr * 0.62;
        if (Math.abs(v) / total > 0.06) {
          s += '<text x="' + lx.toFixed(1) + '" y="' + ly.toFixed(1) + '" text-anchor="middle" font-size="' +
            fs + '" fill="#fff" font-family="Arial,sans-serif">' + Math.round(Math.abs(v) / total * 100) + '%</text>';
        }
        ang = a2;
      });
      if (o.title) s += '<text x="' + (w / 2) + '" y="18" text-anchor="middle" font-size="' + (fs + 2) +
        '" font-weight="600" fill="' + ink + '" font-family="Arial,sans-serif">' + esc(o.title) + '</text>';
      s += '</g>';
      return s;
    }

    /* 坐标轴与刻度 */
    const ticks = 4;
    for (let i = 0; i <= ticks; i++) {
      const v = bottom + ((top - bottom) * i) / ticks;
      const y = Y(v);
      s += '<line x1="' + X0 + '" y1="' + y.toFixed(1) + '" x2="' + (X0 + pw) + '" y2="' + y.toFixed(1) +
        '" stroke="#e8ecf2" stroke-width="1"/>';
      s += '<text x="' + (X0 - 6) + '" y="' + (y + 3).toFixed(1) + '" text-anchor="end" font-size="' + fs +
        '" fill="#6b7484" font-family="Arial,sans-serif">' + (Math.abs(v) >= 100 ? Math.round(v) : v.toFixed(1)) + '</text>';
    }
    s += '<line x1="' + X0 + '" y1="' + T + '" x2="' + X0 + '" y2="' + (T + ph) + '" stroke="' + ink + '" stroke-width="1.4"/>';
    s += '<line x1="' + X0 + '" y1="' + (T + ph) + '" x2="' + (X0 + pw) + '" y2="' + (T + ph) + '" stroke="' + ink + '" stroke-width="1.4"/>';

    const n = labels.length;
    if (o.chart === 'bar') {
      const groupW = pw / Math.max(1, n);
      const barW = Math.max(2, (groupW * 0.72) / Math.max(1, series.length));
      labels.forEach((lb, i) => {
        series.forEach((se, k) => {
          const v = se[i];
          const x = X0 + i * groupW + groupW * 0.14 + k * barW;
          const y = Y(Math.max(0, v)), y0 = Y(0);
          s += '<rect x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + barW.toFixed(1) +
            '" height="' + Math.abs(y0 - y).toFixed(1) + '" fill="' + CHART_PAL[k % CHART_PAL.length] + '"/>';
        });
        if (n <= 12) {
          s += '<text x="' + (X0 + i * groupW + groupW / 2).toFixed(1) + '" y="' + (T + ph + fs + 4) +
            '" text-anchor="middle" font-size="' + fs + '" fill="#5b6577" font-family="Arial,sans-serif">' + esc(lb) + '</text>';
        }
      });
    } else if (o.chart === 'line') {
      const step = n > 1 ? pw / (n - 1) : pw;
      series.forEach((se, k) => {
        const d = se.map((v, i) => (i ? 'L' : 'M') + (X0 + i * step).toFixed(1) + ',' + Y(v).toFixed(1)).join(' ');
        s += '<path d="' + d + '" fill="none" stroke="' + CHART_PAL[k % CHART_PAL.length] +
          '" stroke-width="1.8" stroke-linejoin="round"/>';
        if (n <= 24) {
          se.forEach((v, i) => {
            s += '<circle cx="' + (X0 + i * step).toFixed(1) + '" cy="' + Y(v).toFixed(1) +
              '" r="2.2" fill="' + CHART_PAL[k % CHART_PAL.length] + '"/>';
          });
        }
      });
      labels.forEach((lb, i) => {
        if (n <= 12) {
          s += '<text x="' + (X0 + i * step).toFixed(1) + '" y="' + (T + ph + fs + 4) +
            '" text-anchor="middle" font-size="' + fs + '" fill="#5b6577" font-family="Arial,sans-serif">' + esc(lb) + '</text>';
        }
      });
    } else if (o.chart === 'scatter') {
      const xs = series[0] || [], ys = series[1] || series[0] || [];
      const xmin = Math.min.apply(null, xs.concat([0])), xmax = Math.max.apply(null, xs.concat([1]));
      const X = (v) => X0 + ((v - xmin) / (xmax - xmin || 1)) * pw;
      xs.forEach((xv, i) => {
        s += '<circle cx="' + X(xv).toFixed(1) + '" cy="' + Y(ys[i] || 0).toFixed(1) +
          '" r="3" fill="' + CHART_PAL[0] + '" fill-opacity="0.72"/>';
      });
    } else if (o.chart === 'box') {
      /* 箱线：每组一列，画 Q1/Q2/Q3 与 1.5IQR 触须。医学里比柱状图诚实得多 */
      const groupW = pw / Math.max(1, n);
      const bw = Math.max(8, groupW * 0.42);
      labels.forEach((lb, i) => {
        const arr = series.map((se) => se[i]).sort((a, b) => a - b);
        const q = (p) => {
          const idx = (arr.length - 1) * p;
          const lo = Math.floor(idx), hi = Math.ceil(idx);
          return arr[lo] + (arr[hi] - arr[lo]) * (idx - lo);
        };
        const q1 = q(0.25), q2 = q(0.5), q3 = q(0.75);
        const iqr = q3 - q1 || 1;
        const lo = Math.max(arr[0], q1 - 1.5 * iqr);
        const hi = Math.min(arr[arr.length - 1], q3 + 1.5 * iqr);
        const cx = X0 + i * groupW + groupW / 2;
        s += '<line x1="' + cx + '" y1="' + Y(hi).toFixed(1) + '" x2="' + cx + '" y2="' + Y(lo).toFixed(1) +
          '" stroke="' + ink + '" stroke-width="1.2"/>';
        s += '<line x1="' + (cx - bw / 3) + '" y1="' + Y(hi).toFixed(1) + '" x2="' + (cx + bw / 3) + '" y2="' + Y(hi).toFixed(1) + '" stroke="' + ink + '"/>';
        s += '<line x1="' + (cx - bw / 3) + '" y1="' + Y(lo).toFixed(1) + '" x2="' + (cx + bw / 3) + '" y2="' + Y(lo).toFixed(1) + '" stroke="' + ink + '"/>';
        s += '<rect x="' + (cx - bw / 2) + '" y="' + Y(q3).toFixed(1) + '" width="' + bw +
          '" height="' + Math.max(1, Math.abs(Y(q1) - Y(q3))).toFixed(1) + '" fill="#fff" stroke="' + ink + '" stroke-width="1.3"/>';
        s += '<line x1="' + (cx - bw / 2) + '" y1="' + Y(q2).toFixed(1) + '" x2="' + (cx + bw / 2) + '" y2="' + Y(q2).toFixed(1) +
          '" stroke="' + ink + '" stroke-width="2"/>';
        s += '<text x="' + cx + '" y="' + (T + ph + fs + 4) + '" text-anchor="middle" font-size="' + fs +
          '" fill="#5b6577" font-family="Arial,sans-serif">' + esc(lb) + '</text>';
      });
    }

    if (o.title) {
      s += '<text x="' + (w / 2) + '" y="18" text-anchor="middle" font-size="' + (fs + 2) +
        '" font-weight="600" fill="' + ink + '" font-family="Arial,sans-serif">' + esc(o.title) + '</text>';
    }
    if (o.xlabel) {
      s += '<text x="' + (X0 + pw / 2) + '" y="' + (h - 6) + '" text-anchor="middle" font-size="' + fs +
        '" fill="#5b6577" font-family="Arial,sans-serif">' + esc(o.xlabel) + '</text>';
    }
    s += '</g>';
    return s;
  }


  /* ── 表格 ─────────────────────────────────────────────
   * 医学图里的表格几乎都是「分组 × 时间点」的小矩阵，用矢量渲染而不是贴图：
   * 投稿时整版缩放、改字体、导 PDF 都不糊；单元格内容还能一起复制出去。
   * 单元格覆盖写成稀疏对象 { "r,c": {...} }，没写的走全局默认值。
   */
  /* ── 表格几何 ─────────────────────────────────────────────
   * colW / rowH 是**权重**数组（默认全 1），不是像素：这样改画布尺寸、
   * 缩放对象时列宽按比例走，不会出现「拉宽表格后中间一列还是 80px」。
   * merges 存 [r0,c0,r1,c1] 区间；渲染时跳过区间内部的网格线。
   */
  function colWidths(o) {
    const n = Math.max(1, o.cols || 1);
    const src = (o.colW && o.colW.length === n) ? o.colW : null;
    const arr = src ? src.map((v) => (Number(v) > 0 ? Number(v) : 1)) : new Array(n).fill(1);
    const sum = arr.reduce((a, b) => a + b, 0) || n;
    const total = o.w || 400;
    return arr.map((v) => total * v / sum);
  }

  function rowHeights(o) {
    const n = Math.max(1, o.rows || 1);
    const src = (o.rowH && o.rowH.length === n) ? o.rowH : null;
    const arr = src ? src.map((v) => (Number(v) > 0 ? Number(v) : 1)) : new Array(n).fill(1);
    const sum = arr.reduce((a, b) => a + b, 0) || n;
    const total = o.h || 200;
    return arr.map((v) => total * v / sum);
  }

  function offsets(sizes) {
    const out = [0];
    for (let i = 0; i < sizes.length; i++) out.push(out[i] + sizes[i]);
    return out;
  }

  function mergeFor(o, r, c) {
    const ms = o.merges || [];
    for (let i = 0; i < ms.length; i++) {
      const m = ms[i];
      if (!m || m.length < 4) continue;
      if (r >= m[0] && r <= m[2] && c >= m[1] && c <= m[3]) return m;
    }
    return null;
  }

  function cellRect(o, r, c) {
    const xs = offsets(colWidths(o));
    const ys = offsets(rowHeights(o));
    const m = mergeFor(o, r, c);
    const r0 = m ? m[0] : r, c0 = m ? m[1] : c;
    const r1 = m ? Math.min(m[2], (o.rows || 1) - 1) : r;
    const c1 = m ? Math.min(m[3], (o.cols || 1) - 1) : c;
    return { x: o.x + xs[c0], y: o.y + ys[r0],
      w: xs[c1 + 1] - xs[c0], h: ys[r1 + 1] - ys[r0], r0, c0, r1, c1 };
  }

  function cellAt(o, px, py) {
    const cw = colWidths(o), rh = rowHeights(o);
    let x = o.x, c = 0;
    while (c < cw.length - 1 && px > x + cw[c]) { x += cw[c]; c += 1; }
    let y = o.y, r = 0;
    while (r < rh.length - 1 && py > y + rh[r]) { y += rh[r]; r += 1; }
    const m = mergeFor(o, r, c);
    return m ? [m[0], m[1]] : [r, c];
  }

  function cellOf(o, r, c) {
    return (o.cells && o.cells[r + ',' + c]) || {};
  }

  function tableMarkup(o) {
    const rows = Math.max(1, o.rows || 4);
    const cols = Math.max(1, o.cols || 4);
    const bw = o.borderWidth == null ? 1 : o.borderWidth;
    const bc = o.border || '#8b949e';
    const baseFill = o.cellFill == null ? '#ffffff' : o.cellFill;
    const fs = o.fontSize || 13;
    const font = o.font || 'Arial';
    const xs = offsets(colWidths(o));
    const ys = offsets(rowHeights(o));
    const merges = (o.merges || []).filter((m) => m && m.length >= 4);
    const inMergeNotAnchor = (r, c) => {
      const m = mergeFor(o, r, c);
      return m && !(m[0] === r && m[1] === c);
    };
    let s = '';

    /* 单元格底色（只画非合并区的从属格，避免盖住合并后的文字） */
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        if (inMergeNotAnchor(r, c)) continue;
        const cell = cellOf(o, r, c);
        const f = cell.fill || (r === 0 && o.headerRow ? (o.headFill || '#f1f4f9') : baseFill);
        if (!f || f === 'none') continue;
        const b = cellRect(o, r, c);
        s += '<rect x="' + b.x + '" y="' + b.y + '" width="' + b.w + '" height="' + b.h +
          '" fill="' + f + '"/>';
      }
    }

    const dash = o.borderDash ? ' stroke-dasharray="' + o.borderDash + ' ' +
      Math.round(o.borderDash * 0.8) + '"' : '';
    if (bw > 0) {
      /* 竖线：逐段判断这一行要不要画（合并跨过该列时整段跳过） */
      for (let c = 1; c < cols; c++) {
        let runStart = null;
        for (let r = 0; r <= rows; r++) {
          const spans = r < rows && merges.some((m) => m[1] < c && c <= m[3] && r >= m[0] && r <= m[2]);
          if (r < rows && !spans) {
            if (runStart === null) runStart = r;
          } else if (runStart !== null) {
            s += '<line x1="' + (o.x + xs[c]) + '" y1="' + (o.y + ys[runStart]) +
              '" x2="' + (o.x + xs[c]) + '" y2="' + (o.y + ys[r]) + '" stroke="' + bc +
              '" stroke-width="' + bw + '"' + dash + '/>';
            runStart = null;
          }
        }
      }
      /* 横线 */
      for (let r = 1; r < rows; r++) {
        let runStart = null;
        for (let c = 0; c <= cols; c++) {
          const spans = c < cols && merges.some((m) => m[0] < r && r <= m[2] && c >= m[1] && c <= m[3]);
          if (c < cols && !spans) {
            if (runStart === null) runStart = c;
          } else if (runStart !== null) {
            s += '<line x1="' + (o.x + xs[runStart]) + '" y1="' + (o.y + ys[r]) +
              '" x2="' + (o.x + xs[c]) + '" y2="' + (o.y + ys[r]) + '" stroke="' + bc +
              '" stroke-width="' + bw + '"' + dash + '/>';
            runStart = null;
          }
        }
      }
      s += '<rect x="' + o.x + '" y="' + o.y + '" width="' + (o.w || 400) + '" height="' + (o.h || 200) +
        '" fill="none" stroke="' + bc + '" stroke-width="' + Math.max(bw, 1) + '"' + dash + '/>';
    }

    /* 文字 */
    const pad = o.pad == null ? 6 : o.pad;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        if (inMergeNotAnchor(r, c)) continue;
        const cell = cellOf(o, r, c);
        const txt = cell.text;
        if (txt == null || txt === '') continue;
        const b = cellRect(o, r, c);
        const al = cell.align || o.align || 'center';
        const va = cell.valign || o.valign || 'middle';
        const tx = al === 'left' ? b.x + pad : al === 'right' ? b.x + b.w - pad : b.x + b.w / 2;
        const ty = va === 'top' ? b.y + pad + fs * 0.8 : va === 'bottom' ? b.y + b.h - pad - fs * 0.2 : b.y + b.h / 2;
        const anchor = al === 'left' ? 'start' : al === 'right' ? 'end' : 'middle';
        const baseline = va === 'middle' ? 'central' : 'auto';
        const csize = cell.size || fs;
        s += '<text x="' + tx + '" y="' + ty + '" text-anchor="' + anchor + '" dominant-baseline="' +
          baseline + '" font-size="' + csize + '" font-family="' + (cell.font || font) +
          ',sans-serif" fill="' + (cell.color || o.textColor || '#1c2230') + '"' +
          ((cell.bold || (r === 0 && o.headerRow && o.headBold !== false)) ? ' font-weight="700"' : '') +
          (cell.italic ? ' font-style="italic"' : '') + '>' + esc(String(txt)) + '</text>';
      }
    }
    return s;
  }

  /* 饱和度与发光：用 SVG filter 原语（feColorMatrix / feGaussianBlur），
   * 不用 CSS filter —— 后者在 canvas.drawImage 渲染 SVG 时不生效，导出会静默丢效果。 */
  function fxMarkup(o, inner) {
    const sat = o.sat == null ? 100 : o.sat;
    const glow = o.glow || 0;
    if (sat === 100 && !glow) return inner;
    const fid = 'fx-' + String(o.id).replace(/[^\w-]/g, '');
    let f = '<filter id="' + fid + '" x="-25%" y="-25%" width="150%" height="150%">';
    if (sat !== 100) f += '<feColorMatrix type="saturate" values="' + (sat / 100) + '"/>';
    if (glow > 0) {
      f += '<feGaussianBlur in="SourceGraphic" stdDeviation="' + (glow / 3).toFixed(2) +
        '" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>';
    }
    f += '</filter>';
    return '<defs>' + f + '</defs><g filter="url(#' + fid + ')">' + inner + '</g>';
  }

  /* 新建表格：默认 4×4，首行当表头并给一点底色 —— 医学表多是「分组 / 基线 / 随访」结构。
   * colW / rowH 初值为全 1 的权重数组，拖动列边时会被改写成实际比例。 */
  function makeTable(opt) {
    const o = Object.assign({
      rows: 4, cols: 4, headerRow: true, headFill: '#f1f4f9',
      cellFill: '#ffffff', border: '#8b949e', borderWidth: 1, borderDash: 0,
      fontSize: 13, textColor: '#1c2230', font: 'Arial', pad: 6,
      merges: [],
    }, opt || {});
    const rows = o.rows, cols = o.cols;
    o.colW = new Array(cols).fill(1);
    o.rowH = (o.rowH && o.rowH.length === rows) ? o.rowH : new Array(rows).fill(1);
    const cells = o.cells || {};
    const head = ['', '基线', '6 个月', '12 个月'];
    for (let c = 0; c < cols; c++) {
      if (!cells['0,' + c]) cells['0,' + c] = { text: head[c] != null ? head[c] : '列 ' + (c + 1) };
    }
    for (let r = 1; r < rows; r++) {
      if (!cells[r + ',0']) cells[r + ',0'] = { text: '组 ' + r, align: 'left' };
    }
    o.cells = cells;
    return o;
  }

  function objectMarkup(o, byId) {
    let inner = '';
    switch (o.type) {
      case 'icon': inner = iconMarkup(o); break;
      case 'text': inner = textMarkup(o); break;
      case 'shape': inner = shapeMarkup(o); break;
      case 'bracket': inner = bracketMarkup(o); break;
      case 'line': inner = lineMarkup(o); break;
      case 'path': inner = pathMarkup(o); break;
      case 'chart': inner = chartMarkup(o); break;
      case 'svg': inner = svgMarkup(o); break;
      case 'table': inner = tableMarkup(o); break;
      case 'arrow': inner = arrowMarkup(o, byId); break;
      case 'rect': inner = shapeMarkup(Object.assign({ shape: 'rect' }, o)); break;   // 旧文档兼容
      default: inner = '';
    }
    if (!inner) return '';
    /* 图注：挂在对象自己身上，渲染在包围盒下方。
     * 这样拖动、缩放、旋转都不用额外逻辑——它天然跟着走，不会像「图 + 独立文本框」
     * 那样拖一下图片、字就留在原地。 */
    if (o.caption) {
      const cb = bboxOf(o);
      if (cb) {
        inner += '<text x="' + cb.cx + '" y="' + (cb.y + cb.h + (o.captionGap == null ? 16 : o.captionGap)) +
          '" text-anchor="middle" font-size="' + (o.captionSize || 11) + '" font-family="Arial,sans-serif" fill="' +
          (o.captionColor || '#4a5468') + '">' + esc(String(o.caption)) + '</text>';
      }
    }
    if (_editor) {
      const hb = bboxOf(o);
      if (hb) {
        /* 放在对象下面：不遮挡图形自身的描边，但补上空心区域的命中。
         * 旋转过的对象要把命中区一起转，否则点旋转后的边缘点不中。 */
        let hit = '<rect x="' + hb.x + '" y="' + hb.y + '" width="' + Math.max(1, hb.w) +
          '" height="' + Math.max(1, hb.h) + '" fill="transparent" stroke="none"/>';
        if (o.rotate) {
          hit = '<g transform="rotate(' + o.rotate + ' ' + hb.cx + ' ' + hb.cy + ')">' + hit + '</g>';
        }
        inner = hit + inner;
      }
    }
    return fxMarkup(o, inner);
  }

  const DEFS =
    '<defs><style>' +
    '.s{fill:none;stroke:var(--ink,#2b3245);stroke-width:1.7;stroke-linejoin:round;stroke-linecap:round}' +
    '.f{fill:var(--fill,#fff);stroke:var(--ink,#2b3245);stroke-width:1.7;stroke-linejoin:round}' +
    '</style>' +
    '<marker id="ar-act" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
    '<path d="M2 1 L8 5 L2 9 Z" fill="context-stroke" stroke="context-stroke" stroke-width="1"/></marker>' +
    '<marker id="ar-open" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">' +
    '<path d="M2 1 L8 5 L2 9" fill="none" stroke="context-stroke" stroke-width="1.6" stroke-linecap="round"/></marker>' +
    '<marker id="ar-dot" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">' +
    '<circle cx="5" cy="5" r="3.4" fill="context-stroke"/></marker>' +
    '<marker id="ar-inh" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
    '<path d="M8 1 L8 9" fill="none" stroke="context-stroke" stroke-width="1.8"/></marker>' +
    '<marker id="ar-ind" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
    '<path d="M2 1 L8 5 L2 9 Z" fill="context-stroke" stroke-dasharray="2 2"/></marker>' +
    '<marker id="ar-tr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
    '<path d="M2 1 L8 5 L2 9 Z" fill="#fff" stroke="context-stroke" stroke-width="1.2"/></marker>' +
    '</defs>';

  function sceneToSvg(scene, opts) {
    const o = opts || {};
    _editor = !!o.editor;
    const byId = {};
    (scene.objects || []).forEach((it) => { byId[it.id] = it; });
    const body = (scene.objects || []).slice()
      .filter((it) => !it.hidden || o.showHidden)
      .sort((a, b) => (a.z || 0) - (b.z || 0))
      .map((it) => {
        let inner = objectMarkup(it, byId);
        if (!inner) return '';
        /* 翻转在包围盒中心做，对所有类型统一生效：
         * 线段的端点已经在 dFlip 里换过了，这里只管图标/形状/文字 */
        if (it.flipX || it.flipY) {
          const b = bboxOf(it);
          if (b) {
            inner = '<g transform="translate(' + b.cx + ',' + b.cy + ') scale(' +
              (it.flipX ? -1 : 1) + ',' + (it.flipY ? -1 : 1) + ') translate(' +
              (-b.cx) + ',' + (-b.cy) + ')">' + inner + '</g>';
          }
        }
        return '<g data-oid="' + it.id + '">' + inner + '</g>';
      }).join('');
    /* box：只导出某块区域（导出选中对象时用）。不传就是整张画布 */
    const box = o.box || { x: 0, y: 0, w: scene.canvas.w, h: scene.canvas.h };
    const bg = (o.background === false || o.transparent)
      ? ''
      : '<rect x="' + box.x + '" y="' + box.y + '" width="' + box.w + '" height="' + box.h +
        '" fill="' + (scene.canvas.bg && scene.canvas.bg !== 'transparent' ? scene.canvas.bg : '#fff') + '"/>';
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + Math.round(box.w) + '" height="' + Math.round(box.h) +
      '" viewBox="' + box.x + ' ' + box.y + ' ' + box.w + ' ' + box.h + '">' + DEFS + bg + body + '</svg>';
  }

  function thumbSvg(scene) {
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(sceneToSvg(scene, { background: true }));
  }

  /* 模板缩略图：按内容包围盒裁，而不是整张画布。
   * 很多模板只占画布中间一条（透析通路 666×127 放在 840×630 里），
   * 整画布缩到 160px 宽，图形只剩一道细线，看不出是什么。
   * 由预览卡片负责居中和等比缩放。 */
  function contentThumbSvg(scene, pad) {
    const b = unionBox(scene.objects || []);
    if (!b) return thumbSvg(scene);
    const p = pad == null ? 24 : pad;
    const w = b.w + p * 2, h = b.h + p * 2;
    const box = { x: b.cx - w / 2, y: b.cy - h / 2, w, h };
    return 'data:image/svg+xml;charset=utf-8,' +
      encodeURIComponent(sceneToSvg(scene, { background: true, box }));
  }

  /* ------------------------------ 吸附 ------------------------------ */

  function snap(box, others, thr) {
    const t = thr || 6;
    const cands = [];
    others.forEach((b) => {
      cands.push({ axis: 'x', a: box.x, b: b.x }, { axis: 'x', a: box.x + box.w, b: b.x + b.w },
        { axis: 'x', a: box.x + box.w / 2, b: b.x + b.w / 2 },
        { axis: 'y', a: box.y, b: b.y }, { axis: 'y', a: box.y + box.h, b: b.y + b.h },
        { axis: 'y', a: box.y + box.h / 2, b: b.y + b.h / 2 });
    });
    let dx = 0, dy = 0, bestX = t + 1, bestY = t + 1, lineX = null, lineY = null;
    cands.forEach((c) => {
      const d = c.b - c.a;
      if (c.axis === 'x' && Math.abs(d) < Math.abs(bestX)) { bestX = d; dx = d; lineX = c.b; }
      if (c.axis === 'y' && Math.abs(d) < Math.abs(bestY)) { bestY = d; dy = d; lineY = c.b; }
    });
    const lines = [];
    if (Math.abs(bestX) <= t && lineX != null) lines.push({ x1: lineX, y1: 0, x2: lineX, y2: 1e4 });
    else dx = 0;
    if (Math.abs(bestY) <= t && lineY != null) lines.push({ x1: 0, y1: lineY, x2: 1e4, y2: lineY });
    else dy = 0;
    return { dx, dy, lines };
  }

  /* ------------------------------ 模型 DSL ------------------------------ */

  const OP_MAP = {
    input: { label: '输入', fill: '#F1F5F9', ink: '#475569' },
    conv: { label: 'Conv', fill: '#E8F0FF', ink: '#1D4ED8' },
    pool: { label: 'Pool', fill: '#EAF6F0', ink: '#0F6E56' },
    bn: { label: 'BN', fill: '#F3F0FF', ink: '#5B21B6' },
    relu: { label: 'ReLU', fill: '#FFF4E6', ink: '#9A5B12' },
    gelu: { label: 'GELU', fill: '#FFF4E6', ink: '#9A5B12' },
    fc: { label: 'FC', fill: '#FDEFF4', ink: '#9D174D' },
    gap: { label: 'GAP', fill: '#EAF6F0', ink: '#0F6E56' },
    concat: { label: 'Concat', fill: '#F3F0FF', ink: '#5B21B6' },
    add: { label: 'Add', fill: '#F3F0FF', ink: '#5B21B6' },
    dropout: { label: 'Dropout', fill: '#F1F5F9', ink: '#475569' },
    attn: { label: 'Attention', fill: '#E8F0FF', ink: '#1D4ED8' },
    mhsa: { label: 'MHSA', fill: '#E8F0FF', ink: '#1D4ED8' },
    transformer: { label: 'Transformer', fill: '#E8F0FF', ink: '#1D4ED8' },
    lstm: { label: 'LSTM', fill: '#EAF6F0', ink: '#0F6E56' },
    softmax: { label: 'Softmax', fill: '#FDEFF4', ink: '#9D174D' },
    loss: { label: 'Loss', fill: '#FDECEC', ink: '#A32D2D' },
    unet: { label: 'U-Net', fill: '#E8F0FF', ink: '#1D4ED8' },
  };
  const ALIAS = { maxpool: 'pool', avgpool: 'pool', conv2d: 'conv', conv1d: 'conv',
    linear: 'fc', dense: 'fc', batchnorm: 'bn', sigmoid: 'relu', tanh: 'relu', relu6: 'relu', selfattention: 'attn' };

  function parseSpec(spec) {
    const raw = String(spec || '').replace(/[，、]/g, ',').replace(/→|->|—>|=>/g, '>');
    return raw.split('>').map((s) => s.trim()).filter(Boolean).map((seg) => {
      const m = seg.match(/^([A-Za-z_][A-Za-z0-9_\-]*)\s*(?:\((.*)\))?$/);
      if (!m) return { name: seg.toLowerCase(), args: [], kv: {} };
      const args = [], kv = {};
      (m[2] || '').split(/[,;]/).map((s) => s.trim()).filter(Boolean).forEach((tok) => {
        const eq = tok.split('=');
        if (eq.length === 2) { kv[eq[0].trim().toLowerCase()] = eq[1].trim(); return; }
        const tight = tok.match(/^([kspg])(\d+)$/i);
        if (tight) { kv[tight[1].toLowerCase()] = tight[2]; return; }
        args.push(tok);
      });
      return { name: m[1].toLowerCase(), args, kv };
    });
  }

  function outSize(hw, op) {
    const k = parseInt(op.kv.k || op.args[2] || 0, 10);
    const s = parseInt(op.kv.s || op.args[3] || 1, 10) || 1;
    const p = parseInt(op.kv.p || 0, 10) || 0;
    if (!k || !hw) return null;
    return Math.floor((hw + 2 * p - k) / s) + 1;
  }

  function buildModelScene(spec, opt) {
    const ops = parseSpec(spec);
    const scene = blank('model');
    const bw = 104, bh = 52, gap = 28, padTop = 78, perRow = 6;
    let hw = parseInt((opt && opt.inputSize) || 0, 10) || 0;
    let lastId = null;
    ops.forEach((op, i) => {
      const map = OP_MAP[ALIAS[op.name] || op.name] || { label: op.name.toUpperCase(), fill: '#F1F5F9', ink: '#475569' };
      const row = Math.floor(i / perRow), col = i % perRow;
      const count = Math.min(perRow, ops.length);
      const x0 = (W - (count * bw + (count - 1) * gap)) / 2;
      const x = x0 + (row % 2 ? perRow - 1 - col : col) * (bw + gap);
      const y = padTop + row * (bh + 74);
      const size = ['conv', 'pool'].includes(ALIAS[op.name] || op.name) ? outSize(hw, op) : null;
      if (size) hw = size;
      const node = { id: uid(), type: 'shape', shape: 'round', radius: 7, x, y, w: bw, h: bh,
        fill: map.fill, stroke: map.ink, width: 1.4, z: i * 2 + 10 };
      scene.objects.push(node);
      scene.objects.push({ id: uid(), type: 'text', x: x + bw / 2, y: y + bh / 2 - (size ? 6 : 0),
        z: i * 2 + 11, text: map.label, size: 12, stroke: map.ink, bold: true });
      if (size) {
        scene.objects.push({ id: uid(), type: 'text', x: x + bw / 2, y: y + bh / 2 + 12,
          z: i * 2 + 12, text: hw + '×' + hw, size: 10, stroke: map.ink });
      }
      if (lastId) {
        scene.objects.push({ id: uid(), type: 'arrow', from: lastId, to: node.id, semantics: 'stimulate', width: 1.5, z: i * 2 + 9 });
      }
      lastId = node.id;
    });
    const rows = Math.max(1, Math.ceil(ops.length / perRow));
    scene.canvas.h = Math.max(H, padTop + rows * (bh + 74) + 40);
    scene.objects.push({ id: uid(), type: 'text', x: W / 2, y: 36, z: 999, text: (opt && opt.title) || '模型结构', size: 15, bold: true });
    scene.objects.push({ id: uid(), type: 'text', x: W / 2, y: padTop + rows * (bh + 74) + 6, z: 999,
      text: '输入 ' + ((opt && opt.inputSize) || '—') + ' × ' + ((opt && opt.inputSize) || '—'), size: 11, stroke: '#6b7484' });
    return scene;
  }

  /* ------------------------------ 内置模板 ------------------------------ */


  /* 模板用中心坐标排版。连接线引用图元 ID，拖动或缩放后仍跟随节点。 */
  const inks = ['#236399', '#11776F', '#8652A1', '#B35334', '#40546B'];
  const papers = ['#DCEFFD', '#D6F3EB', '#F0E5F9', '#FFE6D6', '#EBF0F6'];

  function figure(preset, height = 470) {
    const s = blank(preset);
    s.canvas.h = height;
    const put = (type, attrs) => {
      const item = { id: uid(), type, z: s.objects.length + 10, ...attrs };
      s.objects.push(item);
      return item.id;
    };
    const label = (x, y, text, size = 15, color = 4, bold = false, anchor = 'middle') =>
      put('text', { x, y, text, size, stroke: inks[color], bold, anchor });
    const box = (x, y, w, h, text, color = 0, opts = {}) =>
      put('shape', { x: x - w / 2, y: y - h / 2, w, h, text, fill: papers[color], stroke: inks[color],
        width: 1.65, shape: 'round', radius: 8, size: 16, textColor: '#152F48', ...opts });
    const icon = (x, y, asset, size = 96) => put('icon', {
      x: x - size / 2, y: y - size / 2, w: size, h: size, asset: 'aig_schematic_' + asset });
    const link = (from, to, color = 4, opts = {}) =>
      put('arrow', { from, to, semantics: 'stimulate', width: 2.1, stroke: inks[color], ...opts });
    const chain = ids => ids.slice(1).forEach((id, i) => link(ids[i], id));
    const rule = (x1, y1, x2, y2, color = 4, opts = {}) =>
      put('line', { x1, y1, x2, y2, stroke: inks[color], width: 1.8, ...opts });
    const heading = (title, note) => {
      label(36, 34, title, 22, 4, true, 'start');
      if (note) label(804, 35, note, 14, 4, false, 'end');
      rule(36, 62, 804, 62, 4, { opacity: .35, width: 1.2 });
    };
    return { s, put, label, box, icon, link, chain, rule, heading };
  }

  function buildResidualScene(opt) {
    const { s, heading, label, box, link, chain } = figure('resnet', 402);
    heading((opt && opt.title) || 'ResNet · BasicBlock', 'stride 1     /     H × W × C');
    const x = box(72, 216, 72, 56, 'x', 4, { size: 21 });
    const a = box(237, 216, 174, 96, '3 × 3 Conv\nBN → ReLU', 0);
    const b = box(449, 216, 164, 96, '3 × 3 Conv\nBN', 0);
    const sum = box(605, 216, 56, 56, '+', 1, { shape: 'ellipse', size: 28 });
    const relu = box(741, 216, 120, 56, 'ReLU', 2);
    chain([x, a, b, sum, relu]);
    link(x, sum, 1, { viaTop: 100 });
    label(338, 115, 'Identity shortcut · x', 16, 1, true);
    label(344, 296, 'Residual mapping · F(x)', 16, 0, true);
    label(420, 360, 'y = ReLU(F(x) + x)', 20, 4, true);
    return s;
  }

  function unetScene() {
    const { s, heading, box, label, link } = figure('unet', 636);
    heading('U-Net · 语义分割', '原始结构    /    valid 3 × 3 convolution');
    label(121, 88, '输入 572² × 1', 15, 0, true);
    label(719, 88, '1 × 1 Conv → 388² × 2', 15, 1, true);
    const enc = [], dec = [];
    [64, 128, 256, 512].forEach((channels, i) => {
      const y = 136 + i * 99, x = 121 + i * 49;
      enc.push(box(x, y, 172, 58, [568, 280, 136, 64][i] + '² × ' + channels, 0, { bold: true }));
      dec.push(box(840 - x, y, 172, 58, [388, 196, 100, 52][i] + '² × ' + channels, 1, { bold: true }));
      link(enc[i], dec[i], 2, { semantics: 'indirect' });
      label(420, y - 16, 'Crop ' + [392, 200, 104, 56][i] + '² · Concat', 14, 2);
      if (i) {
        link(enc[i - 1], enc[i], 0);
        link(dec[i], dec[i - 1], 1);
      }
    });
    const center = box(420, 530, 180, 54, '28² × 1024', 2, { bold: true });
    link(enc[3], center, 0);
    link(center, dec[3], 1);
    label(138, 588, '↓  2 × 2 Max pool', 15, 0, true);
    label(702, 588, '↑  2 × 2 Up-conv', 15, 1, true);
    label(420, 612, '每个块含两次 3 × 3 Conv + ReLU，标注为输出空间尺寸 × 通道数', 14);
    return s;
  }

  function cnnScene() {
    const { s, heading, icon, box, chain, label } = figure('cnn', 414);
    heading('CNN · 二分类', 'H × W × C');
    const steps = [
      ['Input', 'ml_input', '224² × 3', 'RGB'],
      ['Conv + ReLU', 'ml_conv', '224² × 32', '3 × 3   s1   p1'],
      ['Max pool', 'ml_pool', '112² × 32', '2 × 2   s2'],
      ['Conv + ReLU', 'ml_conv', '112² × 64', '3 × 3   s1   p1'],
      ['Global avg', 'ml_gap', '1² × 64', '112 × 112'],
      ['Classifier', 'ml_fc', '2', 'FC + Softmax'],
    ];
    chain(steps.map(([title, asset, size, op], i) => {
      const x = 85 + i * 134, color = [4, 0, 1, 0, 1, 2][i];
      label(x, 108, title, 16, color, true);
      const id = icon(x, 199, asset, i === 1 ? 101 : 86);
      box(x, 294, 116, 48, size, color, { bold: true });
      label(x, 355, op, 15);
      return id;
    }));
    return s;
  }

  function buildFigureCombo() {
    const { s, heading, label, put } = figure('figure_combo', 610);
    heading('组间比较与时间趋势', '模拟数据 · 投稿前替换');
    const panels = [
      ['bar', '组间比较', [['A', 1.2], ['B', 2.5], ['C', 1.7]]],
      ['line', '随访趋势', [['0 wk', 4.2], ['4 wk', 5.1], ['8 wk', 4.8], ['12 wk', 7]]],
      ['scatter', '变量关联', [[1, 2], [2, 4], [3, 3], [4, 6], [5, 5], [6, 8], [7, 7]].map(([x, y]) => ['x', x, y])],
      ['bar', '分层比较', [['I', 3, 5], ['II', 4, 6], ['III', 5, 3]]],
    ];
    panels.forEach(([chart, title, rows], i) => {
      const x = 36 + i % 2 * 400, y = 94 + Math.floor(i / 2) * 259;
      label(x, y, 'ABCD'[i] + '    ' + title, 17, 4, true, 'start');
      put('chart', { chart, x, y: y + 19, w: 362, h: 208, rows, stroke: '#233249',
        header: ['组别', '组 1', '组 2'], palette: ['#24699E', '#DF7957'] });
    });
    return s;
  }

  function iconSequence(title, steps, note) {
    const { s, heading, icon, label, chain, rule } = figure('sequence', 386);
    heading(title, note);
    const w = 776 / steps.length;
    chain(steps.map(([asset, name, detail], i) => {
      const x = 32 + w * (i + .5);
      const node = icon(x, 166, asset, Math.min(130, w * .69));
      rule(x - 28, 252, x + 28, 252, i % 4, { width: 4 });
      label(x, 290, name, 18, 4, true);
      label(x, 332, detail, 15);
      return node;
    }));
    return s;
  }

  function panels(title, groups, cols) {
    const { s, heading, box, label, icon } = figure('panels', cols === 2 && groups.length > 2 ? 550 : 420);
    heading(title);
    const w = 788 / cols, h = (s.canvas.h - 94) / Math.ceil(groups.length / cols);
    groups.forEach(([name, asset, detail], i) => {
      const x = 26 + (i % cols + .5) * w, y = 80 + (Math.floor(i / cols) + .5) * h;
      box(x, y, w - 18, h - 16, '', i, { fill: '#fff', radius: 4, width: 1.4 });
      label(x - w / 2 + 28, y - h / 2 + 36, 'ABCD'[i] + '   ' + name, 18, i, true, 'start');
      icon(x, y + 5, asset, Math.min(h - 116, 142));
      label(x, y + h / 2 - 37, detail, 16);
    });
    return s;
  }

  function forkScene(kind) {
    const { s, heading, box, link } = figure(kind, 458);
    const trial = kind === 'flow_parallel', tree = kind === 'layout_hierarchy';
    heading(trial ? '平行对照研究' : tree ? '变量类型' : '研究对象筛选', trial ? '两组平行随访' : '');
    const top = box(420, 128, 244, 70, trial ? '随机分组' : tree ? '观测变量' : '符合纳入标准？', 4,
      { shape: trial || tree ? 'round' : 'diamond', h: 84, y: 86 });
    const groups = trial ? [['干预组', '结局评估'], ['对照组', '结局评估']] :
      tree ? [['分类变量', '无序分类  /  有序分类'], ['数值变量', '离散型  /  连续型']] :
        [['是 · 进入队列', '记录基线与随访'], ['否 · 排除', '记录排除原因']];
    groups.forEach(([name, next], i) => {
      const x = 212 + 416 * i;
      const arm = box(x, 252, 246, 66, name, i, { bold: true });
      link(top, arm, i);
      link(arm, box(x, 382, 246, 62, next, i, { fill: '#FFF' }), i);
    });
    return s;
  }

  function cycleScene(model) {
    const { s, heading, box, link, icon, label } = figure('cycle', 510);
    heading(model ? '模型开发与迭代' : '病理反馈假说', model ? '外部验证集独立保留' : '虚线表示假设关联');
    const titles = model ? ['模型训练', '内部验证', '评价误差', '调整超参数'] :
      ['初始损伤', '局部炎症', '组织重塑', '持续损伤'];
    const coords = [[420, 127], [699, 281], [420, 435], [141, 281]];
    const nodes = coords.map(([x, y], i) => box(x, y, 186, 68, titles[i], i, { bold: true, size: 18 }));
    nodes.forEach((id, i) => link(id, nodes[(i + 1) % 4], i,
      model ? {} : { semantics: 'indirect' }));
    icon(420, 281, model ? 'flow_model' : 'cell_generic', 138);
    return s;
  }

  function timelineScene() {
    const { s, heading, icon, rule, label, box } = figure('timeline', 376);
    heading('随访计划', '月份');
    rule(72, 221, 786, 221, 4, { arrowEnd: 'arrow', width: 2.4 });
    ['基线评估', '首次随访', '复查', '结局评估'].forEach((name, i) => {
      const x = 91 + [0, 6, 12, 24][i] * 27;
      icon(x, 140, ['flow_patient', 'flow_sample', 'flow_assay', 'flow_report'][i], 90);
      box(x, 221, 23, 23, '', i, { shape: 'ellipse', width: 3 });
      label(x, 266, [0, 6, 12, 24][i] + ' 月', 18, i, true);
      label(x, 314, name, 16);
    });
    return s;
  }

  function funnelScene() {
    const { s, heading, box, link } = figure('screening', 518);
    heading('研究对象纳入与排除', '示例人数 · 各阶段依次扣除');
    let prev;
    ['初筛   n = 1,200', '符合标准   n = 940', '完成随访   n = 840', '纳入分析   n = 800'].forEach((title, i) => {
      const y = 131 + i * 105;
      const node = box(265, y, 435 - i * 54, 58, title, i === 3 ? 1 : 0, { size: 17, bold: true });
      if (prev) link(prev, node);
      prev = node;
      if (i < 3) link(node, box(675, y, 248, 58,
        ['未达纳入标准   n = 260', '失访   n = 100', '关键数据缺失   n = 40'][i], 3, { fill: '#FFF6EF' }), 3);
    });
    return s;
  }

  function swimScene() {
    const { s, heading, label, box, chain } = figure('swimlane', 472);
    heading('研究分工与交接', '招募  →  测量  →  分析');
    ['临床组', '检测组', '统计组'].forEach((name, i) => {
      box(420, 143 + 119 * i, 764, 104, '', i, { stroke: 'none', radius: 3 });
      label(97, 143 + 119 * i, name, 17, i, true);
    });
    chain(['入组', '采集资料', '指标检测', '质量复核', '汇总分析'].map((name, i) =>
      box(220 + 128 * i, 143 + 119 * Math.floor(i / 2), 105, 59, name, Math.floor(i / 2), { fill: '#fff' })));
    return s;
  }

  function kidneyOverview() {
    const { s, box, icon, label, rule } = figure('kidney_overview', 470);
    label(40, 48, '肾脏的多尺度结构', 25, 4, true, 'start');
    label(798, 50, '器官  /  细胞  /  细胞器', 15, 1, false, 'end');
    rule(40, 82, 800, 82, 4, { opacity: .25, width: 1 });
    const nodes = [
      [150, 'kidney', '肾脏', '器官', '#FFF1ED', '#EFB4AB'],
      [420, 'podocyte', '足细胞', '细胞', '#F3EEFC', '#CBB9E5'],
      [690, 'mitochondrion', '线粒体', '细胞器', '#E4F6F2', '#9CD5CB'],
    ];
    for (const [x, asset, name, level, fill, stroke] of nodes) {
      box(x, 225, 212, 212, '', 0, { shape: 'circle', fill, stroke });
      icon(x, 225, asset, asset === 'podocyte' ? 136 : 166);
      label(x, 376, name, 21, 4, true);
      label(x, 414, level, 16, 1);
    }
    for (const x of [150, 420]) {
      const line = { stroke: '#7093A1', width: 1.5, dash: true };
      rule(x + 88, 214, x + 190, 155, 4, line);
      rule(x + 88, 236, x + 190, 295, 4, line);
      box(x + 76, 225, 32, 32, '', 4, { shape: 'circle', fill: 'none', stroke: line.stroke });
    }
    return s;
  }

  const TEMPLATES = [
    ['kidney_overview', 'layout', '图形摘要 · 肾脏的多尺度结构', '从肾脏、足细胞到线粒体的局部放大图', kidneyOverview],
    ['flow_experiment', 'flow', '实验流程 · 样本分析', '样本、检测、分析与结果汇总', () => iconSequence('样本分析流程', [
      ['flow_sample', '样本', '样本信息'], ['flow_assay', '检测', '观测指标'],
      ['flow_model', '分析', '数据与模型'], ['flow_report', '报告', '结果与图表'],
    ])],
    ['ml_unet', 'ml', '模型结构 · U-Net', '四级下采样、裁剪拼接与上采样', unetScene],
    ['layout_ga', 'layout', '版式 · 图文摘要', '研究问题、分析方法和结局', () => panels('研究设计概览', [
      ['研究对象', 'flow_patient', '入组人群与来源'], ['分析方法', 'flow_model', '特征提取与建模'], ['主要结果', 'flow_report', '效应量与不确定性'],
    ], 3)],
    ['pathway_signal', 'pathway', '通路图 · 受体信号', '从配体识别到细胞应答', () => iconSequence('受体介导的信号传递', [
      ['x_pathwayp_ligand', '配体', '细胞外信号'], ['x_pathwayp_receptor', '受体', '识别与结合'],
      ['x_pathwayp_kinase', '信号转导', '胞内级联'], ['nucleus', '转录调控', '细胞应答'],
    ], '概念示意')],
    ['flow_study', 'flow', '流程 · 临床研究路径', '人群、数据、建模、验证与报告', () => iconSequence('临床研究路径', [
      ['flow_patient', '研究对象', '定义目标人群'], ['flow_sample', '数据采集', '记录测量信息'], ['flow_model', '统计建模', '预设分析方案'],
      ['flow_validate', '验证', '评价稳健性'], ['flow_report', '报告', '呈现估计值'],
    ])],
    ['cnn', 'ml', '模型结构 · CNN', '逐层显示空间尺寸、通道和卷积参数', cnnScene],
    ['ml_resnet', 'ml', '模型结构 · ResNet', '同维恒等捷径、逐元加法与激活', buildResidualScene],
    ['flow_funnel', 'flow', '流程 · 纳入排除', '逐阶段显示入组与排除人数', funnelScene],
    ['figure_combo', 'layout', '整版 Figure · 四面板统计图', '组间比较、时间趋势、相关与分层', buildFigureCombo],
    ['flow_timeline', 'flow', '流程 · 随访时间轴', '按真实时间间距布置四次随访', timelineScene],
    ['pathway_ckd', 'pathway', '通路图 · 透析通路失功', '从血管通路到狭窄及潜在功能障碍', () => iconSequence('动静脉内瘘失功', [
      ['avf', '动静脉内瘘', '血流动力学改变'], ['x_celltype_endothelial', '血管壁重塑', '内膜增生'],
      ['stenosis', '管腔狭窄', '流出受限'], ['dialyzer', '通路功能障碍', '透析血流不足'],
    ], '可能路径 · 示意')],
    ['flow_branch', 'flow', '流程 · 分支判定', '纳入标准与排除分支', () => forkScene('flow_branch')],
    ['flow_loop', 'flow', '流程 · 建模迭代闭环', '训练、验证和调整参数', () => cycleScene(true)],
    ['flow_parallel', 'flow', '流程 · 双臂平行对照', '分组、平行随访与结局评估', () => forkScene('flow_parallel')],
    ['flow_swimlane', 'flow', '流程 · 三泳道分工', '临床、检测和统计协同', swimScene],
    ['layout_compare', 'layout', '版式 · 左右对照', '比较两种血管形态', () => panels('血管结构对照', [
      ['动静脉内瘘', 'avf', '吻合口与流向'], ['局部狭窄', 'stenosis', '管腔与流向'],
    ], 2)],
    ['layout_3col', 'layout', '版式 · 三栏要点', '机制、证据与结论', () => panels('研究证据链', [
      ['机制', 'cell_generic', '细胞层面假说'], ['证据', 'flow_assay', '观测与测量'], ['结论', 'flow_validate', '验证与局限'],
    ], 3)],
    ['layout_panels', 'layout', '版式 · 2 × 2 拼版', '对齐 A–D 面板和图注', () => panels('多尺度结构', [
      ['器官', 'kidney', '肾脏'], ['细胞', 'cell_generic', '细胞结构'], ['细胞器', 'mitochondrion', '线粒体'], ['分子', 'dna', 'DNA 双螺旋'],
    ], 2)],
    ['layout_hierarchy', 'layout', '版式 · 层级分类树', '上下级分类关系', () => forkScene('layout_hierarchy')],
    ['layout_cycle', 'layout', '版式 · 病理循环', '潜在反馈关系与假设路径', () => cycleScene(false)],
    ['blank3', 'layout', '版式 · 三步示意', '数据、处理和输出', () => iconSequence('分析流程', [
      ['flow_sample', '输入', '数据与资料'], ['flow_model', '处理', '分析方法'], ['flow_report', '输出', '结果与图表'],
    ])],
  ].map(([id, cat, zh, note, build]) => ({ id, cat, zh, note, build }));

  /* ------------------------------ 海报骨架 ------------------------------ */

  /* 为什么不做 Poster Builder 那套区块拖拽重排
   * ----------------------------------------
   * 海报的价值在于「版式对了」和「图能塞进去」，不在于拖区块时自动重排。
   * 这里直接生成一整版对象（标题带 + 三栏 + 章节条 + 图位），
   * 之后每个块都是普通图形，可以拖、可以删、可以改字——比专用编辑器更好改。
   *
   * 尺寸：画布按 1/4 缩放到 1152×864（对应 48×36 in），
   * 导出时在导出对话框里选 48×36 in + 300 dpi，得到 14400×10800 的原尺寸。
   */

  /* ── 期刊插图规范（逐条抄自《生命科学插图》附录 II，2017 版 p.202–208） ──
   * 只收录书里明确给出数值的项；书里没写的（如 Nature 的字号）留空，不猜。
   * 投稿前仍须以期刊官网为准——出版社改规格是常事，这里给的是「起点」不是「终稿」。
   */
  const JOURNAL_PRESETS = [
    {
      id: 'cell', name: 'Cell', page: '8.5 × 11 in',
      colsMm: [85, 114, 174],
      dpi: { color: 300, gray: 500, line: 1000 },
      font: 'Arial', fontAlt: 'Helvetica', fontSize: '',
      lineMin: 0.35, lineMax: 1.5, color: 'RGB',
      formats: 'TIFF / PDF（各 ≤20 MB）、AI、EPS',
      note: '线条 0.35–1.5 pt；彩色 300 / 黑白 500 / 线条 1000 dpi；Graphical Abstract 5.5×5.5 in、Arial 12–16 pt',
      source: 'https://www.cell.com/iscience/figureguidelines', checked: '2026-11-25',
    },
    {
      id: 'nature', name: 'Nature', page: '页高 247 mm',
      colsMm: [89, 183, 183],
      dpi: { color: 300, gray: 300, line: 300 },
      font: 'Arial / Helvetica', fontAlt: '', fontSize: '5–7 pt',
      lineMin: null, lineMax: null, color: '',
      formats: 'AI / EPS / PDF / PPT；照片 TIFF / PSD（JPEG 仅高质量）',
      note: '1 栏 89 mm / 2 栏 183 mm；照片 ≥300 dpi；最大高 170 mm；字号 5–7 pt；线宽 0.25–1 pt',
      source: 'https://www.nature.com/documents/nature-final-artwork.pdf', checked: '2026-11-25',
    },
    {
      id: 'nejm', name: 'NEJM', page: '',
      colsMm: [null, null, null],
      dpi: { color: 266, gray: 266, line: 1200 },
      font: '', fontAlt: '', fontSize: '',
      lineMin: null, lineMax: null, color: 'RGB / 灰度 / 位图',
      formats: '插画：PDF/AI/JPEG/TIFF/BMP；图表：AI/PDF/SVG 可编辑矢量；照片：EPS/TIFF/JPEG',
      note: '半色调照片 266 dpi；黑白线稿 1200 dpi；官网未给栏宽；医学插画不建议提交成品图，先给简图由编辑部重绘',
      source: 'https://www.nejm.org/pb-assets/pdfs/Technical-Guidelines-for-Figures-1511366945697.pdf', checked: '2026-11-25',
    },
    {
      id: 'spandidos', name: 'Spandidos（UMM 等）', page: '最大高度 200 mm',
      colsMm: [80, 170, 170],
      dpi: { color: 300, gray: 300, line: 300 },
      font: 'Times', fontAlt: 'Helvetica', fontSize: '8–10 pt',
      lineMin: null, lineMax: null, color: '彩色 RGB/CMYK；黑白与线条 灰度',
      formats: 'TIFF（LZW）/ JPEG（最高质量）',
      note: '单栏 8.00 cm / 双栏 17.00 cm；最大高 20 cm；标签 8–10 pt Times/Arial；拒 BMP/GIF/PNG 低质图；小数写 0.5 不写 .5',
      source: 'https://www.spandidos-publications.com/or/for_authors.jsp', checked: '2026-11-25',
    },
    {
      id: 'jbc', name: 'JBC', page: '最大高度 15 cm',
      colsMm: [85, 127, 175],
      dpi: { color: 300, gray: 300, line: 300 },
      font: 'Helvetica', fontAlt: 'Arial / Times Roman', fontSize: '',
      lineMin: null, lineMax: null, color: 'RGB（不可 CMYK）/ 灰度 / 位图',
      formats: 'PDF / TIFF / EPS',
      note: '官网：1 栏 8.5 cm / 1.5 栏 12.7 cm / 2 栏 17.5 cm；≥300 dpi；仅 RGB，不收 CMYK；Helvetica/European PI',
      source: 'https://www.jbc.org/content/authorinfo', checked: '2026-11-25',
    },
    {
      id: 'jco', name: 'JCO', page: '',
      colsMm: [85, 125, 170],
      dpi: { color: 300, gray: 300, line: 300 },
      font: 'Arial', fontAlt: 'Helvetica', fontSize: '6–12 pt',
      lineMin: null, lineMax: null, color: '',
      formats: 'EPS / PDF / AI',
      note: '书稿栏宽 8.5 / 12.5 / 17 cm（官网未列栏宽）；字号 6–12 pt Univers/Arial/Helvetica；图表交 EPS/PDF 矢量',
      source: 'https://ascopubs.org/jop/site/ifc/formatting-requirements.html', checked: '2026-11-25',
    },
    {
      id: 'lancet', name: 'The Lancet', page: '',
      colsMm: [107, 107, 107],
      dpi: { color: 300, gray: 300, line: 300 },
      font: 'Times New Roman', fontAlt: '', fontSize: '10 pt',
      lineMin: null, lineMax: null, color: '',
      formats: '',
      note: '图宽 107 mm、≥300 dpi；主标题 10 pt Times New Roman 粗体；图注 10 pt 单倍行距；图内不加标题与边框',
      source: 'https://www.thelancet.com/pb/assets/raw/Lancet/authors/ebm-info-for-authors.pdf', checked: '2026-11-25',
    },
  ];

  /* 章节按「列 + 权重」定义，具体 y/h 由版面参数算出来：
   * 改页边距或标题带高度时，章节会自动重排，不用手改坐标。 */
  const POSTER_SECTIONS = [
    { col: 0, w: 1.0, title: 'ABSTRACT' },
    { col: 0, w: 1.1, title: 'INTRODUCTION' },
    { col: 0, w: 1.0, title: 'METHODS' },
    { col: 1, w: 3.2, title: 'RESULTS' },
    { col: 2, w: 1.5, title: 'CONCLUSION' },
    { col: 2, w: 0.9, title: 'ACKNOWLEDGEMENTS' },
  ];

  const POSTER_DEFAULTS = {
    margin: 24, gap: 24, headerH: 132,
    colWeights: [1.0, 1.2, 1.0],
    sectionH: 30,
  };

  /* 海报骨架。opt 可覆盖：margin / gap / headerH / colWeights / title / authors */
  function buildPoster(opt) {
    const o = Object.assign({}, POSTER_DEFAULTS, opt || {});
    const scene = blank('poster');
    const W2 = 1152, H2 = 864;
    scene.canvas.w = W2;
    scene.canvas.h = H2;
    scene.canvas.bg = '#ffffff';
    scene.meta.inch = { w: 48, h: 36 };
    scene.meta.poster = { margin: o.margin, gap: o.gap, headerH: o.headerH,
      colWeights: o.colWeights.slice() };

    const NAVY = '#123749', BLUE = '#107971', PALE = '#EBF6F5';
    const sections = {
      ABSTRACT: '摘要', INTRODUCTION: '研究背景', METHODS: '研究方法',
      RESULTS: '研究结果', CONCLUSION: '结论', ACKNOWLEDGEMENTS: '致谢',
    };
    const zh = o.lang === 'zh';
    const m = o.margin, g = o.gap, hh = o.headerH;

    /* 三栏：按权重分（内容宽 - 两个栏间距） */
    const contentW = W2 - m * 2;
    const wsum = o.colWeights.reduce((a, b) => a + b, 0);
    const freeW = contentW - g * 2;
    const cols = [];
    let cx = m;
    o.colWeights.forEach((wt) => {
      const cw = freeW * wt / wsum;
      cols.push({ x: cx, w: cw });
      cx += cw + g;
    });

    let z = 1;
    /* 顶部标题带 */
    scene.objects.push({ id: uid(), type: 'shape', shape: 'rect', x: 0, y: 0, w: W2, h: hh,
      fill: NAVY, stroke: NAVY, width: 1, z: z++ });
    scene.objects.push({ id: uid(), type: 'text', x: W2 / 2, y: hh * 0.44, z: z++,
      text: o.title || (zh ? '双击填写研究标题' : 'Your Poster Title Goes Here'), size: Math.max(22, Math.round(hh * 0.3)),
      stroke: '#ffffff', bold: true });
    scene.objects.push({ id: uid(), type: 'text', x: W2 / 2, y: hh * 0.76, z: z++,
      text: o.authors || (zh ? '作者姓名  ·  所属单位' : 'Author & Affiliations'), size: 16, stroke: '#dbe9f6' });

    /* 章节：每列独立按权重分配高度 */
    const top = hh + g;
    const bottom = H2 - m - 24;
    const availH = bottom - top;
    [0, 1, 2].forEach((ci) => {
      const list = POSTER_SECTIONS.filter((x) => x.col === ci);
      const wsum2 = list.reduce((a, b) => a + b.w, 0);
      const freeH = availH - g * (list.length - 1);
      let y = top;
      list.forEach((sec) => {
        const h = freeH * sec.w / wsum2;
        const c = cols[ci];
        scene.objects.push({ id: uid(), type: 'shape', shape: 'rect', x: c.x, y, w: c.w, h: o.sectionH,
          fill: BLUE, stroke: BLUE, width: 1, z: z++ });
        scene.objects.push({ id: uid(), type: 'text', x: c.x + c.w / 2, y: y + o.sectionH / 2, z: z++,
          text: zh ? sections[sec.title] + '   ' + sec.title : sec.title, size: 15, stroke: '#ffffff', bold: true });
        scene.objects.push({ id: uid(), type: 'shape', shape: 'rect', x: c.x, y: y + o.sectionH, w: c.w,
          h: Math.max(40, h - o.sectionH), fill: '#fbfdff', stroke: '#b9cfe3', width: 1,
          dash: true, dashLen: 6, dashGap: 5, z: z++ });
        scene.objects.push({ id: uid(), type: 'text', x: c.x + c.w / 2,
          y: y + o.sectionH + (h - o.sectionH) / 2, z: z++,
          text: sec.title === 'RESULTS' && o.withPlaceholders !== false
            ? '' : (zh ? '双击填写内容' : 'Double-click to edit'),
          size: 14, stroke: '#577788' });
        y += h + g;
      });
    });

    /* 页脚 */
    scene.objects.push({ id: uid(), type: 'text', x: W2 - m, y: H2 - 16, z: z++,
      text: 'Created with kunai Figure layout', size: 9, stroke: '#a8b6c4', anchor: 'end' });

    /* 结果区先摆四个图位：不影响后续编辑，删掉即可 */
    if (o.withPlaceholders !== false) {
      const res = cols[1];
      const topRes = top + o.sectionH + 6;
      const gw = (res.w - 8) / 2, gh = (bottom - topRes - 14) / 2;
      [[0, 0], [1, 0], [0, 1], [1, 1]].forEach(([i, j], k) => {
        const gx = res.x + i * (gw + 8), gy = topRes + j * (gh + 8);
        scene.objects.push({ id: uid(), type: 'shape', shape: 'round', radius: 6,
          x: gx, y: gy, w: gw, h: gh,
          fill: PALE, stroke: '#c9dcee', width: 1, dash: true, dashLen: 5, dashGap: 4, z: z++ });
        scene.objects.push({ id: uid(), type: 'text', x: gx + gw / 2, y: gy + gh / 2, z: z++,
          text: (zh ? '图 ' : 'Fig. ') + (k + 1), size: 15, stroke: '#51797C' });
      });
    }
    return scene;
  }

  return { W, H, uid, blank, clone, sceneToSvg, thumbSvg, contentThumbSvg, objectMarkup, bboxOf, unionBox, snap, fxMarkup,
    cellRect, cellOf, makeTable, colWidths, rowHeights, cellAt, mergeFor,
    shapePath, parseSpec, buildModelScene, buildResidualScene, buildFigureCombo,
    TEMPLATES, buildPoster, POSTER_DEFAULTS, JOURNAL_PRESETS, OP_MAP };
})();


/* 二次回归和插图排版共用的数值表解析。 */
function dParseTable(text) {
  const lines = String(text || '').trim().split(/\r?\n/).filter((l) => l.trim());
  if (!lines.length) return null;
  const sep = lines[0].indexOf('\t') >= 0 ? '\t' : (lines[0].indexOf(',') >= 0 ? ',' : /\s+/);
  const cells = lines.map((l) => l.split(sep).map((s) => s.trim().replace(/^"|"$/g, '')));
  const header = cells[0];
  const rows = cells.slice(1).map((r) => {
    const nums = r.slice(1).map((v) => Number(String(v).replace(/[%,]/g, '')));
    return [r[0]].concat(nums);
  }).filter((r) => r.slice(1).some((v) => Number.isFinite(v)));
  return rows.length ? { header, rows } : null;
}
