/* 内置矢量库。每个概念只有一套几何，三种配色沿用旧工程 ID。 */
(function () {
  'use strict';
  const path = (d, role = 'f') => '<path class="' + role + '" d="' + d + '"/>';
  const line = d => path(d, 's');
  const accent = d => path(d, 'a');
  const dot = (x, y, r, role = 'a') =>
    '<circle class="' + role + '" cx="' + x + '" cy="' + y + '" r="' + r + '"/>';
  const group = (count, make) => Array.from({ length: count }, (_, i) => make(i)).join('');
  const turn = (deg, body) => '<g transform="rotate(' + deg + ' 50 50)">' + body + '</g>';
  const membrane = group(10, i => {
    const x = 9.5 + 9 * i;
    return dot(x, 33, 4) + dot(x, 67, 4) + line('M' + (x - 2) + ' 37v12m4 0V37m0 26V51m-4 0v12');
  });
  const nucleus = path('M27 48C24 15 76 20 73 52S30 80 27 48Z') + dot(55, 45, 9) +
    line('M35 47q8-4 7-12M41 59q12-7 19 1');
  const cell = path('M10 42C15 14 32 5 57 9S97 30 90 59 59 96 35 88 4 69 10 42Z') +
    accent('M31 39C36 20 72 25 68 46S52 73 38 64 28 52 31 39Z') + dot(48, 42, 6, 'f') +
    line('M21 55q-6 12 7 12l3-4q-12-1-6-9ZM73 33q11 8 5 20m-7-15q7 6 3 11M43 74q7 6 17 0') +
    dot(30, 24, 3) + dot(71, 68, 4);
  const mito = path('M9 50C9 33 27 23 47 28 66 33 82 12 91 37 102 64 57 85 27 73 15 68 9 60 9 50Z') +
    accent('M16 51C14 41 23 34 30 34Q24 58 31 55T39 34L48 35Q39 66 48 60T56 36L66 34Q60 55 66 51T74 31Q83 26 85 41C86 63 54 72 39 69L43 62Q36 58 32 67Q20 65 16 51Z');
  const dna = group(9, i => {
    const y = 10 + i * 10;
    const r = Math.abs(22 * Math.cos(i * Math.PI / 4));
    return line('M' + (50 - r) + ' ' + y + 'h' + (2 * r));
  }) + path('M23 6C23 27 68 34 68 50S23 73 23 94H32C32 76 77 71 77 50S32 24 32 6Z') +
    accent('M68 6C68 24 23 29 23 50S68 76 68 94H77C77 73 32 66 32 50S77 27 77 6Z');
  const heart = path('M40 38V22Q43 8 61 12L64 5L71 8L68 16Q84 21 79 41L68 44Q74 24 58 25Q52 27 55 38Z') +
    accent('M29 38L19 16L29 12L41 36L56 29L85 23L88 33L65 42L56 58Z') +
    path('M23 35C4 42 13 72 45 85L68 94C79 94 93 50 73 39Q62 32 48 43Q38 30 23 35Z') +
    line('M18 58Q33 46 45 49L54 67L73 88M45 49Q64 47 80 59M51 62L39 68L30 67M55 68L67 63M50 12V5M57 11V4');
  const kidney = path('M59 48C41 55 72 72 53 86C32 100 9 76 13 42S45 4 62 13Q84 26 59 48Z') +
    accent('M56 38Q65 25 52 22L40 38ZM34 30L22 43L39 50ZM24 54L27 70L43 56ZM34 77Q47 87 51 73L47 60Z') +
    line('M45 48Q65 48 86 30M48 53Q74 51 88 45M49 56Q65 55 70 68L76 93');
  const podocyte = path('M31 39C24 25 33 12 48 12C66 11 72 25 67 38' +
    'Q68 43 77 45L89 51Q95 55 91 59Q89 61 83 58L69 53Q58 48 65 59L74 73Q78 81 72 82' +
    'Q68 83 64 76L54 62Q49 54 45 63L36 79Q32 86 27 82T27 71L36 56' +
    'Q41 48 32 52L14 60Q7 62 7 56Q7 52 14 49L27 43Z') +
    accent('M37 28C38 17 55 16 60 26C67 39 45 46 39 37Q36 34 37 28Z') +
    dot(52,29,3,'f') +
    line('M15 59l-4 9m11-12-4 11m12-14-5 11m45-10 4 9m3-7 5 10m4-7 4 8' +
      'M27 76l-8 5m8 0-4 7m9-5-2 7m7-13 3 8M62 73l-4 8m8-2-1 9m7-6 3 7m0-12 7 6M42 45q7 4 15-1');
  const cohort = group(3, i => {
    const x = 22 + 28 * i, y = i === 1 ? 40 : 30;
    return dot(x, y, 10, i === 1 ? 'a' : 'f') +
      path('M' + (x - 15) + ' ' + (y + 42) + 'v-15q1-15 15-15t15 15v15Z', i === 1 ? 'a' : 'f');
  });
  const stacks = group(3, i => path('M' + (12 + 14 * i) + ' ' + (28 - 7 * i) + 'l48 9v52l-48-9Z', i === 2 ? 'a' : 'f')) +
    line('M55 18v51m14-48v51M41 32l46 9M41 49l46 9');
  const net = [20, 50, 80].map(y => [30, 70].map(b =>
    line('M15 ' + b + 'L50 ' + y + 'L85 ' + b)).join('')).join('') +
    [20, 50, 80].map(y => dot(50, y, 7)).join('') +
    [30, 70].map(y => dot(15, y, 7, 'f') + dot(85, y, 7, 'f')).join('');
  const visuals = {
    ml_input: path('M8 16H92V84H8Z') + dot(68, 36, 9) + accent('M9 67L32 39L54 65L69 52L92 74V84H9Z'),
    ml_pool: path('M6 22H58V74H6Z') + line('M32 22V74M6 48H58M64 48H76L71 43M76 48L71 53') +
      accent('M32 22H58V48H32ZM81 41H95V55H81Z'),
    ml_gap: path('M7 12H67V72H7Z') + line('M27 12V72M47 12V72M7 32H67M7 52H67M7 78L82 88L90 73') +
      dot(84, 56, 10) + line('M79 56H89'),
    x_mlx_unet: line('M13 16V43H29V67H44V86H56V67H71V43H87V16M13 16H87M29 43H71M39 67H61') +
      [13,87].map(x=>dot(x,16,8,'f')).join('') + [29,71].map(x=>dot(x,43,8)).join('') +
      [39,61].map(x=>dot(x,67,7,'f')).join('') + dot(50,86,7),
    x_mlx_resnet: line('M5 57H94M12 57V21H78V43M74 37L78 43L82 37M88 51L94 57L88 63') +
      path('M20 41H37V73H20ZM43 41H60V73H43Z') + dot(78,57,11) + line('M73 57H83M78 52V62'),
    x_pathwayp_ligand: path('M14 42Q9 22 33 23Q52 5 62 28Q91 21 87 47Q97 66 72 69Q63 93 45 73Q17 86 21 64Q1 57 14 42Z') +
      accent('M39 28Q51 14 60 31L58 46H39Z') + line('M27 49Q39 65 55 55T78 47'),
    x_pathwayp_receptor: line('M5 47H95M5 56H95') +
      path('M39 61V41Q15 35 21 10H35Q36 26 50 26T65 10H79Q85 35 61 41V61L67 80Q50 96 33 80Z') +
      accent('M42 43H58V62H42Z') + dot(50,76,5),
    x_pathwayp_kinase: path('M15 37Q25 8 63 17Q85 20 85 36L59 43L54 52L82 59Q84 85 41 85Q9 80 15 37Z') +
      line('M59 43H36L26 32M54 52L30 65M62 48H80') + dot(87,48,7),
    dialyzer: path('M32 14H68V86H32ZM43 5H57V14H43ZM43 86H57V95H43Z') +
      accent('M29 15H71V24H29ZM29 76H71V85H29ZM18 27H32V35H18ZM68 65H82V73H68Z') +
      group(5, i => line('M' + (38 + i*6) + ' 25V75')),
    golgi: group(5,i=>'<g transform="translate(0 '+(i*10)+')">'+
      path('M19 25Q50 9 81 25Q85 34 74 29Q50 20 26 29Q15 34 19 25Z',i===2?'a':'f')+'</g>') +
      dot(12,47,5) + dot(81,78,6) + dot(90,37,4) + dot(23,79,4) + dot(62,76,4),
    x_celltype_endothelial: group(3,i=>'<g transform="translate('+i*30+' 0)">'+
      path('M5 46Q19 25 35 46V63H5Z')+dot(20,49,6)+'</g>')+line('M5 70H95'),
    heart, kidney, podocyte, x_anatomy_kidney: kidney, x_anatomy_heart: heart, cell_generic: cell,
    mitochondrion: mito, x_subcell_mitochondrion: turn(-26, mito), x2_topic_mitochondria: turn(25, mito),
    nucleus: dot(50, 50, 36, 'f') + nucleus, dna, x_nucleic_dna: turn(32, dna),
    cell_membrane: membrane, x_cellstruct_membrane: membrane + path('M41 24Q35 51 41 77H59Q65 51 59 24Z'),
    flow_patient: cohort, x_biomed_cohort: cohort,
    flow_sample: turn(22, path('M36 20V79A14 14 0 0 0 64 79V20Z') +
      accent('M40 48V78A10 10 0 0 0 60 78V48ZM32 9H68V23H32Z') + line('M54 32H64M55 40H64M54 56H64')),
    flow_assay: path('M15 24H85V79H15Z') + group(12, i => dot(26 + i % 4 * 16, 35 + Math.floor(i / 4) * 16, 5, i % 3 ? 'a' : 'f')),
    flow_model: net, ml_fc: net, ml_conv: stacks, x_mlx_cnn: stacks,
    flow_validate: path('M50 8Q70 20 87 20V41Q85 74 50 92Q15 74 13 41V20Q30 20 50 8Z') +
      accent('M25 46L33 39L46 52L68 29L76 37L46 67Z'),
    flow_report: path('M21 8H64L80 24V92H21ZM64 8V24H80') +
      accent('M33 68V54H40V68ZM47 68V40H54V68ZM61 68V30H68V68Z') + line('M32 77H69M32 28H49M32 36H40'),
    antibody: path('M42 90V57L11 22L21 12L50 43L79 12L89 22L58 57V90Z') +
      accent('M7 29L13 24L33 46L27 52ZM93 29L87 24L67 46L73 52Z') + line('M50 48V89M40 59H60'),
    rbc: path('M7 53C2 10 83 7 92 44S19 96 7 53Z') + accent('M27 52C24 36 62 27 72 42S35 68 27 52Z') +
      line('M15 57Q33 79 72 64'),
    avf: path('M15 9H31V45Q61 53 65 22V9H80V25Q79 70 31 62V92H15Z') +
      accent('M15 9H31V92H15Z') + line('M41 51Q66 51 71 35M65 37L71 34L74 41'),
    stenosis: path('M6 25H94V75H6Z') + accent('M6 25H94Q77 27 63 42T36 40Q21 27 6 25ZM6 75H94Q75 72 64 62T37 61Q22 73 6 75Z') +
      line('M12 51H84L77 46M84 51L77 56'),
    x_anatomy_lung: path('M45 32C38 12 16 29 9 68S30 75 42 74ZM55 32C62 12 84 29 91 68S70 75 58 74Z') +
      accent('M46 7V34L25 55L30 59L50 41L70 59L75 55L54 34V7Z') + line('M46 14H54M46 21H54M46 28H54M30 50L24 48M70 50L76 48'),
    x_celltype_neuron: path('M16 31L30 39L47 23L42 41L67 43L84 30L90 33L68 50L43 51L52 67L33 57L18 74L22 52L6 44L23 42Z') +
      dot(32, 46, 7) + line('M15 31L10 20M16 31L5 29M46 24L57 18M46 24L45 9M17 74L6 78M17 74L19 89M85 33L89 18M89 33L97 38'),
  };
  const immune = ['tcell', 'bcell', 'nkcell', 'neutrophil', 'macrophage', 'immune'];
  immune.forEach((type, i) => {
    const core = i === 3 ? dot(36, 40, 12) + dot(57, 39, 11) + dot(54, 60, 13) :
      accent('M27 46C23 26 55 17 70 37S60 78 39 70Q50 50 27 46Z');
    const surface = i === 1 ? 'M50 14V9L46 4M50 9L54 4' : 'M47 14L46 8H54L53 14';
    visuals['x_celltype_' + type] = dot(50, 50, 36, 'f') + core +
      group(12, j => turn(j * 30, i < 2 ? line(surface) : dot(50, 20, 2))) +
      group(i + 2, j => dot(29 + j * 4, 56 + Math.sin(j) * 3, 1.5));
  });

  // 药材和器械是分类示意符号，名称用于辨认同类品种，不以随机几何模拟形态。
  const forms = {
    rhizome: path('M13 43Q7 26 22 27L34 31L32 19Q41 5 51 15L54 30L72 21Q91 24 80 39L65 47Q86 53 76 67Q63 78 54 60L43 52L27 65Q11 65 16 51Z') +
      line('M17 39L29 42M36 25L49 23M31 51L39 57M55 38L61 45M61 57L69 52M68 24L74 34'),
    bark: path('M11 24Q19 8 33 13L84 37L72 67Q57 76 45 65L11 44Z') +
      accent('M45 65Q39 41 64 36Q90 31 87 52T59 61Q47 49 66 45T76 54H67') + line('M19 26L43 38M15 36L37 49'),
    bulb: path('M43 10H57Q55 23 73 34Q97 63 56 69H43Q6 67 25 36L43 20Z') +
      line('M46 22Q20 55 44 68M53 22Q79 55 56 68M51 29V66M48 70L42 76M52 70L56 76'),
    pod: path('M12 58Q42 54 74 9L88 15Q72 71 24 71Z') +
      dot(33,58,7) + dot(51,49,8) + dot(66,36,7) + line('M77 10L84 4'),
    mushroom: path('M43 32H58L67 69Q51 76 33 69Z') +
      accent('M8 37Q49 -21 92 37Q58 50 8 37Z') + line('M22 34Q50 27 78 34M46 48L44 63'),
    shell: path('M8 23Q49 -9 92 23Q93 46 60 68H40Q6 48 8 23Z') +
      line('M40 67L18 24M44 63L32 15M50 60V10M56 63L68 15M60 67L82 24M31 70H69'),
    clamp: dot(27,61,10,'f') + dot(73,61,10,'f') + line('M34 54L54 32L53 6H47V32L66 54M42 47H58M48 15H52M48 23H52') + dot(50,36,4),
    suture: line('M71 10C3 3 9 74 54 66Q89 64 82 32M70 10Q22 12 29 45Q31 59 52 66M77 20Q88 19 89 8'),
    bag: path('M30 11H70L77 58Q77 68 65 68H35Q23 68 23 58Z') +
      accent('M27 40H73L76 58Q76 67 65 67H35Q24 67 24 57Z') + line('M44 10V5H56V10M50 68V77M38 24H49M38 32H45M38 40H49'),
    stand: line('M50 8V66M21 73L50 65L79 73M20 15Q24 3 50 10Q76 3 80 15M26 9V20M74 9V20') +
      path('M17 20H35V43H17Z') + accent('M65 20H83V43H65Z') + line('M26 43V50M74 43V50'),
    plate: path('M37 11Q50 3 63 11V69Q50 77 37 69Z') + group(4,i=>dot(50,17+i*15,5)),
    scale: path('M14 17Q14 10 21 10H79Q86 10 86 17V65Q86 72 79 72H21Q14 72 14 65Z') +
      accent('M30 23Q50 12 70 23L63 37H37Z') + line('M50 35L58 23M28 45V61M72 45V61'),
    ultrasound: path('M9 8H70V53H9ZM29 53V64H50V53Z') +
      accent('M39 15L18 40Q39 52 61 40Z') + line('M17 65H62M70 48Q93 86 91 40L85 30M78 33L89 27L83 14L69 22Z'),
    film: path('M20 7H80V72H20Z') + line('M50 15V65M41 18Q18 25 34 55H45V27ZM59 18Q82 25 66 55H55V27ZM33 33H67M33 40H67M33 47H67'),
    leaf: path('M18 70Q8 21 81 7Q88 65 18 70Z') + line('M10 76L70 19M32 56L29 34M45 44L64 42M49 39L48 23'),
    root: path('M46 9L60 12L58 26Q82 42 73 64L54 40L47 71L41 46L19 69Q23 42 39 28Z') +
      line('M29 49L12 55M44 47L35 72M61 44L64 69M46 20L57 22M41 30L51 32'),
    twig: group(3, i => turn((i - 1) * 18, path('M34 64L57 10L67 14L45 69Z') + line('M48 31L60 35M40 51L51 56'))),
    berry: line('M20 15Q56 31 78 10M52 23L36 38M54 23L66 43') + dot(36, 43, 17, 'f') +
      dot(64, 44, 16) + dot(49, 57, 15, 'f') + line('M27 41Q29 34 35 34M41 57Q42 51 48 50'),
    flower: group(9, i => turn(40 * i, path('M50 49Q27 13 50 11Q73 13 50 49Z'))) + dot(50, 50, 12),
    seed: group(5, i => turn(i * 72, path('M44 39Q27 27 48 9Q66 30 52 40Z') + line('M50 36L47 20'))),
    stone: path('M11 56L29 17L55 9L88 30L80 63L44 73Z') + line('M30 18L44 41L88 30M44 41V73M55 10L67 35'),
    sample: path('M20 26H80V65Q80 72 73 72H27Q20 72 20 65Z') + accent('M16 13H84V26H16Z') +
      line('M28 41H72V59H28ZM43 50H57M50 43V57'),
    scissors: dot(30, 61, 10, 'f') + dot(70, 61, 10, 'f') + line('M36 53L72 7Q76 20 64 29L63 18M64 53L29 8Q26 20 38 30') + dot(50, 36, 4),
    forceps: path('M24 12Q50 28 56 65L50 72Q29 50 18 18L44 52Z') + line('M56 65L83 13L56 53L25 11'),
    blade: path('M17 63L49 31L59 41L27 73Z') + accent('M49 31L75 6L84 7Q79 26 59 41Z') + line('M24 61L46 39M31 63L53 41'),
    needle: path('M28 45L60 13L72 25L40 57Z') + line('M65 19L81 4M22 48L37 63M26 57L15 69M10 64L21 75M39 36L45 42M48 26L52 30'),
    tube: path('M25 9H39V25H25ZM62 45H78V62H62Z') + line('M32 25V53Q32 71 56 71H68Q81 71 81 58V29Q81 15 69 15T57 28V46L68 50'),
    scope: path('M16 15H39V45H16ZM19 7H36V15H19Z') + dot(27, 26, 6) +
      line('M27 45V58C27 78 82 79 82 49V17M76 16H88V8H76ZM32 45V56C32 70 77 74 77 46'),
    bed: path('M9 42H90V54H9ZM13 40V29Q27 20 39 40Z') + line('M9 13V64M90 30V64M41 35H86M52 36V28H80V36') +
      dot(15, 66, 6) + dot(84, 66, 6),
    chair: dot(38, 51, 21, 'f') + dot(41, 12, 8) + line('M42 22V46H67L78 66H88M42 30H65'),
    cart: path('M17 18H83V58H17Z') + dot(27, 66, 6) + dot(73, 66, 6) + line('M18 31H82M18 44H82M26 17V9H77V17M45 24H55M45 37H55'),
    scanner: path('M12 37A38 31 0 0 1 88 37V61H12Z') + dot(50, 37, 21, 'f') +
      accent('M37 42H63L80 67H20Z') + line('M20 67V72H80V67M42 49H58'),
    monitor: path('M10 12H90V59H10ZM41 59V69H59V59Z') +
      line('M17 36H31L37 28L46 49L53 20L61 36H82M32 69H68') + dot(81, 50, 3),
    cabinet: path('M22 7H78V73H22Z') + accent('M30 21H70V62H30Z') + line('M30 41H70M50 21V62M40 13H56'),
    pump: path('M24 7H73V70H24ZM30 15H67V33H30Z') + dot(48, 51, 12) + line('M48 39V63M36 51H60M73 18H84V64H75'),
    tray: path('M8 26H92L80 59Q50 72 20 59Z') + line('M12 34H88M26 53Q50 64 74 53'),
    light: path('M14 42Q50 2 86 42L78 50Q50 24 22 50Z') + line('M50 25V10H85M50 46V70M36 47L26 65M64 47L74 65'),
  };
  const herbs = [
    [/姜半夏|附子|天花粉|太子参|山豆根|桔梗|石菖蒲|茜草|防己|木香|藁本|金荞麦|威灵仙|巴戟天/, 'root'],
    [/生姜|干姜|炮姜|姜黄|高良姜|虎杖|狗脊|贯众|千年健|射干|藕节|萆薢/, 'rhizome'],
    [/络石藤|鸡矢藤|钩藤/, 'twig'],
    [/陈皮|青皮|大腹皮|石韦|伸筋草|白花蛇舌草|败酱草|鱼腥草|仙鹤草|垂盆草|淫羊藿|鹅不食草|瞿麦|泽兰|萹蓄|大蓟|小蓟/, 'leaf'],
    [/桂皮|肉桂|皮|杜仲|黄柏|厚朴/, 'bark'],
    [/贝母|葱白|山慈菇/, 'bulb'], [/牡蛎|石决明|珍珠母/, 'shell'],
    [/马勃/, 'mushroom'], [/皂荚|大豆黄卷/, 'pod'],
    [/酸枣仁|补骨脂|槟榔|王不留行|南瓜子|菟丝子|使君子/, 'seed'],
    [/夏枯草|谷精草/, 'flower'], [/豆蔻|荜茇|路路通|苍耳子|苦丁香/, 'berry'],
    [/叶|薄荷|茵陈|青蒿|荆芥|香薷|蒲公英|藿香|佩兰|益母草|金钱草|半枝莲|浮萍|地丁|海藻|草本/, 'leaf'],
    [/菊|花|红花|辛夷|丁香|蒲黄/, 'flower'],
    [/石|磁|砂$|硫黄|雄黄|滑石|灶心土|冰片|龙骨/, 'stone'],
    [/蝉|蕲蛇|牛角|羚羊|牡蛎|水蛭|虻虫|鳖虫|五灵脂|地龙|蝎|蜈蚣|麝香|鹿茸|阿胶|蜂蜜|鸡内金|海螵|螵蛸|牛黄|神曲|血竭|乳香|没药|安息香|青黛|苏合香|竹沥|马勃|茯苓|云苓|猪苓|雷丸/, 'sample'],
    [/五味|枣|枸杞|山楂|乌梅|瓜|木瓜|果|栀子|佛手|连翘|山茱萸|枳|椒|草豆蔻|吴茱萸|蔓荆|牛蒡|砂仁|金樱子/, 'berry'],
    [/子|仁|豆|芽|谷|麦|茴香|胖大海|海金沙/, 'seed'],
    [/枝|梗|皮|藤|麻黄|木通|通草|木贼|桂|黄柏|杜仲|厚朴|檀香|竹茹|灯心草|大血藤|刺|寄生/, 'twig'],
    [/参|芪|耆|归|根|姜|芍|草$|地黄|术|芎|穹|芩|连|半夏|川贝|浙贝|天麻|苓|丹|冬|泻|葛|蒡|芷|牛膝|升麻|黄精|百合|防风|川乌|附子|三七|柴胡|知母|山药|桔梗|玄胡|延胡|元胡|独活|羌活|秦艽|香附|白及|郁金|莪术|三棱|白前|前胡|首乌|菖蒲|龙胆|细辛|紫草|远志|柴胡|骨碎补|续断/, 'root'],
  ];
  const devices = [
    [/OCT|PET-CT/, 'scanner'], [/超声心动图|B 超|彩超/, 'ultrasound'],
    [/X 光|^DR$|乳腺钼靶/, 'film'], [/血管钳|持针器|钳/, 'clamp'],
    [/缝合针|缝合线/, 'suture'], [/取物袋|引流球/, 'bag'], [/钢板/, 'plate'],
    [/输液架/, 'stand'], [/体重秤|轮椅秤/, 'scale'], [/床头呼叫|动态血压/, 'monitor'],
    [/注射泵|血泵|透析器|血透机|腹透机/, 'pump'],
    [/夹|镊/, 'forceps'], [/标本架/, 'tray'], [/转运箱|层流罩|锐器盒/, 'cabinet'],
    [/CT|MRI|SPECT|骨密度|核磁/, 'scanner'], [/内窥|胃镜|肠镜|腔镜|支气管镜|关节镜|膀胱镜|胆道镜|喉镜|镜$/, 'scope'],
    [/刀|刮匙|剥离器|骨锯|骨钻|压舌板/, 'blade'], [/针|注射器|穿刺/, 'needle'],
    [/剪|钳|开口器/, 'scissors'], [/镊|拉钩|牵开|夹/, 'forceps'], [/管|吸引|缝合线|圈套/, 'tube'],
    [/碗|盘|槽|池|压肠板/, 'tray'], [/床|手术台|担架/, 'bed'], [/轮椅/, 'chair'],
    [/车|架/, 'cart'], [/灯|吊塔/, 'light'], [/泵|透析|透机|呼吸机|麻醉机|CRRT|雾化|制氧/, 'pump'],
    [/箱|柜|桶|干燥|消毒|灭菌|保温|净化器|工作台/, 'cabinet'],
    [/超|图|监测|监护|仪|检查|照相|听力|OCT|DR|X 光|DSA|除颤|呼叫|乳腺/, 'monitor'],
  ];
  function medical(a) {
    const herb = a.cat.startsWith('tcm');
    const match = (herb ? herbs : devices).find(([pattern]) => pattern.test(a.zh));
    const kind = match ? match[1] : 'sample';
    const picture = forms[kind];
    const drawing = kind === 'flower' || kind === 'seed' ? '<g transform="translate(8 -2) scale(.84)">' + picture + '</g>' : picture;
    const size = Math.min(15, Math.floor(96 / a.zh.length));
    a.symbol = true;
    return drawing + '<text x="50" y="94" text-anchor="middle" font-family="Arial,sans-serif" font-size="' +
      size + '" fill="currentColor">' + esc(a.zh) + '</text>';
  }
  // 与图元的 fill / stroke 保持同源，预览和导出共用一套绘制逻辑。
  // 科研淡彩版。分层路径可随画布缩放，用户自选颜色时交回通用双色绘制。
  const art = {};
  function plate(ids, ink, body) {
    const drawing = '<g stroke="' + ink + '" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round" fill="none">' + body + '</g>';
    for (const id of ids.split(' ')) art['aig_schematic_' + id] = drawing;
  }
  const area = (color, d) => '<path fill="' + color + '" d="' + d + '"/>';
  const tint = (color, d) => '<path stroke="none" fill="' + color + '" d="' + d + '"/>';
  const trace = (color, width, d) => '<path stroke="' + color + '" stroke-width="' + width + '" d="' + d + '"/>';
  const oval = (color, x, y, rx, ry = rx) => '<ellipse fill="' + color + '" cx="' + x + '" cy="' + y + '" rx="' + rx + '" ry="' + ry + '"/>';
  const specks = (color, pts) => '<g stroke="none">' + pts.map(([x,y,r]) => oval(color,x,y,r)).join('') + '</g>';
  const glint = d => trace('#fff', 2.5, d);
  const chromatin = area('#ae92d4','M27 47C26 26 51 19 68 34C84 49 68 74 49 72Q28 70 27 47Z') +
    tint('#9075bc','M29 55Q50 79 69 43Q74 63 54 70Q35 74 29 55') +
    oval('#7356a3',55,44,8) + specks('#e3d5f1',[[39,40,4],[43,57,2],[53,42,2],[60,59,3]]) +
    trace('#ecddfa',2,'M32 44Q34 33 45 31');
  const granules = specks('#7197bf',[[24,50,2],[34,23,2.4],[52,18,1.5],[67,25,2],[81,43,2.4],
    [74,65,1.5],[66,77,3],[53,81,1.8],[32,74,2],[24,62,2.4],[76,32,1.5],[18,43,1.5]]);
  const crista = area('#f6ab70','M7 49C10 21 36 12 57 26C77 38 97 40 93 59C91 81 63 86 44 74C26 63 4 76 7 49Z') +
    area('#ffe5ad','M13 49C15 27 34 20 53 31Q64 38 79 43C96 49 86 78 62 74C46 71 44 62 27 63Q11 63 13 49Z') +
    trace('#c86b4e',3.6,'M19 48Q22 30 27 36L30 53Q33 60 36 52L38 35Q41 25 45 38L47 55Q48 67 53 56L56 44Q61 37 62 49L62 63Q65 72 70 62L74 51Q78 45 80 57') +
    glint('M17 30Q28 19 42 24M71 39L79 42');
  plate('mitochondrion x_subcell_mitochondrion x2_topic_mitochondria', '#a75243', turn(-24,crista));
  plate('nucleus','#75529d',oval('#e7dcf4',50,50,41) + oval('#cebae9',50,50,35) +
    group(14,i=>turn(i*360/14,oval('#835bb9',50,12,3,2))) + chromatin);
  plate('cell_generic','#526a9c',area('#b4def1','M6 53C3 27 24 9 49 9C83 7 98 35 92 61S60 95 40 90Q9 84 6 53Z') +
    tint('#86bcde','M9 63Q58 103 91 41C99 79 65 96 36 88Q16 82 9 63') + granules + chromatin +
    '<g transform="translate(5 47) scale(.32) rotate(50 50 50)">' + crista + '</g>' +
    '<g transform="translate(57 9) scale(.33)">' + crista + '</g>' +
    glint('M12 40Q17 20 42 15') + trace('#498dad',2,'M57 78Q77 71 78 53M64 80Q84 71 83 56'));
  const disc = area('#e87377','M7 43C9 15 87 5 93 44L92 56C86 86 16 92 7 57Z') +
    oval('#f59594',50,43,43,26) + oval('#d96271',50,43,25,12) +
    tint('#ffd1ba','M27 45Q53 32 73 44Q62 61 36 52Q29 50 27 45') + glint('M16 37Q23 25 41 24M45 23H50');
  plate('rbc x_celltype_blood','#ad435a',turn(-21,disc));
  const immuneCell = (surface, core, base, edge) => surface + oval(base,50,50,38) +
    tint(edge,'M13 56C34 89 77 68 86 40Q94 71 61 86Q24 94 13 56') + granules + core + glint('M18 42Q21 26 38 20');
  plate('x_celltype_tcell','#446e9d',immuneCell(group(14,i=>turn(i*360/14,area('#8ac5de','M47 14V6H53V14Z'))),
    oval('#75a7db',50,50,26) + oval('#6086c8',56,48,8), '#cfebf5','#9bd1e8'));
  plate('x_celltype_bcell','#407e7d',immuneCell(group(12,i=>turn(i*30,trace('#398179',2.3,'M50 13V7L45 3M50 7L55 3'))),
    oval('#77bb9d',51,49,26) + oval('#56a488',55,46,8), '#cfefda','#9cd7bc'));
  plate('x_celltype_immune x_celltype_nkcell','#66548d',immuneCell('',chromatin,'#e5ddf6','#beb5df'));
  plate('x_celltype_neutrophil','#695183',immuneCell('',trace('#8c72a6',6,'M32 42L57 33L61 62') +
    oval('#a183be',32,45,11,15) + oval('#9772b6',57,33,13,10) + oval('#9f79b6',55,62,15,11),'#f1dcec','#dfb9d4'));
  plate('x_celltype_macrophage','#586c9c',area('#a6d9df','M8 40Q2 24 17 26Q28 27 26 15Q28 4 40 12Q50 18 60 8Q70 2 72 19Q76 28 89 23Q99 25 90 38Q81 48 93 57Q102 71 82 71Q71 72 70 86Q63 96 49 85Q43 80 30 90Q17 97 19 77Q21 68 9 66Q0 61 10 53Q18 47 8 40Z') +
    granules + area('#ab90cc','M31 61C16 40 45 17 65 34Q79 47 64 52C45 47 55 69 43 69Q36 70 31 61Z') +
    oval('#f8bb89',66,65,8) + oval('#ffda9b',23,34,5) + glint('M34 37Q43 29 52 32'));
  plate('x_celltype_neuron','#356998',trace('#537ea1',2,'M9 12L24 28L35 46L16 65L7 66M15 78L16 65M24 28L7 31M31 44L42 19L56 9M42 19L40 6M37 56L40 77L30 91M40 77L50 89M45 50Q60 34 77 56L89 66L95 62M89 66L91 81M77 56L89 44L89 34M89 44L97 45') +
    area('#8bd3da','M22 26Q32 46 42 22Q36 47 55 43Q38 49 40 70Q32 53 20 62Q32 48 11 47Q31 47 22 26') +
    oval('#668ec5',33,48,7) + trace('#df9e54',6,'M56 45L61 46M67 48L73 53M79 58L84 62'));
  const renal = area('#dd7778','M58 48C43 57 78 71 53 88C36 98 9 81 11 45S40 2 58 10C74 17 76 38 58 48Z') +
    area('#fac3a7','M52 43Q38 52 53 64Q67 80 46 84C9 86 7 12 49 15Q76 20 52 43Z') +
    tint('#be565e','M49 38L42 19Q59 15 62 27ZM40 41L24 30Q30 22 37 22ZM38 49L18 54Q16 44 20 36ZM39 56L27 74Q20 68 19 60ZM44 61L54 75Q44 83 33 77Z') +
    area('#fff0cb','M47 54L38 43L48 48L52 37L54 46Q63 43 63 52Q77 57 78 91H72Q71 61 56 58L44 66Z') +
    trace('#4d88ba',5,'M90 44Q66 42 55 53') + trace('#dc4d52',5,'M90 32Q72 28 53 46') +
    glint('M16 32Q20 17 36 12');
  plate('kidney x_anatomy_kidney','#9c494f',renal);
  const tuft = 'M85 21Q53 24 38 41C13 73 69 86 63 57C60 39 25 39 29 61S62 74 63 39C65 10 20 28 23 51S51 76 49 48Q48 34 63 35L93 39';
  plate('glomerulus','#a76061',area('#f4d7b4','M90 15Q76 22 65 17A39 39 0 1 0 69 77L90 90L96 79L77 64Q81 52 79 45L94 45Z') +
    oval('#fff3df',44,48,34) + trace('#a44e63',8,tuft) + trace('#f39b9a',4.6,tuft) +
    specks('#8c699e',[[29,34,3],[60,43,3],[33,65,3],[51,71,3]]) + glint('M31 25Q44 19 54 25'));
  const vessels = 'M8 40L26 45L44 53L67 43L93 44M44 53L54 72L76 88M55 73L47 83M36 49L24 61M61 47L76 58';
  plate('heart x_anatomy_heart','#9f4a56',area('#78afd1','M24 53L18 10L28 8L36 43Z') +
    area('#e58179','M34 47C26 15 41 7 62 13L75 29L70 57L56 44Q65 30 51 24Q39 26 47 46Z') +
    trace('#b94c56',6,'M44 15L40 6M53 13L54 5M63 18L69 9') +
    area('#91c6db','M41 47Q49 23 82 21L86 31Q66 33 62 47Z') +
    area('#ee9287','M13 40Q27 24 43 42Q65 25 79 40C95 56 82 94 66 93C14 78 5 56 13 40Z') +
    tint('#cc6170','M12 50Q41 87 82 65Q79 97 62 91Q12 71 12 50') +
    trace('#ad4855',2.3,vessels.replace('M8 40','M16 40').replace('93 44','79 44')) +
    trace('#ffd09f',1.6,'M19 44Q48 49 54 67L72 86M54 67L65 65') + glint('M53 41Q67 34 75 43'));
  const airway = 'M50 6V37L28 55L23 70M30 54L20 50M37 47L35 37M50 37L72 55L79 70M71 55L82 52M62 47V36M67 52L63 65';
  plate('x_anatomy_lung','#ad5a65',area('#f1a6a1','M43 33Q39 8 19 34Q4 55 7 82Q10 92 40 76Q45 70 43 33ZM57 33Q61 8 81 34Q96 55 93 82Q90 92 60 76Q55 70 57 33Z') +
    tint('#df7e86','M8 75Q34 69 43 51L41 74Q7 94 8 82ZM57 51Q69 70 92 75L92 83Q87 90 60 75Z') +
    trace('#5c819b',5,airway) + trace('#b6d7e2',2.6,airway) +
    trace('#62758a',1.5,'M46 11H54M46 17H54M46 23H54M46 29H54') + glint('M14 53Q19 32 30 28M70 28Q81 36 84 48'));
  const glass = '#dcecf3';
  const ticks = trace('#5f879c',1.4,'M66 32H74M69 39H74M66 46H74M69 53H74M66 60H74M69 67H74');
  plate('x_labobj_beaker','#63839b',area(glass,'M18 20L9 15Q26 8 75 13L81 18V81Q52 95 18 81Z') +
    tint('#87c9e3','M21 44H78V79Q51 91 21 79Z') + oval('#bcedf2',49.5,44,28.5,6) +
    trace('#729bb3',1.5,'M18 20Q58 27 81 18M21 79Q52 70 78 79') + ticks + glint('M26 28V74M31 28V48'));
  plate('flask x_labobj_flask','#63839b',area(glass,'M39 14V42L11 81Q7 92 50 92T89 81L61 42V14Z') +
    tint('#f9c562','M29 61H71L85 82Q49 94 15 82Z') + oval('#ffdf8d',50,61,21,4) +
    oval('#f2fafc',50,14,15,4) + glint('M45 24V44L22 77') +
    trace('#7395ab',1.5,'M55 28H61M55 37H61M58 47H64M63 54H69M70 67H78M74 74H82'));
  plate('tube flow_sample x_labobj_testtube','#567893',turn(18,area(glass,'M35 19V77A15 15 0 0 0 65 77V19Z') +
    tint('#e58781','M38 48H62V77A12 12 0 0 1 38 77Z') + oval('#f2b1a4',50,48,12,3) +
    area('#558bbc','M32 8Q50 4 68 8V22Q50 26 32 22Z') + oval('#9ac8e6',50,8,18,3) +
    group(7,i=>trace('#386788',1,'M'+(36+i*4.5)+' 13v7')) + glint('M42 30V73') +
    trace('#597f94',1.3,'M56 34H65M59 41H65M56 55H65M59 62H65M56 69H65')));
  plate('dish x_labobj_dish','#6185a1',area(glass,'M7 40V62A43 18 0 0 0 93 62V40Z') +
    oval('#a4c9dc',50,41,43,19) + oval('#ffd2b6',50,44,39,14) +
    specks('#db8570',[[27,43,4],[41,36,2],[56,50,4],[71,39,3],[35,51,2],[51,42,2]]) +
    glint('M13 61Q25 73 51 73'));
  plate('dna x_nucleic_dna','#2e6b8d',turn(30,
    group(15,i=>{const dx=19*Math.cos(i*Math.PI/7); return trace(i%2?'#70bcae':'#eba85e',3,'M'+(50-dx)+' '+(8+6*i)+'h'+2*dx);}) +
    trace('#407db1',6,'M31 8C31 26 69 30 69 50S31 72 31 92') + trace('#8080bd',6,'M69 8C69 26 31 30 31 50S69 72 69 92') +
    trace('#aacbe1',1.6,'M30 7Q30 17 45 25M69 51Q69 62 55 70')));
  plate('antibody x_protein_antibody','#4876a4',trace('#578dbb',11,'M43 87V56L17 22M57 87V56L83 22') +
    trace('#56b6ac',8,'M9 29L26 51M91 29L74 51') + trace('#ec9a6d',10,'M17 22L11 14M83 22L89 14') +
    trace('#305d81',2,'M39 70H61M38 54H62M22 40L28 35M78 40L72 35') + glint('M41 83V74M55 64V57L74 32'));
  const colors = [
    ['#175475', '#BCE2F6', '#489ED0'], ['#633F85', '#E3D4F5', '#AE83CE'],
    ['#125D5F', '#BAE9DA', '#44BAAA'], ['#873D52', '#F9D1D2', '#E47C80'],
    ['#86501D', '#FFE4B1', '#E9AA46'],
  ];
  const families = {cell: 1, celltype: 1, anatomy: 3, renal: 3, mol: 2, tcmherb: 2, lab: 0, flow: 0, ml: 0};
  const byId = new Map(DrawAssets.items.map(a => [a.id, a]));
  for (const a of DrawAssets.items) {
    if (a.style) continue;
    const body = visuals[a.id] || a.svg || medical(a);
    a.svg = body.replace(/url\(#arrow\)/g, 'url(#ar-act)');
    delete a.file;
  }
  for (const a of DrawAssets.items) {
    if (!a.style) continue;
    const base = byId.get(a.id.slice(('aig_' + a.style + '_').length));
    a.svg = base.svg;
    if (art[a.id]) a.featured = true;
    a.symbol = base.symbol;
    delete a.file;
  }
  DrawAssets.paint = function (a, fill, stroke) {
    const palette = colors[families[a.cat] ?? (a.cat.length % colors.length)];
    const custom = (fill && fill !== '#ffffff') || (stroke && stroke !== '#2b3245');
    if (!custom && art[a.id]) return art[a.id];
    const strong = a.style === 'contrast';
    const ink = custom ? (stroke || '#20354B') : strong ? '#142D46' : a.style ? palette[0] : '#263D56';
    const base = custom ? (fill || '#fff') : strong ? palette[2] : a.style ? palette[1] : '#fff';
    const inside = custom ? base : strong ? '#FFF2CC' : a.style ? palette[2] : '#E4ECF2';
    const width = strong ? 2.65 : a.style ? 2.1 : 1.85;
    return a.svg.replace(/class="([sfa])"([^>]*?)(?=\/?>)/g, (_, key, rest) => {
      const color = key === 's' ? 'none' : key === 'a' ? inside : base;
      // 保留原图局部线宽。重复属性会让独立 SVG（包括整个模板缩略图）解析失败。
      const attributes = rest.replace(/\s(?:fill|stroke)="[^"]*"/g, '');
      const defaults = { 'stroke-width': width, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' };
      const props = Object.entries(defaults).map(([name, value]) =>
        attributes.includes(name + '=') ? '' : ' ' + name + '="' + value + '"').join('');
      return 'fill="' + color + '" stroke="' + ink + '"' + props + attributes;
    }).replace(/currentColor/g, ink);
  };
})();
