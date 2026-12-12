/* 表格处理 · 目录
 *
 * 这五个工具的共同点是「输入一张表、输出一张表」，与画图无关，
 * 所以单独成一个模块，不塞进转录组或组学下面。
 */
'use strict';

const TBL_CATS = [
  {
    id: 'shape', cn: '结构变换', en: 'Reshape', ico: 'data',
    desc: '行列转置、长宽互转、多表拼接与筛选——把表改成能分析的样子。',
  },
  {
    id: 'export', cn: '排版导出', en: 'Layout', ico: 'figures',
    desc: '把整理好的表格做成符合期刊要求的三线表图片。',
  },
];

const TBL_ITEMS = [
  {
    id: 'tbl-transpose', cat: 'shape', name: '行列转置', en: 'Transpose',
    desc: '整块矩阵行列互换，表头行与行名列一起走，不会出现「数据转了表头没转」',
    thumb: 'table', status: 'ready',
    tool: 'transpose', hint: '任意矩阵',
    fields: [],
    need: '一张矩阵（第一行表头、第一列行名）',
    note: '上表始终保留原始数据、下表始终是它的转置，导出取的永远是下方结果，避免「点了一次转置却导出原表」。',
  },
  {
    id: 'tbl-longwide', cat: 'shape', name: '长宽数据互转', en: 'Long · Wide',
    desc: '宽表与长表双向转换：多主键固定，其余列熔成键值两列，或把键列展开成表头',
    thumb: 'table', status: 'ready',
    tool: 'longwide', hint: '宽表或长表',
    fields: [],
    need: '宽表（每列一个变量）或长表（主键 + 键列 + 值列）',
    note: 'ggplot2 / seaborn 分组图与重复测量模型要长格式；DESeq2 表达矩阵、SPSS 录入要宽格式。'
      + '长转宽的新列按源数据首次出现顺序排列，不自动排序。',
  },
  {
    id: 'tbl-merge', cat: 'shape', name: '表格合并', en: 'Merge',
    desc: '多表按行名横向拼接，或按列名纵向堆叠；内连接 / 左连接 / 全连接',
    thumb: 'table', status: 'ready',
    tool: 'tablemerge', hint: '2 张以上表格',
    fields: [],
    need: '两张以上表格，第一列作为行索引',
    note: '横向连接按行名对齐拼列，纵向堆叠按列名对齐追加行。'
      + '重名列默认自动加序号（单细胞_1、单细胞_1_2），不加会互相覆盖。',
  },
  {
    id: 'tbl-filter', cat: 'shape', name: '表格筛选', en: 'Filter',
    desc: '用条件表裁决主表的行或列：取差集、严格交集或并集',
    thumb: 'table', status: 'ready',
    tool: 'tablefilter', hint: '1 张主表 + N 张条件表',
    fields: [],
    need: '一张主表 + 至少一张条件表',
    note: '对行筛选只比对第一列的行名；对列筛选比对表头列名，'
      + '第一列默认强制保留，否则结果会丢掉行名。',
  },
  {
    id: 'tbl-image', cat: 'export', name: '表格转图（三线表）', en: 'Table to image',
    desc: '把整理好的表格渲染成标准三线表，调好行高字号直接导出 PNG',
    thumb: 'table', status: 'ready',
    tool: 'tableimage', hint: '任意表格',
    fields: [],
    need: '一张表格（第一行为表头）',
    note: '三线表只有顶线、栏目线、底线，不加竖线。'
      + '导出按 1x–4x 倍率渲染，3x 可满足多数期刊 300 dpi 要求。',
  },
];
