"""チートの導入手順（チケットの中で1ステップずつ案内する文）。

文を直したいときは、このファイルだけ書き換えればよい。
- PRODUCTS     : チケットのメニューに出す商品
- 各ステップは {"title": 見出し, "body": 本文, "links": [(ボタンの文字, URL), ...]}
  あってもなくてもよいもの："section"（まとまりの名前）・"image"（assets/ の中の画像）・
  "tip"（うまくいかないとき）・"android"（Android だけ差し替える title・body・image）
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
    "tale": {   # キーは前の注文を読めるように "tale" のまま。お客様に見せる名前は tale＋
        "label": "tale＋",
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
    # tale：TalePay（Telegramのミニアプリ）で Telegram Stars を買って残高にチャージし、製品を買う。
    # 手順と画像はオーナーの「TalePay 購入手順ガイド」（PDF）のとおり。画像は assets/tale_guide/
    "tale": [
        {
            "title": "Telegramを入れる",
            "body": (
                "**Telegram** のアプリをダウンロードして、ログインしてください。\n"
                "ここから先は **TalePay**（Telegramの中のお店）でチートを買います。3〜5分ほどで終わります。"
            ),
            "links": [],
        },
        {
            "section": "TalePayを開く",
            "title": "リンクをタップ",
            "body": "下の **TalePayを開く** をタップします。Telegramが開きます。",
            "links": [("TalePayを開く", "https://talepay.bot/ref/RDN5JLU")],
        },
        {
            "section": "TalePayを開く",
            "title": "/start を送信",
            "body": (
                "入力欄に「**/start**」と入力して、送信ボタン（青い紙飛行機）を押します。\n"
                "-# 下に「開始」「START」のボタンが出ているときは、それを押しても同じです"
            ),
            "image": "tale_guide/02.jpg",
            "links": [],
        },
        {
            "section": "TalePayを開く",
            "title": "「Open Menu」をタップ",
            "body": "返ってきたメッセージの下の、緑色の **Open Menu** を押すと、TalePayが開きます。",
            "image": "tale_guide/03.jpg",
            "tip": "「Open Menu」が出ないとき：/start がちゃんと送信されたか確認して、もう一度送ってください。",
            "links": [],
        },
        {
            "section": "製品とプランを選ぶ",
            "title": "製品の「購入」をタップ",
            "body": "「製品」から **Tale Stars Plus** を探して、青い **購入** を押します。",
            "image": "tale_guide/04.jpg",
            "links": [],
        },
        {
            "section": "製品とプランを選ぶ",
            "title": "期間とデバイス数を選ぶ",
            "body": (
                "期間の欄をタップして選び、デバイス数は **1** のままにします。\n"
                "残高が0のときは「**残高不足**」と出ますが、そのまま次へ進んでください。"
            ),
            "image": "tale_guide/05.jpg",
            "links": [],
        },
        {
            "section": "製品とプランを選ぶ",
            "title": "「残高チャージ」をタップ",
            "body": (
                "「**合計**」の数字を覚えておいて（例：2週間なら **350**）、"
                "いちばん下の **残高チャージ** を押します。"
            ),
            "image": "tale_guide/06.jpg",
            "links": [],
        },
        {
            "section": "残高をチャージする",
            "title": "「Telegram Stars」を選ぶ",
            "body": "チャージの方法から **Telegram Stars** を押します。カード・Google Pay・Apple Pay で払えます。",
            "image": "tale_guide/07.jpg",
            "links": [],
        },
        {
            "section": "残高をチャージする",
            "title": "チャージ額を選ぶ",
            "body": "さっき覚えた「**合計**」と同じ数字を選びます。例：2週間なら **350**、1か月なら **500**。",
            "image": "tale_guide/08.jpg",
            "tip": "チャージ額を間違えたとき：足りない分をあとから追加でチャージすれば買えます。",
            "links": [],
        },
        {
            "section": "残高をチャージする",
            "title": "「確認して支払う」をタップ",
            "body": "「**購入を確認**」が出たら数字を確かめて、青い **確認して支払う** を押します。",
            "image": "tale_guide/09.jpg",
            "links": [],
        },
        {
            "section": "支払って購入を完了する",
            "title": "スターを買う",
            "body": (
                "スターを持っていないと「〇〇スターが必要です」と出ます。"
                "**いちばん上**（必要な分ちょうど）を選びます。"
            ),
            "image": "tale_guide/10.jpg",
            "tip": "支払いの画面が閉じてしまったとき：「チャージ額を選ぶ」からやり直してください。承認する前なら、お金はかかっていません。",
            "links": [],
        },
        {
            "section": "支払って購入を完了する",
            "title": "Appleで支払う",
            "body": (
                "「**アプリ内購入**」が出たら、iPhoneの右側の **サイドボタンを2回** 押して承認します"
                "（Face ID またはパスコード）。"
            ),
            "image": "tale_guide/11.jpg",
            "tip": "支払いの画面が閉じてしまったとき：「チャージ額を選ぶ」からやり直してください。承認する前なら、お金はかかっていません。",
            "android": {
                "title": "Google Playで支払う",
                "body": "お支払いの画面が出たら、画面の案内に従って支払います（Google Play に登録したカードなど）。",
                "image": None,
            },
            "links": [],
        },
        {
            "section": "支払って購入を完了する",
            "title": "もう一度「確認して支払う」",
            "body": (
                "スターを買い終わると「**購入を確認**」に戻ります。"
                "もう一度 **確認して支払う** を押すと、TalePay の残高に入ります。"
            ),
            "image": "tale_guide/12.jpg",
            "links": [],
        },
        {
            "section": "支払って購入を完了する",
            "title": "残高で tale＋ を購入する",
            "body": (
                "チャージした残高で、**tale＋**（**Tale Stars Plus**）を買います。\n"
                "ホームに戻って **Tale Stars Plus** の **購入** を押し、さっきと同じ期間を選んで、"
                "いちばん下の **購入** を押してください。今度は残高が足りているので、そのまま買えます。"
            ),
            "image": "tale_guide/04.jpg",
            "tip": "まだ「残高不足」と出るとき：チャージがまだ終わっていないか、足りていません。足りない分をチャージしてください。",
            "links": [],
        },
        {
            "section": "支払って購入を完了する",
            "title": "ファイルを保存する",
            "body": "購入すると{file}が届くので、スマホにダウンロードしてください。",
            "links": [],
        },
    ],
}

# 通常の tale のファイル（1.3GBあってDiscordでは送れないので、MEGAに置いたものをリンクで渡す）
# iPhone は大きいファイルをブラウザだけでは落とせないので、MEGAのアプリを入れてもらう
TALE_FILE_URL = "https://mega.nz/file/MEUFzLTL#hMVwRU4gA0ecC-HM47eylXsfn1UAgaIitz00o2uYJcw"
MEGA_STEPS = [
    {
        "section": "ファイルをダウンロードする",
        "title": "MEGAのアプリを入れる",
        "body": (
            "**App Store**（Androidは **Google Play**）で「**MEGA**」と検索して、アプリを入れてください"
            "（赤い丸に白い **M** のアイコン）。\n"
            "アプリを開いたら **アカウントを作成** を押して、名前・メールアドレス・パスワードを入れます。\n"
            "届いた確認のメールの中のリンクを押したら、アプリでログインしてください。"
        ),
        "tip": "確認のメールが来ないとき：迷惑メールのフォルダも見てください。",
        "links": [],
    },
    {
        "section": "ファイルをダウンロードする",
        "title": "ファイルをダウンロード",
        "body": (
            "下の **ファイルを開く** を押すと、MEGAのアプリでファイルが開きます。\n"
            "**ダウンロード** を押して、終わるまで待ってください（1.3GBあるので、Wi-Fiがおすすめです）。"
        ),
        "tip": "Safariで開いてしまったとき：「アプリで開く」を押すか、リンクをコピーしてMEGAのアプリに貼ってください。",
        "links": [("ファイルを開く", TALE_FILE_URL)],
    },
]


# /チート で出す案内（チケットの注文とは関係なく、スタッフがその場に出す）。
# 証明書のことはスタッフが別で済ませる前提で、チートの買い方だけを出す。
# steps : SHOP_STEPS のキー
COMMAND_GUIDES = {
    "taleplus": {"label": "tale＋", "steps": "tale"},
    # 通常の tale はあとで足す（手順が届いたら SHOP_STEPS に書いて、ここに1行足す）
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
    return _fill(steps, device, product.get("search") or "商品", file_text)


def _fill(steps, device, search, file_text):
    """手順の文の {…} を埋めて、画面に出す形にする。"""
    filled = []
    for step in steps:
        if is_android(device) and step.get("android"):
            step = {**step, **step["android"]}      # Android だけ違う手順（支払い方など）
        filled.append({
            "title": step["title"],
            "body": step["body"].format(
                bundle_id=BUNDLE_ID,
                password=CERT_PASSWORD,
                search=search,
                file=file_text,
            ),
            "links": list(step["links"]),
            "section": step.get("section"),
            "image": step.get("image"),     # assets/ の中の画像（赤枠がタップする場所）
            "tip": step.get("tip"),
        })
    return filled


# 購入前のお客様に出してはいけない言葉（購入先・署名サイト・設定値）。AIの返事にこれが入っていたら止める
PAID_ONLY_TERMS = [
    "regear", "talepay", "ipasign", BUNDLE_ID, TALE_FILE_URL.split("/")[-1].split("#")[0],   # tale のファイル（MEGA）も購入前は出さない
    *{url.split("/")[2] for steps in (SIGN_SETUP_STEPS, *SHOP_STEPS.values(), [FINAL_STEP], MEGA_STEPS)
      for step in steps for _, url in step["links"]},
]


def contains_paid_only_info(text):
    text = (text or "").lower()
    return any(term.lower() in text for term in PAID_ONLY_TERMS)


def command_guide_steps(guide_key, device=None):
    """/チート で出す案内の手順の一覧（チートの買い方だけ）。"""
    shop = SHOP_STEPS[COMMAND_GUIDES[guide_key]["steps"]]
    file_text = "ファイル" if is_android(device) else IOS_FILE_TEXT.get(COMMAND_GUIDES[guide_key]["steps"], "ファイル")
    return _fill(shop, device, "商品", file_text)


def guide_text_for_order(product_key, device):
    """購入した商品・端末の手順だけを、AIに渡す文にする。"""
    product = PRODUCTS.get(product_key) or PRODUCTS["bs"]
    device_label = "Android" if is_android(device) else "iPhone"
    lines = [f"### {product['label']} の導入手順（{device_label}）"]
    for i, step in enumerate(guide_steps(product_key, device), 1):
        body = step["body"].replace("**", "")
        links = "".join(f"\n（{label}：{url}）" for label, url in step["links"])
        tip = f"\n（うまくいかないとき：{step['tip']}）" if step.get("tip") else ""
        lines.append(f"{i}. {step['title']}\n{body}{links}{tip}")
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
