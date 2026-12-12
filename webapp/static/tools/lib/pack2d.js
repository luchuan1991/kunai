/* 二维圆填充共享库（circle packing）
 *
 * 谁在用：包珠图 packbubble、圆形树图 circletree。第三次出现之前提出来，避免两份漂移。
 *
 * 算法三步：
 *   1. 黄金角螺旋给初始位（避免从完全重合出发）
 *   2. 收缩 + 推挤：每轮推开重叠后整体同比缩小，逼近更紧的构型
 *   3. 切向滑动微调 → 最小包络圆定心
 * 保证：**不重叠**；不保证数学最优（启发式，同一组半径每次结果一致）。
 *
 * 入参 items: [{ r, ...任意字段 }]，出参 { items, radius }，坐标写在 item.x / item.y。
 */
(function (root) {
  'use strict';
  const GA = Math.PI * (3 - Math.sqrt(5));

  /* 最小包络圆圆心：Badoiu–Clarkson 迭代，300 轮足够到亚像素 */
  function mecCenter(arr) {
    let cx = 0, cy = 0;
    arr.forEach((o) => { cx += o.x; cy += o.y; });
    cx /= arr.length; cy /= arr.length;
    for (let k = 1; k <= 300; k++) {
      let best = -Infinity, bi = 0;
      for (let i = 0; i < arr.length; i++) {
        const d = Math.hypot(arr[i].x - cx, arr[i].y - cy) + arr[i].r;
        if (d > best) { best = d; bi = i; }
      }
      cx += (arr[bi].x - cx) / k;
      cy += (arr[bi].y - cy) / k;
    }
    return [cx, cy];
  }

  function pack(items, opts) {
    const o = Object.assign({ shrink: 0.997, iters: 2200, compact: 2400 }, opts || {});
    const n = items.length;
    if (!n) return { items: items, radius: 0 };
    if (n === 1) { items[0].x = 0; items[0].y = 0; return { items: items, radius: items[0].r }; }

    const arr = items.slice().sort((a, b) => b.r - a.r);
    const maxR = arr[0].r;

    arr.forEach((it, i) => {
      if (i === 0) { it.x = 0; it.y = 0; return; }
      const ang = i * GA;
      const dist = Math.sqrt(i) * (maxR * 0.55 + it.r * 0.45);
      it.x = Math.cos(ang) * dist;
      it.y = Math.sin(ang) * dist;
    });

    const resolve = (push) => {
      let moved = false;
      for (let i = 0; i < n; i++) {
        for (let j = i + 1; j < n; j++) {
          const a = arr[i], b = arr[j];
          const dx = b.x - a.x, dy = b.y - a.y;
          const d = Math.hypot(dx, dy) || 1e-6;
          const need = a.r + b.r;
          if (d < need - 1e-9) {
            const p = (need - d) * push / d;
            a.x -= dx * p; a.y -= dy * p;
            b.x += dx * p; b.y += dy * p;
            moved = true;
          }
        }
      }
      return moved;
    };

    for (let t = 0; t < o.iters; t++) {
      resolve(0.5);
      arr.forEach((it) => { it.x *= o.shrink; it.y *= o.shrink; });
    }
    for (let t = 0; t < 300; t++) if (!resolve(0.52)) break;

    /* 切向滑动：朝中心挪不动就沿岸滑 */
    const collides = (idx, x, y, gap) => {
      const g = gap || 0;
      for (let j = 0; j < n; j++) {
        if (j === idx) continue;
        const o2 = arr[j];
        if (Math.hypot(x - o2.x, y - o2.y) < o2.r + arr[idx].r + g - 1e-6) return true;
      }
      return false;
    };
    let step = 0.006;
    for (let t = 0; t < o.compact; t++) {
      const i = t % n, it = arr[i];
      const d = Math.hypot(it.x, it.y) || 1;
      const ux = it.x / d, uy = it.y / d;
      const tryMove = (dx, dy) => {
        const nx = it.x + dx, ny = it.y + dy;
        if (collides(i, nx, ny)) return false;
        it.x = nx; it.y = ny; return true;
      };
      let ok = tryMove(-ux * d * step, -uy * d * step);
      if (!ok) {
        const a0 = Math.atan2(it.y, it.x);
        for (let k = 1; k <= 8 && !ok; k++) {
          const a = a0 + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * Math.PI / 8;
          ok = tryMove(Math.cos(a) * d * step, Math.sin(a) * d * step);
        }
      }
      if (t % 400 === 399) step = Math.max(0.002, step * 0.9);
    }
    for (let t = 0; t < 200; t++) if (!resolve(0.52)) break;

    const c = mecCenter(arr);
    arr.forEach((it) => { it.x -= c[0]; it.y -= c[1]; });
    let encl = 0;
    arr.forEach((it) => { encl = Math.max(encl, Math.hypot(it.x, it.y) + it.r); });
    return { items: arr, radius: encl };
  }

  root.Pack2D = { pack: pack, mecCenter: mecCenter };
})(typeof window !== 'undefined' ? window : this);
