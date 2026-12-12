/* 环形曼哈顿图的几何：把线性拼接的染色体坐标绕成一个环
 *
 * 数据解析沿用 MMANH.parse（前三列 + 每列一个 trait，含 P=0 兜底与重合检测），
 * 这里只负责两件事：
 *   - angles()：按各染色体长度比例把 360° 分给各染色体，段间留 gap；
 *   - rings()：从外到内算出每个 trait 圈的内外半径。
 */
(function (root) {
  'use strict';

  /* 从 12 点方向开始、顺时针分配角度（SVG 的 y 向下，角度增大即顺时针） */
  function angles(res, gapDeg) {
    const bands = res.bands;
    const n = bands.length;
    const gap = gapDeg == null ? 1.5 : gapDeg;
    const total = bands.reduce((a, b) => a + b.len, 0) || 1;
    const usable = 360 - gap * n;
    let acc = -90;
    const out = [];
    bands.forEach((b) => {
      const deg = usable * (b.len / total);
      out.push({ chr: b.chr, a0: acc, a1: acc + deg, amid: acc + deg / 2, deg: deg, band: b });
      acc += deg + gap;
    });
    return out;
  }

  /* 每圈半径：从内到外依次排（第一列 trait 在最内圈，与卡片说明一致），中心留洞 */
  function rings(R, n, opt) {
    const o = opt || {};
    const bandW = o.bandW == null ? 12 : o.bandW;
    const gapOuter = o.gapOuter == null ? 8 : o.gapOuter;
    const hole = o.hole == null ? 34 : o.hole;
    const rg = o.ringGap == null ? 9 : o.ringGap;
    const avail = R - bandW - gapOuter;
    const h = (avail - hole - (n - 1) * rg) / Math.max(1, n);
    const out = [];
    for (let i = 0; i < n; i++) {
      const r0 = hole + i * (h + rg);
      out.push({ r0: r0, r1: r0 + h, h: h });
    }
    return out;
  }

  root.CMANH = { angles: angles, rings: rings };
})(window);
