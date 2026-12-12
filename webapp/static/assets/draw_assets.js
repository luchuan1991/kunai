/* 示意图素材库（内置 SVG，viewBox 统一 0 0 100 100）
 *
 * 为什么不用图片文件
 * ------------------
 * 图片换色要重新出图，SVG 换色只改一个 CSS 变量。科研图最常被审稿人要求改的
 * 就是配色（有的期刊要黑白、有的要 CMYK 友好），所以素材必须是矢量且可分色。
 *
 * 两类 class 的约定
 * ----------------
 * .s = 只描边（结构线）      .f = 描边 + 填充（实体）
 * 颜色来自外层 <g> 上的 --ink / --fill，换色时只改这两个变量。
 *
 * 素材范围：细胞/分子/器材/通路符号/深度学习算子/研究流程。
 * 目前 46 个，是演示用的最小集；扩充见 docs/illustration-PLAN.md §6。
 */
'use strict';

const DrawAssets = {
  cats: [
    { id: 'cell', zh: '细胞与组织' },
    { id: 'mol', zh: '分子与通路' },
    { id: 'lab', zh: '实验器材' },
    { id: 'ml', zh: '深度学习算子' },
    { id: 'flow', zh: '研究流程' },
    { id: 'tcm', zh: '中医图示' },
    { id: 'renal', zh: '肾脏与透析' },
  ],

  items: [

    /* ---------------------------- 中医图示 ----------------------------
     * 这组全网没有现成可商用的矢量素材，全部自绘。线条刻意简单：
     * 期刊里的中医示意图需要「一眼认出 + 放大不糊」，不需要写实。 */
    { id: 'tongue', cat: 'tcm', zh: '舌象', en: 'tongue diagnosis', tags: '中医 舌诊 舌体 舌苔 望诊',
      svg: '<path class="f" d="M30 20 C22 38 19 62 33 78 C43 89 57 89 67 78 C81 62 78 38 70 20 C62 13 38 13 30 20 Z"/><path class="s" d="M50 24 V80"/><path class="s" d="M38 40 C44 44 56 44 62 40"/>' },
    { id: 'pulse_tcm', cat: 'tcm', zh: '脉诊', en: 'pulse diagnosis', tags: '中医 切诊 寸关尺 手腕 把脉',
      svg: '<path class="s" d="M16 46 C30 34 44 33 56 38 C68 43 78 52 84 64"/><path class="s" d="M14 58 C28 46 42 45 54 50"/><circle class="f" cx="34" cy="47" r="5"/><circle class="f" cx="48" cy="44" r="5"/><circle class="f" cx="62" cy="46" r="5"/>' },
    { id: 'acupoint', cat: 'tcm', zh: '穴位', en: 'acupoint', tags: '中医 针灸 经络 腧穴',
      svg: '<circle class="s" cx="50" cy="50" r="26"/><circle class="f" cx="50" cy="50" r="7"/><path class="s" d="M50 12 V26 M50 74 V88 M12 50 H26 M74 50 H88"/>' },
    { id: 'meridian', cat: 'tcm', zh: '经络线', en: 'meridian line', tags: '中医 经络 循行',
      svg: '<path class="s" d="M50 10 C38 26 62 38 50 52 C38 66 62 78 50 90"/><circle class="f" cx="50" cy="24" r="4"/><circle class="f" cx="50" cy="50" r="4"/><circle class="f" cx="50" cy="76" r="4"/>' },
    { id: 'herb', cat: 'tcm', zh: '中药饮片', en: 'herbal medicine', tags: '中医 中药 饮片 方剂 草药',
      svg: '<path class="f" d="M22 56 C22 40 34 30 50 30 C66 30 78 40 78 56 Z"/><path class="s" d="M16 56 H84"/><path class="s" d="M38 30 C40 22 46 18 50 18 C54 18 60 22 62 30"/><path class="s" d="M38 62 V72 M50 62 V76 M62 62 V72"/>' },
    { id: 'taiji', cat: 'tcm', zh: '阴阳', en: 'yin-yang', tags: '中医 阴阳 太极 证候',
      svg: '<circle class="s" cx="50" cy="50" r="34"/><path class="s" d="M50 16 A17 17 0 0 1 50 50 A17 17 0 0 0 50 84"/><circle class="f" cx="50" cy="33" r="4"/><circle class="f" cx="50" cy="67" r="4"/>' },
    { id: 'needle', cat: 'tcm', zh: '针灸针', en: 'acupuncture needle', tags: '中医 针刺 毫针',
      svg: '<path class="s" d="M64 14 L70 20 L34 56"/><path class="s" d="M34 56 L28 64"/><path class="s" d="M62 12 L72 22"/><path class="s" d="M26 62 L34 70"/>' },
    { id: 'cupping', cat: 'tcm', zh: '拔罐', en: 'cupping', tags: '中医 拔罐 火罐',
      svg: '<path class="f" d="M28 66 C28 40 36 26 50 26 C64 26 72 40 72 66 Z"/><path class="s" d="M24 66 H76"/><path class="s" d="M38 40 C42 36 58 36 62 40"/>' },

    /* ---------------------------- 肾脏与透析 ---------------------------- */
    { id: 'kidney', cat: 'renal', zh: '肾脏', en: 'kidney', tags: '肾 解剖 肾脏',
      svg: '<path class="f" d="M38 18 C22 22 16 40 22 58 C28 74 44 84 56 78 C66 73 66 62 60 54 C54 46 54 38 60 30 C66 22 56 14 38 18 Z"/><path class="s" d="M48 40 C40 46 40 58 48 64"/><path class="s" d="M60 46 C70 46 74 50 78 54"/>' },
    { id: 'nephron', cat: 'renal', zh: '肾单位', en: 'nephron', tags: '肾单位 肾小球 肾小管',
      svg: '<circle class="f" cx="30" cy="30" r="12"/><path class="s" d="M42 30 H54 C64 30 64 44 54 46 H40 C30 48 30 62 40 64 H60"/><path class="s" d="M60 64 C68 64 70 74 62 78 C54 82 46 76 50 70"/><path class="s" d="M60 64 H80"/>' },
    { id: 'avf', cat: 'renal', zh: 'AVF 内瘘', en: 'arteriovenous fistula', tags: '透析 血管通路 内瘘 动静脉',
      svg: '<path class="s" d="M12 40 C28 40 34 30 50 30 C66 30 72 22 88 22"/><path class="s" d="M12 58 C28 58 34 48 50 48 C66 48 72 40 88 40"/><path class="s" d="M50 30 V48"/><path class="f" d="M56 24 L66 18 L70 24 L60 30 Z"/>' },
    { id: 'stenosis', cat: 'renal', zh: '血管狭窄', en: 'stenosis', tags: '透析 通路 狭窄 内膜增生',
      svg: '<path class="f" d="M10 32 C30 32 40 42 50 42 C60 42 70 32 90 32 L90 46 C70 46 60 56 50 56 C40 56 30 46 10 46 Z"/><path class="s" d="M10 22 V56 M90 22 V56"/>' },
    { id: 'dialyzer', cat: 'renal', zh: '透析器', en: 'dialyzer', tags: '透析 血液透析 滤器',
      svg: '<rect class="f" x="26" y="20" width="48" height="60" rx="8"/><path class="s" d="M34 28 V72 M42 28 V72 M50 28 V72 M58 28 V72 M66 28 V72"/><path class="s" d="M40 20 V10 M60 20 V10 M40 80 V90 M60 80 V90"/>' },
    { id: 'blood_pump', cat: 'renal', zh: '血泵', en: 'blood pump', tags: '透析 血泵 管路 体外循环',
      svg: '<circle class="s" cx="50" cy="52" r="26"/><circle class="s" cx="50" cy="52" r="8"/><path class="s" d="M50 26 L50 40 M50 64 L50 78 M24 52 L38 52 M62 52 L76 52"/><path class="s" d="M14 82 H86"/>' },
    { id: 'catheter', cat: 'renal', zh: '透析导管', en: 'dialysis catheter', tags: '透析 中心静脉 导管',
      svg: '<path class="s" d="M22 78 C34 66 40 54 52 44 C64 34 72 30 84 26"/><rect class="f" x="44" y="38" width="18" height="10" rx="3" transform="rotate(-38 53 43)"/><path class="s" d="M80 20 L88 30"/>' },

    /* ---------------------------- 细胞与组织 ---------------------------- */
    { id: 'cell_membrane', cat: 'cell', zh: '细胞膜', en: 'plasma membrane', tags: '膜 磷脂 bilayer 双层',
      svg: '<path class="s" d="M6 40 Q18 32 30 40 T54 40 T78 40 T94 40"/>' +
           '<path class="s" d="M6 60 Q18 68 30 60 T54 60 T78 60 T94 60"/>' +
           '<path class="s" d="M14 41 L14 59 M24 41 L24 59 M34 41 L34 59 M44 41 L44 59 M54 41 L54 59 M64 41 L64 59 M74 41 L74 59 M84 41 L84 59"/>' },
    { id: 'nucleus', cat: 'cell', zh: '细胞核', en: 'nucleus', tags: '核 核仁 chromatin',
      svg: '<circle class="f" cx="50" cy="50" r="35"/><circle class="s" cx="50" cy="50" r="27"/>' +
           '<circle class="f" cx="59" cy="43" r="9"/>' },
    { id: 'mitochondrion', cat: 'cell', zh: '线粒体', en: 'mitochondrion', tags: '嵴 cristae 能量 atp',
      svg: '<ellipse class="f" cx="50" cy="50" rx="40" ry="22"/>' +
           '<path class="s" d="M18 50 q8 -13 15 0 q8 13 15 0 q8 -13 15 0 q7 11 13 2"/>' },
    { id: 'golgi', cat: 'cell', zh: '高尔基体', en: 'Golgi apparatus', tags: '分泌 囊泡 加工',
      svg: '<path class="s" d="M14 32 Q50 18 86 32"/><path class="s" d="M17 43 Q50 29 83 43"/>' +
           '<path class="s" d="M20 54 Q50 40 80 54"/><path class="s" d="M25 65 Q50 52 75 65"/>' +
           '<circle class="f" cx="16" cy="76" r="5"/><circle class="f" cx="34" cy="80" r="4"/>' +
           '<circle class="f" cx="70" cy="80" r="4"/><circle class="f" cx="86" cy="74" r="5"/>' },
    { id: 'er', cat: 'cell', zh: '内质网', en: 'endoplasmic reticulum', tags: 'ER 粗面 核糖体 折叠',
      svg: '<path class="s" d="M12 26 q16 15 0 30 q-11 11 4 20"/>' +
           '<path class="s" d="M33 22 q18 17 0 34 q-13 13 6 26"/>' +
           '<path class="s" d="M56 26 q16 15 0 30 q-11 11 4 20"/>' +
           '<path class="s" d="M77 22 q18 17 0 34 q-13 13 6 26"/>' +
           '<circle class="f" cx="14" cy="40" r="2.6"/><circle class="f" cx="16" cy="68" r="2.6"/>' +
           '<circle class="f" cx="36" cy="46" r="2.6"/><circle class="f" cx="38" cy="76" r="2.6"/>' },
    { id: 'lysosome', cat: 'cell', zh: '溶酶体', en: 'lysosome', tags: '自噬 降解 酸性',
      svg: '<circle class="f" cx="50" cy="50" r="30"/>' +
           '<circle class="s" cx="42" cy="44" r="5"/><circle class="s" cx="60" cy="54" r="6"/>' +
           '<circle class="s" cx="50" cy="66" r="4"/>' },
    { id: 'cell_generic', cat: 'cell', zh: '细胞', en: 'cell', tags: '胞体 胞质 模式图',
      svg: '<path class="f" d="M50 10 C74 10 92 28 92 50 C92 74 72 92 50 92 C26 92 8 72 8 50 C8 28 26 10 50 10 Z"/>' +
           '<circle class="s" cx="44" cy="48" r="15"/>' },
    { id: 'rbc', cat: 'cell', zh: '红细胞', en: 'erythrocyte', tags: 'RBC 血液 贫血',
      svg: '<ellipse class="f" cx="50" cy="50" rx="42" ry="32"/>' +
           '<ellipse class="s" cx="50" cy="50" rx="24" ry="16"/>' },
    { id: 'podocyte', cat: 'cell', zh: '足细胞', en: 'podocyte', tags: '肾小球 足突 裂孔 slit diaphragm',
      svg: '<path class="f" d="M50 12 C64 12 72 24 70 36 C68 46 58 48 56 58 L56 64"/>' +
           '<path class="s" d="M56 64 L36 76 M56 64 L48 80 M56 64 L60 82 M56 64 L72 76 M70 40 L86 52 M70 40 L88 44"/>' },
    { id: 'glomerulus', cat: 'cell', zh: '肾小球', en: 'glomerulus', tags: '毛细血管袢 鲍曼囊 CKD 肾',
      svg: '<circle class="f" cx="50" cy="50" r="36"/>' +
           '<path class="s" d="M30 46 q12 -16 24 -4 q12 12 16 -2"/>' +
           '<path class="s" d="M28 60 q14 12 26 2 q12 -10 18 4"/>' +
           '<path class="s" d="M34 36 q10 8 4 18 q-6 10 6 14"/>' +
           '<path class="s" d="M62 34 q8 10 0 18 q-8 8 2 16"/>' },
    { id: 'tubule', cat: 'cell', zh: '肾小管', en: 'renal tubule', tags: '小管 上皮 重吸收 间质',
      svg: '<path class="f" d="M10 34 Q50 18 90 34 L90 58 Q50 42 10 58 Z"/>' +
           '<path class="s" d="M10 34 L10 58 M30 30 L30 54 M50 27 L50 51 M70 30 L70 54 M90 34 L90 58"/>' },

    /* ---------------------------- 分子与通路 ---------------------------- */
    { id: 'dna', cat: 'mol', zh: 'DNA', en: 'DNA double helix', tags: '双螺旋 基因 核酸',
      svg: '<path class="s" d="M32 8 C54 22 40 34 32 48 C24 62 48 74 32 92"/>' +
           '<path class="s" d="M68 8 C46 22 60 34 68 48 C76 62 52 74 68 92"/>' +
           '<path class="s" d="M38 20 L62 20 M31 33 L69 33 M38 46 L62 46 M31 59 L69 59 M38 72 L62 72 M44 84 L56 84"/>' },
    { id: 'mrna', cat: 'mol', zh: 'mRNA', en: 'messenger RNA', tags: '转录 单链 帽 尾',
      svg: '<path class="s" d="M14 30 q10 -12 20 0 q10 12 20 0 q10 -12 20 0 q8 10 14 4"/>' +
           '<path class="s" d="M14 50 q10 -12 20 0 q10 12 20 0 q10 -12 20 0 q8 10 14 4"/>' +
           '<path class="s" d="M14 70 q10 -12 20 0 q10 12 20 0 q10 -12 20 0 q8 10 14 4"/>' +
           '<circle class="f" cx="12" cy="30" r="4"/>' },
    { id: 'protein', cat: 'mol', zh: '蛋白质', en: 'protein', tags: '折叠 结构 酶',
      svg: '<path class="f" d="M34 18 C52 12 66 22 64 36 C62 46 74 52 70 64 C66 78 46 82 36 72 C26 62 18 52 22 38 C24 28 28 20 34 18 Z"/>' +
           '<path class="s" d="M36 34 q12 8 0 18 q-8 8 6 12"/>' },
    { id: 'antibody', cat: 'mol', zh: '抗体', en: 'antibody IgG', tags: 'IgG 免疫 可变区',
      svg: '<path class="s" d="M50 90 L50 54 M50 54 L26 22 M50 54 L74 22"/>' +
           '<path class="s" d="M20 16 L32 28 M68 16 L80 28"/>' },
    { id: 'receptor_7tm', cat: 'mol', zh: '七次跨膜受体', en: 'GPCR 7TM receptor', tags: 'GPCR 受体 跨膜',
      svg: '<path class="s" d="M18 16 L18 84 M32 16 L32 84 M46 16 L46 84 M60 16 L60 84 M74 16 L74 84"/>' +
           '<path class="s" d="M18 16 Q25 8 32 16 M32 84 Q39 92 46 84 M46 16 Q53 8 60 16 M60 84 Q67 92 74 84"/>' },
    { id: 'channel', cat: 'mol', zh: '离子通道', en: 'ion channel', tags: '通道 钙 钠 钾 通透',
      svg: '<path class="f" d="M20 14 L44 14 L38 46 L38 86 L26 86 L26 46 Z"/>' +
           '<path class="f" d="M80 14 L56 14 L62 46 L62 86 L74 86 L74 46 Z"/>' },
    { id: 'virus', cat: 'mol', zh: '病毒', en: 'virus', tags: '包膜 刺突 感染',
      svg: '<circle class="f" cx="50" cy="50" r="28"/>' +
           '<path class="s" d="M50 22 L50 8 M50 78 L50 92 M22 50 L8 50 M78 50 L92 50 M30 30 L20 20 M70 70 L80 80 M70 30 L80 20 M30 70 L20 80"/>' +
           '<circle class="s" cx="50" cy="50" r="12"/>' },
    { id: 'exosome', cat: 'mol', zh: '外泌体', en: 'exosome', tags: '囊泡 细胞外囊泡 EV miRNA',
      svg: '<circle class="f" cx="50" cy="50" r="34"/><circle class="s" cx="50" cy="50" r="26"/>' +
           '<circle class="f" cx="42" cy="44" r="4"/><circle class="f" cx="58" cy="52" r="5"/>' +
           '<circle class="f" cx="46" cy="62" r="3"/>' },
    { id: 'cytokine', cat: 'mol', zh: '细胞因子', en: 'cytokine', tags: '炎症 IL TNF 分泌',
      svg: '<circle class="f" cx="34" cy="42" r="18"/>' +
           '<path class="s" d="M34 60 q6 16 -4 26"/>' +
           '<circle class="f" cx="70" cy="62" r="12"/><path class="s" d="M70 74 q4 10 -2 16"/>' },
    { id: 'enzyme', cat: 'mol', zh: '酶', en: 'enzyme', tags: '催化 活性位点 底物',
      svg: '<path class="f" d="M26 24 C46 16 70 20 76 34 C82 48 68 54 70 66 C72 80 52 86 38 80 C24 74 20 58 22 44 C23 34 22 28 26 24 Z"/>' +
           '<path class="s" d="M40 44 L60 44 L56 58 L44 58 Z"/>' },

    /* ---------------------------- 实验器材 ---------------------------- */
    { id: 'dish', cat: 'lab', zh: '培养皿', en: 'culture dish', tags: '皿 平板 培养',
      svg: '<ellipse class="f" cx="50" cy="38" rx="38" ry="14"/>' +
           '<path class="s" d="M12 38 L12 62 Q50 84 88 62 L88 38"/>' },
    { id: 'flask', cat: 'lab', zh: '培养瓶', en: 'culture flask', tags: '瓶 细胞培养 T25',
      svg: '<path class="f" d="M22 30 L62 30 L78 62 Q80 72 68 72 L26 72 Q16 72 18 62 Z"/>' +
           '<path class="s" d="M62 30 L70 18 L80 22 L72 34"/>' },
    { id: 'tube', cat: 'lab', zh: '试管', en: 'test tube', tags: '管 圆底 样本',
      svg: '<path class="f" d="M36 14 L36 72 Q36 86 50 86 Q64 86 64 72 L64 14 Z"/>' +
           '<path class="s" d="M32 14 L68 14 M36 50 L64 50"/>' },
    { id: 'centrifuge_tube', cat: 'lab', zh: '离心管', en: 'centrifuge tube', tags: 'EP 管 锥底 离心',
      svg: '<path class="f" d="M34 12 L34 70 L50 88 L66 70 L66 12 Z"/>' +
           '<path class="s" d="M30 12 L70 12 M34 40 L66 40"/>' },
    { id: 'syringe', cat: 'lab', zh: '注射器', en: 'syringe', tags: '针 注射 给药',
      svg: '<path class="f" d="M26 40 L66 40 L66 60 L26 60 Z"/>' +
           '<path class="s" d="M66 50 L86 50 M66 46 L86 46 M86 46 L86 54 M26 50 L14 50 M20 40 L20 60"/>' +
           '<path class="s" d="M34 40 L34 60 M42 40 L42 60 M50 40 L50 60"/>' },
    { id: 'plate96', cat: 'lab', zh: '96 孔板', en: '96-well plate', tags: '孔板 高通量 板',
      svg: '<rect class="f" x="10" y="20" width="80" height="60" rx="4"/>' +
           '<path class="s" d="M20 30 L20 70 M32 30 L32 70 M44 30 L44 70 M56 30 L56 70 M68 30 L68 70 M80 30 L80 70"/>' +
           '<path class="s" d="M10 32 L90 32 M10 44 L90 44 M10 56 L90 56 M10 68 L90 68"/>' },
    { id: 'microscope', cat: 'lab', zh: '显微镜', en: 'microscope', tags: '显微 观察 镜',
      svg: '<path class="s" d="M42 16 L42 44 L62 44 L62 24"/>' +
           '<path class="f" d="M52 44 L52 60 L78 60 L78 70 L30 70 L30 60 L44 60 L44 44 Z"/>' +
           '<path class="s" d="M38 78 L78 78"/>' },
    { id: 'transwell', cat: 'lab', zh: 'Transwell 小室', en: 'Transwell insert', tags: '迁移 侵袭 膜 共培养',
      svg: '<path class="f" d="M18 30 L82 30 L82 78 L18 78 Z"/>' +
           '<path class="s" d="M26 30 L26 56 L74 56 L74 30"/>' +
           '<path class="s" d="M26 56 L74 56" stroke-dasharray="3 3"/>' +
           '<path class="s" d="M18 40 L82 40"/>' },

    /* ---------------------------- 深度学习算子 ---------------------------- */
    /* 算子画成带装饰的块，比例固定 100x100；实际渲染时按对象宽高拉伸，装饰用点阵不受影响 */
    { id: 'ml_conv', cat: 'ml', zh: '卷积', en: 'Conv2d', tags: 'conv 卷积 特征 核',
      svg: '<rect class="f" x="10" y="22" width="80" height="56" rx="8"/>' +
           '<path class="s" d="M28 34 L28 66 M42 34 L42 66 M56 34 L56 66 M70 34 L70 66" stroke-dasharray="2 2"/>' +
           '<path class="s" d="M28 42 L70 42 M28 58 L70 58" stroke-dasharray="2 2"/>' },
    { id: 'ml_pool', cat: 'ml', zh: '池化', en: 'MaxPool', tags: 'pool 下采样 池化',
      svg: '<rect class="f" x="10" y="22" width="80" height="56" rx="8"/>' +
           '<path class="s" d="M30 36 L30 46 M30 36 L40 36 M50 36 L50 46 M50 36 L40 36"/>' +
           '<path class="s" d="M60 52 L60 62 M60 52 L70 52 M60 62 L70 62 M70 52 L70 62"/>' },
    { id: 'ml_fc', cat: 'ml', zh: '全连接', en: 'Fully connected', tags: 'fc linear dense 全连接',
      svg: '<rect class="f" x="10" y="22" width="80" height="56" rx="8"/>' +
           '<path class="s" d="M26 34 L26 66 M40 34 L40 66 M54 34 L54 66 M68 34 L68 66" stroke-dasharray="3 3"/>' },
    { id: 'ml_bn', cat: 'ml', zh: '批归一化', en: 'BatchNorm', tags: 'bn 归一化 norm',
      svg: '<rect class="f" x="10" y="22" width="80" height="56" rx="8"/>' +
           '<path class="s" d="M24 50 L76 50"/><path class="s" d="M50 34 L50 66"/>' +
           '<circle class="f" cx="50" cy="50" r="5"/>' },
    { id: 'ml_relu', cat: 'ml', zh: '激活函数', en: 'ReLU', tags: 'relu 激活 非线性 gelu sigmoid',
      svg: '<rect class="f" x="10" y="22" width="80" height="56" rx="8"/>' +
           '<path class="s" d="M22 66 L46 66 L78 32"/>' },
    { id: 'ml_dropout', cat: 'ml', zh: '随机失活', en: 'Dropout', tags: 'dropout 正则 过拟合',
      svg: '<rect class="f" x="10" y="22" width="80" height="56" rx="8"/>' +
           '<path class="s" d="M28 38 L40 50 M40 38 L28 50 M56 44 L68 56 M68 44 L56 56 M62 32 L74 44"/>' },
    { id: 'ml_attention', cat: 'ml', zh: '注意力', en: 'Self-attention', tags: 'attention qkv 注意力',
      svg: '<rect class="f" x="10" y="22" width="80" height="56" rx="8"/>' +
           '<circle class="f" cx="28" cy="36" r="4"/><circle class="f" cx="28" cy="54" r="4"/>' +
           '<circle class="f" cx="72" cy="36" r="4"/><circle class="f" cx="72" cy="54" r="4"/>' +
           '<path class="s" d="M32 36 L68 36 M32 36 L68 54 M32 54 L68 36 M32 54 L68 54"/>' },
    { id: 'ml_transformer', cat: 'ml', zh: 'Transformer 块', en: 'Transformer block', tags: 'transformer vit 编码器',
      svg: '<rect class="f" x="10" y="18" width="80" height="64" rx="8"/>' +
           '<path class="s" d="M20 34 L80 34"/><path class="s" d="M20 58 L80 58"/>' +
           '<path class="s" d="M20 42 L80 42" stroke-dasharray="3 3"/><path class="s" d="M20 50 L80 50" stroke-dasharray="3 3"/>' },
    { id: 'ml_lstm', cat: 'ml', zh: 'LSTM / 循环', en: 'LSTM cell', tags: 'rnn lstm gru 时序 序列',
      svg: '<rect class="f" x="10" y="22" width="80" height="56" rx="8"/>' +
           '<path class="s" d="M26 50 q8 -14 16 0 q8 14 16 0 q8 -14 16 0"/>' },
    { id: 'ml_gap', cat: 'ml', zh: '全局池化', en: 'Global average pool', tags: 'gap 全局 平均',
      svg: '<rect class="f" x="10" y="22" width="80" height="56" rx="8"/>' +
           '<path class="s" d="M26 34 L26 66 M38 34 L38 66 M50 34 L50 66 M62 34 L62 66 M74 34 L74 66"/>' +
           '<path class="s" d="M26 50 L74 50" stroke-width="2.4"/>' },
    { id: 'ml_concat', cat: 'ml', zh: '拼接', en: 'Concatenate', tags: 'concat 拼接 融合 多模态',
      svg: '<rect class="f" x="10" y="24" width="34" height="52" rx="6"/>' +
           '<rect class="f" x="56" y="24" width="34" height="52" rx="6"/>' +
           '<path class="s" d="M44 50 L56 50"/>' },
    { id: 'ml_add', cat: 'ml', zh: '逐元素相加', en: 'Element-wise add', tags: 'add 残差 residual skip',
      svg: '<circle class="f" cx="50" cy="50" r="30"/>' +
           '<path class="s" d="M36 50 L64 50 M50 36 L50 64" stroke-width="2.4"/>' },
    { id: 'ml_softmax', cat: 'ml', zh: '分类输出', en: 'Softmax', tags: 'softmax 概率 输出 多分类',
      svg: '<rect class="f" x="10" y="22" width="80" height="56" rx="8"/>' +
           '<path class="s" d="M26 66 L26 42 M42 66 L42 32 M58 66 L58 48 M74 66 L74 38" stroke-width="3"/>' },
    { id: 'ml_loss', cat: 'ml', zh: '损失函数', en: 'Loss', tags: 'loss ce dice 目标函数',
      svg: '<circle class="f" cx="50" cy="50" r="28"/>' +
           '<path class="s" d="M38 50 L62 50"/>' },
    { id: 'ml_input', cat: 'ml', zh: '输入', en: 'Input', tags: 'input 影像 数据 入口',
      svg: '<path class="f" d="M28 24 L92 24 L72 76 L8 76 Z"/>' },
    { id: 'ml_unet', cat: 'ml', zh: 'U-Net', en: 'U-Net', tags: 'unet 分割 编码 解码 skip',
      svg: '<path class="s" d="M14 24 L14 46 L36 46 L36 66 L64 66 L64 46 L86 46 L86 24"/>' +
           '<path class="s" d="M14 24 L86 24" stroke-dasharray="3 3"/>' +
           '<circle class="f" cx="14" cy="20" r="5"/><circle class="f" cx="86" cy="20" r="5"/>' },

    /* ---------------------------- 研究流程 ---------------------------- */
    { id: 'flow_patient', cat: 'flow', zh: '研究对象', en: 'study subjects', tags: '患者 队列 纳入',
      svg: '<circle class="f" cx="50" cy="30" r="14"/>' +
           '<path class="s" d="M50 44 L50 66 M50 50 L30 62 M50 50 L70 62 M50 66 L34 88 M50 66 L66 88"/>' },
    { id: 'flow_sample', cat: 'flow', zh: '样本', en: 'biospecimen', tags: '标本 血清 组织',
      svg: '<path class="f" d="M32 16 L32 72 Q32 86 50 86 Q68 86 68 72 L68 16 Z"/>' +
           '<path class="s" d="M28 16 L72 16 M32 52 Q50 46 68 52"/>' },
    { id: 'flow_assay', cat: 'flow', zh: '检测', en: 'assay', tags: '实验 检测 测序 免疫',
      svg: '<rect class="f" x="14" y="26" width="72" height="48" rx="6"/>' +
           '<path class="s" d="M28 60 L40 44 L52 54 L64 34 L76 46"/>' },
    { id: 'flow_model', cat: 'flow', zh: '建模', en: 'modelling', tags: '模型 训练 算法',
      svg: '<circle class="f" cx="30" cy="30" r="9"/><circle class="f" cx="30" cy="70" r="9"/>' +
           '<circle class="f" cx="70" cy="50" r="9"/>' +
           '<path class="s" d="M38 34 L62 46 M38 66 L62 54"/>' },
    { id: 'flow_validate', cat: 'flow', zh: '验证', en: 'validation', tags: '外部验证 校准 测试',
      svg: '<circle class="f" cx="50" cy="50" r="30"/>' +
           '<path class="s" d="M36 52 L46 62 L66 38" stroke-width="3"/>' },
    { id: 'flow_report', cat: 'flow', zh: '报告', en: 'report', tags: '论文 报告 决策 转化',
      svg: '<path class="f" d="M24 12 L62 12 L80 30 L80 88 L24 88 Z"/>' +
           '<path class="s" d="M62 12 L62 30 L80 30 M34 44 L70 44 M34 56 L70 56 M34 68 L58 68"/>' },
  ],

  /* 分类检索：中英 + 别名（拼音首字母与常见缩写都放进去，医生不会拼英文） */
  byId(id) { return this.items.find((a) => a.id === id) || null; },

  /* 远程素材包（ML Visuals 等由脚本生成的位图元件）。
   * 内置素材写在源码里，够快但改不了；远程包走 index.json，加素材不用改 JS。
   * 载入失败就当没有：素材面板照常显示内置的 51 个，不能因为一个包挂了整页打不开。 */
  async loadRemote(url) {
    if (this._remoteTried) return this._remote;
    this._remoteTried = true;
    this._remote = { packs: [], pages: [] };
    try {
      const res = await fetch(url || '/static/draw/index.json', { cache: 'no-store' });
      if (!res.ok) return this._remote;
      const d = await res.json();
      const seen = new Set(this.items.map((a) => a.id));
      (d.items || []).forEach((it) => {
        if (!it.id || seen.has(it.id)) return;
        this.items.push({ ...it, tags: it.tags || '' });
        seen.add(it.id);
      });
      this._remote = { packs: d.packs || [], pages: d.pages || [] };
    } catch (e) { /* 离线：只用内置素材 */ }
    return this._remote;
  },

  packs() { return (this._remote && this._remote.packs) || []; },
  pages() { return (this._remote && this._remote.pages) || []; },

  search(kw, cat) {
    const q = String(kw || '').trim().toLowerCase();
    return this.items.filter((a) => {
      if (cat && cat !== 'all' && a.cat !== cat) return false;
      if (!q) return true;
      const hay = (a.zh + ' ' + a.en + ' ' + (a.tags || '') + ' ' + a.id).toLowerCase();
      return hay.indexOf(q) >= 0;
    });
  },
};
