/* 轻量 Markdown 渲染（无外部依赖，先转义再渲染，杜绝 XSS）。
 *
 * 支持：标题、段落、加粗/斜体/删除线、行内代码、代码块（语言标签 + 复制按钮）、
 * 有序/无序列表（含简单嵌套）、引用、表格、分隔线、http(s) 链接。
 * 不支持原始 HTML：模型输出里的 <tag> 一律按文本显示。
 * 流式输出时可以反复调用 render()，未闭合的代码块按代码块显示。
 */
(function () {
  'use strict';
  if (window.KMd) return;

  const escHtml = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');

  function inline(text) {
    // 先抽出行内代码，避免其中的 * _ 被当成格式
    const codes = [];
    let s = String(text).replace(/`([^`\n]+)`/g, (_, c) => {
      codes.push('<code>' + escHtml(c) + '</code>');
      return '\u0000' + (codes.length - 1) + '\u0000';
    });
    s = escHtml(s);
    // 链接 [文字](http...)，只放行 http/https
    s = s.replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g,
      (_, t, u) => '<a href="' + u + '" target="_blank" rel="noopener noreferrer">' + t + '</a>');
    // 裸链接
    s = s.replace(/(^|[\s(（])(https?:\/\/[^\s<)）]+)/g,
      (_, p, u) => p + '<a href="' + u + '" target="_blank" rel="noopener noreferrer">' + u + '</a>');
    s = s.replace(/\*\*([^*\n]+?)\*\*/g, '<strong>$1</strong>')
      .replace(/__([^_\n]+?)__/g, '<strong>$1</strong>')
      .replace(/(^|[^*])\*([^*\n]+?)\*(?!\*)/g, '$1<em>$2</em>')
      .replace(/~~([^~\n]+?)~~/g, '<del>$1</del>');
    return s.replace(/\u0000(\d+)\u0000/g, (_, i) => codes[+i]);
  }

  function codeBlock(lang, body, open) {
    const l = escHtml((lang || '').trim());
    return '<div class="kmd-code' + (open ? ' streaming' : '') + '"><div class="kmd-code-h">'
      + '<span>' + (l || 'code') + '</span>'
      + '<button type="button" class="kmd-copy">复制</button></div>'
      + '<pre><code' + (l ? ' class="lang-' + l + '"' : '') + '>' + escHtml(body) + '</code></pre></div>';
  }

  function isTableSep(line) {
    return /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line);
  }
  function cells(line) {
    return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
  }

  function render(src) {
    const lines = String(src || '').replace(/\r\n?/g, '\n').split('\n');
    const out = [];
    let i = 0;
    let para = [];
    const flush = () => {
      if (para.length) { out.push('<p>' + para.map(inline).join('<br>') + '</p>'); para = []; }
    };
    while (i < lines.length) {
      const line = lines[i];
      const fence = line.match(/^\s*(```|~~~)\s*([\w+#.-]*)\s*$/);
      if (fence) {
        flush();
        const body = [];
        i++;
        while (i < lines.length && !/^\s*(```|~~~)\s*$/.test(lines[i])) body.push(lines[i++]);
        const open = i >= lines.length;
        i++;
        out.push(codeBlock(fence[2], body.join('\n'), open));
        continue;
      }
      if (!line.trim()) { flush(); i++; continue; }
      const h = line.match(/^(#{1,6})\s+(.*)$/);
      if (h) { flush(); const n = Math.min(6, h[1].length + 2); out.push('<h' + n + '>' + inline(h[2]) + '</h' + n + '>'); i++; continue; }
      if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { flush(); out.push('<hr>'); i++; continue; }
      if (/^\s*>/.test(line)) {
        flush();
        const q = [];
        while (i < lines.length && /^\s*>/.test(lines[i])) q.push(lines[i++].replace(/^\s*>\s?/, ''));
        out.push('<blockquote>' + render(q.join('\n')) + '</blockquote>');
        continue;
      }
      if (line.includes('|') && i + 1 < lines.length && isTableSep(lines[i + 1])) {
        flush();
        const head = cells(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes('|') && lines[i].trim()) rows.push(cells(lines[i++]));
        out.push('<div class="kmd-table"><table><thead><tr>' + head.map((c) => '<th>' + inline(c) + '</th>').join('')
          + '</tr></thead><tbody>' + rows.map((r) => '<tr>' + head.map((_, k) => '<td>' + inline(r[k] || '') + '</td>').join('')
          + '</tr>').join('') + '</tbody></table></div>');
        continue;
      }
      const li = line.match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
      if (li) {
        flush();
        const items = [];
        while (i < lines.length) {
          const m = lines[i].match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
          if (m) { items.push({ ind: m[1].replace(/\t/g, '  ').length, ord: /\d/.test(m[2]), text: m[3] }); i++; continue; }
          // 列表项的续行
          if (lines[i].trim() && /^\s{2,}/.test(lines[i]) && items.length) { items[items.length - 1].text += '\n' + lines[i].trim(); i++; continue; }
          break;
        }
        out.push(list(items, 0, items.length));
        continue;
      }
      para.push(line);
      i++;
    }
    flush();
    return out.join('');
  }

  function list(items, from, to) {
    if (from >= to) return '';
    const base = items[from].ind;
    const tag = items[from].ord ? 'ol' : 'ul';
    let html = '<' + tag + '>';
    let k = from;
    while (k < to) {
      const it = items[k];
      let j = k + 1;
      while (j < to && items[j].ind > base) j++;
      html += '<li>' + it.text.split('\n').map(inline).join('<br>') + list(items, k + 1, j) + '</li>';
      k = j;
    }
    return html + '</' + tag + '>';
  }

  // 代码块复制：事件委托，一次绑定全页生效
  document.addEventListener('click', (e) => {
    const b = e.target.closest && e.target.closest('.kmd-copy');
    if (!b) return;
    const code = b.closest('.kmd-code')?.querySelector('code');
    if (!code || !navigator.clipboard) return;
    navigator.clipboard.writeText(code.textContent).then(() => {
      b.textContent = '已复制';
      setTimeout(() => { b.textContent = '复制'; }, 1500);
    }).catch(() => { b.textContent = '复制失败'; });
  });

  window.KMd = { render, inline, esc: escHtml };
})();
