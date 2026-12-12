/* 导出：SVG 矢量 / PNG 位图 / PDF（单页 JPEG 内嵌）/ TIFF（未压缩 RGB）
 *
 * 为什么 PDF 与 TIFF 走位图：浏览器里没有矢量 PDF 写出库，直接把 SVG 曲线转成 PDF 路径
 * 需要完整的 SVG→PDF 转换器（pdfkit 之类），离线单文件方案装不下。
 * 折中办法是按 2× 分辨率栅格化再封装，1680×905 出 3360×1810，投稿时 300dpi 也够用。
 */
(function (root) {
  'use strict';

  function svgSize(svgStr) {
    const m = /viewBox="0 0 ([\d.]+) ([\d.]+)"/.exec(svgStr);
    if (m) return { w: parseFloat(m[1]), h: parseFloat(m[2]) };
    const w = /width="([\d.]+)"/.exec(svgStr), h = /height="([\d.]+)"/.exec(svgStr);
    return { w: w ? parseFloat(w[1]) : 1200, h: h ? parseFloat(h[1]) : 800 };
  }

  function downloadBlob(blob, name) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
  }

  function svgToImage(svgStr, scale) {
    const { w, h } = svgSize(svgStr);
    return new Promise((resolve, reject) => {
      const img = new Image();
      const blob = new Blob([svgStr], { type: 'image/svg+xml;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      img.onload = () => { URL.revokeObjectURL(url); resolve({ img, w, h }); };
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('SVG 转位图失败')); };
      img.src = url;
    });
  }

  async function toCanvas(svgStr, scale) {
    const { img, w, h } = await svgToImage(svgStr);
    const k = scale || 1;
    const cv = document.createElement('canvas');
    cv.width = Math.round(w * k);
    cv.height = Math.round(h * k);
    const ctx = cv.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.drawImage(img, 0, 0, cv.width, cv.height);
    return cv;
  }

  function saveSvg(svgStr, name) {
    downloadBlob(new Blob(['<?xml version="1.0" encoding="UTF-8"?>\n' + svgStr],
      { type: 'image/svg+xml;charset=utf-8' }), name + '.svg');
  }

  async function savePng(svgStr, name, scale) {
    const cv = await toCanvas(svgStr, scale || 2);
    cv.toBlob((b) => downloadBlob(b, name + '.png'), 'image/png');
  }

  /* ---------------- 最小 PDF 封装 ---------------- */
  function buildPdf(jpegBytes, pxW, pxH, dpi) {
    const d = dpi || 300;
    const ptW = pxW * 72 / d, ptH = pxH * 72 / d;
    const enc = new TextEncoder();
    const parts = [];
    let pos = 0;
    const add = (x) => {
      const u = typeof x === 'string' ? enc.encode(x) : x;
      parts.push(u); pos += u.length; return pos;
    };
    const objStart = {};
    const begin = (n) => { objStart[n] = pos; add(n + ' 0 obj\n'); };
    const end = () => add('endobj\n');

    add('%PDF-1.4\n%\xE2\xE3\xCF\xD3\n');
    begin(1); add('<< /Type /Catalog /Pages 2 0 R >>\n'); end();
    begin(2); add('<< /Type /Pages /Kids [3 0 R] /Count 1 >>\n'); end();
    begin(3);
    add('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ' + ptW.toFixed(2) + ' ' + ptH.toFixed(2) + ']'
      + ' /Resources << /XObject << /Im0 4 0 R >> /ProcSet [/PDF /ImageC] >> /Contents 5 0 R >>\n');
    end();
    begin(4);
    add('<< /Type /XObject /Subtype /Image /Width ' + pxW + ' /Height ' + pxH
      + ' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ' + jpegBytes.length + ' >>\nstream\n');
    add(jpegBytes); add('\nendstream\n'); end();
    const content = 'q\n' + ptW.toFixed(2) + ' 0 0 ' + ptH.toFixed(2) + ' 0 0 cm\n/Im0 Do\nQ\n';
    begin(5);
    add('<< /Length ' + enc.encode(content).length + ' >>\nstream\n' + content + 'endstream\n');
    end();

    const xrefPos = pos;
    let xref = 'xref\n0 6\n0000000000 65535 f \n';
    [1, 2, 3, 4, 5].forEach((n) => {
      xref += String(objStart[n]).padStart(10, '0') + ' 00000 n \n';
    });
    add(xref);
    add('trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n' + xrefPos + '\n%%EOF\n');

    const total = parts.reduce((s, p) => s + p.length, 0);
    const out = new Uint8Array(total);
    let off = 0;
    parts.forEach((p) => { out.set(p, off); off += p.length; });
    return out;
  }

  async function savePdf(svgStr, name, scale) {
    const cv = await toCanvas(svgStr, scale || 2);
    const dataUrl = cv.toDataURL('image/jpeg', 0.95);
    const bin = atob(dataUrl.split(',')[1]);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const pdf = buildPdf(bytes, cv.width, cv.height, 300);
    downloadBlob(new Blob([pdf], { type: 'application/pdf' }), name + '.pdf');
  }

  /* ---------------- 最小 TIFF 封装（未压缩 RGB，兼容 ImageJ/Fiji） ---------------- */
  function buildTiff(rgba, w, h) {
    const nTags = 13;
    const ifdOffset = 8;
    const ifdSize = 2 + nTags * 12 + 4;
    const bpsOffset = ifdOffset + ifdSize;
    const xresOffset = bpsOffset + 6;
    const yresOffset = xresOffset + 8;
    const pixOffset = yresOffset + 8;
    const pixBytes = w * h * 3;
    const total = pixOffset + pixBytes;
    const buf = new ArrayBuffer(total);
    const dv = new DataView(buf);
    const u8 = new Uint8Array(buf);

    dv.setUint8(0, 0x49); dv.setUint8(1, 0x49);          // II 小端
    dv.setUint16(2, 42, true);
    dv.setUint32(4, ifdOffset, true);

    dv.setUint16(ifdOffset, nTags, true);
    let p = ifdOffset + 2;
    const tag = (id, type, count, value) => {
      dv.setUint16(p, id, true);
      dv.setUint16(p + 2, type, true);
      dv.setUint32(p + 4, count, true);
      dv.setUint32(p + 8, value, true);
      p += 12;
    };
    // type: 3=SHORT 4=LONG 5=RATIONAL；单值 SHORT 也占 4 字节并左对齐
    tag(256, 4, 1, w);
    tag(257, 4, 1, h);
    tag(258, 3, 3, bpsOffset);
    tag(259, 3, 1, 1);
    tag(262, 3, 1, 2);
    tag(273, 4, 1, pixOffset);
    tag(277, 3, 1, 3);
    tag(278, 4, 1, h);
    tag(279, 4, 1, pixBytes);
    tag(282, 5, 1, xresOffset);
    tag(283, 5, 1, yresOffset);
    tag(284, 3, 1, 1);
    tag(296, 3, 1, 2);
    dv.setUint32(p, 0, true);                             // 下一个 IFD = 无

    dv.setUint16(bpsOffset, 8, true);
    dv.setUint16(bpsOffset + 2, 8, true);
    dv.setUint16(bpsOffset + 4, 8, true);
    [xresOffset, yresOffset].forEach((o) => {
      dv.setUint32(o, 300, true); dv.setUint32(o + 4, 1, true);
    });

    // RGBA → RGB
    let q = pixOffset;
    for (let i = 0; i < rgba.length; i += 4) {
      u8[q++] = rgba[i]; u8[q++] = rgba[i + 1]; u8[q++] = rgba[i + 2];
    }
    return new Uint8Array(buf);
  }

  async function saveTiff(svgStr, name, scale) {
    const cv = await toCanvas(svgStr, scale || 2);
    const ctx = cv.getContext('2d');
    const data = ctx.getImageData(0, 0, cv.width, cv.height).data;
    downloadBlob(new Blob([buildTiff(data, cv.width, cv.height)], { type: 'image/tiff' }), name + '.tiff');
  }

  root.VExport = { saveSvg, savePng, savePdf, saveTiff, svgSize, _build: { buildPdf, buildTiff, toCanvas } };
})(typeof globalThis !== 'undefined' ? globalThis : this);
