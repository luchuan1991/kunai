/* 极简 XLSX 读取：zip 中央目录 + 浏览器原生 DecompressionStream('deflate-raw')
 *
 * 只读第一张工作表、只取值不读格式。够用于「把 Excel 里的矩阵粘进分析工具」，
 * 复杂表格（合并单元格、公式、多表联动）请先另存为 CSV。
 * 用法：const rows = await XLSXRead(file);   // rows[0] 是表头
 */
(function (root) {
  'use strict';

  async function unzip(buf) {
    const dv = new DataView(buf), u8 = new Uint8Array(buf);
    let eocd = -1;
    for (let i = buf.byteLength - 22; i >= Math.max(0, buf.byteLength - 66000); i--) {
      if (dv.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error('不是有效的 xlsx（找不到 zip 结束标记）');
    const count = dv.getUint16(eocd + 10, true);
    let off = dv.getUint32(eocd + 16, true);
    const out = {};
    for (let i = 0; i < count; i++) {
      if (dv.getUint32(off, true) !== 0x02014b50) break;
      const method = dv.getUint16(off + 10, true);
      const csize = dv.getUint32(off + 20, true);
      const nlen = dv.getUint16(off + 28, true);
      const elen = dv.getUint16(off + 30, true);
      const clen = dv.getUint16(off + 32, true);
      const lho = dv.getUint32(off + 42, true);
      const name = new TextDecoder().decode(u8.subarray(off + 46, off + 46 + nlen));
      const lnlen = dv.getUint16(lho + 26, true);
      const lelen = dv.getUint16(lho + 28, true);
      const start = lho + 30 + lnlen + lelen;
      out[name] = { method, data: u8.subarray(start, start + csize) };
      off += 46 + nlen + elen + clen;
    }
    return out;
  }

  async function inflate(entry) {
    if (!entry) return null;
    if (entry.method === 0) return entry.data;
    if (typeof DecompressionStream === 'undefined') throw new Error('当前浏览器不支持解压 xlsx，请另存为 CSV');
    const ds = new DecompressionStream('deflate-raw');
    const stream = new Blob([entry.data]).stream().pipeThrough(ds);
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }

  const unxml = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'").replace(/&#(\d+);/g, (_, d) => String.fromCharCode(+d)).replace(/&amp;/g, '&');

  async function readSheet(file, sheetIndex) {
    const buf = await file.arrayBuffer();
    const files = await unzip(buf);
    const dec = new TextDecoder();
    const shared = [];
    if (files['xl/sharedStrings.xml']) {
      const xml = dec.decode(await inflate(files['xl/sharedStrings.xml']));
      xml.split('<si>').slice(1).forEach((si) => {
        shared.push(Array.from(si.matchAll(/<t[^>]*>([\s\S]*?)<\/t>/g)).map((m) => unxml(m[1])).join(''));
      });
    }
    const names = Object.keys(files).filter((n) => /^xl\/worksheets\/sheet\d+\.xml$/.test(n)).sort();
    const target = names[(sheetIndex || 0)] || names[0];
    if (!target) throw new Error('xlsx 里没找到工作表');
    const sheet = dec.decode(await inflate(files[target]));
    const rows = [];
    for (const rm of sheet.matchAll(/<row[^>]*>([\s\S]*?)<\/row>/g)) {
      const cells = [];
      for (const cm of rm[1].matchAll(/<c\b([^>]*)(?:\/>|>([\s\S]*?)<\/c>)/g)) {
        const attrs = cm[1] || '', inner = cm[2] || '';
        const ref = /r="([A-Z]+)\d+"/.exec(attrs);
        const col = ref ? ref[1].split('').reduce((a, ch) => a * 26 + ch.charCodeAt(0) - 64, 0) - 1 : cells.length;
        const type = /t="([^"]+)"/.exec(attrs);
        const v = /<v>([\s\S]*?)<\/v>/.exec(inner);
        let val = '';
        if (type && type[1] === 's' && v) val = shared[+v[1]] || '';
        else if (type && type[1] === 'inlineStr') {
          const t = /<t[^>]*>([\s\S]*?)<\/t>/.exec(inner);
          val = t ? unxml(t[1]) : '';
        } else if (v) val = unxml(v[1]);
        cells[col] = val;
      }
      rows.push(Array.from(cells, (c) => (c == null ? '' : c)));
    }
    // 去掉整齐的空行/空列
    while (rows.length && rows[rows.length - 1].every((c) => c === '')) rows.pop();
    return rows.filter((r) => r.some((c) => c !== ''));
  }

  /* 文件 → 二维数组：xlsx 走 zip 解析，其余按文本分隔符切 */
  async function readTable(file, sheetIndex) {
    /* sheetIndex 可选：0/1/… 取第几张工作表；不传就是第一张（老调用方行为不变） */
    if (/\.xlsx$/i.test(file.name)) return readSheet(file, sheetIndex || 0);
    const text = (await file.text()).replace(/^\ufeff/, '');
    const lines = text.split(/\r?\n/).filter((l) => l.trim() !== '');
    if (!lines.length) return [];
    const head = lines[0];
    const delim = (head.match(/\t/g) || []).length >= (head.match(/,/g) || []).length ? '\t' : ',';
    return lines.map((line) => {
      const out = [];
      let cur = '', q = false;
      for (let i = 0; i < line.length; i++) {
        const c = line[i];
        if (q) {
          if (c === '"' && line[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false;
          else cur += c;
        } else if (c === '"') q = true;
        else if (c === delim) { out.push(cur); cur = ''; }
        else cur += c;
      }
      out.push(cur);
      return out.map((v) => v.trim());
    });
  }

  root.XLSXRead = readTable;
})(typeof globalThis !== 'undefined' ? globalThis : this);
