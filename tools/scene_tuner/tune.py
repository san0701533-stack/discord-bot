"""認証ページの景色（verify_site/page.html の SCENE）を調整する画面を作る・調整した値をページに入れる。

  python3 tools/scene_tuner/tune.py build            いまの page.html から tools/scene_tuner/index.html を作る
  python3 tools/scene_tuner/tune.py apply 値.json    調整画面で「コピー」した JSON を page.html（と長押しの長さ）に入れる

調整画面の「変更前」は、build したときの page.html の値。数字の場所は下の KNOBS の正規表現で探すので、
page.html の書き方を変えたら、ここも合わせる（見つからないと止まる）。
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAGE = os.path.join(ROOT, "verify_site", "page.html")
HOLD_FILES = [os.path.join(ROOT, "verify_web.py"), os.path.join(ROOT, "verify_site", "server.js")]
HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "template.html")
OUT = os.path.join(HERE, "index.html")

N = r"(?P<v>-?[\d.]+)"
# id, グループ, 名前, 最小, 最大, 刻み, どこ（u=シェーダー js=ページの JS）, 正規表現（v が数字）, 見つかる数
KNOBS = [
    # 日の高さ
    ("EL_IDLE", "sun", "待っているとき", -10, 8, .1, "js", r"EL_IDLE = " + N, 1),
    ("EL_HELD", "sun", "長押しが終わったとき", -10, 8, .1, "js", r"EL_HELD = " + N, 1),
    ("EL_OK", "sun", "認証できた", -10, 8, .1, "js", r"EL_OK = " + N, 1),
    ("EL_WAIT", "sun", "確認しています（サブ垢かも）", -10, 8, .1, "js", r"EL_WAIT = " + N, 1),
    ("EL_WARN", "sun", "サーバーにいない・期限切れ", -10, 8, .1, "js", r"EL_WARN = " + N, 1),
    ("EL_BAD", "sun", "BAN・エラー", -10, 8, .1, "js", r"EL_BAD = " + N, 1),
    ("curve", "sun", "昇り方（大きいほど はじめに速く昇る）", .5, 4, .05, "js", r"Math\.pow\(1 - p, " + N + r"\)\)\);", 1),
    # 雲
    ("cloudIdle", "cloud", "待っているときの雲の量", 0, 1, .01, "js", r"(?:cloud|cloudTo): " + N, 2),
    ("cloudOp", "cloud", "雲の濃さ", 0, 1, .01, "u", r"return vec4\(col,cv\*" + N + r"\)", 1),
    ("cloudX", "cloud", "雲の流れる速さ（横）", 0, .03, .0005, "u", r"vec2\(uT\*" + N + r",uT\*[\w.]+\)", 1),
    ("cloudY", "cloud", "雲の流れる速さ（奥）", 0, .02, .0005, "u", r"vec2\(uT\*[\w.]+,uT\*" + N + r"\)", 1),
    # 日の光
    ("glow1", "light", "日のまわりの光（近く）", 0, .12, .001, "u", r"exp\(-ang\*58\.\)\*" + N, 1),
    ("glow2", "light", "日のまわりの光（中くらい）", 0, .03, .0005, "u", r"exp\(-ang\*15\.\)\*" + N, 1),
    ("glow3", "light", "日のまわりの光（広く）", 0, .004, .0001, "u", r"exp\(-ang\*4\.2\)\*" + N, 1),
    ("glint", "light", "海に映る日（まん中の強さ）", 0, 1.2, .01, "u", r"pow\(rs,mix\(900\.,150\.,far\)\)\*" + N, 1),
    ("glitter", "light", "海のきらめきのつぶ", 0, .8, .01, "u", r"\+" + N + r"\*pow\(gn,4\.\)", 1),
    ("flare1", "light", "レンズに入る光（丸）", 0, .01, .0001, "u", r"exp\(-length\(sp2\)\*9\.\)\*" + N, 1),
    ("flare2", "light", "レンズに入る光（横の筋）", 0, .005, .0001, "u", r"exp\(-abs\(sp2\.x\)\*2\.6\)\*" + N, 1),
    ("rim", "light", "鳥居のふちに回り込む光", 0, .06, .001, "u", r"uLo\*" + N + r"\+uSunCol\*", 1),
    # 海・波
    ("AMP", "sea", "波の高さ", 0, 1.6, .01, "const", None, 0),
    ("seaSpd", "sea", "波の速さ", 0, 2, .01, "u", r"uT\*sqrt\(9\.8\*f\)\*" + N, 1),
    ("fog", "sea", "遠くの海のかすみ", 0, .05, .0005, "u", r"exp\(-tw\*" + N + r"\)", 1),
    # 景色の形
    ("CH", "shape", "目の高さ（m）", .3, 6, .05, "const", None, 0),
    ("FL", "shape", "レンズ（大きいほど望遠）", .8, 3.5, .01, "const", None, 0),
    ("ZT", "shape", "鳥居までの距離（m）", 15, 120, .5, "const", None, 0),
    ("GH", "shape", "鳥居の高さ（m）", 4, 30, .1, "const", None, 0),
    ("SR", "shape", "日の大きさ", .008, .08, .001, "const", None, 0),
    ("bob", "shape", "目線のゆれ", 0, .15, .001, "u", r"sin\(uT\*\.42\)\*" + N, 1),
    ("hillNear", "shape", "手前の山の高さ", 0, .15, .001, "u", r"\(\.004\+" + N + r"\*fbm\(vec2\(az\*17\.", 1),
    ("hillFar", "shape", "奥の山の高さ", 0, .2, .001, "u", r"\(\.002\+" + N + r"\*fbm\(vec2\(az\*9\.", 1),
    # 動き
    ("stiffHold", "motion", "押している間の日の追いつき（ばねの強さ）", 1, 150, 1, "js", r"const stiff = holding \? " + N, 1),
    ("dampHold", "motion", "押している間の止まりやすさ", .5, 40, .1, "js", r"damp = holding \? " + N, 1),
    ("stiffFree", "motion", "離したあと・結果の日の動き（ばねの強さ）", .5, 60, .1, "js", r"const stiff = holding \? [\d.]+ : " + N, 1),
    ("dampFree", "motion", "離したあと・結果の止まりやすさ", .2, 30, .1, "js", r"damp = holding \? [\d.]+ : " + N, 1),
    ("badRate", "motion", "赤い空になる速さ", .1, 8, .05, "js", r"api\.bad \+= \(api\.badTo - api\.bad\) \* Math\.min\(1, dt \* " + N, 1),
    ("cloudRate", "motion", "雲が増える・減る速さ", .05, 5, .05, "js", r"api\.cloud \+= \(api\.cloudTo - api\.cloud\) \* Math\.min\(1, dt \* " + N, 1),
    ("camRate", "motion", "マウス・傾きに景色がついてくる速さ", .2, 12, .1, "js", r"\(tilt[XY] - api\.c[xy]\) \* Math\.min\(1, dt \* " + N, 2),
    ("hold", "motion", "長押しの長さ（ミリ秒）", 500, 6000, 50, "hold", None, 0),
    # 画質・仕上げ
    ("scale", "finish", "はじめの細かさ（重いと自動で下がる）", .2, 1, .01, "js", r"let scale = " + N, 1),
    ("dprMax", "finish", "細かさの上限（画面の密度）", 1, 3, .25, "js", r"Math\.min\(devicePixelRatio \|\| 1, " + N + r"\)", 1),
    ("vig", "finish", "画面のすみを暗く", 0, .8, .01, "u", r"col\*=1\.-" + N + r"\*dot\(", 1),
    ("grain", "finish", "ざらつきの弱さ（大きいほど弱い）", 40, 2000, 10, "u", r"-\.5\)/" + N + r";", 1),
]
MARK_KINDS = ["ok", "hold", "banned", "no_member", "expired", "error"]
MARK_RE = r"(?P<k>\w+): \['k-\w+', '[^']*', \[(?P<el>EL_\w+), (?P<bad>[\d.]+), (?P<cloud>[\d.]+)\]\]"
SKY_KEYS = ["zen", "hor", "lo", "hi", "sun", "cl", "cd", "wat", "tor"]


def js_num(v):
    v = round(float(v), 6)
    s = ("%.6f" % v).rstrip("0").rstrip(".")
    if s in ("", "-0", "-"):
        s = "0"
    if s.startswith("0."):
        s = s[1:]
    elif s.startswith("-0."):
        s = "-" + s[2:]
    return s


def gl_num(v):
    s = js_num(v)
    return s if "." in s else s + "."


def js_obj(text):
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"(\w+):", r'"\1":', text)
    text = re.sub(r"(?<![\d\w])(-?)\.(\d)", r"\g<1>0.\2", text)
    text = re.sub(r",\s*([\]}])", r"\1", text)
    return json.loads(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def one(pattern, text, count=1, what=""):
    found = list(re.finditer(pattern, text))
    if len(found) != count:
        sys.exit(f"page.html の「{what or pattern}」が {len(found)} か所（{count} か所のはず）。tune.py の KNOBS を直してください")
    return found


def fs_span(page):
    a = page.index("const FS = `") + len("const FS = `")
    return a, page.index("`;", a)


def const_line(fs):
    m = one(r"const float ([^;]+);", fs, what="const float")[0]
    vals = {}
    for part in m.group(1).split(","):
        k, v = part.split("=")
        vals[k.strip()] = float(v)
    return m, vals


def read_base(page):
    """いまの page.html の値（変更前）。"""
    sky_m = one(r"(?s)const SKY = (\[.*?\n\]);", page.replace("\r", ""), what="const SKY")[0]
    sky = js_obj(re.sub(r"(?s)\A.*?=\s*", "", sky_m.group(0))[:-1])
    bad = js_obj(one(r"const SKY_BAD = (\{[^\n]*\});", page, what="SKY_BAD")[0].group(1))
    a, b = fs_span(page)
    fs = page[a:b]
    _, consts = const_line(fs)
    num = {}
    for kid, _g, _l, _lo, _hi, _st, where, pat, cnt in KNOBS:
        if where == "const":
            num[kid] = consts[kid]
        elif where == "hold":
            num[kid] = float(re.search(r"HOLD_MS = (\d+)", read(HOLD_FILES[0])).group(1))
        else:
            num[kid] = float(one(pat, fs if where == "u" else page, cnt, kid)[0].group("v"))
    marks = {}
    for m in re.finditer(MARK_RE, page):
        marks[m.group("k")] = {"el": m.group("el"), "bad": float(m.group("bad")), "cloud": float(m.group("cloud"))}
    if sorted(marks) != sorted(MARK_KINDS):
        sys.exit("page.html の MARKS が読めません")
    return {"sky": sky, "bad": bad, "num": num, "marks": marks}


def tuner_shader(fs):
    """調整画面のシェーダー：数字を uniform に置きかえる（値は変更前と同じなので、見た目は同じ）。"""
    m, consts = const_line(fs)
    fs = fs[:m.start()] + "uniform float " + ",".join(consts) + ";" + fs[m.end():]
    names = []
    for kid, _g, _l, _lo, _hi, _st, where, pat, cnt in KNOBS:
        if where != "u":
            continue
        hit = one(pat, fs, cnt, kid)[0]
        fs = fs[:hit.start("v")] + "uK_" + kid + fs[hit.end("v"):]
        names.append("uK_" + kid)
    head = "precision highp float;"
    return fs.replace(head, head + "\nuniform float " + ",".join(names) + ";", 1)


def build():
    page = read(PAGE)
    base = read_base(page)
    a, b = fs_span(page)
    fs = tuner_shader(page[a:b])
    knobs = [{"id": k, "g": g, "label": l, "min": lo, "max": hi, "step": st, "where": w}
             for k, g, l, lo, hi, st, w, _p, _c in KNOBS]
    data = "const FS_SRC = " + json.dumps(fs, ensure_ascii=False) + ";\n" \
           + "const BASE = " + json.dumps(base, ensure_ascii=False) + ";\n" \
           + "const KNOBS = " + json.dumps(knobs, ensure_ascii=False) + ";"
    html = read(TEMPLATE).replace("/*__DATA__*/", data)
    write(OUT, html)
    print("作りました:", os.path.relpath(OUT, ROOT))


def sky_line(f, with_el=True):
    parts = []
    if with_el:
        parts.append("el: " + js_num(f["el"]))
    for k in SKY_KEYS:
        parts.append(k + ": [" + ",".join(js_num(x) for x in f[k]) + "]")
    parts.append("stars: " + js_num(f["stars"]))
    parts.append("exp: " + js_num(f["exp"]))
    return "{" + ", ".join(parts) + "}"


def apply(path):
    new = json.loads(read(path))
    page = read(PAGE)
    base = read_base(page)
    num = {**base["num"], **new.get("num", {})}
    sky = sorted(new.get("sky", base["sky"]), key=lambda f: f["el"])
    bad = new.get("bad", base["bad"])
    marks = {**base["marks"], **new.get("marks", {})}
    # 空の色
    if sky != base["sky"]:                         # 変えていないときは、ページの並びのまま
        m = one(r"(?s)const SKY = \[.*?\n\];", page, what="const SKY")[0]
        body = "const SKY = [\n" + "".join("  " + sky_line(f) + ",\n" for f in sky) + "];"
        page = page[:m.start()] + body + page[m.end():]
    if bad != base["bad"]:
        m = one(r"const SKY_BAD = \{[^\n]*\};", page, what="SKY_BAD")[0]
        page = page[:m.start()] + "const SKY_BAD = " + sky_line(bad, False) + ";" + page[m.end():]
    # 結果ごとの景色
    def mark(mm):
        k = marks[mm.group("k")]
        s = mm.group(0)
        tail = "[" + k["el"] + ", " + js_num(k["bad"]) + ", " + js_num(k["cloud"]) + "]]"
        return s[:s.rindex("[EL_")] + tail
    page = re.sub(MARK_RE, mark, page)
    # シェーダーの数字
    a, b = fs_span(page)
    fs = page[a:b]
    cm, consts = const_line(fs)
    line = "const float " + ",".join(k + "=" + gl_num(num[k]) for k in consts) + ";"
    fs = fs[:cm.start()] + line + fs[cm.end():]
    for kid, _g, _l, _lo, _hi, _st, where, pat, cnt in KNOBS:
        if where == "u":
            one(pat, fs, cnt, kid)
            fs = re.sub(pat, lambda x: x.group(0)[:x.start("v") - x.start()] + gl_num(num[kid])
                        + x.group(0)[x.end("v") - x.start():], fs)
    page = page[:a] + fs + page[b:]
    # ページの JS の数字
    for kid, _g, _l, _lo, _hi, _st, where, pat, cnt in KNOBS:
        if where == "js":
            one(pat, page, cnt, kid)
            page = re.sub(pat, lambda x: x.group(0)[:x.start("v") - x.start()] + js_num(num[kid])
                          + x.group(0)[x.end("v") - x.start():], page)
    write(PAGE, page)
    hold = int(round(num["hold"]))
    for f in HOLD_FILES:
        t = read(f)
        write(f, re.sub(r"(HOLD_MS = )\d+", lambda x: x.group(1) + str(hold), t, count=1))
    print("入れました:", os.path.relpath(PAGE, ROOT), "（長押し", hold, "ミリ秒）")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "build":
        build()
    elif len(sys.argv) >= 3 and sys.argv[1] == "apply":
        apply(sys.argv[2])
        build()
    else:
        print(__doc__)
