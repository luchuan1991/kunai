/* 门户插画库：手绘线稿风格（照参考产品的观感）。
 *
 * 为什么手写 SVG 而不引图片库
 * --------------------------
 * 1. 线稿要跟随主题色，用 currentColor 才能一处改全站；
 *    引 PNG 就得为浅色/深色各备一套，还得管 retina。
 * 2. 门户首屏不能被几张图拖慢，内联 SVG 随 HTML 一起到，零额外请求。
 *
 * 画法约定
 * --------
 * - 全部 path 用 stroke，不用 fill（沙粒感的重点在"线"，不在"块"）。
 * - stroke-width 统一 1.4，线稿才有纸面感；放大缩小都保持。
 * - 每张都带几个 "+" 小十字和散点，这是线稿插画的呼吸感，不加会显得呆板。
 * - 尺寸统一 200×160 的 viewBox，用的时候设置宽度即可等比缩放。
 */
'use strict';

const ART = {
  /* 显微镜：科研 / 研究 */
  microscope: `
    <g stroke="currentColor" stroke-width="1.4" fill="none" stroke-linecap="round" stroke-linejoin="round">
      <!-- 底座：宽而扁的马蹄形，这是显微镜最稳的识别特征 -->
      <path d="M58 130h84"/>
      <path d="M62 130c-6 0-10-5-10-11 0-14 10-25 24-25h22"/>
      <path d="M142 130c6 0 10-5 10-11 0-6-3-11-8-14"/>
      <!-- 镜臂：从底座后侧立起，到顶部向前弯（C 形） -->
      <path d="M76 94c0-22 12-36 30-36 16 0 26 9 30 22"/>
      <path d="M132 74c4 12 2 24-4 32"/>
      <!-- 载物台：水平一块，带厚度 -->
      <path d="M72 104h56"/>
      <path d="M72 104v7h56v-7"/>
      <!-- 镜筒：竖直，与载物台垂直，这是与"壶嘴"的分界 -->
      <rect x="92" y="52" width="15" height="34" rx="2"/>
      <path d="M90 52h19"/>
      <!-- 目镜：镜筒顶部外扩一点 -->
      <path d="M92 52v-7h15v7"/>
      <path d="M93 45h13"/>
      <!-- 物镜：镜筒下方的短锥 -->
      <path d="M93 86h13l-3 8h-7z"/>
      <!-- 调焦旋钮：镜臂右侧的圆 -->
      <circle cx="126" cy="96" r="7"/>
      <path d="M126 89v14"/>
      <!-- 反光镜：底座中央的斜椭圆 -->
      <ellipse cx="100" cy="114" rx="11" ry="4.5" transform="rotate(-18 100 114)"/>
    </g>
    <g stroke="currentColor" stroke-width="1" opacity=".4">
      <path d="M46 58v8M42 62h8"/>
      <path d="M158 44v8M154 48h8"/>
      <path d="M166 100v7M162.5 103.5h7"/>
      <circle cx="58" cy="42" r="1.5" fill="currentColor" stroke="none"/>
      <circle cx="150" cy="118" r="1.5" fill="currentColor" stroke="none"/>
      <circle cx="38" cy="96" r="1.2" fill="currentColor" stroke="none"/>
    </g>`,

  compass: `
    <g stroke="currentColor" stroke-width="1.4" fill="none" stroke-linecap="round">
      <circle cx="100" cy="78" r="34"/>
      <circle cx="100" cy="78" r="27" opacity=".55"/>
      <path d="M100 44v-6"/>
      <path d="M96 38h8"/>
      <path d="M100 78l16-26-30 22z"/>
      <path d="M100 78l-16 26 30-22z" opacity=".5"/>
      <circle cx="100" cy="78" r="2.6"/>
      <path d="M96 112h8l-4 6z"/>
    </g>
    <g stroke="currentColor" stroke-width="1" opacity=".45">
      <path d="M148 40v8M144 44h8"/><path d="M40 100v7M36.5 103.5h7"/>
      <circle cx="54" cy="52" r="1.6" fill="currentColor" stroke="none"/>
      <circle cx="156" cy="108" r="1.6" fill="currentColor" stroke="none"/>
    </g>`,

  /* 档案盒 + 窗口：接力 / 继续已有项目 */
  handoff: `
    <g stroke="currentColor" stroke-width="1.4" fill="none" stroke-linecap="round">
      <path d="M36 92h34l5 7h40v22H36z"/>
      <path d="M36 99h34"/>
      <rect x="96" y="52" width="70" height="46" rx="4"/>
      <path d="M96 64h70"/>
      <circle cx="103" cy="58" r="1.4"/><circle cx="109" cy="58" r="1.4"/>
      <path d="M106 78h28M106 86h18"/>
      <path d="M84 92c8-8 14-20 14-30" stroke-dasharray="3 4"/>
    </g>
    <g stroke="currentColor" stroke-width="1" opacity=".45">
      <path d="M168 104v8M164 108h8"/><path d="M48 40v7M44.5 43.5h7"/>
      <circle cx="72" cy="122" r="1.6" fill="currentColor" stroke="none"/>
      <circle cx="140" cy="118" r="1.6" fill="currentColor" stroke="none"/>
    </g>`,

  /* 柱状图 + 放大镜：科研作图 */
  chart: `
    <g stroke="currentColor" stroke-width="1.4" fill="none" stroke-linecap="round">
      <path d="M34 122h96"/>
      <rect x="46" y="92" width="13" height="30" rx="2"/>
      <rect x="66" y="76" width="13" height="46" rx="2"/>
      <rect x="86" y="58" width="13" height="64" rx="2"/>
      <rect x="106" y="86" width="13" height="36" rx="2"/>
      <circle cx="142" cy="74" r="20"/>
      <path d="M156 88l10 10"/>
      <path d="M134 80l6-8 6 6 7-9" opacity=".8"/>
    </g>
    <g stroke="currentColor" stroke-width="1" opacity=".45">
      <path d="M158 36v8M154 40h8"/><path d="M40 46v7M36.5 49.5h7"/>
      <circle cx="52" cy="60" r="1.4" fill="currentColor" stroke="none"/>
      <circle cx="124" cy="122" r="1.6" fill="currentColor" stroke="none"/>
    </g>`,

  /* 统计表 + 正态曲线：临床统计 */
  stats: `
    <g stroke="currentColor" stroke-width="1.4" fill="none" stroke-linecap="round">
      <rect x="32" y="44" width="60" height="76" rx="3"/>
      <path d="M32 58h60M52 58v62M32 78h60M32 98h60"/>
      <path d="M104 120V60"/>
      <path d="M100 120h56"/>
      <path d="M104 116c10-1 14-46 26-46s16 45 26 46"/>
      <path d="M118 106h24" stroke-dasharray="3 3" opacity=".7"/>
    </g>
    <g stroke="currentColor" stroke-width="1" opacity=".45">
      <path d="M160 44v8M156 48h8"/><path d="M40 30v7M36.5 33.5h7"/>
      <circle cx="146" cy="130" r="1.6" fill="currentColor" stroke="none"/>
      <circle cx="24" cy="100" r="1.5" fill="currentColor" stroke="none"/>
    </g>`,

  /* 齿轮 + 烧瓶：科研工具 */
  tools: `
    <g stroke="currentColor" stroke-width="1.4" fill="none" stroke-linecap="round">
      <path d="M78 46h18v16l22 38a8 8 0 0 1-7 12H63a8 8 0 0 1-7-12l22-38z"/>
      <path d="M70 88h34"/>
      <path d="M80 46v-6h14v6"/>
      <circle cx="132" cy="66" r="13"/>
      <path d="M132 47v-6M132 91v-6M151 66h6M107 66h6M145 53l4-4M115 79l4-4M145 79l4 4M115 53l4 4"/>
      <circle cx="132" cy="66" r="4"/>
    </g>
    <g stroke="currentColor" stroke-width="1" opacity=".45">
      <path d="M46 42v8M42 46h8"/><path d="M164 100v8M160 104h8"/>
      <circle cx="88" cy="120" r="1.6" fill="currentColor" stroke="none"/>
      <circle cx="150" cy="112" r="1.5" fill="currentColor" stroke="none"/>
    </g>`,

  /* 路线图：研究方案 */
  roadmap: `
    <g stroke="currentColor" stroke-width="1.4" fill="none" stroke-linecap="round">
      <circle cx="46" cy="112" r="8"/>
      <path d="M54 108c14-6 18-24 32-28"/>
      <circle cx="98" cy="76" r="8"/>
      <path d="M106 72c14-6 18-22 32-26"/>
      <circle cx="150" cy="42" r="8"/>
      <path d="M46 96v-8M98 60v-8M150 26v-8"/>
      <path d="M38 112h-8M90 76h-8M142 42h-8" opacity=".5"/>
    </g>
    <g stroke="currentColor" stroke-width="1" opacity=".45">
      <path d="M74 40v8M70 44h8"/><path d="M164 92v7M160.5 95.5h7"/>
      <circle cx="62" cy="52" r="1.5" fill="currentColor" stroke="none"/>
      <circle cx="120" cy="118" r="1.6" fill="currentColor" stroke="none"/>
    </g>`,

  /* 拼图模块：技能市场 */
  market: `
    <g stroke="currentColor" stroke-width="1.4" fill="none" stroke-linecap="round">
      <rect x="40" y="46" width="40" height="40" rx="6"/>
      <path d="M80 62c6 0 10-4 10-9s-4-9-10-9"/>
      <rect x="106" y="46" width="40" height="40" rx="6"/>
      <rect x="40" y="100" width="40" height="34" rx="6"/>
      <path d="M106 100h40v34h-40z" stroke-dasharray="4 4"/>
      <path d="M60 46v-8M60 140v-6"/>
    </g>
    <g stroke="currentColor" stroke-width="1" opacity=".45">
      <path d="M162 60v8M158 64h8"/><path d="M30 84v7M26.5 87.5h7"/>
      <circle cx="156" cy="120" r="1.6" fill="currentColor" stroke="none"/>
      <circle cx="92" cy="30" r="1.4" fill="currentColor" stroke="none"/>
    </g>`,

  /* 文档 + 引用：论文复现 */
  paper: `
    <g stroke="currentColor" stroke-width="1.4" fill="none" stroke-linecap="round">
      <path d="M52 34h46l18 18v76H52z"/>
      <path d="M98 34v18h18"/>
      <path d="M64 66h40M64 78h40M64 90h28"/>
      <path d="M64 106h22M112 106h16"/>
      <circle cx="132" cy="52" r="14"/>
      <path d="M142 62l12 12"/>
    </g>
    <g stroke="currentColor" stroke-width="1" opacity=".45">
      <path d="M36 56v8M32 60h8"/><path d="M160 100v8M156 104h8"/>
      <circle cx="44" cy="126" r="1.6" fill="currentColor" stroke="none"/>
      <circle cx="150" cy="34" r="1.4" fill="currentColor" stroke="none"/>
    </g>`,

  /* 终端窗口：运行记录 */
  terminal: `
    <g stroke="currentColor" stroke-width="1.4" fill="none" stroke-linecap="round">
      <rect x="34" y="44" width="132" height="84" rx="6"/>
      <path d="M34 60h132"/>
      <circle cx="46" cy="52" r="1.8"/><circle cx="54" cy="52" r="1.8"/>
      <path d="M48 78l12 10-12 10"/>
      <path d="M70 98h34"/>
      <path d="M70 78h48" opacity=".55"/>
      <path d="M70 88h30" opacity=".55"/>
    </g>
    <g stroke="currentColor" stroke-width="1" opacity=".45">
      <path d="M172 34v8M168 38h8"/><path d="M26 104v7M22.5 107.5h7"/>
      <circle cx="162" cy="132" r="1.6" fill="currentColor" stroke="none"/>
    </g>`,
};

/* 把插画包成一段 HTML。size 只控制宽度，高度按 200:160 等比缩放。 */
function art(name, size) {
  const body = ART[name];
  if (!body) return '';
  const w = size || 200;
  const h = Math.round(w * 160 / 200);
  return `<svg class="art" viewBox="0 0 200 160" width="${w}" height="${h}"
    aria-hidden="true" focusable="false">${body}</svg>`;
}
