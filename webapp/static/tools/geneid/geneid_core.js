/* 基因ID转换内核：ENSEMBL / ENTREZID / SYMBOL 三向转换 + 注释回填
 *
 * 数据：一列 ID（含表头）。按 ID 类型查内置注释库，未命中的再走 Ensembl REST
 * 与 MyGene 在线补全（浏览器直接请求，失败静默降级，不阻塞其余行）。
 *
 * 为什么内置一份注释库：医院内网经常没有外网，而 ENSG → symbol 这一步是
 * 转录组下游的必经环节；内置示例覆盖的 34 条足够把流程跑通，其余交给在线接口。
 */
(function (root) {
  'use strict';

  const TYPES = [
    ['ENSEMBL', 'ENSEMBL'],
    ['ENTREZID', 'ENTREZID'],
    ['SYMBOL', 'SYMBOL'],
  ];

  const SPECIES = [
    ['homo_sapiens', '人 (Homo sapiens)'],
    ['mus_musculus', '小鼠 (Mus_musculus)'],
    ['rattus_norvegicus', '大鼠 (Rattus norvegicus)'],
    ['drosophila_melanogaster', '果蝇 (Drosophila melanogaster)'],
    ['danio_rerio', '斑马鱼 (Danio rerio)'],
    ['bos_taurus', '牛 (Bos taurus)'],
    ['macaca_mulatta', '猕猴 (Macaca mulatta)'],
    ['canis_lupus_familiaris', '犬 (Canine)'],
    ['gallus_gallus', '鸡 (Gallus gallus)'],
  ];

  /* 人源注释（Ensembl GRCh38 + MyGene EntrezGene 映射） */
  const GENES = [{"ens":"ENSG00000175899","sym":"A2M","ez":"2","chr":"12","start":9067664,"end":9116229,"strand":-1,"bt":"protein_coding","desc":"alpha-2-macroglobulin"},{"ens":"ENSG00000171428","sym":"NAT1","ez":"9","chr":"8","start":18170399,"end":18223746,"strand":1,"bt":"protein_coding","desc":"N-acetyltransferase 1"},{"ens":"ENSG00000156006","sym":"NAT2","ez":"10","chr":"8","start":18391247,"end":18401220,"strand":1,"bt":"protein_coding","desc":"N-acetyltransferase 2"},{"ens":"ENSG00000196136","sym":"SERPINA3","ez":"12","chr":"14","start":94598861,"end":94627000,"strand":1,"bt":"protein_coding","desc":"serpin family A member 3"},{"ens":"ENSG00000114771","sym":"AADAC","ez":"13","chr":"3","start":151813931,"end":151853589,"strand":1,"bt":"protein_coding","desc":"arylacetamide deacetylase"},{"ens":"ENSG00000127837","sym":"AAMP","ez":"14","chr":"2","start":218264125,"end":218270889,"strand":-1,"bt":"protein_coding","desc":"angio associated migratory cell protein"},{"ens":"ENSG00000129673","sym":"AANAT","ez":"15","chr":"17","start":76452749,"end":76470122,"strand":1,"bt":"protein_coding","desc":"aralkylamine N-acetyltransferase"},{"ens":"ENSG00000090861","sym":"AARS1","ez":"16","chr":"16","start":70251983,"end":70289707,"strand":-1,"bt":"protein_coding","desc":"alanyl-tRNA synthetase 1"},{"ens":"ENSG00000183044","sym":"ABAT","ez":"18","chr":"16","start":8674596,"end":8784575,"strand":1,"bt":"protein_coding","desc":"4-aminobutyrate aminotransferase"},{"ens":"ENSG00000165029","sym":"ABCA1","ez":"19","chr":"9","start":104781006,"end":104928248,"strand":-1,"bt":"protein_coding","desc":"ATP binding cassette subfamily A member 1"},{"ens":"ENSG00000107331","sym":"ABCA2","ez":"20","chr":"9","start":137007226,"end":137028915,"strand":-1,"bt":"protein_coding","desc":"ATP binding cassette subfamily A member 2"},{"ens":"ENSG00000167972","sym":"ABCA3","ez":"21","chr":"16","start":2275878,"end":2340788,"strand":-1,"bt":"protein_coding","desc":"ATP binding cassette subfamily A member 3"},{"ens":"ENSG00000131269","sym":"ABCB7","ez":"22","chr":"X","start":75044938,"end":75156732,"strand":-1,"bt":"protein_coding","desc":"ATP binding cassette subfamily B member 7"},{"ens":"ENSG00000225989","sym":"ABCF1","ez":"23","chr":"HSCHR6_MHC_SSTO_CTG1","start":1872133,"end":1897937,"strand":1,"bt":"protein_coding","desc":"ATP binding cassette subfamily F member 1"},{"ens":"ENSG00000236342","sym":"ABCF1","ez":"23","chr":"HSCHR6_MHC_MCF_CTG1","start":1915422,"end":1941226,"strand":1,"bt":"protein_coding","desc":"ATP binding cassette subfamily F member 1"},{"ens":"ENSG00000231129","sym":"ABCF1","ez":"23","chr":"HSCHR6_MHC_MANN_CTG1","start":1881605,"end":1907409,"strand":1,"bt":"protein_coding","desc":"ATP binding cassette subfamily F member 1"},{"ens":"ENSG00000206490","sym":"ABCF1","ez":"23","chr":"HSCHR6_MHC_QBL_CTG1","start":1826463,"end":1852267,"strand":1,"bt":"protein_coding","desc":"ATP binding cassette subfamily F member 1"},{"ens":"ENSG00000236149","sym":"ABCF1","ez":"23","chr":"HSCHR6_MHC_COX_CTG1","start":2051098,"end":2076903,"strand":1,"bt":"protein_coding","desc":"ATP binding cassette subfamily F member 1"},{"ens":"ENSG00000232169","sym":"ABCF1","ez":"23","chr":"HSCHR6_MHC_DBB_CTG1","start":1827203,"end":1853009,"strand":1,"bt":"protein_coding","desc":"ATP binding cassette subfamily F member 1"},{"ens":"ENSG00000204574","sym":"ABCF1","ez":"23","chr":"6","start":30571383,"end":30597179,"strand":1,"bt":"protein_coding","desc":"ATP binding cassette subfamily F member 1"},{"ens":"ENSG00000198691","sym":"ABCA4","ez":"24","chr":"1","start":93992834,"end":94121177,"strand":-1,"bt":"protein_coding","desc":"ATP binding cassette subfamily A member 4"},{"ens":"ENSG00000097007","sym":"ABL1","ez":"25","chr":"9","start":130713043,"end":130887675,"strand":1,"bt":"protein_coding","desc":"ABL proto-oncogene 1, non-receptor tyrosine kinase"},{"ens":"ENSG00000002726","sym":"AOC1","ez":"26","chr":"7","start":150824627,"end":150872465,"strand":1,"bt":"protein_coding","desc":"amine oxidase copper containing 1"},{"ens":"ENSG00000143322","sym":"ABL2","ez":"27","chr":"1","start":179099330,"end":179229684,"strand":-1,"bt":"protein_coding","desc":"ABL proto-oncogene 2, non-receptor tyrosine kinase"},{"ens":"ENSG00000175164","sym":"ABO","ez":"28","chr":"9","start":133233278,"end":133276024,"strand":-1,"bt":"protein_coding","desc":"ABO, alpha 1-3-N-acetylgalactosaminyltransferase and alpha 1-3-galactosyltransferase"},{"ens":"ENSG00000281879","sym":"ABO","ez":"28","chr":"HG2030_PATCH","start":59224,"end":102118,"strand":-1,"bt":"protein_coding","desc":"ABO, alpha 1-3-N-acetylgalactosaminyltransferase and alpha 1-3-galactosyltransferase"},{"ens":"ENSG00000159842","sym":"ABR","ez":"29","chr":"17","start":1003519,"end":1229738,"strand":-1,"bt":"protein_coding","desc":"ABR activator of RhoGEF and GTPase"},{"ens":"ENSG00000276016","sym":"ABR","ez":"29","chr":"HSCHR17_3_CTG2","start":42766,"end":155453,"strand":-1,"bt":"protein_coding","desc":"ABR activator of RhoGEF and GTPase"},{"ens":"ENSG00000278741","sym":"ABR","ez":"29","chr":"HSCHR17_2_CTG2","start":42766,"end":231794,"strand":-1,"bt":"protein_coding","desc":"ABR activator of RhoGEF and GTPase"},{"ens":"ENSG00000060971","sym":"ACAA1","ez":"30","chr":"3","start":38103129,"end":38137647,"strand":-1,"bt":"protein_coding","desc":"acetyl-CoA acyltransferase 1"},{"ens":"ENSG00000278540","sym":"ACACA","ez":"31","chr":"17","start":37084992,"end":37406853,"strand":-1,"bt":"protein_coding","desc":"acetyl-CoA carboxylase alpha"},{"ens":"ENSG00000275176","sym":"ACACA","ez":"31","chr":"HSCHR17_7_CTG4","start":1320988,"end":1645974,"strand":-1,"bt":"protein_coding","desc":"acetyl-CoA carboxylase alpha"},{"ens":"ENSG00000076555","sym":"ACACB","ez":"32","chr":"12","start":109116320,"end":109268226,"strand":1,"bt":"protein_coding","desc":"acetyl-CoA carboxylase beta"},{"ens":"ENSG00000115361","sym":"ACADL","ez":"33","chr":"2","start":210187000,"end":210225447,"strand":-1,"bt":"protein_coding","desc":"acyl-CoA dehydrogenase long chain"}];

  const byEns = {}, bySym = {}, byEz = {};
  GENES.forEach((g) => {
    byEns[g.ens] = g;
    (bySym[g.sym.toUpperCase()] = bySym[g.sym.toUpperCase()] || []).push(g);
    (byEz[g.ez] = byEz[g.ez] || []).push(g);
  });

  /* 同一 symbol 在单倍型 / patch 上有多个 Ensembl ID，取主染色体那条 */
  function primary(list) {
    const pure = list.filter((g) => /^(\d+|X|Y|MT)$/.test(String(g.chr)));
    return pure[0] || list[0];
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function norm(raw, type) {
    let s = String(raw == null ? '' : raw).trim().replace(/^["']|["']$/g, '');
    if (!s) return '';
    if (type === 'ENSEMBL') s = s.split('.')[0].toUpperCase();
    if (type === 'SYMBOL') s = s.toUpperCase();
    return s;
  }

  /* 解析上传表：取第一列，跳过表头 */
  function parse(rows, type) {
    if (!rows || !rows.length) throw new Error('表是空的');
    const head = String((rows[0] || [])[0] == null ? '' : rows[0][0]);
    const ids = [];
    for (let i = 1; i < rows.length; i++) {
      const v = rows[i] && rows[i][0];
      const s = norm(v, type);
      if (s) ids.push(String(v).trim());
    }
    if (!ids.length) throw new Error('第一列没有读到 ID（第一行当表头跳过了）');
    if (ids.length > 5000) throw new Error('单次最多 5000 个 ID，当前 ' + ids.length);
    return { head, ids, n: ids.length };
  }

  function fromEnsembl(d, id) {
    return {
      ens: d.id || id,
      sym: d.display_name || '',
      ez: '',
      chr: d.seq_region_name ? String(d.seq_region_name) : '',
      start: d.start || '', end: d.end || '', strand: d.strand || '',
      bt: d.biotype || '',
      desc: String(d.description || '').replace(/\s*\[Source:.*$/, ''),
    };
  }

  /* 在线补全：只查本地库没有的那些 */
  async function online(keys, type, species) {
    const out = {};
    if (!keys.length) return out;
    if (type === 'ENSEMBL') {
      const r = await fetch('https://rest.ensembl.org/lookup/id', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ ids: keys }),
      });
      if (!r.ok) throw new Error('Ensembl HTTP ' + r.status);
      const j = await r.json();
      Object.keys(j).forEach((k) => { if (j[k]) out[k] = fromEnsembl(j[k], k); });
    } else if (type === 'SYMBOL') {
      const r = await fetch('https://rest.ensembl.org/lookup/symbol/' + species, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ symbols: keys }),
      });
      if (!r.ok) throw new Error('Ensembl HTTP ' + r.status);
      const j = await r.json();
      Object.keys(j).forEach((k) => { if (j[k]) out[k.toUpperCase()] = fromEnsembl(j[k], j[k].id); });
    } else {
      /* ENTREZID：先用 MyGene 拿 ensembl，再取注释 */
      const r = await fetch('https://mygene.info/v3/query?q=' + encodeURIComponent(keys.join(','))
        + '&scopes=entrezgene&fields=ensembl.gene,entrezgene&species='
        + (species === 'homo_sapiens' ? 'human' : 'all'));
      if (!r.ok) throw new Error('MyGene HTTP ' + r.status);
      const j = await r.json();
      const need = [];
      (j.hits || []).forEach((h) => {
        const eg = Array.isArray(h.ensembl) ? h.ensembl[0] : h.ensembl;
        if (eg && eg.gene) { need.push(eg.gene); out['__' + h.entrezgene] = eg.gene; }
      });
      if (need.length) {
        const r2 = await fetch('https://rest.ensembl.org/lookup/id', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify({ ids: need }),
        });
        const j2 = await r2.json();
        Object.keys(j2).forEach((k) => {
          if (!j2[k]) return;
          const g = fromEnsembl(j2[k], k);
          Object.keys(out).forEach((key) => {
            if (key.slice(0, 2) === '__' && out[key] === k) { delete out[key]; out[key.slice(2)] = g; }
          });
        });
      }
    }
    return out;
  }

  function localLookup(raw, type) {
    const k = norm(raw, type);
    if (!k) return null;
    if (type === 'ENSEMBL') return byEns[k] || null;
    if (type === 'SYMBOL') { const l = bySym[k]; return l ? primary(l) : null; }
    return byEz[k] ? primary(byEz[k]) : null;
  }

  /* 主流程：本地库 → 在线补全 → 结果表 */
  async function convert(parsed, opts) {
    const type = opts.type || 'ENSEMBL';
    const species = opts.species || 'homo_sapiens';
    const res = parsed.ids.map((raw) => ({ input: raw, g: localLookup(raw, type), src: 'local' }));
    const miss = res.filter((x) => !x.g).map((x) => norm(x.input, type)).filter(Boolean);
    let onlineHit = 0, onlineErr = '';
    if (opts.online !== false && miss.length) {
      try {
        const got = await online(miss, type, species);
        res.forEach((x) => {
          if (x.g) return;
          const k = norm(x.input, type);
          const hit = got[k] || (type === 'SYMBOL' ? got[k.toUpperCase()] : null);
          if (hit) { x.g = hit; x.src = 'online'; onlineHit++; }
        });
      } catch (e) {
        onlineErr = e.message || 'net';
      }
    }
    const matched = res.filter((x) => x.g).length;
    return {
      type, species, res, n: res.length, matched, failed: res.length - matched,
      onlineHit, onlineErr, library: GENES.length,
    };
  }

  const COLS = ['Input ID', 'Ensembl ID', 'Symbol', 'Entrez ID', 'Chromosome', 'Start', 'End', 'Strand', 'Biotype', 'Description'];

  function cell(v, cls) {
    return '<td' + (cls ? ' class="' + cls + '"' : '') + '>' + esc(v == null || v === '' ? '—' : v) + '</td>';
  }

  /* 结果表：直接给 setPlot 用的 HTML（这张"图"其实是注释表） */
  function tableHtml(r) {
    const rows = r.res.map((x) => {
      if (!x.g) {
        return '<tr class="bad"><td class="mono">' + esc(x.input) + '</td>'
          + '<td colspan="9" style="color:#b4544a">未匹配（ID 不存在 / 已退役 / 与所选物种不符）</td></tr>';
      }
      const g = x.g;
      const tag = x.src === 'online' ? '<span class="tag">online</span>' : '';
      return '<tr>'
        + '<td class="mono key">' + esc(x.input) + '</td>'
        + '<td class="mono">' + esc(g.ens) + tag + '</td>'
        + '<td class="b">' + esc(g.sym) + '</td>'
        + cell(g.ez, 'mono') + cell(g.chr) + cell(g.start, 'mono') + cell(g.end, 'mono')
        + cell(g.strand === '' || g.strand == null ? '' : (Number(g.strand) > 0 ? '+' : '-'))
        + cell(g.bt)
        + '<td title="' + esc(g.desc) + '" style="max-width:280px;overflow:hidden;text-overflow:ellipsis">'
        + esc(g.desc || '—') + '</td></tr>';
    }).join('');
    return '<style>'
      + '.gdt{width:100%;border-collapse:collapse;font-size:11.5px}'
      + '.gdt th{position:sticky;top:0;background:#eef1f7;color:#3a4252;font-weight:600;padding:5px 7px;'
      + 'border:1px solid #e2e7f0;text-align:left;white-space:nowrap;z-index:2}'
      + '.gdt td{padding:4px 7px;border:1px solid #eceff5;color:#4a5262;white-space:nowrap;'
      + 'max-width:300px;overflow:hidden;text-overflow:ellipsis}'
      + '.gdt tr:nth-child(even) td{background:#fafbfe}'
      + '.gdt tr.bad td{background:#fff5f3}'
      + '.gdt td.key{position:sticky;left:0;z-index:2;background:#f4f6fb;font-weight:600;color:#2f3a4d}'
      + '.gdt th:first-child{left:0;z-index:4}'
      + '.gdt td.mono{font-family:Consolas,Menlo,monospace;font-size:11px}'
      + '.gdt td.b{font-weight:600}'
      + '.gdt .tag{font-size:9.5px;background:#e6f5ef;color:#2f7d63;border-radius:3px;padding:0 4px;margin-left:4px}'
      + '</style>'
      + '<div style="max-height:100%;overflow:auto;border:1px solid #e6e9f0;border-radius:6px;background:#fff">'
      + '<table class="gdt"><thead><tr>' + COLS.map((c) => '<th>' + c + '</th>').join('') + '</tr></thead>'
      + '<tbody>' + rows + '</tbody></table></div>';
  }

  function toCsv(r) {
    const lines = [COLS.join(',')];
    r.res.forEach((x) => {
      if (!x.g) { lines.push([x.input, 'NA', 'NA', 'NA', 'NA', 'NA', 'NA', 'NA', 'NA', 'not found'].join(',')); return; }
      const g = x.g;
      const row = [x.input, g.ens, g.sym || 'NA', g.ez || 'NA', g.chr || 'NA',
        g.start || 'NA', g.end || 'NA',
        (g.strand === '' || g.strand == null) ? 'NA' : (Number(g.strand) > 0 ? '+' : '-'),
        g.bt || 'NA', g.desc || 'NA'];
      lines.push(row.map((v) => {
        const s = String(v);
        return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
      }).join(','));
    });
    return '\ufeff' + lines.join('\n');
  }

  root.GD = {
    TYPES, SPECIES, GENES, parse, convert, tableHtml, toCsv, norm, esc,
    lookupLocal: localLookup,
  };
}(typeof window !== 'undefined' ? window : globalThis));
