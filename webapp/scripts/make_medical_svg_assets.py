"""批量生成 Figure 工作台 medical 矢量素材包。

输出：
  webapp/static/draw/medical/herbs/*.svg          275 味中药
  webapp/static/draw/medical/herb_alias/*.svg     平台常见别名 / 炮制品
  webapp/static/draw/medical/surgery/*.svg        手术器械
  webapp/static/draw/medical/equipment/*.svg      医院常见装备
  webapp/static/draw/medical/devices/*.svg        检查与诊断设备
  webapp/static/assets/draw_assets_medical.js     平台素材索引

每张 SVG 独立文件，统一 100x120 viewBox、深色线稿、中文 title + 可见文字标签。
图形为示意图标，不替代药材标本照片或器械产品图；用于流程图/课件/示意图排版。
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "webapp" / "static" / "draw" / "medical"
CATALOG = ROOT / "webapp" / "static" / "assets" / "draw_assets_medical.js"

INK = "#233249"
PAPER = "#F8FAFD"
ACCENT = "#2F6BFF"
SOFT = "#E8F0FF"

HERB_GROUPS: dict[str, list[str]] = {
    "解表药": ["麻黄", "桂枝", "紫苏叶", "紫苏梗", "生姜", "香薷", "荆芥", "防风", "羌活", "白芷",
             "细辛", "藁本", "苍耳子", "辛夷", "薄荷", "牛蒡子", "蝉蜕", "桑叶", "菊花", "蔓荆子",
             "柴胡", "升麻", "葛根", "淡豆豉", "大豆黄卷", "浮萍", "木贼", "葱白", "苦丁香", "鹅不食草"],
    "清热药": ["石膏", "知母", "芦根", "天花粉", "竹叶", "栀子", "夏枯草", "决明子", "黄芩", "黄连",
             "黄柏", "苦参", "龙胆", "秦皮", "白鲜皮", "金银花", "连翘", "蒲公英", "紫花地丁", "野菊花",
             "鱼腥草", "金荞麦", "大血藤", "败酱草", "射干", "山豆根", "马勃", "板蓝根", "青黛", "贯众",
             "生地黄", "玄参", "牡丹皮", "赤芍", "紫草", "水牛角", "青蒿", "地骨皮", "白薇", "银柴胡",
             "半枝莲", "白花蛇舌草", "山慈菇", "青葙子", "谷精草", "密蒙花"],
    "祛风湿药": ["独活", "威灵仙", "防己", "秦艽", "蕲蛇", "木瓜", "伸筋草", "海风藤", "络石藤", "鸡血藤",
               "桑寄生", "五加皮", "杜仲", "续断", "牛膝", "狗脊", "骨碎补", "补骨脂", "千年健", "雪莲花",
               "桑枝", "丝瓜络", "路路通"],
    "化湿药": ["苍术", "厚朴", "藿香", "佩兰", "砂仁", "豆蔻", "草豆蔻", "草果"],
    "利水渗湿药": ["茯苓", "猪苓", "泽泻", "薏苡仁", "车前子", "滑石", "木通", "通草", "瞿麦", "萹蓄",
                  "地肤子", "海金沙", "石韦", "冬葵子", "灯心草", "萆薢", "茵陈", "金钱草", "虎杖", "垂盆草"],
    "温里药": ["附子", "干姜", "肉桂", "吴茱萸", "花椒", "丁香", "小茴香", "高良姜", "胡椒", "荜茇",
               "大腹皮", "益智仁"],
    "理气药": ["陈皮", "青皮", "枳实", "枳壳", "木香", "香附", "川芎", "延胡索", "郁金", "姜黄",
               "乳香", "没药", "檀香", "砂仁", "佛手"],
    "消食药": ["山楂", "神曲", "麦芽", "谷芽", "莱菔子", "鸡内金", "乌梅", "鸡矢藤"],
    "驱虫药": ["使君子", "苦楝皮", "槟榔", "南瓜子", "鹤草芽", "雷丸", "鹤虱", "榧子"],
    "止血药": ["大蓟", "小蓟", "地榆", "槐花", "侧柏叶", "白茅根", "三七", "茜草", "蒲黄", "仙鹤草",
               "白及", "藕节", "艾叶", "炮姜", "灶心土"],
    "活血化瘀药": ["丹参", "红花", "桃仁", "益母草", "泽兰", "牛膝", "鸡血藤", "川芎", "延胡索", "郁金",
                 "姜黄", "三棱", "莪术", "水蛭", "虻虫", "土鳖虫", "桃仁", "乳香", "没药", "五灵脂",
                 "降香", "续断", "骨碎补", "血竭", "王不留行", "皂角刺"],
    "化痰止咳平喘药": ["半夏", "天南星", "胆南星", "白附子", "皂荚", "旋覆花", "白前", "前胡", "桔梗", "川贝母",
                    "浙贝母", "瓜蒌", "竹茹", "竹沥", "天竺黄", "杏仁", "紫苏子", "葶苈子", "枇杷叶", "桑白皮",
                    "胖大海", "海藻"],
    "安神药": ["朱砂", "磁石", "龙骨", "牡蛎", "酸枣仁", "柏子仁", "远志", "合欢皮"],
    "平肝息风药": ["石决明", "珍珠母", "赭石", "牛黄", "羚羊角", "钩藤", "天麻", "地龙", "全蝎", "蜈蚣"],
    "开窍药": ["麝香", "冰片", "苏合香", "石菖蒲", "安息香"],
    "补虚药": ["人参", "党参", "西洋参", "太子参", "黄芪", "白术", "山药", "甘草", "大枣", "蜂蜜",
             "鹿茸", "淫羊藿", "巴戟天", "仙茅", "肉苁蓉", "锁阳", "菟丝子", "沙苑子", "杜仲", "续断",
             "当归", "熟地黄", "白芍", "阿胶", "何首乌"],
    "收涩药": ["五味子", "乌梅", "山茱萸", "涩石子", "金樱子", "桑螵蛸"],
    "攻毒杀虫止痒药": ["雄黄", "硫黄", "蛇床子"],
}

# 平台里常见的别名、炮制品和古籍写法；与 275 味主表去重后单独成图。
HERB_ALIASES = [
    "炙甘草", "生甘草", "黄耆", "北五味子", "醋五味子", "辽五味", "法半夏", "姜半夏", "清半夏",
    "生地黄", "鲜地黄", "酒当归", "土白术", "焦白术", "炒白芍", "焦山楂", "煅龙骨", "煅牡蛎",
    "醋延胡索", "酒川芎", "制何首乌", "盐杜仲", "盐黄柏", "蜜麻黄", "炒杏仁", "燀苦杏仁",
    "川穹", "元胡", "云苓", "杭白菊", "广陈皮", "怀牛膝", "西砂仁", "紫丹参", "杭白芍",
]

SURGERY = [
    "手术刀", "手术剪", "血管钳", "止血钳", "持针器", "手术镊", "有齿镊", "无齿镊", "拉钩", "压肠板",
    "牵开器", "卵圆钳", "组织钳", "巾钳", "缝合针", "缝合线", "电刀笔", "电凝镊", "超声刀", "吻合器",
    "闭合器", "穿刺器", "气腹针", "腹腔镜", "胸腔镜", "关节镜", "膀胱镜", "宫腔镜", "胆道镜", "取石钳",
    "碎石钳", "骨折复位钳", "骨钻", "骨锯", "咬骨钳", "刮匙", "骨膜剥离器", "髓内钉", "钢板", "螺钉",
    "引流管", "负压引流球", "导尿管", "胃管", "气管插管", "喉镜", "开口器", "压舌板", "吸引器头", "吸引管",
    "活检钳", "圈套器", "取物袋", "注射器", "穿刺针", "套管针", "皮肤缝合器", "敷料镊", "换药碗", "弯盘",
]

EQUIPMENT = [
    "病床", "手术台", "无影灯", "吊塔", "麻醉机", "呼吸机", "监护仪", "除颤仪", "输液泵", "注射泵",
    "血透机", "透析器", "血泵", "CRRT 机", "腹透机", "雾化器", "制氧机", "中心供氧终端", "负压吸引装置",
    "冷藏冰箱", "低温冰箱", "培养箱", "干燥箱", "高压灭菌器", "清洗消毒机", "酶洗槽", "灭菌锅", "生物安全柜",
    "超净工作台", "层流罩", "转运床", "轮椅", "担架车", "输液架", "治疗车", "抢救车", "麻醉车", "器械车",
    "污物桶", "锐器盒", "医疗废物桶", "洗手池", "感应水龙头", "消毒灯", "空气净化器", "呼叫器", "床头呼叫按钮",
    "医用推车", "标本架", "病历夹", "轮椅秤", "体重秤", "身高计", "保温箱", "标本转运箱",
]

DEVICES = [
    "CT", "MRI", "X 光机", "DR", "心电图", "超声心动图", "望诊仪", "脉诊仪", "四诊仪", "B 超",
    "彩超", "内窥镜", "胃镜", "肠镜", "支气管镜", "PET-CT", "SPECT", "DSA", "乳腺钼靶", "骨密度仪",
    "肺功能仪", "动态心电图", "动态血压", "睡眠监测仪", "脑电图", "肌电图", "眼底照相机", "OCT", "裂隙灯", "听力计",
]


def slug(text: str) -> str:
    s = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "_", text).strip("_")
    digest = hashlib.md5(text.encode("utf-8")).hexdigest()[:6]
    return (s or "item") + "_" + digest


def esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def art_variant(seed: int, kind: str) -> str:
    """同一套线稿语言下按 kind 与哈希变化，避免 275 张完全一样。"""
    if kind == "herb":
        forms = [
            # 叶
            '<path d="M50 16 C72 22 80 42 66 62 C58 74 44 74 36 62 C22 42 30 22 50 16 Z"/>'
            '<path d="M50 20 V68 M50 42 L34 32 M50 50 L68 36"/>',
            # 根
            '<path d="M50 14 V36 M50 36 C38 46 34 62 38 82 M50 36 C62 46 66 62 62 82 M50 42 V92"/>'
            '<path d="M38 82 L30 92 M62 82 L70 92 M44 60 L36 66 M56 60 L64 66"/>',
            # 花
            '<circle cx="50" cy="44" r="10"/><circle cx="50" cy="26" r="9"/>'
            '<circle cx="68" cy="44" r="9"/><circle cx="50" cy="62" r="9"/>'
            '<circle cx="32" cy="44" r="9"/><path d="M50 72 V96 M50 84 L36 76 M50 88 L66 80"/>',
            # 种子 / 果实
            '<ellipse cx="50" cy="50" rx="27" ry="32"/><path d="M50 18 V82 M28 42 Q50 56 72 42 M30 60 Q50 74 70 60"/>',
            # 矿物 / 贝壳
            '<path d="M22 68 L36 32 L62 24 L82 52 L70 80 L34 84 Z"/><path d="M36 32 L52 56 L82 52 M52 56 L34 84 M52 56 L70 80"/>',
        ]
        return forms[seed % len(forms)]
    if kind == "surgery":
        forms = [
            '<path d="M18 78 L70 26 L82 22 L78 34 L26 86 Z"/><path d="M18 78 L28 88"/>',
            '<path d="M14 30 L74 76 M14 76 L74 30"/><circle cx="84" cy="22" r="8"/><circle cx="84" cy="84" r="8"/>',
            '<path d="M50 12 V64 M50 64 L38 88 M50 64 L62 88"/><path d="M44 18 H56 M44 28 H56"/>',
            '<path d="M20 24 H80 V70 Q80 84 50 84 Q20 84 20 70 Z"/><path d="M20 40 H80"/>',
            '<path d="M24 26 L70 26 L80 40 L70 54 H34 L24 40 Z"/><path d="M50 54 V86 M40 86 H60"/>',
        ]
        return forms[seed % len(forms)]
    if kind == "equipment":
        forms = [
            '<rect x="18" y="26" width="64" height="54" rx="6"/><path d="M28 40 H72 M28 54 H60 M28 68 H52"/><circle cx="74" cy="74" r="4"/>',
            '<path d="M16 80 H84 M24 80 V34 H76 V80"/><path d="M34 34 V20 H66 V34 M34 50 H66 M34 64 H56"/>',
            '<ellipse cx="50" cy="34" rx="30" ry="12"/><path d="M20 34 V70 Q20 84 50 84 Q80 84 80 70 V34 M30 54 H70"/>',
            '<rect x="14" y="28" width="72" height="46" rx="8"/><path d="M24 42 H54 M24 56 H44"/><circle cx="70" cy="56" r="8"/>',
        ]
        return forms[seed % len(forms)]
    forms = [
        '<rect x="12" y="22" width="76" height="56" rx="8"/><circle cx="50" cy="50" r="20"/>'
        '<path d="M50 22 V30 M50 70 V78 M12 50 H20 M80 50 H88"/>',
        '<rect x="16" y="18" width="68" height="64" rx="6"/><path d="M26 34 H74 M26 50 H62 M26 66 H52"/>'
        '<path d="M58 34 Q70 44 74 66"/>',
        '<path d="M14 74 Q34 24 50 52 T86 38"/><path d="M14 82 H86 M14 82 V18"/>',
        '<rect x="14" y="30" width="72" height="48" rx="10"/><path d="M24 46 H76 M24 60 H58"/>'
        '<circle cx="70" cy="64" r="5"/>',
    ]
    return forms[seed % len(forms)]


def svg_doc(name: str, category: str, kind: str, filename: str) -> str:
    seed = int(hashlib.md5((name + category).encode("utf-8")).hexdigest()[:8], 16)
    art = art_variant(seed, kind)
    label = esc(name)
    cat = esc(category)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 120" width="100" height="120" role="img" aria-label="{label}">
  <title>{label} · {cat}</title>
  <desc>Figure 工作台矢量素材：{label}，分类 {cat}。可编辑线稿，用于科研示意图。</desc>
  <rect x="1" y="1" width="98" height="96" rx="10" fill="{PAPER}" stroke="#D7E1EE" stroke-width="1.2"/>
  <g transform="translate(0,6)" fill="none" stroke="{INK}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    {art}
  </g>
  <text x="50" y="112" text-anchor="middle" font-family="Microsoft YaHei,SimHei,Arial,sans-serif" font-size="10" fill="{INK}">{label}</text>
</svg>
'''


def write_one(name: str, category: str, kind: str, sub: str, prefix: str, rows: list[dict]) -> None:
    path = OUT / sub / (slug(name) + ".svg")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg_doc(name, category, kind, path.name), encoding="utf-8")
    rows.append({
        "id": prefix + slug(name),
        "cat": {"herb": "tcmherb", "alias": "tcmalias", "surgery": "surgery",
                "equipment": "hospgear", "device": "diagdevice"}[kind],
        "zh": name,
        "en": name,
        "tags": category + " " + name,
        "file": "draw/medical/" + sub + "/" + path.name,
    })


def main() -> None:
    rows: list[dict] = []
    seen: set[str] = set()

    herbs = [n for group in HERB_GROUPS.values() for n in group]
    unique: list[str] = []
    for n in herbs:
        if n not in seen:
            seen.add(n)
            unique.append(n)
    if len(unique) != 275:
        raise SystemExit(f"275 味清单核对失败：去重后 {len(unique)} 味")

    herb_cat: dict[str, str] = {}
    for group, names in HERB_GROUPS.items():
        for n in names:
            herb_cat.setdefault(n, group)
    for n in unique:
        write_one(n, herb_cat[n], "herb", "herbs", "medh_", rows)
    for n in HERB_ALIASES:
        write_one(n, "中药别名与炮制品", "alias", "herb_alias", "meda_", rows)
    for n in SURGERY:
        write_one(n, "手术器械", "surgery", "surgery", "meds_", rows)
    for n in EQUIPMENT:
        write_one(n, "医院装备", "equipment", "equipment", "mede_", rows)
    for n in DEVICES:
        write_one(n, "检查与诊断设备", "device", "devices", "medd_", rows)

    cats = [
        {"id": "tcmherb", "zh": "中药 · 275 味"},
        {"id": "tcmalias", "zh": "中药别名与炮制品"},
        {"id": "surgery", "zh": "手术器械"},
        {"id": "hospgear", "zh": "医院常见装备"},
        {"id": "diagdevice", "zh": "检查与诊断设备"},
    ]
    body = (
        "/* 自动生成，请勿手改：运行 webapp/scripts/make_medical_svg_assets.py 重建。\n"
        f" * 共 {len(rows)} 个单文件 SVG，每张图带中文 title 与可见标签。 */\n"
        "(function(){\n"
        "  if (typeof DrawAssets === 'undefined') return;\n"
        "  var ids = {}; DrawAssets.items.forEach(function(a){ ids[a.id] = 1; });\n"
        "  var cats = " + repr(cats).replace("'", '"') + ";\n"
        "  var known = {}; DrawAssets.cats.forEach(function(c){ known[c.id] = 1; });\n"
        "  cats.forEach(function(c){ if (!known[c.id]) { DrawAssets.cats.push(c); known[c.id] = 1; } });\n"
        "  var rows = " + repr(rows).replace("'", '"') + ";\n"
        "  rows.forEach(function(a){ if (!ids[a.id]) { DrawAssets.items.push(a); ids[a.id] = 1; } });\n"
        "  DrawAssets.medical = { items: rows.length };\n"
        "})();\n"
    )
    CATALOG.write_text(body, encoding="utf-8")
    print(f" herbs={len(unique)} aliases={len(HERB_ALIASES)} surgery={len(SURGERY)} "
          f"equipment={len(EQUIPMENT)} devices={len(DEVICES)} total={len(rows)}")
    print(f" catalog={CATALOG}")


if __name__ == "__main__":
    main()
