"""bsre の設定（本体とは別に売る、bsre のメニューの値の組み合わせ）。

・売るもの（PLANS）… 名前・値段・一言。だれでも見える（マイページの「設定」のページに並ぶ）
・中身（表）… 買った人にだけ出す。**このファイルにも、リポジトリのどこにも書かない**
  （GitHub のリポジトリは公開で、だれでも読める。書くと、買わなくても見られてしまう）。
  オーナーが Discord（/メンバー やること:設定の中身）で入れて、Bot の記録（device_log の config_sets＝
  data/bsre_devices.json。りなのDMにバックアップ）に残す。Web のページ（verify_site/bsre.html）にも入れない
  （買った人には、Bot が答えの中に入れて返す。main.py の config_state）。
  テスト・見本・CLAUDE.md にも、本物の値は書かない（見本は SAMPLE_TABLE。値は「見本」）。

表の形：{"name": 題名, "where": どの画面で合わせるか, "groups": [{"name": まとまり, "rows": [行, …]}]}
行は [名前, 値] か [名前, 値, 合わせ方の一言]。値は、スイッチなら True（ON）／False（OFF）、ほかは画面に出ている字のまま。
オーナーは、表を文で書く（parse が読む。to_text が文に戻す）：
    名前：題名
    場所：どの画面で合わせるか（**太字** が使える）
    【まとまりの名前】
    項目の名前：値            ← スイッチは ON か OFF
    ※合わせ方の一言          ← すぐ上の項目に付く
"""
import unicodedata

PLANS = [
    {"id": "weak", "name": "弱い避け設定", "price": 1000,
     "text": "マスター3まで、報告レッド 0 です。",
     "sets": ["dodge_weak"]},
    {"id": "strong", "name": "最強避け設定", "price": 3500,
     "text": "コスモ、ティックなどの真ん中を出入りできるほどの強さです。これを使えば負けません。",
     "sets": ["dodge_strong"]},
    {"id": "full", "name": "Aimbot ＋ Auto dodge（弱＋強）", "price": 5000, "pick": True,
     "text": "当て感がまったく違います。迷ったら、これを買うべきです。",
     "sets": ["aimbot", "dodge_weak", "dodge_strong"]},
]

# 中身（表）の名前。オーナーが中身を入れる画面のボタンと、表の題名（「名前：」を書かなかったとき）に使う
SET_NAMES = {
    "dodge_weak": "Auto dodge（弱い避け設定）",
    "dodge_strong": "Auto dodge（最強避け設定）",
    "aimbot": "Aimbot",
}

TEXT_MAX = 4000             # Discord のフォームに入る長さ（今の中身を入れたフォームを開けるように、これより長い表は受け付けない）
LIMITS = {"name": 60, "where": 400, "group": 30, "label": 40, "value": 60, "hint": 150}
ROWS_MAX = 100

# 見本のページに出す表。項目の名前は bsre の Auto dodge の画面のもの（メニューを開けばだれでも見える）。値は全部「見本」
SAMPLE_TABLE = {
    "name": "Auto dodge（見本）",
    "where": "bsre のメニューの **Battle** を開いて、Auto dodge（自動でよける機能）の設定の画面で、下のとおりに合わせてください。",
    "groups": [
        {"name": "設定", "rows": [["モード", "見本", "押して、出てきた中から選びます"], ["確率", "見本"], ["回避不能な攻撃を無視", True]]},
        {"name": "回避タイプ", "rows": [["投擲キャラを回避", True], ["範囲効果を回避", False], ["トラップを回避", True],
                                     ["ボットを回避", False], ["回避しない相手", "見本"]]},
        {"name": "タイミング", "rows": [["反応時間", "見本", "つまみが2つあります。左が小さいほうの数字、右が大きいほうの数字です"]]},
        {"name": "条件", "rows": [["長押し必須", True], ["運搬中は無効", False], ["最小距離", "見本"],
                                ["プレイヤー付近で無効", "見本"], ["壁付近で無効", "見本"]]},
        {"name": "回避対策", "rows": [["回復エリアに入る", True]]},
    ],
}


def plan(plan_id):
    return next((p for p in PLANS if p["id"] == plan_id), None)


def ready(item, sets):
    """中身（表）が全部入っていて、売れるか。sets は、今入っている中身（{名前: 表}）。"""
    return all(key in sets for key in item["sets"])


def covered(paid_plan_ids):
    """買ったもの（PLANS の id）で見られる中身の名前（表がまだ入っていないものも入る）。"""
    paid = set(paid_plan_ids)
    return {key for p in PLANS if p["id"] in paid for key in p["sets"]}


def state(sets, paid_plan_ids, pending_plan_id=None):
    """マイページに返す、このお客様の設定の状態。sets は、今入っている中身（{名前: 表}）。
    plans：売るもの全部（名前・一言・値段・売れるか・買ってあるか・中身の名前）
    ／pending：受け取りの確認を待っている申し込み（PLANS の id）
    ／have：買ってある中身の名前／set_names：中身の名前 → 題名
    ／content：買った分の表だけ（中身の名前 → 表）。買っていない分は、入れない。
    「買ってある」＝その中身を全部見られる（まとめて買った人は、1つずつのものも買ってあることになる）。
    買ってあるのに表が入っていない（消えた）ときは、「買ってある」のまま、content にだけ入らない。"""
    have = covered(paid_plan_ids)
    plans = [{"id": p["id"], "name": p["name"], "text": p["text"], "price": p["price"], "pick": bool(p.get("pick")),
              "ready": ready(p, sets), "owned": all(key in have for key in p["sets"]), "sets": list(p["sets"])}
             for p in PLANS]
    return {"plans": plans, "pending": pending_plan_id if plan(pending_plan_id) else None,
            "have": sorted(have), "set_names": {key: SET_NAMES.get(key, key) for p in PLANS for key in p["sets"]},
            "content": {key: sets[key] for key in sorted(have) if key in sets}}


def missing(got):
    """買ってあるのに、表が入っていない中身の名前（state の答えから）。"""
    return [key for key in got["have"] if key not in got["content"]]


def sample_state():
    """見本のページ用。売るもの（名前・値段・一言）は本物、表は見本（SAMPLE_TABLE）。
    本番で中身がそろっているときと同じ見え方にする：1つ目は「買ってある」、2つ目は買える、Aimbot の入った3つ目は「準備中」。"""
    sets = {key: SAMPLE_TABLE for key in ("dodge_weak", "dodge_strong")}
    return state(sets, [PLANS[0]["id"]])


# ---- オーナーが書く文 ⇔ 表 ----
def _switch(value):
    word = unicodedata.normalize("NFKC", value).strip().lower()
    return True if word in ("on", "オン") else False if word in ("off", "オフ") else value


def _split(line):
    """「名前：値」を分ける（：は全角でも半角でもよい。はじめの1つで分ける）。分けられなければ None。"""
    at = min((i for i in (line.find("："), line.find(":")) if i >= 0), default=-1)
    if at < 0:
        return None
    label, value = line[:at].strip(), line[at + 1:].strip()
    return (label, value) if label and value else None


def parse(text, default_name=""):
    """オーナーが書いた文を、表にする。(表, None) か (None, 直してほしい所の文) を返す。"""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > TEXT_MAX:
        return None, f"長すぎます（{len(text)}文字）。{TEXT_MAX}文字までにしてください。"
    table = {"name": default_name, "where": "", "groups": []}
    rows = 0

    def too_long(what, value, kind, n):
        if len(value) > LIMITS[kind]:
            return f"{n}行目：{what}が長すぎます（{len(value)}文字。{LIMITS[kind]}文字まで）。"
        return None

    for n, raw in enumerate(text.split("\n"), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("【") and line.endswith("】"):
            name = line[1:-1].strip()
            if not name:
                return None, f"{n}行目：【】の中に、まとまりの名前を書いてください。"
            error = too_long("まとまりの名前", name, "group", n)
            if error:
                return None, error
            table["groups"].append({"name": name, "rows": []})
            continue
        if line.startswith("※"):
            hint = line[1:].strip()
            if not table["groups"] or not table["groups"][-1]["rows"]:
                return None, f"{n}行目：「※」の行は、項目（名前：値）のすぐ下に書いてください。"
            row = table["groups"][-1]["rows"][-1]
            if len(row) > 2:
                return None, f"{n}行目：「※」の行は、1つの項目に1つまでです。"
            error = too_long("「※」の一言", hint, "hint", n)
            if error:
                return None, error
            if hint:
                row.append(hint)
            continue
        pair = _split(line)
        if pair is None:
            return None, f"{n}行目「{line[:30]}」が読めませんでした。「名前：値」の形で書いてください。"
        label, value = pair
        if not table["groups"]:
            if label in ("名前", "場所"):
                kind = "name" if label == "名前" else "where"
                error = too_long(f"「{label}」", value, kind, n)
                if error:
                    return None, error
                table[kind] = value
                continue
            return None, f"{n}行目：項目の前に、まとまりの名前（「【設定】」のような行）を書いてください。"
        error = too_long("項目の名前", label, "label", n) or too_long("値", value, "value", n)
        if error:
            return None, error
        table["groups"][-1]["rows"].append([label, _switch(value)])
        rows += 1
        if rows > ROWS_MAX:
            return None, f"項目が多すぎます。{ROWS_MAX}個までにしてください。"
    if not rows:
        return None, "項目（名前：値）が1つもありません。"
    empty = next((g["name"] for g in table["groups"] if not g["rows"]), None)
    if empty:
        return None, f"まとまり「{empty}」に、項目（名前：値）がありません。"
    if not table["name"]:
        return None, "1行目に「名前：…」（表の題名）を書いてください。"
    return table, None


def to_text(table):
    """表を、オーナーが書く文に戻す（フォームに入れて、直せるようにする）。"""
    lines = [f"名前：{table['name']}"]
    if table.get("where"):
        lines.append(f"場所：{table['where']}")
    for group in table["groups"]:
        lines += ["", f"【{group['name']}】"]
        for row in group["rows"]:
            value = row[1]
            lines.append(f"{row[0]}：{'ON' if value is True else 'OFF' if value is False else value}")
            if len(row) > 2:
                lines.append(f"※{row[2]}")
    return "\n".join(lines)


def valid(table):
    """記録から読んだ表が、ページに出せる形か（こわれた記録を、お客様に出さないため）。"""
    try:
        if not (isinstance(table["name"], str) and table["name"] and isinstance(table.get("where", ""), str)):
            return False
        if not (isinstance(table["groups"], list) and table["groups"]):
            return False
        for group in table["groups"]:
            if not (isinstance(group["name"], str) and isinstance(group["rows"], list) and group["rows"]):
                return False
            for row in group["rows"]:
                if not (isinstance(row, list) and len(row) in (2, 3) and isinstance(row[0], str)
                        and isinstance(row[1], (str, bool)) and all(isinstance(x, str) for x in row[2:])):
                    return False
        return True
    except (KeyError, TypeError):
        return False


def row_count(table):
    return sum(len(group["rows"]) for group in table["groups"])
