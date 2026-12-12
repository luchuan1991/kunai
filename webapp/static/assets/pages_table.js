/* 表格处理：目录页 + 条目页
 *
 * 与转录组页同一套卡片样式（figcard / figsec / figgrid），
 * 但不带缩略图差异——表格工具的缩略图都是同一张表格示意图，靠标题区分就够了。
 */
'use strict';

const TBL = { cat: 'all', kw: '' };

function tblItem(id) { return TBL_ITEMS.find(function (x) { return x.id === id; }); }
function tblCatsOf(id) { return TBL_ITEMS.filter(function (x) { return x.cat === id; }); }

/* 统一的表格缩略图：三线表骨架 */
function tblThumb() {
  var rows = 4, y0 = 22, dy = 15;
  var s = '<svg viewBox="0 0 160 100" class="thumb" role="img">'
    + '<rect width="160" height="100" rx="6" fill="#fff"></rect>';
  s += '<line x1="18" y1="18" x2="142" y2="18" stroke="#2b3550" stroke-width="2"></line>';
  s += '<line x1="18" y1="34" x2="142" y2="34" stroke="#2b3550" stroke-width="1"></line>';
  for (var i = 0; i < rows; i++) {
    var y = 34 + dy * (i + 1);
    s += '<line x1="18" y1="' + y + '" x2="142" y2="' + y + '" stroke="#e6eaf3"></line>';
    for (var c = 0; c < 4; c++) {
      var w = c === 0 ? 34 : 22;
      var x = 22 + (c === 0 ? 0 : 34 + (c - 1) * 24);
      s += '<rect x="' + x + '" y="' + (y - 10) + '" width="' + w + '" height="4" rx="2" fill="'
        + (c === 0 ? '#c9d3ef' : '#e8ecf6') + '"></rect>';
    }
  }
  s += '<line x1="18" y1="' + (34 + dy * rows) + '" x2="142" y2="' + (34 + dy * rows)
    + '" stroke="#2b3550" stroke-width="2"></line>';
  return s + '</svg>';
}

Pages.table = function (view) {
  setTitle('表格处理', '<a href="#/">概览</a> / <a href="#/figures/omics">科研作图</a> / 表格处理', 'data');

  view.innerHTML = ''
    + '<div class="card tight"><div class="row spread" style="gap:12px">'
    + '  <div class="sub">五个工具的共同点是「输入一张表、输出一张表」：'
    + '先把表改成能分析的样子（转置、长宽、合并、筛选），再做成符合期刊要求的三线表图片。</div>'
    + '  <input class="search" id="tbl-search" placeholder="搜工具…">'
    + '</div><div class="tabs" id="tbl-cats" style="margin-top:10px"></div></div>'
    + '<div id="tbl-main"></div>';

  var card = function (it) {
    var ready = it.status === 'ready';
    return '<div class="figcard' + (ready ? '' : ' off') + '" data-open="' + esc(it.id) + '">'
      + '<div class="figthumb">' + tblThumb() + '</div>'
      + '<div class="figmeta"><b>' + esc(it.name) + '</b><span class="en">' + esc(it.en) + '</span></div>'
      + '<div class="figdesc">' + esc(it.desc) + '</div>'
      + '<div class="figfoot"><span class="chip ' + (ready ? 'ok' : 'warn') + '">'
      + (ready ? '可计算' : '需后端') + '</span>'
      + '<span class="sub" style="font-size:10.5px">' + esc(it.hint || '') + '</span></div></div>';
  };

  var paintCats = function () {
    $('#tbl-cats').innerHTML = [{ id: 'all', cn: '全部' }].concat(TBL_CATS).map(function (c) {
      var n = c.id === 'all' ? TBL_ITEMS.length : tblCatsOf(c.id).length;
      return '<button class="tab' + (TBL.cat === c.id ? ' on' : '') + '" data-c="' + c.id + '">'
        + esc(c.cn) + '<i>' + n + '</i></button>';
    }).join('');
  };

  var paint = function () {
    var kw = TBL.kw.trim().toLowerCase();
    var list = TBL_ITEMS.filter(function (it) {
      if (TBL.cat !== 'all' && it.cat !== TBL.cat) return false;
      if (!kw) return true;
      return (it.name + it.en + it.desc + (it.note || '')).toLowerCase().indexOf(kw) >= 0;
    });
    if (!list.length) {
      $('#tbl-main').innerHTML = '<div class="empty">没有匹配的工具。</div>';
      return;
    }
    var byCat = {};
    list.forEach(function (it) { (byCat[it.cat] = byCat[it.cat] || []).push(it); });
    var order = TBL.cat === 'all' ? TBL_CATS.map(function (c) { return c.id; }) : [TBL.cat];
    $('#tbl-main').innerHTML = order.filter(function (k) { return byCat[k]; }).map(function (k) {
      var meta = TBL_CATS.filter(function (c) { return c.id === k; })[0] || { cn: k, desc: '' };
      return '<section class="figsec"><div class="figsec-h"><b>' + esc(meta.cn) + '</b>'
        + '<span class="sub">' + esc(meta.desc || '') + '</span><i>' + byCat[k].length + '</i></div>'
        + '<div class="figgrid">' + byCat[k].map(card).join('') + '</div></section>';
    }).join('');
  };

  paintCats();
  paint();

  $('#tbl-search').addEventListener('input', function (e) { TBL.kw = e.target.value; paint(); });
  $('#tbl-cats').addEventListener('click', function (e) {
    var b = e.target.closest('[data-c]');
    if (!b) return;
    TBL.cat = b.dataset.c;
    paintCats();
    paint();
  });
  view.onclick = function (e) {
    var c = e.target.closest('[data-open]');
    if (c) location.hash = '#/table/' + encodeURIComponent(c.dataset.open);
  };
};

Pages.tableItem = function (view, id) {
  var it = tblItem(id);
  if (!it) {
    view.innerHTML = '<div class="empty">没有这个工具：' + esc(id) + '</div>';
    return;
  }
  setTitle(it.name, '<a href="#/">概览</a> / <a href="#/figures/omics">科研作图</a> / '
    + '<a href="#/table">表格处理</a> / ' + esc(it.name), 'data');
  if (window.OpenToolPage && OpenToolPage(view, it, function () { Pages.tableItem(view, id); })) return;
  if (it.tool && Pages['tool_' + it.tool]) {
    Pages['tool_' + it.tool](view, it);
    return;
  }
  view.innerHTML = '<div class="card"><div class="row spread"><h2 style="margin:0">' + esc(it.name) + '</h2>'
    + '<a class="btn sm" href="#/table">← 返回</a></div>'
    + '<div class="note warn" style="margin-top:12px"><b>这个工具还没接入前端</b>'
    + '<div class="sub" style="margin-top:6px">' + esc(it.note || '') + '</div></div></div>';
};
