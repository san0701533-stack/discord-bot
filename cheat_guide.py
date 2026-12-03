"""チートの導入手順（チケットの中で1ステップずつ案内する文）。

文を直したいときは、このファイルだけ書き換えればよい。
- PRODUCTS     : チケットのメニューに出す商品
- 各ステップは {"title": 見出し, "body": 本文, "links": [(ボタンの文字, URL), ...]}
- 本文の中の {bundle_id} {password} {search} {file} は自動で置き換わる
- Android は証明書と署名サイトがいらないので、Telegram の手順から始まる
"""

SIGN_SITE_URL = "https://sign.ipasign.cc"
CERT_PASSWORD = "1"
BUNDLE_ID = "com.rsgy.app"

# チケットのメニューに出す商品
# shop      : どの手順で買うか（SHOP_STEPS のキー）
# search    : ショップの中で探す商品名
# price     : 決まった料金（証明書込み）。ないものはスタッフが個別に案内する
PRODUCTS = {
    "bs": {   # 以前の「bs」。キーは前の注文を読めるように残す
        "label": "bsre",
        "emoji": "⭐",
        "description": "¥5,000（証明書込み）／オーナーいちおし・一番強い",
        "shop": "regear",
        "search": "bsre",
        "price": 5000,
    },
    "bscrack": {
        "label": "bsクラック",
        "emoji": "💥",
        "description": "¥5,000（証明書込み）／3つのチートが1つに",
        "shop": "regear",
        "search": "bsre",  # 未定：bsクラックの商品名が違う場合はここを直す
        "price": 5000,
    },
    "tale": {
        "label": "tale",
        "emoji": "📘",
        "description": "¥3,000（証明書込み）／コスパ◎・楽しむ専用",
        "shop": "tale",
        "search": "",
        "price": 3000,
    },
}

# 1. 証明書を受け取る（スタッフが用意して、このチケットに送る）
CERT_STEP = {
    "title": "証明書を受け取る",
    "body": (
        "スタッフが証明書を用意しています。少しお待ちください。\n"
        "このチケットに証明書のファイル（**p12** と書かれたものと、もう1つ）が届いたら、"
        "2つともスマホに保存して「できた」を押してください。"
    ),
    "links": [],
}

# 2〜3. 署名サイトで、IPA以外を先に入れておく
SIGN_SETUP_STEPS = [
    {
        "title": "署名サイトを開く",
        "body": (
            "下のボタンから署名サイトを開いて、下にスクロールし、"
            "**Step 1: Select your files** と書かれている所まで進んでください。"
        ),
        "links": [("署名サイトを開く", SIGN_SITE_URL)],
    },
    {
        "title": "証明書を入れる",
        "body": (
            "それぞれの欄に、次のように入れてください。\n"
            "・**P12 Certificate File**：証明書の中の **p12** と書かれている方\n"
            "・**P12 Certificate Password**：`{password}`\n"
            "・**Provisioning Profile**：証明書の中の **p12じゃない方**\n"
            "・**Bundle ID**：`{bundle_id}`\n"
            "・**App Name**：好きな名前\n\n"
            "⚠️ **IPA File** と **Sign it now!** はまだ触らないでください。"
            "この画面のまま、次のステップでチートを買います。"
        ),
        "links": [("署名サイトを開く", SIGN_SITE_URL)],
    },
]

# 4〜. チートを買う（ショップごと）
SHOP_STEPS = {
    "regear": [
        {
            "title": "Telegramを入れる",
            "body": "**Telegram** のアプリをダウンロードして、ログインしてください。",
            "links": [],
        },
        {
            "title": "商品と値段を確認する",
            "body": (
                "下のボタンからリンクを開き、左下の **Open REGeared** をタップします。\n"
                "下のバーの **カタログ** をタップして **{search}** を探し、何スターか値段を確認してください。"
            ),
            "links": [("REGearedを開く", "https://regear.cc/r/84NbBc")],
        },
        {
            "title": "スターを買う",
            "body": (
                "下のバーから **ホーム** を選び、**スター残高** をタップします。\n"
                "お支払い方法は **テレグラムスター** を選び、さっき確認した値段分のスターを買ってください。"
            ),
            "links": [],
        },
        {
            "title": "チートを買う",
            "body": (
                "**{search}** に戻って **今すぐ購入** をタップし、何日分買うか決めて **購入** をタップします。\n"
                "**アドオンなし** を2回タップしたら、**残高から支払う** をタップして購入完了です。\n"
                "購入すると{file}が届くので、スマホに保存してください。"
            ),
            "links": [],
        },
    ],
    "tale": [
        {
            "title": "Telegramを入れる",
            "body": "**Telegram** のアプリをダウンロードして、ログインしてください。",
            "links": [],
        },
        {
            "title": "チートを買う",
            "body": (
                "下のボタンからリンクを開くとチャットに飛びます。\n"
                "左下の **オープン** を押して、「製品」の所の **購入** をタップします。\n"
                "何日分買うか決めたら **残高チャージ** → **テレグラムスター** をタップし、"
                "値段分のスターを選んで **Confirm and Pay** をタップしてください。"
            ),
            "links": [("TalePayを開く", "https://talepay.bot/ref/RDN5JLU")],
        },
        {
            "title": "ファイルを保存する",
            "body": "購入すると{file}が届くので、スマホにダウンロードしてください。",
            "links": [],
        },
    ],
}

# 最後. アプリ化する
FINAL_STEP = {
    "title": "アプリ化する",
    "body": (
        "署名サイトに戻り、**IPA File** の枠に、さっき保存したipaファイルを入れてください。\n"
        "最後に **Sign it now!** を押せば、アプリ化できます。"
    ),
    "links": [("署名サイトを開く", SIGN_SITE_URL)],
}


# iPhone で届くファイルの呼び方（ショップごと）。Android はただの「ファイル」
IOS_FILE_TEXT = {
    "regear": "**ipa** という名前の入ったファイル",
    "tale": "**ios** または **ipa** とついたファイル",
}

# Android の最後. 届いたファイルを入れる（証明書・署名サイトはいらない）
ANDROID_FINAL_STEP = {
    "title": "アプリを入れる",
    "body": (
        "保存したファイルを開いて、画面の案内に従ってインストールしてください。\n"
        "分からないところがあれば、このチャンネルに書き込んでください。"
    ),
    "links": [],
}


def is_android(device):
    return device == "android"


def guide_steps(product_key, device=None):
    """商品と端末に合わせた手順の一覧を返す。"""
    product = PRODUCTS.get(product_key) or PRODUCTS["bs"]
    shop = SHOP_STEPS[product["shop"]]
    if is_android(device):
        steps = [*shop, ANDROID_FINAL_STEP]
        file_text = "ファイル"
    else:
        steps = [CERT_STEP, *SIGN_SETUP_STEPS, *shop, FINAL_STEP]
        file_text = IOS_FILE_TEXT.get(product["shop"], "ファイル")
    filled = []
    for step in steps:
        filled.append({
            "title": step["title"],
            "body": step["body"].format(
                bundle_id=BUNDLE_ID,
                password=CERT_PASSWORD,
                search=product.get("search") or "商品",
                file=file_text,
            ),
            "links": list(step["links"]),
        })
    return filled


# 購入前のお客様に出してはいけない言葉（購入先・署名サイト・設定値）。AIの返事にこれが入っていたら止める
PAID_ONLY_TERMS = [
    "regear", "talepay", "ipasign", BUNDLE_ID,
    *{url.split("/")[2] for steps in (SIGN_SETUP_STEPS, *SHOP_STEPS.values(), [FINAL_STEP])
      for step in steps for _, url in step["links"]},
]


def contains_paid_only_info(text):
    text = (text or "").lower()
    return any(term.lower() in text for term in PAID_ONLY_TERMS)


def guide_text_for_order(product_key, device):
    """購入した商品・端末の手順だけを、AIに渡す文にする。"""
    product = PRODUCTS.get(product_key) or PRODUCTS["bs"]
    device_label = "Android" if is_android(device) else "iPhone"
    lines = [f"### {product['label']} の導入手順（{device_label}）"]
    for i, step in enumerate(guide_steps(product_key, device), 1):
        body = step["body"].replace("**", "")
        links = "".join(f"\n（{label}：{url}）" for label, url in step["links"])
        lines.append(f"{i}. {step['title']}\n{body}{links}")
    return "\n".join(lines)


def guide_text_for_ai():
    """AIに渡す手順書（すべての商品の手順をまとめた文）。"""
    parts = []
    for key, product in PRODUCTS.items():
        for device, device_label in (("ios", "iPhone"), ("android", "Android")):
            lines = [f"### {product['label']} の導入手順（{device_label}）"]
            for i, step in enumerate(guide_steps(key, device), 1):
                body = step["body"].replace("**", "")
                links = "".join(f"\n（{label}：{url}）" for label, url in step["links"])
                lines.append(f"{i}. {step['title']}\n{body}{links}")
            parts.append("\n".join(lines))
    return "\n\n".join(parts)
