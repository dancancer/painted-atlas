"""挑出地图上要标的城市和城镇，写成 assets/cities.json。要在 macOS 上运行，繁体转简体用的是系统自带的功能。

    python3 tools/cities.py                  # 改了同目录的表格以后重新生成
    python3 tools/cities.py cities500.txt    # 换用新下载的 GeoNames，同时更新 geonames.tsv.gz

地方有三个来源，前面的优先：
1. places.json.gz（0.3 MB）：Natural Earth v5.1.2 里十万人以上的城市。文件由松鸦的 tools/places/build.py 生成，归属已按中国的口径整理，这里只留下地名、城市点和有争议地方的范围；
2. places.tsv：中国的县市区，以及国内外有名的小地方；
3. geonames.tsv.gz（1.3 MB）：GeoNames 里国外有名的，以及一片地方里比较大的，中文名不对的写在 names.tsv 里改。它是从 2026-06-16 的 cities500.txt（https://download.geonames.org/export/dump/，CC BY 4.0）里挑出的用得上的行，
   GeoNames 不保留旧版，换用新下载的会多少有些出入。

每条是 [经度, 纬度, 分量, 中文, 英文]，没有中文名的只写一个原文名字。分量决定放大到第几级出现（对照表是 src/room.ts 里的 STEPS），也决定谁先占位置，从大到小排。
分量先按人口（万）算，后两种来源最多 29，再把一些地方提前：
- 有名的地方和省会、高原和西北的地级市，写在 famous.txt 里；各国首都至少第 4 级；
- 四周空着的，提前一两级出现，免得一整屏没有几个名字。
分量是 0 的不写出来。归属有争议的地方不标，已经标了的也不提前；地图上也不写国家名。
"""
import difflib
import gzip
import json
import math
import re
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from itertools import accumulate, pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

LEAST = 100_000
# 原始数据里这几处只有大片范围，没有城市点。香港写得比深圳大一点，第 4 级只放得下一个时先写香港
ADDED = [(114.17, 22.30, 7_600_000, "香港", "Hong Kong"), (113.55, 22.19, 680_000, "澳门", "Macau"), (121.54, 25.04, 6_600_000, "台北", "Taipei"),
         (120.67, 24.15, 2_800_000, "台中", "Taichung"), (120.31, 22.63, 2_700_000, "高雄", "Kaohsiung")]
# 原始数据里位置错了的，整条不要：都是和别处大城市重名的小地方，人口却照着大城市写
WRONG = {(-51.22, 3.22), (-60.27, -6.98), (-63.04, -7.46), (77.52, 67.75), (91.23, 64.48), (46.76, 23.49)}
# 原始数据里点到了邻近的另一座城上，或者偏了十几公里（位置取自 GeoNames）
MOVED = {"侯马": (111.36, 35.61), "茂名": (110.92, 21.66), "石嘴山": (106.39, 38.98), "天水": (105.74, 34.58), "新乡": (113.88, 35.30), "双鸭山": (131.13, 46.68),
         "铜川": (108.95, 34.90), "鹤壁": (114.29, 35.73), "玉门": (97.20, 40.28), "涿州": (116.00, 39.48), "徐州": (117.20, 34.26)}
# 原始数据把整个地级市、整片都市圈的人口算给了一座小城，它会压过旁边更有名的；反过来首都要压过旁边的大城，苏州和慕尼黑写少了，第 4 级会被旁边的挤掉
PEOPLE = {"苏州": 360, "河池": 33, "漳州": 60, "湘潭": 96, "葫芦岛": 60, "南充": 120, "枣庄": 90, "宿州": 90, "沭阳": 29, "天门": 30, "仙桃": 40, "万州": 80, "内江": 70, "泸州": 100, "遂宁": 70,
          "六安": 90, "茂名": 90, "信阳": 90, "赤峰": 60, "鸡西": 60, "淄博": 200, "诸城": 29, "新沂": 29, "莎车": 13, "兴义": 33, "凌源": 10, "富阳": 10, "伊春": 33, "沾益": 3, "昌平": 9,
          "涿州": 29, "瓦房店": 29, "陇西": 10, "玉门": 10, "惠山": 3, "海州": 3, "津市": 10, "庄河": 10, "枝城": 3, "汉沽": 6, "富拉尔基": 9, "宣化": 9,
          "阿马拉瓦蒂": 10, "尔湾": 26, "伯诺尼": 60, "赛杜": 5, "曼海姆": 31, "卡托维兹": 170, "伊卡雷": 46, "慕尼黑": 300, "阿伯塔巴德": 28, "伊斯兰堡": 190}

# 原始数据里译错、截断或只在台湾和香港用的译名，和改了名的；同名的写成“中文/英文”，英文也要改的写在斜线后面
RENAMED = {"赞克勒": "墨西拿", "波隆那": "博洛尼亚", "杜塞道夫": "杜塞尔多夫", "加地夫": "加的夫", "沙加缅度": "萨克拉门托", "奥克兰都会区": "奥克兰", "努尔苏丹": "阿斯塔纳/Astana",
           "仁川广域": "仁川", "大田广域": "大田", "光州广域": "光州", "蔚山广域": "蔚山", "南浦特别": "南浦", "开城特级": "开城", "顺化市社": "顺化", "山西市社": "山西", "吉州郡": "吉州",
           "思茅": "普洱/Pu'er", "临川": "抚州/Fuzhou", "榆次": "晋中/Jinzhong", "椒江区": "台州/Taizhou", "海拉尔": "呼伦贝尔/Hulunbuir", "集宁": "乌兰察布/Ulanqab",
           "圣地牙哥": "圣地亚哥", "圣荷西": "圣何塞", "瓜地马拉": "危地马拉城", "伊莉莎白港": "伊丽莎白港", "奥克拉荷马": "俄克拉何马城", "维珍尼亚海滩": "弗吉尼亚海滩", "圣彼德斯堡": "圣彼得斯堡",
           "哈密尔顿": "汉密尔顿", "京斯敦": "金斯敦", "宿雾": "宿务", "瓦兰希": "瓦拉纳西/Varanasi", "乔治/George Town": "槟城", "阿么达巴德": "艾哈迈达巴德", "奈比多": "内比都", "描戈律": "巴科洛德",
           "三投斯将军": "桑托斯将军城", "吉佳利": "基加利", "摩加迪休": "摩加迪沙", "戈奇": "科钦", "西菈子": "设拉子", "奥郎加巴德": "奥兰加巴德", "莱科特": "拉杰果德", "皮文迪": "比万迪", "萨兰姆": "塞勒姆",
           "圣马刁": "圣马特奥", "梅尔辛": "梅尔辛/Mersin", "克赖斯特彻奇": "基督城", "巴夫那加尔": "包纳加尔", "特拉斯卡拉联邦": "特拉斯卡拉", "荣/Vinh": "荣市", "德罕": "达勒姆", "纽华克": "纽瓦克",
           "塞康第─塔科拉迪": "塞康第", "奥士廷": "奥尔什丁", "小岩城": "小石城", "波启浦夕": "波基普西", "苏瀑": "苏福尔斯", "瓦拉达里斯州长": "瓦拉达里斯州长城", "圣斐利-银港": "普拉塔港", "古尔代盖": "赫尔格达",
           "安条克": "安塔基亚", "库斯塔奈": "库斯塔奈/Kostanay", "下瓦尔托夫斯克": "下瓦尔托夫斯克/Nizhnevartovsk", "班加西": "班加西/Benghazi", "邬阇衍那": "乌贾因", "姜": "章格", "韦利亚镇": "维拉韦利亚", "五山城": "皮亚季戈尔斯克",
           "春山/Spring Hill": "斯普林希尔", "十月镇": "奥克佳布里斯基", "伊瓜拉德拉独立镇": "伊瓜拉", "沙沙山": "沙舍梅内", "博克拉": "博卡拉", "沙阿礼萨": "沙赫雷扎/Shahreza", "谢胡布林专区": "谢胡布拉/Sheikhupura", "任抹县": "任抹", "杰马勒布尔县": "贾马勒布尔", "巴布纳县": "巴布纳", "卑谬镇": "卑谬",
           "麦尔兹堡": "迈尔斯堡", "匹尔斯堡": "皮尔斯堡", "哈尔婷": "河静", "大田/Okara": "奥卡拉", "圣路易/San Luis": "圣路易斯", "瓦西瓦": "瓦希阿瓦", "马拉迪": "马拉迪/Maradi", "美因河畔法兰克福": "法兰克福",
           "华盛顿哥伦比亚特区": "华盛顿/Washington, D.C.", "胡志明": "胡志明市", "欧文/Irvine": "尔湾", "德拉·伊斯·梅尔汗": "德拉伊斯梅尔汗", "东方/Ciudad del Este": "东方市", "琅勃拉邦": "琅勃拉邦/Luang Prabang",
           "巴色": "巴色/Pakse", "利马索尔": "利马索尔/Limassol", "伊拉克利翁": "伊拉克利翁/Heraklion", "比尔森": "比尔森/Plzeň", "塞得港": "塞得港/Port Said", "哥本哈根": "哥本哈根/Copenhagen", "利雅德": "利雅得", "卡塔纳": "卡塔尼亚", "谢尔吉耶夫镇": "谢尔吉耶夫波萨德", "培亚": "普拉亚",
           "阿瑜陀耶": "大城", "堪察加彼得巴甫洛夫斯克": "堪察加彼得罗巴甫洛夫斯克", "圣克里斯托瓦尔-德拉斯卡萨斯": "圣克里斯托瓦尔",
           "吉布地": "吉布提", "嘉柏隆里": "哈博罗内", "三兰港": "达累斯萨拉姆", "加萨": "加沙", "希伯仑": "希伯伦", "艾尔帕索": "埃尔帕索", "纳格普尔": "那格浦尔", "因多尔": "印多尔", "科伊巴拓雷": "哥印拜陀",
           "科兹科德": "科泽科德", "诗法摩嘎": "希莫加", "基隆拿": "基洛纳", "基秦拿": "基奇纳", "普若佛": "普罗沃", "由提卡": "尤蒂卡", "木尔西亚": "穆尔西亚", "苏齐化": "苏恰瓦",
           "古巴尔嘎": "古尔伯加", "拓图昆迪": "杜蒂戈林", "斯希隆格": "西隆", "斯哈赫贾汉普尔": "沙贾汉布尔", "拉贾赫穆恩德尔伊": "拉贾蒙德里", "霍诗雅普尔": "霍希亚布尔", "菲兹安纳嘎兰姆": "维济亚讷格勒姆", "贺斯佩特": "霍斯佩特",
           "楚达罗尔": "古德洛尔", "修查尔": "锡尔杰尔", "奥瓦": "阿尔瓦尔", "尼扎玛巴特": "尼扎马巴德", "嘎雅": "加雅", "密札浦": "米尔扎布尔", "提鲁凡纳马拉": "蒂鲁文纳默莱", "铁尔米兹": "铁尔梅兹",
           "帕嘎蒂安": "帕加迪安"}

# 国人常去的国家，标得密一些
CLOSER = {"JP", "KR", "IT", "CH", "FR", "ES", "AT", "NZ", "IS"}
# 首府只是小镇，旁边又有更该标的，不跟着各国首都提前
MINOR = {"AI", "AX", "BL", "BQ", "CX", "GG", "IM", "JE", "LI", "MF", "SX"}

# 有争议的地方。附带的地名数据里没写国家的区域已经算在内，这里是另外的：GeoNames 的国家或省代码，那份数据里的区域名，手画的范围（GeoNames 的国家，西、南、东、北）
DISPUTED_CODES = {"EH", "XK", "PS", "FK", "GS", "GI", "YT", "IO", "IL.WE", "IN.30", "IN.12", "IN.41", "PK.06", "PK.07", "UA.05", "UA.08", "UA.11", "UA.14", "UA.20", "UA.26",
                  "GE.02", "MD.58", "MD.62", "ES.CE", "ES.ML", "GY.10", "GY.11", "GY.16", "GY.17", "GY.19"}
DISPUTED_AREAS = {"钓鱼岛", "三沙市", "东沙群岛", "加沙省", "约旦河西岸", "联合国脱离接触观察员部队"}
DISPUTED_BOXES = [("GE", 43.5, 42.08, 44.3, 42.75), ("GE", 44.3, 42.08, 44.6, 42.3), ("UA", 36.8, 50.2, 37.4, 50.45), ("UA", 37.4, 48.9, 38.6, 50.3), ("MA", -18, 20, -8.6, 27.68), ("IN", 95.3, 27.75, 97, 28.5),
                  ("AZ", 46, 39, 47.2, 40.36), ("IL", 34.97, 31.8, 35.06, 31.95), ("IL", 35.6, 32.7, 35.95, 33.4), ("LB", 35.6, 33.2, 35.95, 33.3), ("SY", 35.6, 32.7, 35.95, 33.4),
                  ("RU", 145, 43, 149.5, 46.5), ("EG", 34, 21.9, 37.5, 23.3), ("SD", 27.8, 9.3, 29, 10.2), ("SS", 27.8, 9.3, 29, 10.2), ("ER", 37.6, 14.5, 38, 14.9), ("IR", 54.8, 25.8, 55.4, 26.4),
                  ("ES", -7.25, 38.55, -7, 38.8)]

# 系统的繁简转换漏掉的，多半是译名里的
TRADITIONAL = str.maketrans(
    "亞佈來倫傑儂兒內凱別劍勞區喬國圖夢奧孫實寧寬將專岡島峽崑庫廣彥徹恆愛憲懷戶揚曉會東棟楨極樂樓橋檳欽歐歷溫漢澤濟濱灘灣烏熱爾瑪環瓊當盧碼窩約納紐紹統綏綠維緬縣總羅義聖聯興舊茲華萊萬葉蓋薩藍蘇蘭蘿裏訥誇誕諫諾謝讓豐貝貢費賈賓賽贊車軍農連達邁邊鄧錫鎮長門開關陽雙霧靈韋順頓領馬魚魯鮑鮭鷹麗麥麼黃齊龍龐巿玆掦",
    "亚布来伦杰侬儿内凯别剑劳区乔国图梦奥孙实宁宽将专冈岛峡昆库广彦彻恒爱宪怀户扬晓会东栋桢极乐楼桥槟钦欧历温汉泽济滨滩湾乌热尔玛环琼当卢码窝约纳纽绍统绥绿维缅县总罗义圣联兴旧兹华莱万叶盖萨蓝苏兰萝里讷夸诞谏诺谢让丰贝贡费贾宾赛赞车军农连达迈边邓锡镇长门开关阳双雾灵韦顺顿领马鱼鲁鲍鲑鹰丽麦么黄齐龙庞市兹扬")
# 日文汉字换成简体，系统的繁简转换不管这些
JAPANESE = str.maketrans("沢戸豊瀬塩郷黒広桜稲恵亀辺巣滝篠蔵児巻徳楽総渋竜軽氷脇気検栃舎騨縄荘舘県焼発覇満曽呉観鎌嶋諌姫竃帯歳増対穂渓渕摂斎両帰収苅仮労穏読駄壱売栄浜弁斉桧囲圏円駅塚薬芸讃沖焔倶桟壌",
                         "泽户丰濑盐乡黑广樱稻惠龟边巢泷筱藏儿卷德乐总涩龙轻冰胁气检枥舍驒绳庄馆县烧发霸满曾吴观镰岛谏姬灶带岁增对穗溪渊摄斋两归收刈假劳稳读驮一卖荣滨辩齐桧围圈圆驿冢药艺赞冲焰俱栈壤")


STROKES = str.maketrans({"đ": "d", "ð": "d", "ł": "l", "ø": "o", "ı": "i", "ħ": "h", "ß": "ss"})


def convert(texts: list[str], how: str) -> list[str]:
    script = """function run(a){ObjC.import("Foundation");return $.NSString.alloc.initWithUTF8String(a[0]).stringByApplyingTransformReverse(a[1],false).js}"""
    out = []
    for n in range(0, len(texts), 4000):
        got = subprocess.run(["osascript", "-l", "JavaScript", "-e", script, "\n".join(texts[n:n + 4000]), how], capture_output=True, text=True, check=True).stdout
        out += got.removesuffix("\n").split("\n")
    return out


def characters(texts: list[str], how: str) -> list[str]:
    # 大阪的“阪”不是“坂”的繁体
    return ["".join(a if a == "阪" else b for a, b in zip(old, new, strict=True)) for old, new in zip(texts, convert(texts, how), strict=True)]


def outline(flat: list[int]) -> list[tuple[int, int]]:
    """places.json.gz 里的范围：千分之一度，相邻两点只存差值。"""
    return list(zip(accumulate(flat[::2]), accumulate(flat[1::2]), strict=True))


def inside(x: float, y: float, ring: list) -> bool:
    hit = False
    for (ax, ay), (bx, by) in pairwise([ring[-1], *ring]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            hit = not hit
    return hit


def letters(name: str) -> str:
    return re.sub("[^a-z ]", "", unicodedata.normalize("NFD", name.lower().translate(STROKES)))


def plain(name: str) -> str:
    return letters(name).replace(" ", "")


def short(zh: str) -> str:
    """龙江镇 → 龙江，沭阳县 → 沭阳；两个字的（凤县、礼县）不动。"""
    return re.sub("(?<!景德)[市县区镇]$", "", zh) if len(zh) > 2 else zh


def chinese(name: str) -> str | None:
    """别名里的中文名：连字符统一，去掉“，密歇根州”“马里兰州”这类说明和日文的“ヶ”；不是中文的返回 None。"""
    name = re.sub("[，,(（、].*$", "", unicodedata.normalize("NFKC", name))
    name = re.sub("^[^-]{2,6}[州省](?=..)", "", re.sub(r"\s*[-–—‐─]\s*", "-", re.sub("[ヶケ]", "", name)))
    return name if re.fullmatch("[\u4e00-\u9fff]+([-·][\u4e00-\u9fff]+)*", name) and len(name) > 1 else None


def latin(name: str) -> str:
    """英文名去掉看不见的字符、多余的空格、括号里的说明、斜线和“ - ”后面的另一种写法，以及俄文、阿拉伯文转写时首尾的撇号。"""
    name = " ".join("".join(c for c in name.replace("i\u0307", "i") if unicodedata.category(c) != "Cf").split())
    return re.sub(r" \(.*\)$| ?/.*$| - .*$|^gorod ", "", name).replace("Ft. ", "Fort ").strip("‘’-").rstrip("'")


def better(zh: str, en: str, cc: str) -> tuple[str, str]:
    """中文去掉括号里的说明，换成简体。英文按通行的写法不带长音和下加点（Osaka、Colombo 一类），越南地名什么符号都不带；Zürich、São Paulo 照旧。"""
    marks = unicodedata.normalize("NFD", en.replace("Đ", "D").replace("đ", "d") if cc == "VN" else en)
    en = unicodedata.normalize("NFC", "".join(c for c in marks if not (unicodedata.combining(c) if cc == "VN" else c in "\u0304\u0306\u0323")))
    return re.sub(r"(?<=.)（[^）]*）$", "", zh).translate(TRADITIONAL), en


# 辅音大致归成六类，拿来比中文名的读音和原文像不像
SOUNDS = re.compile("(?P<S>sch|tch|[czs]h|[tcs]z|ts|dz|x|[cg](?=[eiy])|[jsz])|(?P<T>th|[dt])|(?P<P>ph|[pbfvw])|(?P<K>[ckghq]+)|(?P<L>[lr])|(?P<N>[mn]g?)")


def sounds(name: str) -> str:
    return re.sub(r"(.)\1+", r"\1", "".join(m.lastgroup for m in SOUNDS.finditer(letters(name))))


def alike(name: str, pinyin: str) -> float:
    return difflib.SequenceMatcher(None, sounds(name), sounds(re.sub(r"\by", "", pinyin.replace("q", "j")).replace("er", "r")), False).ratio()


class Shown:
    """已经选上的，按一度一格放，好找附近的。"""

    def __init__(self):
        self.rows, self.cells = [], defaultdict(list)

    def add(self, x, y, weight, zh, en):
        row = [x, y, weight, zh, en]
        self.rows.append(row)
        self.cells[int(x // 1), int(y // 1)].append(row)

    def near(self, x, y, km):
        squeeze, reach = max(0.05, math.cos(math.radians(y))), km / 111.2
        wide = int(reach / squeeze) + 1
        for i in range(int(x // 1) - wide, int(x // 1) + wide + 1):
            for j in range(int((y - reach) // 1), int((y + reach) // 1) + 1):
                for row in self.cells.get((i, j), ()):
                    if math.hypot((row[0] - x) * squeeze, row[1] - y) <= reach:
                        yield row


def lines(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]


# 日文假名、韩文、希伯来文、希腊文、泰文
SCRIPTS = [re.compile(f"[{r}]") for r in ("\u30a0-\u30ff", "\uac00-\ud7af", "\u0590-\u05ff", "\u0370-\u03ff", "\u0e00-\u0e7f")]


def trim(f: list[str]) -> list[str]:
    """GeoNames 的一行只留用得上的几列；别名只留中文的、字母不一样的，和上面几种文字各一个。"""
    seen, kept = {"", plain(f[2])}, []
    for o in f[3].split(","):
        new = {plain(o), *(s.pattern for s in SCRIPTS if s.search(o))} - seen
        if new or chinese(o):
            kept.append(o)
            seen |= new
    return ["", f[1], f[2], ",".join(kept), f[4], f[5], "", f[7], f[8], "", f[10], "", "", "", f[14]]


def rank(rows: list, capitals: list, touchy: Shown) -> None:
    """人口之外再看两件事，把一些地方提前：有没有名气，周围空不空。直接改分量并排好先后；有争议的地方一律不提前。"""
    steps = {int(z): int(n) for z, n in re.findall(r"\[(\d+), (\d+)\]", re.search("STEPS = (.*)", (ROOT / "src/room.ts").read_text(encoding="utf-8"))[1])}
    free, people = [r for r in rows if not next(touchy.near(r[0], r[1], 12), None)], {id(r): r[2] for r in rows}
    named, missing = defaultdict(list), []
    for r in free:
        named[r[3]].append(r)
    early = [(4, r) for x, y, same in capitals for r in free if abs(r[0] - x) < 0.4 and abs(r[1] - y) < 0.4 and plain(r[4]) in same]
    for line in lines(HERE / "famous.txt"):
        zoom, *places = line.split()
        for place in places:
            name, _, at = place.partition("@")
            x, y = map(float, at.split(",")) if at else (0, 0)
            found = max((r for r in named[name] if not at or abs(r[0] - x) < 0.5 and abs(r[1] - y) < 0.5), key=lambda r: people[id(r)], default=None)
            early.append((int(zoom), found)) if found else missing.append(place)
    if missing:
        sys.exit(f"famous.txt 里这些不在数据里：{missing}")
    for zoom, r in early:
        r[2] = max(r[2], steps[zoom])

    order = lambda r: (-r[2], -people[id(r)])
    for zoom in range(3, 9):
        # 四周 150 像素内一个名字都没有的，提前一两级出现
        size, cells = 512 * 2 ** zoom, defaultdict(list)
        for r in sorted(rows, key=order):
            x, y = size * (r[0] + 180) / 360, size * (0.5 - math.asinh(math.tan(math.radians(r[1]))) / 2 / math.pi)
            a, b = int(x // 150), int(y // 150)
            if r[2] < steps[zoom]:
                if r[2] < steps[zoom + 2] or r[3] == r[4] or next(touchy.near(r[0], r[1], 12), None) or any(math.dist(p, (x, y)) < 150 for i in (-1, 0, 1) for j in (-1, 0, 1) for p in cells[a + i, b + j]):
                    continue
                r[2] = steps[zoom]
            cells[a, b].append((x, y))
    rows.sort(key=order)


def main(source: Path | None) -> None:
    data = json.load(gzip.open(HERE / "places.json.gz"))
    names, areas = data["names"], data["areas"]
    zh = lambda i: names[i][0] if i >= 0 else None
    countries = {n for a in areas if a[0] >= 0 for n in names[a[0]]} | {"台湾", "Taiwan"}

    closed = []
    for country, province, city, polygons in areas:
        if country < 0 or {zh(province), zh(city)} & DISPUTED_AREAS:
            for rings in polygons:
                outer = outline(rings[0])
                closed.append((min(p[0] for p in outer), min(p[1] for p in outer), max(p[0] for p in outer), max(p[1] for p in outer), outer))

    def disputed(x, y, cc):
        px, py = x * 1000, y * 1000
        return any(cc == c and w <= x <= e and s <= y <= n for c, w, s, e, n in DISPUTED_BOXES) or any(w <= px <= e and s <= py <= n and inside(px, py, ring) for w, s, e, n, ring in closed)

    shown, known = Shown(), {}
    for x, y, n, people, name in data["cities"]:
        x, y, (cn, en) = round(x / 1000, 2), round(y / 1000, 2), names[name]
        if areas[n][0] < 0 or (x, y) in WRONG:
            continue
        if people >= LEAST:
            name, _, english = (RENAMED.get(f"{cn}/{en}") or RENAMED.get(cn) or (short(cn) if zh(areas[n][0]) == "中国" else cn)).partition("/")
            x, y = MOVED.get(name, (x, y))
            if not any(r[3] == name for r in shown.near(x, y, 60)):
                shown.add(x, y, PEOPLE.get(name, round(people / 10_000)), name.replace("－", "-"), latin(english or en))
        elif cn[-1] != "州":
            known.setdefault((plain(en), round(x), round(y)), chinese(cn))  # 小城市的中文名留着用
    for x, y, people, cn, en in ADDED:
        shown.add(x, y, round(people / 10_000), cn, en)

    big = defaultdict(set)
    for row in shown.rows:
        big[row[3]].add(plain(row[4]))
    kept = len(shown.rows)
    for line in lines(HERE / "places.tsv"):
        cn, en, x, y, weight = line.split("\t")
        x, y = float(x), float(y)
        if not any(r[3] == cn for r in shown.near(x, y, 80)) and not any(r[4] == en for r in shown.near(x, y, 15)):
            shown.add(x, y, int(weight), cn, en)

    # 国外的。日文假名、韩文、希伯来文、希腊文、泰文的名字都有几种，大致就是有多出名；中文、俄文等常是机器批量加的，不作数
    towns, capitals, touchy, used = [], [], Shown(), set()
    table = [line.split("\t") for line in (source.read_bytes() if source else gzip.open(HERE / "geonames.tsv.gz").read()).decode().splitlines()]
    for n, f in enumerate(table):
        code, cc, people, x, y = f[7], f[8], int(f[14] or 0), float(f[5]), float(f[4])
        if cc in DISPUTED_CODES or f"{cc}.{f[10]}" in DISPUTED_CODES or cc not in ("CN", "TW", "HK", "MO") and disputed(x, y, cc):
            touchy.add(x, y, 0, "", "")
            used.add(n)
        elif cc not in ("CN", "TW", "HK", "MO") and code in ("PPL", "PPLA", "PPLA2", "PPLA3", "PPLA4", "PPLA5", "PPLC", "PPLG", "PPLS"):
            fame = sum(bool(s.search(f[3])) for s in SCRIPTS)
            if people >= 1000 or fame >= 2:
                towns.append((max(people, 1), fame, x, y, cc, f[1], f[2], f[3].split(",") if f[3] else [], n))
            if code == "PPLC" and people >= 500 and cc not in MINOR:
                capitals.append((x, y, {plain(f[2]), *map(plain, f[3].split(","))}))
                used.add(n)
    towns.sort(key=lambda t: (-t[0], -t[1]))
    byhand = {}
    for line in lines(HERE / "names.tsv"):
        cc, name, cn = line.split("\t")
        name, _, at = name.partition("@")
        byhand[cc, plain(name), at] = cn
    chosen = []
    for people, fame, x, y, cc, name, ascii_name, others, n in towns:
        same = {plain(ascii_name), *map(plain, others)}
        if any(plain(r[4]) in same for r in shown.near(x, y, 60)):
            continue
        # 人越少，离已经选上的越远才标：五万人的隔 15 公里，一万人的隔 46 公里；常去的国家隔 4 公里和 12 公里；有名的不论大小
        apart = 3 if fame >= 2 else max(3, (4 if cc in CLOSER else 15) * (50_000 / people) ** 0.7)
        if next(shown.near(x, y, apart), None):
            continue
        weight = max(round(people / 10_000), 6 if fame >= 3 and people >= 5000 else 3 if fame >= 2 else 1)
        cn = byhand.pop((cc, plain(name), f"{x:.0f},{y:.0f}"), None) or byhand.pop((cc, plain(name), ""), None)
        shown.add(round(x, 2), round(y, 2), 0 if cn == "-" else min(29, weight), None, latin(name))
        used.add(n)
        chosen.append((shown.rows[-1], cc, cn, [o for o in dict.fromkeys(map(chinese, others)) if o]))
    if byhand:
        sys.exit(f"names.tsv 里这些没有用上：{list(byhand)}")

    # 中文名没注明是哪种写法，先都换成简体，再从几种里挑
    flat = [o.translate(JAPANESE) if cc in ("JP", "KR", "KP") else o for _, cc, _, others in chosen for o in others]
    simple, traditional = iter(characters(flat, "Hant-Hans")), iter(characters(flat, "Hans-Hant"))
    raw = iter(flat)
    options = []
    for row, cc, _, others in chosen:
        best = {}
        for _ in others:
            now, s, t = next(raw), next(simple).translate(TRADITIONAL), next(traditional)
            if s[-1] != "州" or cc in ("JP", "KR", "KP"):  # 别处的“州”是把所在的州当成了城市名
                best[s] = max(best.get(s, 0), (now == s and now != t) * 2 + (now == s))
        extra = known.get((plain(row[4]), round(row[0]), round(row[1])))
        if extra:
            best.setdefault(extra, 2)
        options.append(best)
    every = sorted({n for best in options for n in best})
    pinyin = dict(zip(every, convert(every, "Han-Latin; Latin-ASCII"), strict=True))
    common = Counter("".join(n[0] for n in names))
    for (row, cc, cn, _), best in zip(chosen, options, strict=True):
        en, asian = row[4], cc in ("JP", "KR", "KP", "VN", "MN")

        def worse(name):
            # 和别处大城市重名而读音对不上的，是张冠李戴；其次看读音像不像、有没有生僻字、是不是本来就写成简体，最后取短的
            like = 1 if asian else alike(en, pinyin[name])
            return name in big and plain(en) not in big[name] and like < 0.8, like < 0.5, sum(common[c] < 3 for c in name), like < 0.75, -best[name], len(name), name

        if cn:
            cn, _, english = cn.partition("/")
            en = english or en
        elif best:
            cn = min(best, key=worse)
            cn = None if worse(cn)[0] else cn
        cn, en = better(cn or "", en, cc)
        if cc in ("JP", "KR", "KP"):
            if len(cn) > 2 and not cn.endswith(("日市", "日町", "新町")):
                cn = re.sub("(?<=..)(本町|[市町村郡邑洞])$", "", cn)
            en = re.sub("(cho|machi)-.+$|(?<=....)cho$|-(shi|si|gun|up|dong|ri|cho|honcho)$", "", en)
        elif cc == "VN":
            cn, en = re.sub("(?<=..)(市社|市)$", "", cn), re.sub("^(Thi Tran|Thanh Pho|Huyen|Thi Xa) ", "", en, flags=re.I)
        elif len(cn) > 2 and cn[-1] in "省县" or len(cn) > 3:
            cn = re.sub("(人口普查|自治)?[市县区省]$|区政府$", "", cn)
        row[3], row[4] = cn or en, en
        if any(r is not row and r[3] == row[3] for r in shown.near(*row[:2], 60)):
            row[2] = 0
    old = {id(r) for r in shown.rows[:kept]}
    rows = [r for r in shown.rows if r[2] and (id(r) in old or not {r[3], r[4]} & countries)]
    rank(rows, capitals, touchy)
    if source:
        text = "\n".join("\t".join(trim(table[n])) for n in sorted(used)) + "\n"
        (HERE / "geonames.tsv.gz").write_bytes(gzip.compress(text.encode(), mtime=0))
    out = ROOT / "assets/cities.json"
    text = json.dumps([r if r[3] != r[4] else r[:4] for r in rows], ensure_ascii=False, separators=(",", ":")) + "\n"
    out.write_text(text, encoding="utf-8")
    print(f"{len(rows)} 个，{len(text.encode()) / 1e6:.2f} MB，压缩后 {len(gzip.compress(text.encode())) / 1e3:.0f} KB")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if sys.argv[1:] else None)
