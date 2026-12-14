/* 组学小工具的页面外壳：把「左图 + 右面板」的三栏布局做进 SPA 页面
 *
 * 为什么要有这层：四个工具（火山图 / PLS-DA / Z-score / KEGG）界面结构一样，
 * 之前各写一个独立 HTML，点卡片就跳出去、样式也和平台不一致。
 * 这里统一成：页头（标题 + 数据摘要 + 导出）+ 左侧画布 + 右侧四页签。
 */
'use strict';

const TK = (function () {
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  /* ======================= 悬停提示 =======================
   * 参数太多、名称又短（「标度」「节点阈值」「切割灵敏度」），光看名字不知道填什么。
   * 这里按「控件标签」给一句人话解释，TK.field 自动挂上问号徽标；鼠标停上去出气泡。
   * 页面里也能自己写 def.tip 覆盖（个别工具同名参数含义不同时用）。
   */
  const TIPS_LABEL = {
    /* —— 通用 —— */
    '标题': '图上方的主标题。留空则由工具按数据自动生成，投稿前建议统一改成「图 3  xxx」。',
    '当前图标题': '只影响当前这张图的标题，换图后各自独立。',
    '标题字号': '标题字号，10–16 之间最稳；导出 PDF 时按矢量缩放不会糊。',
    '宽': '画布宽（px）。改宽会重排坐标轴，不会拉伸图形；投稿单栏一般 800–900。',
    '高': '画布高（px）。行数多（如瀑布图 20 个基因）时先加高，否则行会被压扁。',
    '背景色': '整张图底色。期刊多为白底，需要透明背景请导出 SVG 后在 AI 里删底。',
    '显示图例': '关掉后图例不画，但导出的表格里仍有分组信息。',

    /* —— 颜色 —— */
    '上调': '上调（正 logFC / 正富集）用的颜色。默认红，符合国内期刊习惯。',
    '下调': '下调（负 logFC / 负富集）用的颜色。默认蓝，与上调成对。',
    '不显著': '未通过阈值的点/柱用的中性色。调太深会抢走显著项的注意力。',
    '正富集': '正富集方向（z > 0）的配色，与「负富集」成对出现。',
    '负富集': '负富集方向（z < 0）的配色，与「正富集」成对出现。',
    '高显著': '色标「更显著」一端（-log10 p 更大）的颜色。',
    '低显著': '色标「较不显著」一端的颜色。',
    '无 log2FC 时': '输入里没有 log2FC 列时节点用的单色。',

    /* —— 字号 / 元素尺寸 —— */
    '字号': '整体字号基准，其余字号多由此派生。导出高分辨率图时可适当放大。',
    '坐标字号': '坐标轴刻度与轴标题的字号。',
    '标签字号': '数据标签字号。图密（>30 项）时降到 9 以下更干净。',
    '术语字号': '术语/基因名标签的字号；名字长时优先改字号而不是截断。',
    '通路名字号': '通路名称标签字号，名称过长会按可用宽度自动截断。',
    '激酶名字号': '激酶名标签字号。',
    '基因字号': '基因名标签字号。',
    '基因名字号': '基因名标签字号；名字互相压住时先降字号再加高画布。',
    '图例字号': '图例文字字号，一般比正文小 1–2 号。',
    '患者字号': '患者/样本标签字号。',
    '注释标签字号': '底部注释条列名的字号。',
    '结构域名号': '结构域名称字号；结构域很窄时会自动换行。',
    '格内字号': '热图格子内文字字号；格子窄时会按格宽自动缩小。',
    '点大小': '散点半径（px）。点多了以小为佳，别用大小再编码一次数值。',
    '点透明度': '散点透明度，0.3–0.7 之间可以缓解重叠（overplotting）。',
    '圆点大小': '棒棒糖圆点半径；同一图里圆点大小通常代表样本数。',
    '气泡最小半径': '气泡图里数值最小那项对应的半径，太小会看不见。',
    '气泡最大半径': '气泡图里数值最大那项对应的半径，超过 22 容易互相粘连。',
    '图形大小': '结局/事件图形的边长或半径。行距小时要同步调小。',
    '事件图形大小': '事件标记的大小，行高 18px 时 4–6 比较合适。',
    '最大节点': '网络图节点最大半径（对应连接度最高的那个）。',
    '最小节点': '网络图节点最小半径，太小会点不中、也看不清颜色。',
    '条高占比': '每根柱/条占行高的比例，0.6–0.8 之间留白舒服。',
    '条宽占比': '每根条占行高的比例。行多时调小（如 0.6）避免糊成一片。',
    '柱间距': '并排柱之间的间隙（px）。',
    '格子高（0=自动）': '热图每行高度，0 表示按画布高度自动均分；行多时建议手动给 12–16。',
    '格子宽（0=自动）': '热图每列宽度，0 表示自动均分；样本特别多时可手动收窄。',
    '热图格宽': '热图格子宽度，0 = 自动。',
    '格子高度占比': '泳道图每行里色条占的高度比例。',
    '注释条高度': '底部临床注释条的高度（px），行数多时可适当加高。',
    '结构条高度': '蛋白结构条的高度（px），太矮会让结构域边界看不清。',
    '边粗细': '网络图连线粗细。',
    '柱图字号': '右上角横条区的字号（通路名 + 刻度）。条数多时降到 8–9。',
    '柱高': '右上角每根横条的高度。条数多时自动压扁，手动调小可以留出间隙。',
    '柱图字号': '右上角横条区的字号（通路名 + 刻度）。条数多时降到 8–9。',
    '柱高': '右上角每根横条的高度。条数多时自动压扁，手动调小可以留出间隙。',
    '标注不受阈值限制': '默认只给显著基因标名字（平台口径）。打开后，标签列填 1 的点即使没过阈值也标'
      + '——点仍是灰色空心，只是多了名字，适合标注"差一点但值得提"的基因。',
    '检验阈值': '判显著的 p（或 q）阈值，默认 0.05。必须与 Log2FC 阈值同时满足。',
    '最多标注 N 个（0=全部）': '名字多了必然重叠。填 10–15，按 p 值从最显著往下取，0 表示不限。',
    '上调色': '上调基因的点色，默认红。',
    '下调色': '下调基因的点色，默认绿（国内期刊习惯红上绿下，与欧美红下绿上相反）。',
    '不显著色': '未过阈值的点色，默认灰。灰色点里也可能有 p 很小的，别把它们当"没意义"。',
    'p值阈值': '判显著的 p（或 q）阈值，默认 0.05。它与 LogFC 阈值必须同时满足。',
    'LogFC阈值': '判显著的 |log2FC| 下限，默认 1（即 2 倍）。填 0 表示只看 p。',
    'x轴标题': '留空则用输入表第 2 列的列名。',
    'y轴标题': '留空则用「-log10 + 第 3 列列名」。',
    '散点形状': '圆/方/三角。形状也可以再编码一层信息（比如按显著方向），但本页形状是全局的。',
    '散点透明度': '点重叠严重时降到 0.6–0.7，密度高的区域颜色会自然加深，能看出堆积程度。',
    '散点大小': '点半径。点多时调小到 2.5 左右，否则显著区会糊成一片。',
    '散点描边': '给点加白边，密集区域能分出层次；点少时可以关掉。',
    '显示背景': '在「下调显著区」和「上调显著区」铺半透明底色，边界即阈值线。',
    '左侧颜色': '左下（下调）显著区的底色。',
    '右侧颜色': '右上（上调）显著区的底色。',
    '背景透明度': '底色越浅越不干扰读点，0.3–0.6 比较合适。',
    '相关性算法': 'pearson 衡量线性关系，对异常值敏感；spearman 用秩，抗异常值但只看单调关系。'
      + '数据跨好几个数量级、或有极端值时优先 spearman。',
    'P值阈值': '先按这个 P 值筛（默认 0.05），再在通过的配对里取 |r| 前 N。'
      + '样本少时 |r| 门槛很高：n=12 要 |r|≥0.576，n=6 要 0.811。',
    'top数量': '画多少条相关对（按 |r| 排序取前 N）。条数多时环上扇区被切碎、色带难辨，20 左右最稳。',
    '先取 log2 再算相关': '原始强度跨多个数量级时勾上，避免 Pearson 被少数高丰度点主导。'
      + 'Spearman 只看秩，勾不勾结果一样。',
    '节点排序': '「强相关相邻」把相关的物质排在一起，色带更短、交叉更少；'
      + '「按出现顺序」更接近平台原图，但线会更乱。',
    '标签距图形距离': '标签离圆环的距离。名字长、或与色带挤在一起时调大。',
    '扇区间隙': '相邻扇区之间的空白弧度。调大能看清每个扇区的边界，调小则弧更长。',
    '色带透明度': '色带的不透明度。交叉密集时降到 0.5–0.6 能看出叠加层次。',
    '物质名截断': '名字超过这个长度就加省略号，避免顶出画布。',
    '正相关': 'r > 0 时的色带颜色。默认红，越接近 1 越深。',
    '负相关': 'r < 0 时的色带颜色。默认绿，越接近 −1 越深。',
    '图例': '右侧那组 Down / Not sig / Up 的说明。单图发表时一般保留；'
      + '版面紧张时删掉、改在图注里说明颜色含义。',
    '显示色标': '左下角那个绿—白—红的横条，标 −1 / 0 / +1。单图发表时一般要保留。',
    '组间距': '堆积柱状图里两个分组之间的空隙，用来把 AMI/HD 分开。',
    '箱体宽度': '箱线图里箱子的宽度。组多时调窄，避免相邻箱体重叠。',
    '箱线图叠散点': '在箱子上叠出每个样本的实际值。样本少时很必要——只有 3 个点时箱线图的形状几乎无意义。',
    '组间显著性标记': '两组时自动做 Mann-Whitney U 检验并标星号（* p<0.05，** p<0.01，*** p<0.001，ns 不显著）。'
      + '注意各细胞类型比例之和为 1、彼此不独立，多个星号不能当多个独立结论。',
    '刻度字号': '坐标刻度与底部标签的字号。细胞类型名长时调小。',
    '带间距': '相邻 cluster 色带之间的空隙（占带宽比例）。组多时调小能塞下更多点。',
    '交替底色': '偶数号的簇铺这个颜色，奇数号留白，用来区分相邻的带。',
    '零线': 'y = 0 的虚线。判断某组整体偏上调还是偏下调，就看点云相对这条线的位置。',
    '刻度和组名字号': '底部旋转的 cluster 名与坐标刻度的字号。名字长、组多时调小。',
    '圆环宽度': '外环的粗细（像素）。环越粗越醒目，但会挤压圆内空间；12–14 最稳。',
    '连线透明度': '连线的不透明度。基因或通路多时线会糊成一团，降到 0.35–0.45 能看出层次。',
    '通路名截断': '名字超过这个长度就加省略号。需要全名时导出 SVG 后在 AI/Illustrator 里改回。',
    '边透明度': '网络图连线透明度，边密时降到 0.3 以下更干净。',
    '竖线粗细': '泳道图每个样本竖线的粗细。',
    '零线': '是否画 y=0 的参考线（富集图一般要画，火山图不必）。',
    '网格线': '是否画网格。投稿图里网格建议关掉，只留主刻度。',
    '横向网格': '只画横向网格，纵向留给标签。',
    '空格描边': '热图空格子加描边，样本×基因很密时能看清格子边界。',
    '空格底色': '没有突变/没有数值的格子的底色，默认浅灰比纯白更易分辨。',

    /* —— 单细胞 KEGG 富集（富集分析（KEGG）卡片） —— */
    '物种选择': '通路注释库按物种存：人、小鼠用的是 Enrichr 维护的 KEGG 快照（320 / 302 条通路）。'
      + '其余 7 个物种的库还没构建，选到会明确提示，不会退化成人的结果。',
    '功能选择': 'KEGG 通路没有 BP / CC / MF 三个本体（那是 GO 的分法）。'
      + '这一栏保留 all / BP / CC / MF 是为了与平台面板一致，选后三个等同 all；'
      + '要按本体看请用「富集分析（GO）」卡片。',
    '显示数目': '图上展示前 N 条通路，按 p 值从小到大取。'
      + '10 条左右最清楚；超过 20 条时先加高画布，否则行距被压扁、名字互相压住。',
    '颜色定义': '气泡/条带的颜色按哪个指标上色：pvalue（原始 p）、p.adjust（BH 校正）、qvalue（Storey）。'
      + '投稿一般报 p.adjust；条目很少（<20）时 qvalue 估不稳，别单独拿它下结论。',
    '大小定义': '气泡半径代表什么：Count（命中该通路的基因数）或 GeneRatio（命中数 / 输入基因数）。'
      + '只影响气泡图，条带图不用它。',
    'X轴定义': '横轴代表什么：GeneRatio（命中比例，跨通路可比）或 Count（命中个数，通路越大越占优）。'
      + '平台默认 GeneRatio。',
    '字体选择': '图里所有文字的字体系列。Arial / Helvetica 最通用；Times 配宋体适合中文期刊；'
      + '改成系统里没有的字体，导出位图时会回落成默认字体。',
    '标题颜色': '主标题的颜色。期刊正文多为黑或深灰，标题用纯黑反而显得重。',
    '按簇筛选': '只拿某一个簇的 marker 去富集。选「全部簇」是把所有簇的 marker 混在一起跑，'
      + '适合看整体功能倾向；看「这个簇是什么细胞」时应当按簇分开跑。',
    'marker log2FC 下限': '只保留 avg_log2FC 大于该值的 marker（FindAllMarkers 的 only.pos 逻辑）。'
      + '表里没有这一列时该设置不起作用。0.25 是 Seurat 的默认阈值。',
    'marker padj 上限': '只保留 p_val_adj 小于该值的 marker。表里没有校正 p 列时不起作用。',
    '每簇最多取 N': '每个簇按显著性取前 N 个 marker（0 = 不限）。'
      + '簇多、marker 上万条时限制一下，避免少数簇的基因淹没结果。',

    /* —— 单细胞 CNV（inferCNV 卡片） —— */
    '注释字号': '染色体编号、Reference/Observation 标签、图例文字的字号。'
      + '图密（40 个细胞类型以上）时降到 9 以下更干净。',
    '观察细胞最多画': '观察块最多画多少行。细胞数超过时按等距抽稀——一行不到 1 像素，'
      + '全画上去既看不出差别又拖慢渲染。',
    '参考细胞最多画': '参考块最多画多少行。参考细胞只是本底，画多了会挤压观察块。',
    '显示聚类树': '左侧的层次聚类树（平均连接，按分组内做）。关掉后细胞仍按分组排列。',
    '染色体编号': '横轴下方的 1–22/X/Y。染色体窄到放不下时自动转 90°。',

    /* —— 免疫丰度 × 基因表达 相关热图 —— */
    '相关性计算方法': 'pearson 用原始值看线性关系；spearman 用秩，抗离群值、只看单调关系；'
      + 'kendall 数一致对比例（tau-b）。三者数值不可直接比，kendall 通常比 pearson 小三分之一。',
    '显著性星号': '按原始 p 打：* <0.05、** <0.01、*** <0.001。没有做多重校正，'
      + '格子多了会有假阳性，别把星号当独立证据。',
    '格内显示 r 值': '在小格子里同时写出相关系数（两位小数）。行少列少时打开更直观，格子多时会挤。',
    '列名角度': '基因名太长时切 45° 斜排或 90° 竖排。斜排要占更多下边距。',
    '列名截断（px）': '基因名超过该像素宽就加省略号。需要全名时导出 SVG 后在 AI 里改回。',
    '标签字号': '细胞类型与基因名的字号。细胞类型名长（Endothelial-cell）时会占掉左边距。',
    '星号字号': '格子里的 */** 字号，默认会跟着格子高度自动缩小。',
    '格子描边': '格与格之间画 1px 白线。格子很小时关掉更干净，但相邻色块会糊在一起。',

    /* —— 蜂巢小提琴图 —— */
    '数据格式': '长数据一行一个观测（基因 / 分组 / 数值三列）；宽数据一行一个观测、首列分组、其余列基因。'
      + '两种都能画，写方法段时说明用的是哪种。',
    '蜂群排布': '重叠的点怎么错开：swarm 就近找空位；compactswarm 允许轻微重叠、更省空间；'
      + 'center 不排布只看密度；hex 蜂窝错位；square 按列堆。只影响位置，不影响数值。',
    '散点间距': '点与点之间的最小间距系数。调大更疏（会抽掉更多点），调小更密。',
    '数据缩放（log值处理）': '画之前对数值取 log2 / log10。表达量跨好几个数量级时打开；已经取过对数就别再取。',
    'log 预处理': '取对数前先加这个数，避免 log(0)。数据里有 0 或负数时必须填正数，否则会报错并告诉你有多少个值取不了对数。',
    '每格最多点数': '一格里最多画多少个点，超出的按等距抽稀（保留首尾）。格子小、点又多时，全画上去只会糊成一坨；'
      + '要一个不落地看，把它调大并同时加高画布。',
    '反转轴': '把分组从上到下翻转，方便把要对比的两组排在一起。',

    /* —— UMAP 亚群比对 —— */
    '分组显示名': '把数据里的分组代号换成图上显示的名字，写「代号=显示名」，多组用逗号分隔，如 N=Normal,T=Tumor。'
      + '留空就原样显示（N、T 这种代号读者看不懂）。',
    '标题带细胞数': '在面板标题后面加「n=细胞数」。两组细胞数差很多时，这一条能避免读者把「看起来密」当成「比例高」。',
    '副标题': '主标题下面的一行小字，写样本来源、组织或图号。',
    '面板间距': '两个面板之间的空白宽度。',
    '图例标题': '图例上方的小标题，写清颜色代表的是细胞类型还是别的分组。',

    /* —— 细胞周期比例图 —— */
    '字体更改': '整张图的字体。中英混排时 Arial 的英文好看、中文会落到雅黑；'
      + 'Times 会落到宋体，接近中文期刊正文的观感。',
    'Y轴标签大小': '亚群名的字号。名字长（Epithelial cells）时会挤占左边距，字号调小反而更整齐。',
    'X轴标签大小': '横轴刻度数字的字号。',
    '图1X轴标题': '左栏横轴标题，默认 proportion。投英文刊就写比例的含义（如 Proportion of cells）。',
    '图2X轴标题': '右栏横轴标题，默认 cell_num。写成 Cell number 更符合英文刊习惯，改完记得保存参数。',
    '亚群排序': '两栏共用同一行顺序。按细胞数排能一眼看出「细胞很少但增殖很旺」的亚群；'
      + '按表内顺序则与你上一张图的亚群次序一致，方便拼图。',
    '显示细胞数': '在右栏条的末端写出细胞数。条短、亚群多时会互相压住，届时关掉或用导出的比例表。',
    '显示网格': '两栏的竖向参考线。色块本身已经很满，投黑白印刷时关掉更干净。',

    /* —— β 多样性进化树 —— */
    '字号选择': '这一段文字的字号。图例/标题各自独立，改一个不会牵动另一个。',
    '标签角度': '叶标签的朝向。竖排省横向宽度，横排更好读；样本名长的时候用竖排或 45°。',
    '分支线宽': '树枝线宽。导单栏图（85mm）时 1.2–1.6 最稳，太细印刷会断线。',
    '分支颜色': '混组枝与未分组样本的颜色。默认深灰——彩色要留给分组。',
    '距离计算方法': '决定「两个样本有多不一样」。Bray-Curtis 看丰度差、对双零不惩罚；'
      + 'Jaccard 只看有无；Aitchison 是组成数据的正规做法；欧氏/曼哈顿吃原始计数会被测序深度带偏。',
    '层次聚类方法': '决定「两类之间怎么量距离」。average 最稳；single 容易链式拉长；'
      + 'ward 系列只有在欧氏距离上才有方差含义，配 Bray-Curtis 时只是几何合并规则。',

    /* —— 显著性 —— */
    '火山图 logFC 阈值': '横轴阈值：|log2FC| 超过该值才算差异。常用 1（2 倍），严格一点用 1.5。',
    '火山图 adj.P 阈值': '纵向阈值：校正后 p 值小于该值才算显著。常用 0.05。',
    '标记显著 *': '在显著项上加星号；星号数量按 p 值分档（* <0.05、** <0.01、*** <0.001）。',
    '条末标数值': '在每条末端标出具体数值（富集图多为 -log10 p 或基因数）。',
    '右侧百分比': '在右侧标出该基因的突变样本占比。',

    /* —— 排序 / 布局 —— */
    '布局': '圆形布局适合展示分组归属、力导向适合看枢纽。节点 >40 时圆形更稳。',
    '行排序': '按输入原序、按均值或按分组排序。原序通常已是作者想强调的顺序。',
    '样本排序': '按突变负荷（降序）或按分组再排，可看出高负荷样本是否集中于某组。',
    '患者排序': '按总时长降序（随访最久在最上）或按输入顺序。',
    '正负各半': '开关打开时正负各取一半，避免图上全是一侧；数据本身偏斜时建议关掉。',
    '标签方式': '全部标注 / 只标 top N / 不标。标签重叠严重时先减数量再加字号。',
    '显示标签': '是否画节点名。节点多时关掉，靠图例+表格看。',
    '名字截断': '超长名称截断到指定字符数，避免标签压到图形。',
    '置信椭圆': '按分组画 95% 置信椭圆，看组间分离程度。',
    '椭圆范围': '椭圆覆盖范围：标准误（更小）或置信区间。',
    '行内抖动': '同一行内多个点水平错开，避免完全重叠看不出个数。',
    '显示组均值': '在每组上方画均值横线。',
    '隐藏孤立蛋白': '关掉没有互作边的蛋白，否则图上全是散点、看不出网络结构。',
  };

  /* 控件 key 级提示：个别同名标签在不同工具里含义不同，用 key 精确指到 */
  const TIPS_KEY = {
    'params.nu': 'nu-SVR 的 nu，控制支持向量上界比例。CIBERSORT 默认 0.25；'
      + '调大拟合更紧、更容易过拟合，调小更平滑。',
    'params.C': '惩罚系数。越大越贴近数据、也越容易把噪声拟合进比例；默认 1（与 CIBERSORT 一致）。',
    'params.qn': '把每个 bulk 样本的表达分布对齐到签名矩阵的分位。跨平台/跨批次数据建议开；'
      + '若你的 bulk 与单细胞来自同一平台，可以关掉对比一下。',
    'style.colorHigh': 'log2FC 最大（最上调）时的颜色，默认深褐。',
    'style.colorMid': 'log2FC 接近 0 时的颜色。默认近黑，是为了让「没变化」的基因在环上仍然可见；'
      + '改成 #F5F5F5 这类浅色会几乎看不见。',
    'style.colorLow': 'log2FC 最小（最下调）时的颜色，默认深青。',
    'style.linkWidth': '连线的线宽。基因多的时候 0.8–1.0 更干净，答辩用图可以到 1.5。',
    'params.method': '选择检验方法。DESeq2 更保守、适合小样本；edgeR 对低表达基因更敏感。两者结果不一致时以方向一致的部分为准。',
    'params.paired': '配对检验：要求两组样本按分组表里的先后顺序一一对应（第 1 个实验组对第 1 个对照组）。顺序乱了结论就反了。',
    'params.log2': '输入是原始荧光值/未取对数的表达量时打开。已经取过对数（数值多在 0–15）就不要再取，否则差异被压平。',
    'params.normalize': '不同批次/不同芯片之间做分位数归一化。单批次数据一般不必开，开了会改变 p 值。',
    'params.weights': 'limma 的样本权重：质量差的样本降权。样本量小或技术变异大时更稳，但需在方法段声明。',
    'params.minSubstrates': '一个激酶至少要有多少个底物才参与打分。调到 3 会多出很多低置信激酶，建议保持 5。',
    'params.networkinCutoff': 'NetworKIN 预测打分阈值，越高越严（默认 2）。只想要实验验证过的底物就选「仅 PhosphoSitePlus」。',
    'params.pCutoff': '富集显著性阈值（原始 p），只用于筛选展示，不改变 z 值。',
    'params.minSize': '术语/通路至少包含多少基因才参与检验。太小（<5）的术语 p 值极不稳定。',
    'params.sdCut': '先按基因标准差过滤：低于该值的基因表达几乎不动，留在网络里只会变成灰模块。默认 0.5。',
    'params.minModule': '一个模块至少多少基因。小于该数的分支归入灰模块（不参与后续分析）。',
    'params.mergeCut': '模块合并阈值（0–1）：越小越容易把相似模块并成一个，模块数变少、每个更大。',
    'params.sensitivity': '切割灵敏度 2–4：越大切得越细、模块越多。默认 2。',
    'params.power': '软阈值 β。0 = 由程序按 R²≥0.8 自适应选；手填则用「网络构建参数」里那张图选中的值。',
    'params.minOverlap': '一个基因集至少命中几个输入基因才打分。命中太少时分数没有意义，默认 3。',
    'params.alpha': '秩权重指数：0 = Barbie 原版等权；0.75 = GSVA 实现（更看重高表达端基因）。改这个会改变分数的量级但排序通常不变。',
    'params.minScore': 'STRING 互作置信度下限：400 中、700 高、900 最高。调到 700 边会明显变少，属正常。',
    'params.clipZ': '把 z 值截断在 ±该值内再上色，防止个别极端值把整张色标拉平。',
    'params.conf': '置信水平，用于置信区间/椭圆。常用 0.95。',
    'params.lfc': '差异倍数阈值（log2 尺度）。1 = 2 倍，0.58 = 1.5 倍。',
    'params.p': '显著性阈值，可按数据质量在 0.01 / 0.05 / 0.1 之间调整，需在方法段写明。',
    'params.topN': '图上显示的条目数。平台默认 20（p 值前 20）。',
    'params.sortBy': '排序依据。差异分析结果一般按 p 值排，展示图按效应量排更直观。',
    'params.transform': '数据变换方式（如 log / 中心化）。已标准化的矩阵不要再变换。',
    'params.scale': '是否按变量（列）缩放。缩放后不同量纲的变量才能放进同一张 PCA/PLS-DA。',
    'params.vip': 'VIP > 1 的成分变量通常认为对分组有贡献。',
    'params.nComp': '保留的主成分数，2–3 足够看结构，太多会过拟合。',
    'params.nOrtho': '正交信号校正的成分数，用于去掉与分组无关的变异。',
    'params.nPerm': '置换检验次数，200 起步，正式结果建议 1000。次数越多越慢。',
    'params.aspect': 'GO 三个本体：BP 生物过程、CC 细胞组分、MF 分子功能。疾病机制分析一般看 BP。',

    /* —— 各工具特有 —— */
    'style.topN': '图上展示的条数：富集图默认 p 值前 20，火山/棒棒糖按需要调整。',
    'style.maxItems': '柱状/气泡/圈图展示的条目数（按 p 值取前 N，平台默认 20）。',
    'style.networkTop': '网络图里最多画几个术语/通路节点（平台默认前 5）。',
    'style.networkTop2': '',
    'style.topNode': '网络图每个模块里按连接度取前 N 个基因画（默认 30）。',
    'style.edgeCut': '只画权重高于该值的连线（默认 0.1）。调大图会稀疏、调小会糊成毛线团。',
    'style.nodeMin': '节点最小半径。',
    'style.nodeMax': '节点最大半径。',
    'style.showDomain': '是否在底部画蛋白结构域条（数据来自 UniProt，需联网取一次并缓存）。',
    'style.showTmb': '顶部每个样本的突变条数条形图。注意这是突变条数，不是 muts/Mb 的 TMB。',
    'style.tmbColor': '顶部突变数条的颜色。',
    'style.showGroup': '按分组画顶部注释条（需要生存/分组表）。',
    'style.showPct': '右侧显示该基因的突变样本百分比。',
    'style.showTopBar': '顶部每个样本的突变数色条。',
    'style.showCellText': '格子里是否写突变类型缩写（Mu/FI/FD）。列很多时格子窄，会自动缩字号。',
    'style.showAnn': '底部临床注释条（性别/分期等），数据来自注释表。',
    'style.showLabels': '是否显示样本名。样本 >60 个建议关掉。',
    'style.showLabel': '是否显示节点/条目名称。',
    'style.labelMode': '标签显示策略：全部 / top N / 无。',
    'style.lineStyle': '随访线的虚实样式，实线最清楚。',
    'style.endShape': '泳道末端标记的图形（圆/方/三角），通常用来编码末次状态。',
    'style.balance': '正负两边各取一半展示，避免全图都是同调。',
    'style.barGap': '并排柱之间的间距。',
    'style.jitter': '同一行内多个点横向错开，避免完全重叠。',
    'style.grid': '网格线开关。',
    'style.zeroLine': 'y=0 参考线开关。',
    'style.showBg': '左右两侧加浅色背景分区（左上调/右下调）。',
    'style.showStar': '显著项加星号标注。',
    'style.colorBy': '按 p 值上色（同一条色标）或按固定分组上色。',
    'style.classColors': '三类突变的配色，与图例一一对应。',
    'style.classColors.Missense': '错义突变（Missense_Mutation）的棒棒糖颜色。最常见的类型，建议用醒目色。',
    'style.classColors.Truncating': '截断类突变（Nonsense / Frame_Shift）的颜色。和错义区分开才能看出功能丧失。',
    'style.classColors.Inframe': '框内插入缺失（In_Frame_Ins/Del）的颜色。数量通常很少。',
    'style.xMetric': '横轴用哪个指标：富集图常用 RichFactor（命中数/背景数）或 -log10(p)；'
      + '激酶图可用 z 值或平均 log2FC。条形图也按这个指标排序。',
    'style.xLabel': '横轴标题文字，留空则用默认名称。投稿时建议写全英文指标名与单位。',
    'style.yLabel': '纵轴标题文字，留空则用默认名称。',
    'style.upColor': 'UP（上调）组的柱/点颜色。',
    'style.downColor': 'DOWN（下调）组的柱/点颜色。',
    'style.title': '图标题。留空则按数据自动生成，正式投稿前建议改成图号+一句话结论。',
    /* —— 染色体结构图 —— */
    'style.palette': '热图色段用的 5 个色标（内部插值成 8 级）。蓝—黄—红是 RIdeogram 的默认观感，'
      + '色盲友好场景选 Viridis。换配色只改颜色，不改分档位置。',
    'style.sort': '「按输入顺序」保持 1–22、X、Y 的基因组次序，读者最容易对号；'
      + '「按长度降序」会打乱编号，除非专门讨论染色体大小，否则别改。',
    'style.showHeat': '关掉后只剩单色条带，适合只想讲「某个基因在第几条染色体上」的场合。',
    'style.showLabel': '关掉后不画形状标签。条带很窄、标签挤成一列时先关掉，靠文字或图注说明位置。',
    'style.showLen': '染色体编号下面那行小字（如 249Mb）。投稿图版很挤时可以关掉，长度写进图注。',
    'style.barColor': '条带本色。有热图时它几乎看不见（被色段盖住）；只有核型时它就是主色，建议用中灰蓝。',
    'style.fontScale': '整体字号倍率。图宽压到 600 px 以下时调到 1.2 以上，否则染色体编号会糊。',
  };

  /* 数据区提示：按上传框 id 挂，鼠标停在虚线框或下面的输入框上都能看到 */
  const TIPS_DROP = {
    'd2-drop1': '表里必须是整数 read count（如 132、0），不能是 RPKM/FPKM/TPM、也不能是已取对数的值。'
      + '第一列基因 ID、第一行样本名。建议先剔除「所有样本 count 都 <5」的基因，否则离散度被拉高、显著基因反而变少。',
    'd2-drop2': '两列：样本名 + 组名，每组至少 2 个样本（否则方差估不出来）。'
      + '这个工具按组别在表里出现的先后定方向：先出现的当实验组，后出现的是对照组。',
    'de-drop1': '表里必须是原始 read count（整数），不是 RPKM/FPKM/TPM，也不要先取对数。'
      + '第一列基因 ID、第一行样本名；行数建议控制在 2 万以内。',
    'de-drop2': '两列：样本名 + 组名。每组至少 2 个样本。名称必须与 count 表里的列名完全一致。',
    'de-drop3': '每行一个比较：第一列是实验组、第二列是对照组，logFC 按「第一列 ÷ 第二列」计算。'
      + '不需要写表头；组名要与分组表里的组名一字不差。',
    'go-drop': '第一列必须是 UniProt accession（如 P04406、Q9UHD2），不是基因符号也不是 Ensembl ID。'
      + '第二列可放 log2FC，只用于给点上色。',
    'cb-sig': '单细胞参考：签名矩阵 CSV（基因 × 细胞类型）最稳；'
      + '.rds 需要本机 librdata 能解析，Seurat 的 S4 对象通常读不了，会提示你导出签名矩阵；'
      + '.h5ad 读 X 与 obs 里的聚类列。',
    'cb-bulk': 'bulk RNA-seq 表达矩阵：首列基因符号（与签名矩阵同一套），其余列是样本名。'
      + '不要用 Ensembl ID——两边对不上会只交集出几个基因。',
    'cb-grp': '两列（样本、分组）最常用；也支持「样本 × 分组」的 0/1 宽表。'
      + '样本名必须和表达矩阵的列名完全一致，差一个空格就匹配不上。',
    'vc-drop': '5 列固定顺序：名称、log2FC、p（或 q）、cluster、标签（1=标名字）。'
      + 'cluster 列决定横轴从左到右的排列顺序（按首次出现的先后）。',
    'mx-drop1': '主表长表四列：标签1 / 标签2 / 类别 / 数量。每个 (标签1,标签2) 合成一张饼，'
      + '类别按名字认颜色（含 Positive 红、Negative 蓝、Non-significant 灰）。'
      + '数量必须是数字，别带 % 或千分位。同一个 xlsx 的第二张工作表若只有两列，会自动当分组表。',
    'mx-drop2': '分组表两列：标签 / 分组。主表里出现的每个标签都必须在这里出现，缺一个就报错；'
      + '分组决定行列的排列顺序与色带颜色（同组连续）。',
    'sp-drop': '两列：名称 / 数值。数值必须是非负数字（空值当 0），不要带 %、逗号、科学计数法；'
      + '名称可以写中文。第一行如果是表头，随便写什么都行。'
      + '注意：柱高按「本图最大值」等比缩放，换一份数据后所有柱子会整体变高或变矮，跨图比高矮没有意义。',
    'dr-drop': 'A 列分组（同一分组的行要连在一起）、B 列亚群、C 列数量（非负数字，空值写 0，'
      + '不要带 %、逗号或科学计数法）。第四列可选：按它并排画多幅，对应原图的左右两个面板。',
    'sb-drop': '前几列是层级、最后一列是数值。三列（name / group / value）→ 中心 1 环，'
      + '每个 name 外侧挂一个饼；四列（root / g1 / g2 / value）→ 中心 2 环，每个 g2 挂一个饼。'
      + '第一列只有一个取值（如 overall）时它当中心标签，不算一层。',
    's3d-drop': '一张表三列：X、Y、Z，首行是列名（会拿来做轴标题）。'
      + '规则网格直接拼；散点会用反距离加权插到 60×60 的格子上（状态栏会标「已插值」）。'
      + 'X、Y 建议等比缩放过的坐标，量纲相差几个数量级时图会歪。',
    'nst-drop': '两张表。丰度表：首列 OTU 名、首行样本名，整数 read count（Bray-Curtis 直接在计数上算，'
      + '不做相对丰度换算，与 NST 包一致）。分组表：两列（样本名 + 组名），样本名要与丰度表列名一字不差；'
      + '每组建议 ≥6 个样本，<3 个样本无法算组内 β 多样性。',
    'ncm-drop': '一张 OTU 丰度表就够：首列 OTU 名、首行样本名，单元格是整数 read count。'
      + 'NCM 只用两件事——每个 OTU 的平均相对丰度与检出频率，所以不需要分组表；'
      + 'reads 数会影响 N（局部群落规模），不要先用相对丰度或抽平表顶替（会把 Nm 整体带偏）。',
    'pl-drop': 'OTU 丰度表：首列 OTU 名、首行样本名，单元格是整数 read count（不是相对丰度、也不是 RPKM）；'
      + '分组表：两列（样本名 + 组名），样本名要与丰度表的列名一字不差。'
      + '两张表先后拖进同一个框即可，按列数自动识别（≤3 列当分组表）。',
    'vt-drop': '4 列固定顺序：名称、log2FC、p（或 q）、标签（1=标名字，0=不标）。'
      + '第 2、3 列必须是数值，不能有空值或「-」；名称含空格/逗号/特殊符号请用 xlsx 上传。',
    'vg-drop': '5 列固定顺序：名称、log2FC（比值取对数）、p 或 q、分组、标签（1=标名字，0=不标）。'
      + '第 4 列只是上色用，不参与统计；名称含空格/逗号/特殊符号请用 xlsx 上传。',
    'cr-drop': '一张「物质 × 样本」矩阵：首行是样本名，首列是物质 ID，中间填数值'
      + '（表达量、峰面积、count 都行）。样本至少 5 个，物质名不能重复，不能有空行空列。',
    'cd-drop': '一张 0/1 矩阵：首行是通路名（第一格写 name 即可），首列是基因 ID，'
      + '中间每个格子填 0 或 1（1 = 该基因属于该通路），最后一列是 log2FC。'
      + '末列不能省——它决定左半圆环的颜色深浅。',
    'at-drop': '四张表都按「首列样本名」对齐：tree = OTU × 样本的丰度（决定树），'
      + '热图 = 连续值（每列一圈），symbol = 分类标签（每列一圈），柱状图 = 类群计数（每列一段）。'
      + '先切到对应的数据页签再传，文件会归到那一栏。后三张可以不给。',
    'pc-drop': '数据一随「文件类型」变：丰度表 = 首列 ASV/OTU 名、其余列样本；'
      + '距离矩阵 = 首行首列都是样本名的方阵（对角线必须为 0、必须对称）。'
      + '数据二固定两列：样本名、组名，样本名要与数据一一字不差。',
    'pcc-drop': '两张表：数据一 = 首列 ASV 名、其余列样本的丰度表；数据二 = 两列（样本、组名）。'
      + '两列的表会被自动认成数据二。分组表里的样本名要和丰度表的列名一字不差；'
      + '对不上的样本画成灰点、不进 PERMANOVA。整列全零的样本会被拦下来（Bray-Curtis 分母为 0）。',
    'abx-drop': '首列是分组，其余每一列是一个 α 多样性指标（S.obs / S.chao1 / S.ACE / Shannon / '
      + 'Simpson / Pielou / goods_coverage），Heip 可以不给（会用 Shannon 与 Sobs 现算）。'
      + '分组至少 2 个、每组每指标至少 2 个数值；空样本可以留空，会自动跳过。',
    'cb-drop': '3 列固定顺序：通路名、基因/代谢物（多个用 / 分隔）、P 值。'
      + 'P 必须是正数；同一基因出现在多条通路里是正常的，和弦图就是用来看这种共享。',
    'ec-drop': '6 列固定顺序：ID、分类（BP/CC/MF，大小写要一致）、背景基因数、P 或 Q、上调数、下调数。'
      + '只有 5 列时第 5 列当作前景基因数（配合关掉「区分上下调」）。',
    'sb-drop': '5 列固定顺序：通路、GeneRatio/Impact、P/Q、基因列表（用 / 分隔）、数量。'
      + '通路名含逗号时必须用 Excel 上传或 Tab 分隔粘贴，否则一行会被拆成多列、整行丢失。',
    'gsea-drop1': '第一列基因 ID（ENSEMBL 或符号，与参数里的「ID 类型」一致），其余列是样本。'
      + '如果 A 列混了基因名，会大量映射失败——GSEA 对 ID 类型最敏感。',
    'gsea-drop2': '两列：样本名 + 分组，必须恰好两组且每组 ≥2。先出现的组当实验组（对比方向为「第一组 减 第二组」）。',
    'gsea-gmt': 'gmt 格式：每行「基因集名 <TAB> 描述 <TAB> 基因1 <TAB> 基因2 …」。上传后自动切到「自定义 gmt」。',
    'gs-drop': '基因 × 样本的表达矩阵：第一列基因符号（大小写不敏感、不能重复），其余列样本名。'
      + '数值可以是原始表达量或已取对数——本工具只用样本内排序，取对数不改变名次。',
    'gs-drop2': '两列：样本名 + 分组名，必须恰好两组且每组 ≥2 个样本。'
      + '组别方向按出现顺序：先出现的当实验组，t>0 表示该基因集在实验组更高。',
    'gs-gmt': 'gmt 格式：每行「基因集名 <TAB> 描述 <TAB> 基因1 <TAB> 基因2 …」。'
      + '上传后数据库会自动切到「自定义 gmt」。',
    'gs-drop': '基因 × 样本的表达矩阵：第一列基因符号（大小写不敏感、不能重复），其余列样本名。'
      + '数值可以是原始表达量或已取对数——本工具只用样本内排序，取对数不改变名次。',
    'gs-drop2': '两列：样本名 + 分组名，必须恰好两组且每组 ≥2 个样本。'
      + '组别方向按出现顺序：先出现的当实验组，t>0 表示该基因集在实验组更高。',
    'gs-gmt': 'gmt 格式：每行「基因集名 <TAB> 描述 <TAB> 基因1 <TAB> 基因2 …」。'
      + '上传后数据库会自动切到「自定义 gmt」。',
    'gg-drop': '第一列基因 ID：ENSG00000…（推荐）或基因符号，第二列可放 log2FC。'
      + 'ID 类型要和参数里选的一致，选错会几乎全部映射失败。'
      + '只有人支持 ENSEMBL，其他物种请用 SYMBOL。',
    'cb-drop': '细胞宽表一行一个细胞。至少要能认出亚群列（cluster / celltype / 亚群）和周期信息：'
      + '有 phase 列就直接用，没有则要含各细胞的 S 期与 G2M 期标记基因表达值（PCNA、MKI67、TOP2A、CDK1 等）。'
      + 'rds 只在里面存的是 data.frame 时能直读，Seurat 对象请先在 R 里导 csv。',
    'uc-drop': '四列：UMAP_1 / UMAP_2（或 tSNE_1 / tSNE_2）、亚群名、分组名。'
      + '列名认不出就按这四列的顺序读。分组多于两个时只画前两个，其余会在芯片里提示被忽略。',
    'bw-drop': '支持 csv / txt / xlsx。长表三列（gene / ident / expression，或 基因 / 分组 / 数值）；'
      + '宽表首列分组、其余列基因，一行一个观测。缺失值留空即可，但每组至少 2 个数值。',
    'im-drop1': '表一：首行样品名（左上角空着），首列基因符号，格子里是表达量（建议 log2 或 TPM）。'
      + '这一表的列名就是后面用来对齐样本的键，别带空格。',
    'im-drop2': '表二：首行细胞类型（左上角写 Mixture 或随便什么，不影响），首列样本名，'
      + '格子里是丰度或比例。CIBERSORT 的结果表直接拖进来就行——但要注意它的第 1 列是样本、'
      + '最后几列是 P-value/Correlation/RMSE，删掉再存，或留着也行（它们会被当成额外细胞类型画上去）。',
    'im-drop3': '表三：一列基因符号，可带表头 genes。只保留你想展示的基因；'
      + '表一里没有的基因会被丢掉，页面会告诉你丢了几个。',
    'ic-drop1': '表达矩阵：首行是细胞名（空出左上角那一格），首列是基因符号（A1BG、TP53 这种）。'
      + '数值是归一化后的表达量（Seurat 的 data 槽即可），不要放原始 counts 也不要放 FPKM。'
      + 'rds 只有在里面存的是 data.frame 时能直读，Seurat 对象请在 R 里导 csv。',
    'ic-drop2': '两列就行：第一列细胞名（与矩阵列名一字不差）、第二列细胞类型。'
      + '有 group 列也可一起放进来，但注释用的是细胞类型。参考细胞按类型名挑，不按样本挑。',
    'ke-drop': '单细胞 marker 表：首行是列名，至少要有基因列（gene / symbol / 第一列）。'
      + 'FindAllMarkers 的 cluster、avg_log2FC、p_val_adj 会被自动识别，用来按簇筛选和按显著性筛基因。'
      + '.rds 只有在里面存的是 data.frame 时能直读；Seurat 的 S4 对象读不动，页面会给一行 R 导出命令。',
    'kgg-drop': '第一列基因 ID（ENSG00000… 或 ABCA1），第二列可放 log2FC（比值取对数，不是倍数）。'
      + 'ID 类型要和参数里选的一致：选 ENSEMBL 却填了基因符号，会几乎全部映射失败。'
      + '小鼠等物种只支持 SYMBOL。',
    'do-drop': '每行一个 Ensembl gene ID（ENSG00000121410），带版本号也行。'
      + '基因符号（TP53）和 UniProt（P04637）都映射不上——DO 注释是以 Ensembl 为键建的。'
      + '整列必须是基因 ID，不要混样本名或分组。',
    'kg-drop': '每行一个 KEGG 化合物 ID（C00031 这类，以 C 开头）。第二列可放 log2FC 用于上色。',
    'ks-drop': '固定 6 列：Protein、Gene、Peptide、Residue.Both（如 S298）、p、FC。FC 是比值（1.5 表示上调 50%），不是 log2FC。',
    'lm-drop1': '探针/基因 × 样本的数值矩阵，第一列 ID、第一行样本名。'
      + '芯片原始荧光值（几万量级）记得在参数里打开 log2；不要有空值。',
    'lm-drop2': '两列：样本名 + 分组。必须每组 ≥2 个重复。第一组当实验组、第二组当对照组，logFC = 实验 − 对照。',
    'lp-drop': 'MAF 至少要有 Hugo_Symbol、Variant_Classification、HGVSp_Short（形如 p.V600E）。'
      + '没有 HGVSp_Short 就无法定位氨基酸，Start_Position 是基因组坐标，换算不了。',
    'mh-drop1': '首行是样本名、首列是基因名，格子里填突变类型（Missense_Mutation 等）。'
      + '没有突变就留空——不要填 0、NA 或 Wildtype，否则会被当成一种突变类型画进图里。',
    'mh-drop2': '首行样本名必须与表一完全一致（大小写、空格都算），否则对应列会整段留白且不报错。'
      + '首列写注释名（性别、分期…），可多行。',
    'op-drop1': 'MAF 必须含 Hugo_Symbol、Tumor_Sample_Barcode、Variant_Classification 三列。'
      + '缺 Tumor_Sample_Barcode 的合并型 MAF 画不了瀑布图。.maf.gz 可直接拖入，浏览器端解压。',
    'op-drop2': '四列固定顺序：样本名、组别、生存时间、事件（1=死亡/进展，0=删失）。'
      + '本页只用来画顶部分组条，不做 KM 生存分析。',
    'pl-m': '变量（基因/代谢物）× 样本 的数值矩阵，第一列变量名、第一行样本名。行数别超过几千。',
    'pl-g': '两列：样本名 + 分组。样本名要与矩阵列名一致；组别 ≥2 组才能做判别分析。',
    'pp-drop': '第一列蛋白 ID。填 UniProt 就用「uniprot」类型、填基因名就切到「SYMBOL」，类型选错会大量映射失败。'
      + '有 log2FC 时第二列填数值，节点按红上调/蓝下调上色。',
    'sg-drop': '基因符号 × 样本的表达矩阵（第一列基因名、第一行样本名）。'
      + 'ssGSEA 依赖全转录组规模，几十个基因的 panel 会让绝大部分基因集命中不足。',
    'sg-gmt': 'gmt 格式：每行「基因集名 <TAB> 描述 <TAB> 基因1 <TAB> 基因2 …」。'
      + 'KEGG / MSigDB 未内置（授权与体积原因），请在官网导出 gmt 后上传。',
    'sh-drop1': '首行是列名（列名就是热图图例），首列是患者标签，之后每列一个临床注释。'
      + '注意这张表的首行是列名、不是患者，与表二/表三相反。',
    'sh-drop2': '三列：患者、跟踪总时间（数值，年/月都行但要统一）、末次状态。患者名要与表一一致。',
    'sh-drop3': '三列：患者、事件发生时间点、事件标签。同一患者可多行（多次事件）。',
    'sw-drop1': '三列：患者、该段时长（数值，不是日期！）、治疗/阶段名。同一患者可多行表示多段治疗。',
    'sw-drop2': '两列：患者、结局分类。每个患者只能有一个结局，不能重复。',
    'sw-drop3': '三列：患者、状态出现的时间点、状态标签。同一患者可多个时间点。',
    'wg-drop1': '基因 × 样本的表达矩阵，必须已标准化、不能有空值或 NA（有就填 0 或用缺失值填充工具处理）。'
      + '千万不要用差异基因做 WGCNA：差异基因天然共表达，会聚成单个巨型模块、软阈值失效。',
    'wg-drop2': '样本 × 表型的表，首列样本名必须与表达矩阵列名一致，其余列是表型（分组、年龄、分期…）。'
      + '非数值表型会被自动编码为 0/1 再算相关。',
    'tk-drop': 'CSV / TSV / XLSX 都行，需含 ID、log2FC、p 三列（列名可识别大小写变体）。',
    'ci-drop1': '五列固定顺序：Chr / Start / End / CE_start / CE_end。CE 是着丝粒（centromere）的起止，'
      + '可留空，留空就不画缢痕。坐标用 bp（不是 Mb），并且要与你热图、标签用的是同一版基因组——'
      + 'GRCh37 与 GRCh38 的同一染色体长度差几 Mb，混用会让色段整体偏移。'
      + '常直接抄 UCSC / Ensembl 的 chrom.sizes 再补着丝粒两列。',
    'ci-drop2': '四列：Chr / Start / End / Value。Value 是该区段的填充量（基因密度、GC、CNV log2 比、'
      + '甲基化水平都行），同一区段不要重复出现两行——后画的会盖住前一行。'
      + '区间超出染色体末端时会裁到 [Start, End]，不报错但说明坐标版本可能不对。',
    'ci-drop3': '六列：Type / Shape / Chr / Start / End / Color。Shape 认 circle / triangle / square / '
      + 'diamond / star（中文「圆/三角/方/菱/星」也认），Color 写 #e8703a 这类十六进制，'
      + '写成 #e8703 少一位会退回默认橙色。Type 决定图例里的分组名，同名同形状只出一个图例项。',
    'zs-m': '变量 × 样本的数值矩阵，第一列变量名、第一行样本名。',
    'zs-g': '两列：样本名 + 分组。样本名要与矩阵列名一致。',
    'zs-c': '一行两列：第一列是实验组、第二列是对照组，z 值按「实验 − 对照」方向计算。',
  };

  function tipOfLabel(label) {
    if (TIPS_LABEL[label]) return TIPS_LABEL[label];
    /* 「标题（留空自动生成）」这类带括号说明的标签，去掉括号再查一次 */
    const bare = String(label).replace(/[（(][^）)]*[）)]\s*$/, '').trim();
    return bare && bare !== label ? (TIPS_LABEL[bare] || '') : '';
  }

  /* 气泡：跟随鼠标、贴边自动翻转；比原生 title 快，也不会被 overflow 裁掉 */
  let tipBox = null;
  function tipBoxEl() {
    if (!tipBox) { tipBox = document.createElement('div'); tipBox.className = 'tk-tipbox'; document.body.appendChild(tipBox); }
    return tipBox;
  }
  function placeTip(x, y) {
    const b = tipBoxEl();
    b.style.maxWidth = 'min(330px, calc(100vw - 16px))';
    const w = b.offsetWidth, h = b.offsetHeight;
    let left = x + 14, top = y + 18;
    if (left + w > window.innerWidth - 8) left = x - w - 14;
    if (top + h > window.innerHeight - 8) top = y - h - 12;
    b.style.left = Math.max(8, left) + 'px';
    b.style.top = Math.max(8, top) + 'px';
  }
  function showTip(text, x, y) {
    const b = tipBoxEl();
    b.textContent = text;
    b.classList.add('on');
    placeTip(x, y);
  }
  function hideTip() { if (tipBox) tipBox.classList.remove('on'); }

  if (typeof document !== 'undefined' && !document._tkTipBound) {
    document._tkTipBound = true;
    document.addEventListener('mouseover', (e) => {
      const el = e.target.closest && e.target.closest('[data-tip]');
      if (!el) { hideTip(); return; }
      const t = el.getAttribute('data-tip');
      if (t) showTip(t, e.clientX, e.clientY);
    });
    document.addEventListener('mousemove', (e) => {
      if (tipBox && tipBox.classList.contains('on')) placeTip(e.clientX, e.clientY);
    });
    document.addEventListener('mouseout', (e) => {
      const el = e.target.closest && e.target.closest('[data-tip]');
      if (el) hideTip();
    });
    document.addEventListener('focusin', event => {
      if (!event.target.matches(':focus-visible')) return;
      const control = event.target.closest('[data-tip]');
      if (!control) return;
      const rect = control.getBoundingClientRect();
      showTip(control.dataset.tip, rect.left, rect.bottom - 10);
    });
    document.addEventListener('focusout', hideTip);
    document.addEventListener('pointerdown', hideTip);
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape') hideTip();
    });
    document.addEventListener('scroll', hideTip, true);
  }

  /* 给新插入的页签内容挂提示：上传框按 id 查，紧跟其后的输入框同步一份 */
  function enhance(host) {
    if (!host) return;
    Array.from(host.querySelectorAll('.tk-drop')).forEach((d) => {
      const t = TIPS_DROP[d.id];
      if (!t) return;
      d.setAttribute('data-tip', t);
      d.setAttribute('title', t);
      let sib = d.nextElementSibling;
      while (sib && !/^(TEXTAREA|INPUT)$/.test(sib.tagName)) {
        if (sib.classList && sib.classList.contains('tk-drop')) break;
        sib = sib.nextElementSibling;
      }
      if (sib && /^(TEXTAREA|INPUT)$/.test(sib.tagName)) {
        sib.setAttribute('data-tip', t);
        sib.setAttribute('title', t);
      }
    });
  }

  /* 一个控件：number / select / switch / range / color / text */
  function field(def, val) {
    const id = 'f_' + def.key.replace(/\./g, '_');
    const tipRaw = def.tip || TIPS_KEY[def.key] || tipOfLabel(def.label) || '';
    const tip = tipRaw
      ? '<i class="tk-tip" data-tip="' + esc(tipRaw) + '" title="' + esc(tipRaw) + '">?</i>'
      : '';
    const label = '<label for="' + id + '">' + esc(def.label) + tip + '</label>';
    const tit = tipRaw ? ' title="' + esc(tipRaw) + '"' : '';
    if (def.type === 'switch') {
      return '<div class="tk-field"><span>' + label + '</span>'
        + '<span class="tk-switch"><input id="' + id + '" type="checkbox" data-bind="' + def.key + '"'
        + (val ? ' checked' : '') + tit + '><i></i></span></div>';
    }
    if (def.type === 'select') {
      return '<div class="tk-field">' + label + '<select id="' + id + '" class="tk-input" data-bind="' + def.key + '"'
        + tit + '>'
        + (def.options || []).map((o) => {
          const v = typeof o === 'string' ? o : o.v;
          const t = typeof o === 'string' ? o : o.t;
          return '<option value="' + esc(v) + '"' + (String(val) === String(v) ? ' selected' : '') + '>' + esc(t) + '</option>';
        }).join('') + '</select></div>';
    }
    if (def.type === 'range') {
      return '<div class="tk-field">' + label
        + '<span class="tk-range"><input id="' + id + '" type="range" min="' + def.min + '" max="' + def.max
        + '" step="' + (def.step || 1) + '" data-bind="' + def.key + '" data-num="1" value="' + val + '"' + tit + '>'
        + '<b data-for="' + def.key + '">' + val + '</b></span></div>';
    }
    if (def.type === 'color') {
      return '<div class="tk-field"><span>' + label + '</span>'
        + '<input id="' + id + '" class="tk-color" type="color" data-bind="' + def.key + '" value="' + esc(val || '#4C72B0') + '"'
        + tit + '></div>';
    }
    return '<div class="tk-field">' + label + '<input id="' + id + '" class="tk-input" type="' + (def.type || 'text')
      + '" data-bind="' + def.key + '"' + (def.num ? ' data-num="1"' : '')
      + (def.ph ? ' placeholder="' + esc(def.ph) + '"' : '')
      + (def.min != null ? ' min="' + def.min + '"' : '') + (def.max != null ? ' max="' + def.max + '"' : '')
      + tit + ' value="' + esc(val == null ? '' : val) + '"></div>';
  }

  function setPath(obj, path, v) {
    const keys = path.split('.');
    let o = obj;
    for (let i = 0; i < keys.length - 1; i++) o = o[keys[i]];
    o[keys[keys.length - 1]] = v;
  }
  function getPath(obj, path) {
    return path.split('.').reduce((o, k) => (o == null ? o : o[k]), obj);
  }

  /* 外壳：stage 放图，panel 放页签 */
  function shell(view, cfg) {
    view.onclick = null;
    view.innerHTML = ''
      /* tkx：作图阶段统一外观（伊红主色、页签编号），样式见 style.css 末尾 */
      + '<div class="tk-page tkx">'
      + '  <div class="tk-head">'
      + '    <div class="tk-title"><b>' + esc(cfg.title) + '</b><span class="tk-sub">' + esc(cfg.sub || '') + '</span></div>'
      + '    <div class="tk-chips" id="tk-chips"></div>'
      + '    <div class="tk-actions" id="tk-actions">'
      + '      <button class="btn sm fx-wait" data-exp="svg">SVG</button>'
      + '      <button class="btn sm fx-wait" data-exp="png">PNG</button>'
      + '      <button class="btn sm fx-wait" data-exp="pdf">PDF</button>'
      + '      <button class="btn sm fx-wait" data-exp="tiff">TIFF</button>'
      + '      <a class="btn sm ghost" href="#/figures">← 图库</a>'
      + '    </div>'
      + '  </div>'
      + '  <div class="tk-body">'
      + '    <section class="tk-stage"><div class="tk-status" id="tk-status"></div><div id="tk-plot"></div></section>'
      + '    <aside class="tk-panel"><nav class="tk-tabs" id="tk-tabs"></nav><div class="tk-panes" id="tk-panes"></div></aside>'
      + '  </div>'
      + '</div>';

    const api = {
      view,
      setChips(html) { const el = document.getElementById('tk-chips'); if (el) el.innerHTML = html; },
      setStatus(t) { const el = document.getElementById('tk-status'); if (el) el.textContent = t || ''; },
      setPlot(svg) {
        const el = document.getElementById('tk-plot');
        if (!el) return;
        el.innerHTML = svg;
        /* 画布里有 SVG 才算「有图可导出」；表格类结果仍可点，点了会提示 */
        const ready = !!el.querySelector('svg');
        document.querySelectorAll('#tk-actions [data-exp]').forEach((b) => b.classList.toggle('fx-wait', !ready));
      },
      svg() { const el = document.querySelector('#tk-plot svg'); return el ? new XMLSerializer().serializeToString(el) : ''; },
    };

    /* 页签 */
    let first = true;
    let paneSeq = 0;
    api.pane = function (name, bodyHtml) {
      const tabs = document.getElementById('tk-tabs');
      const panes = document.getElementById('tk-panes');
      /* id 不能由中文页签名派生：name.replace(/\W/g,'') 会把「数据/参数/样式」全变成空串，
       * 三个面板拿到同一个 id，点任意页签都会把三个面板一起展开。用序号即可。 */
      const id = 'tkp_' + (paneSeq++);
      /* 步骤编号放在 data-step 里由 CSS 画出来：不改按钮文字，
       * 测试与各工具按 textContent === '上传数据' 找页签的写法照旧可用。
       * 「说明 / 帮助」不是操作步骤，不编号。 */
      const isDoc = /^(说明|帮助|使用说明|关于)$/.test(String(name).trim());
      if (!isDoc) api._step = (api._step || 0) + 1;
      const stepAttr = isDoc ? '' : ' data-step="' + api._step + '"';
      tabs.insertAdjacentHTML('beforeend', '<button class="tk-tab' + (first ? ' on' : '') + '" data-pane="' + id + '"'
        + stepAttr + '>' + esc(name) + '</button>');
      panes.insertAdjacentHTML('beforeend', '<div class="tk-pane' + (first ? ' on' : '') + '" id="' + id + '">' + bodyHtml + '</div>');
      enhance(document.getElementById(id));
      first = false;
    };
    tabsClick();
    function tabsClick() {
      const tabs = document.getElementById('tk-tabs');
      tabs.addEventListener('click', (e) => {
        const b = e.target.closest('.tk-tab');
        if (!b) return;
        Array.from(tabs.children).forEach((x) => x.classList.toggle('on', x === b));
        document.querySelectorAll('.tk-pane').forEach((p) => p.classList.toggle('on', p.id === b.dataset.pane));
      });
    }

    /* 绑定：state 里按 'params.x' / 'style.y' 读写 */
    api.bind = function (state, onChange) {
      const paneHost = document.getElementById('tk-panes');
      const handler = (e) => {
        const el = e.target.closest('[data-bind]');
        if (!el) return;
        const path = el.dataset.bind;
        let v;
        if (el.type === 'checkbox') v = el.checked;
        else if (el.dataset.num === '1') { v = el.value === '' ? null : Number(el.value); if (v != null && !isFinite(v)) v = null; }
        else v = el.value;
        setPath(state, path, v);
        const out = paneHost.querySelector('[data-for="' + path + '"]');
        if (out) out.textContent = v == null ? '' : v;
        onChange(path, v);
      };
      paneHost.addEventListener('input', handler);
      paneHost.addEventListener('change', handler);
    };

    /* 导出：统一走 VExport（与工具页同一套 PNG/PDF/TIFF 实现） */
    api.onExport = function (nameFn) {
      document.getElementById('tk-actions').addEventListener('click', async (e) => {
        const b = e.target.closest('[data-exp]');
        if (!b) return;
        const svg = api.svg();
        if (!svg) { Tools.toast('还没有图可导出', true); return; }
        const k = b.dataset.exp;
        const base = (typeof nameFn === 'function' ? nameFn() : (nameFn || 'figure'));
        b.disabled = true;
        try {
          if (k === 'svg') VExport.saveSvg(svg, base);
          if (k === 'png') await VExport.savePng(svg, base, 2);
          if (k === 'pdf') await VExport.savePdf(svg, base, 2);
          if (k === 'tiff') await VExport.saveTiff(svg, base, 2);
          Tools.toast('已导出 ' + k.toUpperCase());
        } catch (err) {
          console.error(err);
          Tools.toast('导出失败：' + err.message, true);
        } finally { b.disabled = false; }
      });
    };

    return api;
  }

  /* 区块标题 */
  function section(title, bodyHtml) {
    return '<div class="tk-sec"><b>' + esc(title) + '</b>' + bodyHtml + '</div>';
  }

  return { shell, field, section, esc, setPath, getPath, enhance, TIPS_LABEL, TIPS_KEY, TIPS_DROP };
})();

/* 工具通用的小动作：toast、下载、CSV 解析、拖拽区 */
const Tools = (function () {
  function toast(msg, bad) {
    let el = document.getElementById('toast');
    if (!el) { el = document.createElement('div'); el.id = 'toast'; el.className = 'toast'; document.body.appendChild(el); }
    el.textContent = msg;
    el.style.background = bad ? '#c93b3b' : '#1c2230';
    el.classList.add('on');
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove('on'), 2400);
  }
  function download(text, name, mime) {
    const blob = new Blob([text], { type: mime || 'text/csv;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
  }
  function stamp() {
    const d = new Date(), p = (n) => String(n).padStart(2, '0');
    return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate());
  }
  function parseCsv(text) {
    return String(text).replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim() !== '').map((line) => {
      const out = []; let cur = '', q = false;
      for (let i = 0; i < line.length; i++) {
        const c = line[i];
        if (q) { if (c === '"' && line[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false; else cur += c; }
        else if (c === '"') q = true;
        else if (c === '\t' || c === ',') { out.push(cur); cur = ''; }
        else cur += c;
      }
      out.push(cur);
      return out.map((v) => v.trim());
    });
  }
  function dropzone(el, accept, cb) {
    /* 把回调挂在元素上：「最近上传」选中后直接灌进来，走同一条解析/出图路径 */
    el.__tkDrop = cb;
    el.addEventListener('click', () => {
      const inp = document.createElement('input');
      inp.type = 'file'; inp.accept = accept;
      inp.onchange = () => { if (inp.files[0]) cb(inp.files[0]); };
      inp.click();
    });
    ['dragover', 'dragenter'].forEach((ev) => el.addEventListener(ev, (e) => { e.preventDefault(); el.classList.add('over'); }));
    ['dragleave', 'drop'].forEach((ev) => el.addEventListener(ev, () => el.classList.remove('over')));
    el.addEventListener('drop', (e) => {
      e.preventDefault();
      if (e.dataTransfer.files[0]) cb(e.dataTransfer.files[0]);
    });
  }
  /* 往某个拖拽区塞一个文件，等价于用户拖进来（页面无需改解析逻辑） */
  function injectFile(dropEl, file) {
    if (dropEl && typeof dropEl.__tkDrop === 'function') { dropEl.__tkDrop(file); return true; }
    return false;
  }

  /* 把工具页产出的表存成平台数据集（file_id = cap:xxx），供下游卡片直接引用。
   * 走的是和「上传数据」同一个接口，所以存下来的文件在平台里就是一份普通数据，
   * 换卡片、换浏览器标签都能继续用，不需要重跑当前工具。 */
  async function saveDataset(text, filename) {
    const fd = new FormData();
    fd.append('file', new Blob([String(text).replace(/^\ufeff/, '')],
      { type: 'text/csv;charset=utf-8' }), filename);
    const res = await fetch('/api/caps/upload', { method: 'POST', body: fd });
    const data = await res.json().catch(() => ({ ok: false, error: '返回不是 JSON' }));
    if (!res.ok || data.ok === false) throw new Error(data.error || res.statusText);
    return data;
  }

  /* 最近上传：工具页把结果存成 cap 数据集后，别的卡片能直接挑，不用再传一遍 */
  async function recentUploads() {
    const res = await fetch('/api/caps/uploads?limit=20');
    const d = await res.json().catch(() => ({ ok: false, files: [] }));
    return d.files || [];
  }
  async function rawCsv(ref) {
    const res = await fetch('/api/caps/raw?ref=' + encodeURIComponent(ref));
    const d = await res.json().catch(() => ({ ok: false, error: '返回不是 JSON' }));
    if (!res.ok || d.ok === false) throw new Error(d.error || res.statusText);
    return d;
  }
  /* 给一个 <select> 填最近上传并接管选择事件；接口不通时静默降级为本机上传 */
  async function bindRecent(sel, onRows) {
    if (!sel) return;
    try {
      const files = await recentUploads();
      if (!files.length) {
        sel.innerHTML = '<option value="">（还没有最近上传）</option>';
        return;
      }
      sel.innerHTML = '<option value="">（不用，从本机选）</option>'
        + files.map((f) => '<option value="' + TK.esc(f.file_id) + '">'
          + TK.esc(f.filename) + ' · ' + Math.max(1, Math.round(f.size / 1024)) + ' KB</option>').join('');
      sel.addEventListener('change', async () => {
        if (!sel.value) return;
        try {
          const d = await rawCsv(sel.value);
          onRows(parseCsv(d.text), d.filename, d.text, d);
        } catch (e) {
          toast('读取失败：' + e.message, true);
        }
      });
    } catch (e) { /* 老版本后端没有这两个接口，忽略 */ }
  }

  return { toast, download, stamp, parseCsv, dropzone, saveDataset, recentUploads, rawCsv, bindRecent, injectFile };
})();
