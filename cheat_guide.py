"""チートの導入手順（チケットの中で1ステップずつ案内する文）。

文を直したいときは、このファイルだけ書き換えればよい。
- PRODUCTS     : チケットのメニューに出す商品
- SALE         : 期間限定のセール（値段と、いつからいつまでか）
- 各ステップは {"title": 見出し, "body": 本文, "links": [(ボタンの文字, URL), ...]}
  あってもなくてもよいもの："section"（まとまりの名前）・"image"（assets/ の中の画像）・
  "tip"（うまくいかないとき）・"image_note"（画像の下の一言）・"android"（Android だけ差し替える title・body・image）
- 見出し・本文・うまくいかないときの中の {password} {search} {file} {ipa} は自動で置き換わる
- iPhone は「証明書を作ってもらう（UDIDを送る）」から始まり、証明書が届くまで先に進めない
- 文は、専門用語を何も知らない人向けに書く（書き方の決まりは CLAUDE.md の「導入の案内の文の書き方」）
- アプリにするのは GBox（GBOX_STEPS。tale・bsre 共通）
- bsre（iPhone）は REGeared での買い方 → GBox で入れる。bsre の Android・bsクラックは案内をまだ作っていないので何も出さない
- tale の Android はスタッフに引き継ぐ（"handoff"）
"""
import re
import time
from datetime import datetime, timedelta, timezone


REGEAR_URL = "https://regear.cc/r/84NbBc"
GLOW_NOTE = "赤く光っているところを押します"
STEPS_NOTE = "①→②の順に押します"
# bsre の写真のスターの数（2500）は前の録画（Signify Pro 付き）のもの。期間でも変わるので「例」と書く
EXAMPLE_GLOW_NOTE = GLOW_NOTE + "（写真のスターの数と値段は例です。お客様の画面と違っていても大丈夫です）"
CERT_PASSWORD = "1"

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
        "guide": "regear_gbox",  # 入金後の案内は UDID → REGeared での買い方 → GBox で入れる（BS_STEPS。iPhoneだけ）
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
        "guide": "tale_ipa",   # 入金後の案内は通常の tale の入れ方（TALE_IPA_STEPS）。tale＋の買い方（SHOP_STEPS["tale"]）は /導入 だけ
        "search": "",
        "price": 3000,
    },
}

# 期間限定のセール。start〜until の間だけ、ここの値段になる。過ぎたら、何もしなくても元の値段に戻る。
# 終わっても消さなくてよい（セール中に確定した注文を、その値段のままにするのに使う）。次のセールのときに書き換える。
# 値段を出すときは、PRODUCTS の "price" や BODY_PRICE をそのまま使わずに、下の product_price()・body_price() を使う
SALE = {
    "start": 1798157820,         # 2026年12月25日 9:17（日本時間。お知らせを出したとき）
    "until": 1798251480,         # 2026年12月26日 11:18（日本時間）
    "products": {"bs": 4000},    # 導入（証明書込み）の料金。書いていない商品は、いつもの料金のまま
    "body": 7500,                # bsre 本体・期限の延長（1ヶ月）の代金
}
_JST = timezone(timedelta(hours=9))


def on_sale(*moments):
    """渡した時刻のどれか1つでもセール中なら True（何も渡さなければ、今）。None は数えない。"""
    if not SALE:
        return False
    return any(m and SALE["start"] <= m < SALE["until"] for m in (moments or (time.time(),)))


def product_price(key, *moments):
    """導入（証明書込み）の料金。渡した時刻（なければ今）がセール中なら、セールの料金。決まっていない商品は None。"""
    price = (PRODUCTS.get(key) or {}).get("price")
    sale = SALE["products"].get(key) if on_sale(*moments) else None
    return sale if price and sale else price


def body_price(*moments):
    """bsre 本体（1ヶ月）の代金。渡した時刻（なければ今）がセール中なら、セールの代金。"""
    return SALE["body"] if on_sale(*moments) and SALE.get("body") else BODY_PRICE


def sale_until_text():
    """セールが終わる日と時刻（例：12月26日 11:18）。"""
    end = datetime.fromtimestamp(SALE["until"], _JST)
    return f"{end.month}月{end.day}日 {end:%H:%M}"


def product_price_text(key):
    """料金表・AIに出す料金。セール中は、いつまでかも書く。"""
    price, now = PRODUCTS[key]["price"], product_price(key)
    if now == price:
        return f"**¥{price:,}**（証明書込み）"
    return f"~~¥{price:,}~~ **¥{now:,}**（証明書込み・{sale_until_text()} までのセール）"


def product_description(key):
    """チケットのメニューに出す説明。セール中は、料金のところをセールの料金にする。"""
    text, price, now = PRODUCTS[key]["description"], PRODUCTS[key].get("price"), product_price(key)
    return text if now == price else text.replace(f"¥{price:,}", f"⏰セール中 ¥{now:,}", 1)

# 1. 証明書を作る：お客様がUDIDを調べて「UDIDを送る」から送る → りなのDMに届く →
#    スタッフが証明書を作って、このチケットに送る。届くまでお客様は先に進めない（"cert": True）。
#    証明書のファイルがチケットに届く（またはスタッフが「証明書を送った」を押す）と、自動で次に進む。
UDID_SITE_URL = "https://udid.tech/download-profile"
CERT_STEP = {
    "title": "証明書を作ってもらう（UDIDを送る）",
    "body": (
        "**🔑 証明書とは？**\n"
        "iPhoneにチートのアプリを入れるために必要な、**お客様のiPhone専用の「許可証」のようなファイル**です。\n"
        "**こちらで作ってお渡しします**（料金に込み）。お客様が自分で用意したり、買ったりするものではありません。\n\n"
        "作るには、iPhoneの **UDID**（iPhone1台ごとに違う番号）が必要です。次の順に調べて、送ってください。\n"
        "① 下の **UDIDを調べる** を押し、「**Discordを退出**」と出たら **サイトを見る** を押します（サーバーから抜けることはありません）\n"
        "② 開いた画面の右下に **コンパスのマーク** があれば押して、**Safari**（iPhoneにはじめから入っている、サイトを見るアプリ）で開き直します\n"
        "③ サイトの案内どおりに、プロファイル（UDIDを調べるためのファイル）をダウンロードします。**許可** と出たら押します\n"
        "④ **設定** アプリを開き、上の方に出る **プロファイルがダウンロードされました** を押して、**インストール** を押します（パスコードを聞かれたら入れます）\n"
        "⑤ Safari に戻ると、サイトに `00000000-0000000000000000` のような文字（これがUDID）が出るので、全部コピーします\n"
        "⑥ Discord のこの案内に戻り、下の **UDIDを送る** を押して、コピーしたUDIDを貼り付けて送ります\n\n"
        "送れると、下に「**⏳ 証明書を作っています**」と出ます。あとは **スタッフが証明書を作って、このチケットに送るのを待つだけ** です。"
    ),
    "links": [("UDIDを調べる", UDID_SITE_URL)],
    "udid": True,       # チケットの案内に「UDIDを送る」ボタンを付ける
    "cert": True,       # 証明書が届くまで「できた」で先に進めない
    "tip": (
        "プロファイルのダウンロードは Safari でしかできません。"
        "③でうまくいかないときは、下の **UDIDを調べる** を長押ししてリンクをコピーし、Safari を開いて、文字を入れるところに貼り付けて開いてください。"
    ),
}

# スタッフに引き継ぐステップ（入れ方の案内をまだ作っていないもの）。"handoff": True だと
# 「できた」「戻る」を出さず、ここで止まる（スタッフがチケットで案内する）。
HANDOFF_ANDROID_STEP = {
    "title": "スタッフがご案内します",
    "body": (
        "Android は証明書がいらないので、UDIDを送ったりする必要はありません。\n"
        "**入れ方は、スタッフがこのチケットで1つずつご案内します。** 少しお待ちください。"
    ),
    "links": [],
    "handoff": True,
}


# チートを買う（ショップごと）
SHOP_STEPS = {
    # bsre：REGeared（Telegramのミニアプリ）で、bsre を Telegram Stars をチャージした残高で買う。
    # Signify Pro（TestFlight で入れる追加機能）は今使えないので付けない（入れるのは GBox）。
    # 手順と画像はオーナーの画面録画のとおり。画像は assets/bsre_guide/
    # （tools/bsre_guide/make_images.py で作る。押すところが赤く光る。09・10・13 は Signify Pro なしに手で直した）
    "regear": [
        {
            "section": "準備",
            "title": "Telegramを入れる",
            "body": (
                "{search} は、**Telegram**（テレグラム）というアプリの中のお店 **REGeared** で買います。\n"
                "-# Telegram は、LINE のようなメッセージのアプリです。\n"
                "① **App Store** で「**Telegram**」と検索して、アプリを入れます\n"
                "② Telegram を開いて、画面の案内どおりに電話番号を入れます\n"
                "③ SMS（ショートメッセージ）で届いた数字を入れます\n"
                "ログインできたら準備OKです。買うのは5分ほどで終わります。\n"
                "-# 💰 {search} 本体は、ここでお客様ご自身で買います（こちらの料金は「導入のお手伝い＋証明書」の分です）。お金がかかるのは、買う手順の最後です。"
            ),
            "tip": "もう Telegram を使っている方は、入れ直さなくて大丈夫です。そのまま **できた** を押してください。",
            "links": [],
        },
        {
            "section": "1. REGearedを開く",
            "title": "お店のリンクを開く",
            "body": (
                "① 下の **REGearedを開く**（お店のリンク）を押します\n"
                "② 「**Discordを退出**」と出たら、青い **サイトを見る** を押します\n"
                "**REGeared** と書かれたページが開けばOKです。\n"
                "-# 「Discordを退出」は、Discord の外のサイトを開くときの確認です。サーバーから抜けることはありません。"
            ),
            "image": "bsre_guide/01.jpg", "image_note": GLOW_NOTE,
            "links": [("REGearedを開く", REGEAR_URL)],
        },
        {
            "section": "1. REGearedを開く",
            "title": "OPEN APP を押す",
            "body": (
                "**REGeared** と書かれたページのまん中あたりにある、青い **OPEN APP** を押します。\n"
                "押すと「**“Telegram” で開きますか?**」と出るので、そのまま続けて、**キャンセル** の右の **開く** を押してください。\n"
                "-# 上のほうにある **開く** や **DOWNLOAD** は押しません。\n"
                "-# ページを閉じてしまったときは、下の **REGearedを開く** から、もう一度開けます。"
            ),
            "image": "bsre_guide/02.jpg", "image_note": GLOW_NOTE,
            "links": [("REGearedを開く", REGEAR_URL)],
        },
        {
            "section": "1. REGearedを開く",
            "title": "Telegramで開く",
            "body": (
                "「**“Telegram” で開きますか?**」と出たら、**キャンセル** の右の **開く** を押します。\n"
                "Telegram が開いて、上に **REGeared** と書かれたお店の画面が出ればOKです。\n"
                "-# もう **開く** を押して、お店の画面が出ている方は、そのまま **できた** を押してください。"
            ),
            "image": "bsre_guide/03.jpg", "image_note": GLOW_NOTE,
            "tip": (
                "お店の画面も「開きますか?」の画面も出ていないときは、この案内の **戻る** でひとつ前に戻り、もう一度 **OPEN APP** を押してください。"
                "押しても何も起きないときは、Telegram が入っていて、ログインできているか確かめてください。"
            ),
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "カタログを開く",
            "body": (
                "**REGeared**（お店）の画面のいちばん下に並んでいるボタンの中から、**カタログ**（ゲームのコントローラーの絵）を押します。\n"
                "「**カタログ**」と大きく書かれた、商品の一覧が開けばOKです。\n"
                "-# 画面のほかのボタンは、押さなくて大丈夫です。"
            ),
            "image": "bsre_guide/04.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "bsre を選ぶ",
            "body": (
                "商品の一覧の中から、大きく **bsre1.** と書かれた絵を押します。\n"
                "-# 「1.」が付いていますが、これが bsre です。\n"
                "**BSRE** と書かれた画面が開けばOKです。"
            ),
            "image": "bsre_guide/05.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "「今すぐ購入」を押す",
            "body": (
                "**BSRE** の画面が開いたら、「**利用可能なプラン**」の表の下にある、青い **今すぐ購入** を押します。\n"
                "-# 押しても、まだお金はかかりません。使う期間は、次の画面で選びます。"
            ),
            "image": "bsre_guide/06.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "期間を選ぶ",
            "body": (
                "① 使いたい期間を押します（**1週間**・**1ヶ月**・**3ヶ月** など、お好きなもので大丈夫です）\n"
                "② いちばん下の青い **購入** を押します\n"
                "-# 写真は **1ヶ月** を選んだ例です。⭐ の左の数字が、払う **スター**（Telegram の中のお店で使う、ポイントのようなもの）の数です。「$」はドルの値段です。\n"
                "-# 押しても、まだお金はかかりません。実際に払う金額（円）は、あとでスターを買う画面に出ます。"
            ),
            "image": "bsre_guide/07.jpg", "image_note": STEPS_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "「2台目の端末」は付けない",
            "body": (
                "「**2台目の端末**」と出ます。もう1台のスマホでも使うか、という質問です。\n"
                "使うのはこのiPhone 1台なので、上の **アドオンなし**（追加しない、という意味）を押します。\n"
                "-# 下の **2台目の端末** は押しません（スターが多くかかります）。"
            ),
            "image": "bsre_guide/08.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "Signify Pro は付けない",
            "body": (
                "続けて「**Signify Pro**」と出ます。さっきと似た画面ですが、別の質問です。\n"
                "ここでも、上の **アドオンなし**（追加しない）を押します。\n"
                "⚠️ 下の **Signify Pro** は、今は修理中で使えません。押さないでください。\n"
                "-# アプリは、あとで **GBox** という別のアプリを使って入れます（そのときに案内します）。"
            ),
            "image": "bsre_guide/09.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "注文を確かめて「はい、購入します」",
            "body": (
                "「**購入の確認**」と出ます。次の順に進めてください。\n"
                "① 買うものが **BSRE** の1つだけになっているか確かめます\n"
                "② **合計** の数（払うスターの数。1ヶ月なら **2000**）を覚えます（このあと使います）\n"
                "③ 右の青い **はい、購入します** を押します\n"
                "-# 押しても、まだお金はかかりません。このあとスターを買うときに、はじめて支払います。"
            ),
            "image": "bsre_guide/10.jpg", "image_note": GLOW_NOTE,
            "tip": "**Signify Pro** など、BSRE のほかにも入っていたら、**キャンセル** を押して、ひとつ前からやり直してください（この案内の **戻る** で、前の説明を見られます）。",
            "links": [],
        },
        {
            "section": "3. スターをチャージ",
            "title": "「残高から支払う」を押す",
            "body": (
                "「**お支払い方法を選択してください**」と出たら、星のマークが付いた **残高から支払う** を押します。上のカードのマークは押しません。\n"
                "-# ここでは、スター（ポイントのようなもの）で払います。「残高」は、今持っているスターの数です。\n"
                "-# スターはこのあと買うので、まだ持っていなくて大丈夫です。"
            ),
            "image": "bsre_guide/11.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "3. スターをチャージ",
            "title": "「チャージ」を押す",
            "body": (
                "はじめはスターを持っていない（残高が0）ので、「**スターが足りません**」と出ます。失敗ではありません。\n"
                "右の青い **チャージ** を押します。\n"
                "-# 「チャージ」は、必要な数のスターを買って、残高に入れることです。"
            ),
            "image": "bsre_guide/12.jpg", "image_note": EXAMPLE_GLOW_NOTE,
            "links": [],
        },
        {
            "section": "3. スターをチャージ",
            "title": "買うスターの数を選ぶ",
            "body": (
                "**残高をチャージ** の画面が開きます。ここで、買うスターの数を選びます。\n"
                "① 少し前の「**購入の確認**」に出ていた **合計** と同じ数を押します（1ヶ月なら **2000**）。押したものは、左の丸が青くなります\n"
                "② いちばん下の青い **支払いに進む** を押します\n"
                "-# 数の下の「$」は、ドルの値段です（円の金額は、あとでスターを買う画面に出ます）。"
            ),
            "image": "bsre_guide/13.jpg", "image_note": STEPS_NOTE,
            "tip": "ちょうどの数がないときは、一覧の最後の **カスタム** を押して、合計と同じ数を入れてください。",
            "links": [],
        },
        {
            "section": "4. 支払う",
            "title": "「Telegram Stars」を押す",
            "body": (
                "支払い方法を選ぶ画面が開きます。上に、選んだスターの数が出ています。\n"
                "いちばん下の、星のマークが付いた **Telegram Stars** を押します。\n"
                "-# **Telegram Stars** は、スターのことです。カードのマークなど、上の4つは押しません。"
            ),
            "image": "bsre_guide/14.jpg", "image_note": EXAMPLE_GLOW_NOTE,
            "links": [],
        },
        {
            "section": "4. 支払う",
            "title": "「確認して支払う」を押す",
            "body": (
                "Telegram に戻って「**購入を確認**」と出たら、青い **確認して支払う** を押します（ボタンには、スターの数も出ています）。\n"
                "-# 実際にお金を払うのは、このあとに出る Apple の支払いの画面です。"
            ),
            "image": "bsre_guide/15.jpg", "image_note": EXAMPLE_GLOW_NOTE,
            "links": [],
        },
        {
            "section": "4. 支払う",
            "title": "スターを買う（Apple で支払う）",
            "body": (
                "「◯◯ **スターが必要です**」と出たら、ここでスターを買います。**実際にお金を払うのは、このステップです。**\n"
                "① いちばん上の行（必要な数のスターが買えるもの）を押します。値段は、行の右に出ています\n"
                "② Apple の支払いの画面が出るので、画面の案内どおりに支払います（Face ID など）\n"
                "支払いが終わったら、Discord のこの案内に戻って **できた** を押してください。\n"
                "-# 下の行は、スターの数が多く、値段も高いので押しません。"
            ),
            "image": "bsre_guide/16.jpg", "image_note": EXAMPLE_GLOW_NOTE,
            "tip": "支払い方は、App Store でアプリを買うときと同じです（お客様の Apple ID で払います）。支払ったあとの画面で迷ったときは、**うまくいかない** を押してください。",
            "links": [],
        },
        {
            "title": "お支払いありがとうございました",
            "body": (
                "ここまでお疲れさまでした。\n"
                "**この先（アプリを入れるところ）は、スタッフがこのチケットでご案内します。** 少しお待ちください。"
            ),
            "links": [],
            "handoff": True,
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

ORANGE_NOTE = "オレンジの枠のところを押します"     # tale の ipa のダウンロードの画像（枠がオレンジ）

# 証明書（zip）を「ファイル」アプリに入れる（tale・bsre 共通）
CERT_SAVE_STEPS = [
    {
        "section": "証明書を「ファイル」アプリに入れる",
        "title": "証明書を保存する",
        "body": (
            "スタッフがこのチケットに送った **証明書**（お客様のiPhone専用の「許可証」のようなファイル）を、iPhoneの中に保存します。\n"
            "証明書は、名前の最後が「**.zip**」のファイルです。このチケットを上にさかのぼると見つかります。\n"
            "① 証明書のファイルを押して開きます\n"
            "② 共有ボタン（四角から上に矢印が出ているマーク）を押します\n"
            "③ **\"ファイル\"に保存** を押します\n"
            "④ **このiPhone内** を選んで、右上の **保存** を押します\n"
            "-# zip は、いくつかのファイルを1つにまとめたものです。中身は次のステップで取り出します。"
        ),
        "tip": "証明書のファイルが見つからないときは、**うまくいかない** を押してください。スタッフがご案内します。",
        "links": [],
    },
    {
        "section": "証明書を「ファイル」アプリに入れる",
        "title": "証明書の中身を取り出す（解凍）",
        "body": (
            "保存した証明書（zip）から、中のファイルを取り出します（これを「解凍」といいます）。\n"
            "① iPhoneにはじめから入っている「**ファイル**」アプリを開きます\n"
            "② 下の **ブラウズ** を押して、**このiPhone内** を開きます\n"
            "③ 保存した証明書（名前の最後が「**.zip**」）を **1回だけ** 押します。自動でフォルダができます\n"
            "④ できたフォルダを押して開きます（この先「証明書のフォルダ」と呼びます）\n"
            "中に、名前の最後が「**.p12**」と「**.mobileprovision**」の2つのファイルがあればOKです（見るだけで、押しません）。\n"
            "🔐 **証明書のパスワードは「{password}」です**。あとで使うので覚えておいてください。"
        ),
        "tip": "証明書（zip）が見つからないときは、**戻る** でひとつ前に戻って、もう一度保存してください。",
        "links": [],
    },
]

# GBox で ipa をアプリにする（tale・bsre 共通。前に使っていた署名サイトは使えなくなった）。
# 手順と画像はオーナーの画面録画2本とスクリーンショットのとおり。画像は assets/gbox_guide/
# （tools/gbox_sign_guide/make_images.py で作る。押すところが赤く光る。UDID・ファイル名・証明書の名前はぼかしてある）
# {ipa} は ipa の呼び方（「tale の ipa」「bsre の ipa」）
GBOX_URL = "https://gbox.run/"
GBOX_STEPS = [
    {
        "section": "GBoxを入れる",
        "title": "GBoxのサイトを開く",
        "body": (
            "ここからは **GBox** というアプリを使います。保存した {ipa}（アプリのもとになるファイル）を、iPhoneで使えるアプリにするためのものです。\n"
            "GBox は、GBox のサイトから入れます。\n"
            "① 下の **GBoxのサイトを開く** を押します\n"
            "② 「**Discordを退出**」と出たら **サイトを見る** を押します（写真で赤く光っているところ）\n"
            "GBox のサイトが開けばOKです。Discord のこの案内に戻って **できた** を押してください（サイトは閉じても大丈夫です）。\n"
            "-# 「Discordを退出」は、Discord の外のサイトを開くときの確認です。サーバーから抜けることはありません。"
        ),
        "image": "gbox_guide/01.jpg", "image_note": GLOW_NOTE,
        "links": [("GBoxのサイトを開く", GBOX_URL)],
    },
    {
        "section": "GBoxを入れる",
        "title": "Safariで開き直す",
        "body": (
            "GBox のサイトを **Safari**（iPhoneにはじめから入っている、サイトを見るアプリ）で開き直します。この先は Safari で進めます。\n"
            "① サイトを閉じていたら、下の **GBoxのサイトを開く** → **サイトを見る** で、もう一度開きます\n"
            "② サイトの右下の **コンパスのマーク**（丸の中に針がある形）を押します（写真で赤く光っているところ）\n"
            "Safari に切りかわって、同じサイトが開けばOKです（左上に小さく **◀ Discord** と出ます）。\n"
            "-# ここからは、Discord のこの案内と Safari を行き来しながら進めます。"
        ),
        "image": "gbox_guide/02.jpg", "image_note": GLOW_NOTE,
        "tip": (
            "コンパスのマークがないときは、下の **GBoxのサイトを開く** を長押ししてリンクをコピーし、Safari を開いて、文字を入れるところに貼り付けて開いてください。"
            "Safari で `gbox.run` と入れて開いても同じです。"
        ),
        "links": [("GBoxのサイトを開く", GBOX_URL)],
    },
    {
        "section": "GBoxを入れる",
        "title": "「GBoxに署名」を押す",
        "body": (
            "Safari で開いた GBox のサイトで進めます。\n"
            "青いボタンがたくさん並んでいるので、下へスクロールして（画面を指で上へなぞって）、**GBoxに署名** を探して押します。\n"
            "すぐ下に赤い字で「**ご自身の証明書でGBoxに署名**」と書いてあるボタンです。\n"
            "「**GBoxの署名**」という画面が開けばOKです。\n"
            "-# **GBoxカスタマイズ版** など、ほかのボタンは押しません。\n"
            "-# 「署名」は、証明書を使って、アプリをiPhoneに入れられるようにすることです。"
        ),
        "image": "gbox_guide/03.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "p12 の枠を押す",
        "body": (
            "「**GBoxの署名**」の画面で、証明書の2つのファイル（「**.p12**」と「**.mobileprovision**」）を1つずつ選びます。まずは p12 です。\n"
            "① 上の **p12** と書いてある枠を押します（写真で赤く光っているところ）\n"
            "② 出てきたメニューの **ファイルを選択** を押します\n"
            "ファイルを選ぶ画面が開けばOKです。"
        ),
        "image": "gbox_guide/04.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "「.p12」を選ぶ",
        "body": (
            "ファイルを選ぶ画面で、証明書のフォルダ（zip を押してできたフォルダ）を押して開きます。\n"
            "中にある2つのうち、名前の最後が「**.p12**」のファイルを押します（写真で赤く光っているところ）。\n"
            "サイトの画面に戻って、**p12** の枠にファイルの名前が出ていればOKです。"
        ),
        "image": "gbox_guide/05.jpg", "image_note": GLOW_NOTE,
        "tip": "証明書のフォルダが見えないときは、下の **ブラウズ** を押して、**このiPhone内** を開いてください（証明書を保存した場所です）。",
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "mp の枠を押す",
        "body": (
            "次は、もう1つのファイル（「**.mobileprovision**」）です。\n"
            "① **p12** の枠の下にある **mp** の枠（**mobileprovision 形式** と書いてあります）を押します（写真で赤く光っているところ）\n"
            "② 出てきたメニューの **ファイルを選択** を押します\n"
            "さっきと同じ、ファイルを選ぶ画面が開けばOKです。"
        ),
        "image": "gbox_guide/06.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "「.mobileprovision」を選ぶ",
        "body": (
            "さっきと同じ証明書のフォルダにある、もう1つのファイル（名前の最後が「**.mobileprovision**」。「.p12」ではない方）を押します。\n"
            "サイトの画面に戻って、**mp** の枠にもファイルの名前が出ていればOKです。\n"
            "-# 写真では名前をぼかしてあるので、最後の「vision」だけ見えています。"
        ),
        "image": "gbox_guide/07.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "パスワードを入れて「署名」",
        "body": (
            "① 「**p12証明書のパスワードを入力してください**」と書いてあるところを押して、証明書のパスワード「**{password}**」を入れます\n"
            "② **署名** を押します\n"
            "**ダウンロードしてインストール** のボタンがある画面に変わればOKです。\n"
            "-# 入れた文字は点（●）になって見えませんが、それで合っています。\n"
            "-# サイトに「署名後はすぐにインストールしてください」とあるので、時間をあけずに次のステップへ進んでください。"
        ),
        "image": "gbox_guide/08.jpg", "image_note": STEPS_NOTE,
        "tip": "画面が変わらないときは、**p12** と **mp** の両方の枠にファイルの名前が出ているか、パスワードが「{password}」かを確かめて、もう一度 **署名** を押してください。",
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "GBoxをインストール",
        "body": (
            "① **ダウンロードしてインストール** を押します（写真で赤く光っているところ）\n"
            "② ダウンロードの確認が出たら、**ダウンロード** を押します\n"
            "ホーム画面（アプリが並んでいる、いつもの画面）に **GBox**（緑のアイコン）が出ればOKです。"
        ),
        "image": "gbox_guide/09.jpg", "image_note": GLOW_NOTE,
        "tip": "GBox が開けないときは、iPhoneの **設定** アプリ → **プライバシーとセキュリティ** → **デベロッパモード** をオンにしてください（サイトの緑の字の「開発者モード」と同じものです）。",
        "links": [],
    },
    {
        "section": "GBoxに証明書を入れる",
        "title": "GBoxを開いて「設定」→「証明書管理」",
        "body": (
            "次は、**GBox** のアプリにも証明書を入れます（サイトで選んだのと同じ2つのファイルです）。\n"
            "ホーム画面の **GBox**（緑のアイコン）を開いてください。\n"
            "① 右下の **設定**（歯車のマーク）を押します\n"
            "② いちばん上の **証明書管理** を押します"
        ),
        "image": "gbox_guide/10.jpg", "image_note": STEPS_NOTE,
        "tip": "GBox が開けないときは、iPhoneの **設定** アプリ → **プライバシーとセキュリティ** → **デベロッパモード** をオンにしてください。",
        "links": [],
    },
    {
        "section": "GBoxに証明書を入れる",
        "title": "「証明書をインポートする」→「同意」",
        "body": (
            "① **証明書をインポートする**（インポート＝取り込む）を押します\n"
            "② 「**警告**」が出たら、右の **同意** を押します\n"
            "**p12証明書をインポートする** などが並んだメニューが出ればOKです。"
        ),
        "image": "gbox_guide/11.jpg", "image_note": STEPS_NOTE,
        "links": [],
    },
    {
        "section": "GBoxに証明書を入れる",
        "title": "1つ目：「.p12」を入れる",
        "body": (
            "証明書の2つのファイルを、1つずつ入れます。まず1つ目です。\n"
            "① メニューの **p12証明書をインポートする** を押します（写真で赤く光っているところ）\n"
            "② ファイルを選ぶ画面が開くので、証明書のフォルダを開いて、名前の最後が「**.p12**」のファイルを押します\n"
            "パスワードを聞かれたら、証明書のパスワード「**{password}**」を入れてください。"
        ),
        "image": "gbox_guide/12.jpg", "image_note": GLOW_NOTE,
        "tip": "証明書のフォルダが見つからないときは、「**このiPhone内**」を開いてください（証明書を保存した場所です）。",
        "links": [],
    },
    {
        "section": "GBoxに証明書を入れる",
        "title": "2つ目：「.mobileprovision」を入れる",
        "body": (
            "続けて、2つ目のファイルを入れます。\n"
            "① もう一度 **証明書をインポートする** を押して、**同意** を押します\n"
            "② メニューの **mobileprovision 説明ファイルをインポートする** を押します（写真で赤く光っているところ）\n"
            "③ 証明書のフォルダの中の、名前の最後が「**.mobileprovision**」のファイル（「.p12」ではない方）を押します\n"
            "「**私の証明書**」に、緑のチェックが付いた証明書が出ればOKです。"
        ),
        "image": "gbox_guide/13.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "アプリにする",
        "title": "{ipa} を GBox に入れる",
        "body": (
            "次は、{ipa}（名前の最後が「**.ipa**」のファイル）を GBox に入れます。\n"
            "まず、左上の **＜** を押して、ひとつ前の画面に戻ります。\n"
            "① GBox のいちばん下に並んでいる **ファイル**（フォルダのマーク）を押します\n"
            "② 右上の、四角に下向きの矢印が入ったマーク（**編集** の左）を押します\n"
            "ファイルを選ぶ画面が開くので、保存しておいた {ipa} を押します。\n"
            "GBox の一覧に {ipa} が出ればOKです。"
        ),
        "image": "gbox_guide/14.jpg", "image_note": STEPS_NOTE,
        "tip": "{ipa} が見つからないときは、「**このiPhone内**」を開いてください（保存した場所です）。",
        "links": [],
    },
    {
        "section": "アプリにする",
        "title": "{ipa} を押して「辞任」",
        "body": (
            "① 一覧の {ipa} を押します\n"
            "② メニューが出るので、赤い字の **辞任** を押します\n"
            "-# **辞任** は訳がおかしいだけで、本当は「署名」（証明書を使って、アプリをiPhoneに入れられるようにすること）のボタンです。押して大丈夫です。"
        ),
        "image": "gbox_guide/15.jpg", "image_note": STEPS_NOTE,
        "links": [],
    },
    {
        "section": "アプリにする",
        "title": "「サイン」を押す",
        "body": (
            "「**サイン設定**」が開いたら、何も変えずに、いちばん下の緑の **サイン** を押します。\n"
            "サインが終わったら、画面の案内どおりにインストールしてください。\n"
            "ホーム画面にアプリが出ればOKです。"
        ),
        "image": "gbox_guide/16.jpg", "image_note": GLOW_NOTE,
        "tip": "インストールの画面が出ないときは、GBox の **ファイル** の一覧で {ipa} をもう一度押して、**署名済みアプリをインストールする** を押してください。",
        "links": [],
    },
]

# 通常の tale の入れ方（iPhone だけ。オーナーの手順と動画どおり）
# ファイルは1.3GBあってDiscordでは送れないので、MEGAに置いたものをリンクで渡す。
# iPhone は大きいファイルをブラウザだけでは落とせないので、MEGAのアプリを入れてもらう
TALE_FILE_URL = "https://mega.nz/file/MEUFzLTL#hMVwRU4gA0ecC-HM47eylXsfn1UAgaIitz00o2uYJcw"
TALE_DOWNLOAD_STEPS = [
    {
        "section": "準備",
        "title": "空き容量を確かめる",
        "body": (
            "ファイルが大きい（約1.3GB）ので、iPhoneの空き容量が **2GB以上** あるか確かめてください。\n"
            "**設定** → **一般** → **iPhoneストレージ** で見られます。"
        ),
        "tip": "足りないときは、使っていないアプリや写真・動画を消して空けてください。",
        "links": [],
    },
    {
        "section": "準備",
        "title": "MEGAのアプリを入れる",
        "body": (
            "**App Store** で「**MEGA**」と検索して、アプリを入れてください（赤い丸に白い **M** のアイコン）。\n"
            "アプリを開いて **アカウントを作成** を押し、名前・メールアドレス・パスワードを入れます。\n"
            "届いた確認のメールの中のリンクを押したら、アプリでログインしてください。"
        ),
        "tip": "確認のメールが来ないとき：迷惑メールのフォルダも見てください。",
        "links": [],
    },
    {
        "section": "ipaをダウンロード",
        "title": "MEGAのリンクを押す",
        "body": "送られたMEGAのリンク（下の **ファイルを開く** と同じもの）を押してください。",
        "image": "tale_ipa_guide/01.jpg", "image_note": ORANGE_NOTE,
        "links": [("ファイルを開く", TALE_FILE_URL)],
    },
    {
        "section": "ipaをダウンロード",
        "title": "「サイトを見る」を押す",
        "body": "「**Discordを退出**」と出たら、**サイトを見る** を押します。\nMEGAのアプリが開きます。",
        "image": "tale_ipa_guide/02.jpg", "image_note": ORANGE_NOTE,
        "tip": "Safariで開いてしまったとき：「アプリで開く」を押すか、リンクをコピーしてMEGAのアプリに貼ってください。",
        "links": [],
    },
    {
        "section": "ipaをダウンロード",
        "title": "「…」→「ダウンロード」",
        "body": "MEGAのアプリが開いたら、右上の **…** → **ダウンロード** を押します。",
        "image": "tale_ipa_guide/03.jpg", "image_note": ORANGE_NOTE,
        "links": [],
    },
    {
        "section": "ipaをダウンロード",
        "title": "100%になるまで待つ",
        "body": (
            "右上の **⇅** マークを押すと、進み具合が見られます。\n"
            "⚠️ **100%になるまで、MEGAのアプリを開いたまま待ってください。**\n"
            "ホーム画面に戻ったり画面を消したりすると、止まることがあります。"
        ),
        "image": "tale_ipa_guide/04.jpg", "image_note": ORANGE_NOTE,
        "tip": "Wi-Fiがおすすめです。止まってしまったときは、もう一度 **…** → **ダウンロード** を押してください。",
        "links": [],
    },
    {
        "section": "ipaを「ファイル」アプリに移す",
        "title": "ipaを「ファイル」に保存",
        "body": (
            "ダウンロードしたipaはまだMEGAのアプリの中にあるだけなので、「**ファイル**」アプリに移します。\n"
            "① MEGAのアプリのホーム画面で **オフライン** を開く\n"
            "② ダウンロードしたipaの右の **…** → **エクスポート**（または **共有**）→ **\"ファイル\"に保存**\n"
            "③ **このiPhone内** を選んで、右上の **保存**"
        ),
        "links": [],
    },
]

TALE_IPA_STEPS = [*TALE_DOWNLOAD_STEPS, *CERT_SAVE_STEPS, *GBOX_STEPS]


# bsre（iPhone）：REGeared で買う → bsre の ipa を保存 → 証明書を保存 → GBox で入れる
# ※ REGeared で買ったあと ipa がどう届くかは、オーナーの録画にないので、分かったら BS_IPA_STEP を直す
BS_IPA_STEP = {
    "section": "bsreを保存",
    "title": "bsre のファイル（ipa）を保存",
    "body": (
        "購入が終わると、REGeared（Telegram）で **bsre** のファイル（名前の最後が「**.ipa**」）を受け取れます。"
        "アプリのもとになるファイルで、この先は「bsre の ipa」と呼びます。\n"
        "これを、iPhoneの中に保存します。\n"
        "① 受け取ったファイルを押して開きます\n"
        "② 共有ボタン（四角から上に矢印が出ているマーク）を押します\n"
        "③ **\"ファイル\"に保存** を押します\n"
        "④ **このiPhone内** を選んで、右上の **保存** を押します\n"
        "-# 保存先は、iPhoneにはじめから入っている「**ファイル**」アプリの中の **このiPhone内** です。あとで、ここから選びます。"
    ),
    "tip": "ファイルの受け取り方が分からないとき・購入が終わったか分からないときは、**うまくいかない** を押してください。スタッフがご案内します。",
    "links": [],
}
BS_STEPS = [
    *[step for step in SHOP_STEPS["regear"] if not step.get("handoff")],
    BS_IPA_STEP,
    *CERT_SAVE_STEPS,
    *GBOX_STEPS,
]


# bsre（iPhone）の今の流れ：本体はこちらで買って、チケットに届ける（お客様は Telegram もスターもいらない）。
# 証明書を待っている間に「bsre 本体代のお支払い」の画面を出し（main.py の render_body_pay）、
# りなが「受け取りました」を押したら本体を用意して、ダウンロードのリンクをチケットに届ける。
# 最後に、入れた bsre のアプリの「ログイン失敗」の画面で「コピー」したもの（コード入りのリンク）を送ってもらい、使えるようにする。
BODY_PRICE = 8000          # bsre 本体（1ヶ月）の、いつもの代金（出すときは body_price()）。導入代とは別。週のまとめの2割には入れない
BODY_TERM = "1ヶ月"
BODY_STEP = {
    "section": "bsre 本体を保存",
    "title": "bsre 本体を保存する",
    "body": (
        "お客様用の **bsre 本体** を、iPhoneの中に保存します。\n"
        "① 下の **bsre 本体をダウンロード** を押します\n"
        "-# 「**Discordを退出**」と出たら **サイトを見る** を押します（Discord の外のサイトを開くときの確認です。サーバーから抜けることはありません）\n"
        "② 出てきたファイル（名前の最後が「**.ipa**」）を押して開き、共有ボタン（四角から上に矢印が出ているマーク）→ **\"ファイル\"に保存** を押します\n"
        "③ **このiPhone内** を選んで、右上の **保存** を押します\n"
        "このファイルが bsre 本体（アプリのもとになるファイル）です。この先の案内では「{ipa}」と呼びます。\n"
        "⚠️ **このリンクは、ほかの人に教えないでください。** お客様のために用意したものです。"
    ),
    "tip": "リンクが開けないとき・保存のしかたが分からないときは、**うまくいかない** を押してください。スタッフがご案内します。",
    "links": [],
    "body_wait": True,     # 本体が届くまで「できた」で先に進めない（届いたらダウンロードのボタンを出す）
}
ACTIVATE_STEP = {
    "section": "bsre を使えるようにする",
    "title": "bsre を開いて、コードを送る",
    "body": (
        "**最後のステップです。** 入れた bsre を、このiPhoneで使えるようにします。\n"
        "① ホーム画面に出たアプリ（今入れた bsre）を開きます\n"
        "② 「**ログイン失敗**」と出たら、右の **コピー** を押します（写真で赤く光っているところ）\n"
        "③ Discord のこの案内に戻って、下の **コードを送る** を押します\n"
        "④ 出てきた、文字を入れるところを長押しして **ペースト** を押し、送ります\n"
        "送ると、こちらでお客様のiPhoneの bsre を使えるようにします。できたら、このチケットでお知らせします。\n"
        "-# 「ログイン失敗」は、まだ使えるようにしていないだけです。故障ではありません。\n"
        "-# 左の **有効化** は押しません（別のアプリが開きますが、使いません）。"
    ),
    "tip": "うまく送れないとき・「ログイン失敗」が出ないときは、アプリの画面のスクリーンショットを、このチケットに送ってください。スタッフがご案内します。",
    "links": [],
    "image": "bsre_guide/17.jpg", "image_note": GLOW_NOTE,
    "activate": True,      # 「できた」の代わりに「コードを送る」を出す。使えるようになったら案内が終わる
}


# チケットの案内の最初：証明書（UDID）。証明書は zip で届き、保存のしかたは CERT_SAVE_STEPS で案内する
TALE_CERT_STEP = {
    **CERT_STEP,
    "body": CERT_STEP["body"] + "\n-# 証明書は **zip**（いくつかのファイルを1つにまとめたもの）で届きます。保存のしかたは、届いたあとに案内します。",
}


# /導入 で出す案内（チケットの注文とは関係なく、スタッフがその場に出す）。
# label    : 一覧に出す名前
# what     : 「〇〇の買い方」「〇〇の入れ方」の〇〇のあと
# steps    : 手順の一覧
# file     : {file} を何と呼ぶか（IOS_FILE_TEXT のキー）
# ipa      : {ipa} を何と呼ぶか（GBox で入れるときの ipa）
# number   : まとまりの名前に 1. 2. … の番号を付ける
# ios_only : iPhone だけの案内（Android を選んでも出さない）
# done     : 最後まで進んだときの文
# /導入 種類:UDID で出す、UDIDだけを送ってもらう画面（注文・証明書の案内とは別。どの商品のお客様にも使える）
UDID_ONLY_STEP = {
    "title": "UDIDを調べて送る",
    "body": (
        "iPhoneの **UDID**（iPhone1台ごとに違う番号）が必要です。次の順に調べて、送ってください。\n"
        "① 下の **UDIDを調べる** を押し、「**Discordを退出**」と出たら **サイトを見る** を押します（サーバーから抜けることはありません）\n"
        "② 開いた画面の右下に **コンパスのマーク** があれば押して、**Safari**（iPhoneにはじめから入っている、サイトを見るアプリ）で開き直します\n"
        "③ サイトの案内どおりに、プロファイル（UDIDを調べるためのファイル）をダウンロードします。**許可** と出たら押します\n"
        "④ **設定** アプリを開き、上の方に出る **プロファイルがダウンロードされました** を押して、**インストール** を押します（パスコードを聞かれたら入れます）\n"
        "⑤ Safari に戻ると、サイトに `00000000-0000000000000000` のような文字（これがUDID）が出るので、全部コピーします\n"
        "⑥ Discord のこの案内に戻り、下の **UDIDを送る** を押して、コピーしたUDIDを貼り付けて送ります\n\n"
        "送れると、下に「**✅ UDIDを受け取りました**」と出ます。あとは、スタッフからの案内をお待ちください。"
    ),
    "links": [("UDIDを調べる", UDID_SITE_URL)],
    "udid": True,       # 「できた」の代わりに「UDIDを送る」ボタンを出す
    "tip": CERT_STEP["tip"],
}

COMMAND_GUIDES = {
    "udid": {
        "label": "UDID", "what": "送り方", "steps": [UDID_ONLY_STEP], "ios_only": True,
        "done": "このまま、スタッフからの案内をお待ちください。",
    },
    "bsre": {
        # チケットの注文と同じ手順（買い方 → GBox で入れる）。証明書は先に「UDID」で送ってもらっておく
        "label": "bsre", "what": "買い方・入れ方", "search": "bsre", "ios_only": True,
        "steps": BS_STEPS, "ipa": "bsre の ipa", "number": True,
        "done": "bsre をiPhoneに入れる案内は、ここまでです。ホーム画面にアプリが出ているか確かめてください。このあとスタッフも確認します。\nアプリが出ていない・開けないときは、このチャンネルにそのまま書き込んでください。",
    },
    "tale": {
        "label": "tale", "what": "入れ方", "steps": TALE_IPA_STEPS, "ios_only": True,
        "ipa": "tale の ipa", "number": True,
        "done": "tale をiPhoneに入れる案内は、ここまでです。ホーム画面にアプリが出ているか確かめてください。このあとスタッフも確認します。\nアプリが出ていない・開けないときは、このチャンネルにそのまま書き込んでください。",
    },
    "taleplus": {
        "label": "tale＋", "what": "買い方", "steps": SHOP_STEPS["tale"], "file": "tale",
        "done": "tale＋ の購入まで終わりました。スタッフが確認します。",
    },
}


# iPhone で届くファイルの呼び方（ショップごと）。Android はただの「ファイル」
IOS_FILE_TEXT = {
    "regear": "**ipa** という名前の入ったファイル",
    "tale": "**ios** または **ipa** とついたファイル",
}

def is_android(device):
    return device == "android"


def guide_steps(product_key, device=None, *, legacy=False, body=False):
    """商品と端末に合わせた手順の一覧を返す。空なら、チケットに案内を出さない。

    - tale（iPhone）     ：証明書を作る（UDID）→ （届いたら）ipa のダウンロード → 証明書の保存 → GBox で入れる
    - tale（Android）    ：スタッフに引き継ぐ
    - bsre（iPhone）     ：証明書を作る（UDID）→ （届いたら）REGeared での買い方 → ipa・証明書の保存 → GBox で入れる
                           legacy=True は GBox にする前に始めた注文（REGeared での買い方 → スタッフに引き継ぐ）
                           body=True は本体をこちらで買う注文（証明書 → 本体を保存 → 証明書の保存 → GBox → コードを送る）
    - bsre（Android）・bsクラック：案内はまだ作っていないので、何も出さない（スタッフが案内する）
    """
    product = PRODUCTS.get(product_key) or PRODUCTS["bs"]
    if product.get("guide") == "regear_gbox":
        if is_android(device):
            return []
        search = product.get("search") or "商品"
        if legacy:
            return _fill(SHOP_STEPS["regear"], device, search, "ファイル")
        if body:
            return _fill([TALE_CERT_STEP, BODY_STEP, *CERT_SAVE_STEPS, *GBOX_STEPS, ACTIVATE_STEP],
                         device, search, "ファイル", ipa="bsre の ipa", number=True)
        return _fill([TALE_CERT_STEP, *BS_STEPS], device, search, "ファイル", ipa="bsre の ipa", number=True)
    if product.get("guide") != "tale_ipa":
        return []
    if is_android(device):
        return _fill([HANDOFF_ANDROID_STEP], device, "商品", "ファイル")
    return _fill([TALE_CERT_STEP, *TALE_IPA_STEPS], device, "商品", "ファイル", ipa="tale の ipa", number=True)


def has_guide(product_key, device=None):
    """チケットに導入の案内を出す商品か。"""
    return bool(guide_steps(product_key, device))


def _number_sections(steps):
    """まとまりの名前に、出てくる順に 1. 2. … の番号を付ける（「準備」には付けない）。"""
    numbered, count, last = [], 0, None
    for step in steps:
        section = re.sub(r"^\d+\.\s*", "", step.get("section") or "")
        if section and section != "準備":
            if section != last:
                count += 1
                last = section
            step = {**step, "section": f"{count}. {section}"}
        numbered.append(step)
    return numbered


def _fill(steps, device, search, file_text, *, ipa="ipa", number=False):
    """手順の文の {…} を埋めて、画面に出す形にする。"""
    if number:
        steps = _number_sections(steps)
    values = {"password": CERT_PASSWORD, "search": search, "file": file_text, "ipa": ipa}
    filled = []
    for step in steps:
        if is_android(device) and step.get("android"):
            step = {**step, **step["android"]}      # Android だけ違う手順（支払い方など）
        filled.append({
            "title": step["title"].format(**values),
            "body": step["body"].format(**values),
            "links": list(step["links"]),
            "section": step.get("section"),
            "image": step.get("image"),     # assets/ の中の画像（赤枠がタップする場所）
            "tip": step["tip"].format(**values) if step.get("tip") else None,
            "image_note": step.get("image_note"),   # 画像の下の一言（なければ「赤い枠のところをタップします」）
            "udid": step.get("udid", False),
            "cert": step.get("cert", False),        # 証明書が届くまで先に進めない
            "handoff": step.get("handoff", False),  # ここから先はスタッフが案内する
            "body_wait": step.get("body_wait", False),  # bsre 本体が届くまで先に進めない
            "activate": step.get("activate", False),    # アクティベーションコードを送ってもらう
        })
    return filled


# 購入前のお客様に出してはいけない言葉（購入先・署名サイト・設定値）。AIの返事にこれが入っていたら止める
PAID_ONLY_TERMS = [
    "regear", "talepay", "gbox", TALE_FILE_URL.split("/")[-1].split("#")[0],   # tale のファイル（MEGA）も購入前は出さない
    *{url.split("/")[2] for steps in (*SHOP_STEPS.values(), TALE_IPA_STEPS)
      for step in steps for _, url in step["links"]},
]


def contains_paid_only_info(text):
    text = (text or "").lower()
    return any(term.lower() in text for term in PAID_ONLY_TERMS)


# tale だけの手順に出てくる言葉。tale 以外を買ったお客様のAIの答えに混ぜない
TALE_ONLY_TERMS = ["mega", "ipaをダウンロード"]


def contains_tale_only_info(text):
    text = (text or "").lower()
    return any(term in text for term in TALE_ONLY_TERMS)


def command_guide_device(guide_key, device):
    """iPhone だけの案内なら、端末は iPhone にそろえる。"""
    return "ios" if COMMAND_GUIDES[guide_key].get("ios_only") else device


def command_guide_steps(guide_key, device=None):
    """/導入 で出す案内の手順の一覧。"""
    guide = COMMAND_GUIDES[guide_key]
    device = command_guide_device(guide_key, device)
    file_text = "ファイル" if is_android(device) else IOS_FILE_TEXT.get(guide.get("file"), "ファイル")
    return _fill(guide["steps"], device, guide.get("search") or "商品", file_text,
                 ipa=guide.get("ipa", "ipa"), number=guide.get("number", False))


def guide_text_for_order(product_key, device, *, legacy=False, body=False):
    """購入した商品・端末の手順だけを、AIに渡す文にする。"""
    product = PRODUCTS.get(product_key) or PRODUCTS["bs"]
    device_label = "Android" if is_android(device) else "iPhone"
    lines = [f"### {product['label']} の導入手順（{device_label}）"]
    steps = guide_steps(product_key, device, legacy=legacy, body=body)
    if not steps:
        lines.append("（この商品の導入は、スタッフがこのチケットで案内する。UDID・証明書・入れ方の手順は"
                     "AIからは何も教えず、スタッフの案内を待ってもらう）")
    for i, step in enumerate(steps, 1):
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
