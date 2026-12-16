"""チートの導入手順（チケットの中で1ステップずつ案内する文）。

文を直したいときは、このファイルだけ書き換えればよい。
- PRODUCTS     : チケットのメニューに出す商品
- 各ステップは {"title": 見出し, "body": 本文, "links": [(ボタンの文字, URL), ...]}
  あってもなくてもよいもの："section"（まとまりの名前）・"image"（assets/ の中の画像）・
  "tip"（うまくいかないとき）・"image_note"（画像の下の一言）・"android"（Android だけ差し替える title・body・image）
- 見出し・本文・うまくいかないときの中の {password} {search} {file} {ipa} は自動で置き換わる
- iPhone は「証明書を作る（UDID）」から始まり、証明書が届くまで先に進めない
- アプリにするのは GBox（GBOX_STEPS。tale・bsre 共通）
- bsre（iPhone）は REGeared での買い方 → GBox で入れる。bsre の Android・bsクラックは案内をまだ作っていないので何も出さない
- tale の Android はスタッフに引き継ぐ（"handoff"）
"""
import re


REGEAR_URL = "https://regear.cc/r/84NbBc"
GLOW_NOTE = "赤く光っているところを押します"
STEPS_NOTE = "①→②の順に押します"
# bsre の写真のスターの数（2500）は前の録画（Signify Pro 付き）のもの。期間でも変わるので「例」と書く
EXAMPLE_GLOW_NOTE = GLOW_NOTE + "（写真のスターの数は例です）"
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

# 1. 証明書を作る：お客様がUDIDを調べて「UDIDを送る」から送る → りなのDMに届く →
#    スタッフが証明書を作って、このチケットに送る。届くまでお客様は先に進めない（"cert": True）。
#    証明書のファイルがチケットに届く（またはスタッフが「証明書を送った」を押す）と、自動で次に進む。
UDID_SITE_URL = "https://udid.tech/download-profile"
CERT_STEP = {
    "title": "証明書を作る（UDIDを送る）",
    "body": (
        "**🔑 証明書とは？**\n"
        "iPhoneにチートのアプリを入れるために必要な、**お客様のiPhone専用の「許可証」のようなファイル**です。\n"
        "**こちらで作ってお渡しします**（料金に込み）。お客様が自分で用意したり、買ったりするものではありません。\n\n"
        "作るのに、iPhoneの **UDID**（iPhone1台ごとに違う番号）が必要です。次の順に調べて送ってください。\n"
        "① 下の **UDIDを調べる** を **Safari** で開き、サイトの案内どおりにプロファイルをダウンロードします"
        "（「許可」を押します）\n"
        "② **設定** アプリを開き、上の方に出る **プロファイルがダウンロードされました** を押して、"
        "**インストール** を押します（パスコードを聞かれたら入れます）\n"
        "③ サイトに戻ると `00000000-0000000000000000` のような英数字（これがUDID）が出るので、コピーします\n"
        "④ 下の **UDIDを送る** を押して、コピーしたものを貼り付けて送ります\n\n"
        "送ったら、あとは **スタッフが証明書を作ってこのチケットに送るのを待つだけ** です。"
        "届いたら自動で次の案内に進みます。"
    ),
    "links": [("UDIDを調べる", UDID_SITE_URL)],
    "udid": True,       # チケットの案内に「UDIDを送る」ボタンを付ける
    "cert": True,       # 証明書が届くまで「できた」で先に進めない
    "tip": "プロファイルのダウンロードは Safari でしかできません。Chrome などで開いたときは、リンクをコピーして Safari に貼ってください。",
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
                "**App Store** で **Telegram** のアプリを入れて、ログインしてください。\n"
                "ここから先は **REGeared**（Telegramの中のお店）で {search} を買います。5分ほどで終わります。"
            ),
            "tip": "ログインは電話番号でします。SMSで届く番号を入れてください。",
            "links": [],
        },
        {
            "section": "1. REGearedを開く",
            "title": "リンクを開く",
            "body": (
                "下の **REGearedを開く** を押します。\n"
                "「Discordを退出」と出たら **サイトを見る** を押してください。"
            ),
            "image": "bsre_guide/01.jpg", "image_note": GLOW_NOTE,
            "links": [("REGearedを開く", REGEAR_URL)],
        },
        {
            "section": "1. REGearedを開く",
            "title": "OPEN APP を押す",
            "body": "開いたページの **OPEN APP** を押します。",
            "image": "bsre_guide/02.jpg", "image_note": GLOW_NOTE,
            "links": [("REGearedを開く", REGEAR_URL)],
        },
        {
            "section": "1. REGearedを開く",
            "title": "Telegramで開く",
            "body": "「\"Telegram\" で開きますか？」と出たら **開く** を押します。Telegram の中で REGeared が開きます。",
            "image": "bsre_guide/03.jpg", "image_note": GLOW_NOTE,
            "tip": "Telegram が入っていて、ログインできているか確かめてください。",
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "カタログを開く",
            "body": "下のバーの **カタログ** を押します。",
            "image": "bsre_guide/04.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "bsre を選ぶ",
            "body": "**bsre1.** と書かれたものを押します。",
            "image": "bsre_guide/05.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "今すぐ購入を押す",
            "body": "**BSRE** の画面が開くので、**今すぐ購入** を押します。",
            "image": "bsre_guide/06.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "期間を選ぶ",
            "body": (
                "① 使いたい期間を選びます（1週間・1ヶ月・3ヶ月など。お好きなもので大丈夫です）\n"
                "② **購入** を押します"
            ),
            "image": "bsre_guide/07.jpg", "image_note": STEPS_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "「2台目の端末」は付けない",
            "body": "「2台目の端末」と出たら、**アドオンなし** を押します。",
            "image": "bsre_guide/08.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "Signify Pro は付けない",
            "body": (
                "「Signify Pro」と出たら、上の **アドオンなし** を押します。\n"
                "Signify Pro は今使えないので、付けないでください（アプリは、あとで **GBox** で入れます）。"
            ),
            "image": "bsre_guide/09.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "2. bsreを選ぶ",
            "title": "購入を確かめる",
            "body": (
                "「購入の確認」が **BSRE だけ** になっているか確かめて、**はい、購入します** を押します。\n"
                "（Signify Pro が入っていたら **キャンセル** して、ひとつ前からやり直してください）\n"
                "**合計** の数（スターの数。1ヶ月なら **2000**）は、このあと使うので覚えておいてください。"
            ),
            "image": "bsre_guide/10.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "3. スターをチャージ",
            "title": "残高から支払う",
            "body": "「お支払い方法を選択してください」と出たら **残高から支払う** を押します。",
            "image": "bsre_guide/11.jpg", "image_note": GLOW_NOTE,
            "links": [],
        },
        {
            "section": "3. スターをチャージ",
            "title": "チャージを押す",
            "body": "はじめは残高が0なので「スターが足りません」と出ます。**チャージ** を押します。",
            "image": "bsre_guide/12.jpg", "image_note": EXAMPLE_GLOW_NOTE,
            "links": [],
        },
        {
            "section": "3. スターをチャージ",
            "title": "チャージする数を選ぶ",
            "body": (
                "① さっきの **合計** と同じ数のスターを選びます（例：合計が2000なら **2000**）\n"
                "② **支払いに進む** を押します"
            ),
            "image": "bsre_guide/13.jpg", "image_note": STEPS_NOTE,
            "tip": "ちょうどの数がないときは、下のバーを動かすか **カスタム** で、合計と同じ数にしてください。",
            "links": [],
        },
        {
            "section": "4. 支払う",
            "title": "Telegram Stars を選ぶ",
            "body": "支払い方法の画面が開くので、いちばん下の **Telegram Stars** を押します。",
            "image": "bsre_guide/14.jpg", "image_note": EXAMPLE_GLOW_NOTE,
            "links": [],
        },
        {
            "section": "4. 支払う",
            "title": "確認して支払う",
            "body": "Telegram に戻って「購入を確認」と出たら、**確認して支払う** を押します。",
            "image": "bsre_guide/15.jpg", "image_note": EXAMPLE_GLOW_NOTE,
            "links": [],
        },
        {
            "section": "4. 支払う",
            "title": "スターを買う",
            "body": (
                "「◯◯スターが必要です」と出たら、**いちばん上**（必要な数のスター）を押して、"
                "Apple の画面で支払います（Face ID など）。\n"
                "支払いが終わったら「できた」を押してください。"
            ),
            "image": "bsre_guide/16.jpg", "image_note": EXAMPLE_GLOW_NOTE,
            "tip": "支払いはお客様のApple IDで行います（App Storeでアプリを買うときと同じです）。",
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
        "title": "証明書を保存",
        "body": (
            "送られた証明書（**zip**）を開いて、共有ボタン → **\"ファイル\"に保存** → "
            "**このiPhone内** に保存してください。"
        ),
        "links": [],
    },
    {
        "section": "証明書を「ファイル」アプリに入れる",
        "title": "証明書を解凍する",
        "body": (
            "「ファイル」アプリでzipを **1回タップ** すると、自動で解凍されてフォルダになります。\n"
            "フォルダの中に「**〜.p12**」と「**〜.mobileprovision**」の2つがあればOKです。\n"
            "🔐 **証明書のパスワードは「{password}」です**（どのお客様も同じです）。あとで使うので覚えておいてください。"
        ),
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
            "ここからは **GBox** というアプリを使って、{ipa} をアプリにします。\n"
            "下の **GBoxのサイトを開く** を押して、「**Discordを退出**」と出たら **サイトを見る** を押します。"
        ),
        "image": "gbox_guide/01.jpg", "image_note": GLOW_NOTE,
        "links": [("GBoxのサイトを開く", GBOX_URL)],
    },
    {
        "section": "GBoxを入れる",
        "title": "Safariで開く",
        "body": "サイトが開いたら、右下の **コンパスのマーク** を押して、**Safari** で開き直します。",
        "image": "gbox_guide/02.jpg", "image_note": GLOW_NOTE,
        "tip": "コンパスのマークがないとき：下の **GBoxのサイトを開く** を長押しして、リンクをコピーし、Safari に貼ってください。",
        "links": [("GBoxのサイトを開く", GBOX_URL)],
    },
    {
        "section": "GBoxを入れる",
        "title": "「GBoxに署名」を押す",
        "body": "下にスクロールして、「**ご自身の証明書でGBoxに署名**」と書いてある **GBoxに署名** を押します。",
        "image": "gbox_guide/03.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "p12 の枠を押す",
        "body": "「**GBoxの署名**」の画面が開いたら、上の **p12** の枠を押して、**ファイルを選択** を押します。",
        "image": "gbox_guide/04.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "「.p12」を選ぶ",
        "body": "証明書のフォルダを開いて、名前の最後が「**.p12**」のファイルを選びます。",
        "image": "gbox_guide/05.jpg", "image_note": GLOW_NOTE,
        "tip": "証明書のフォルダは「**このiPhone内**」にあります（前のステップで保存したところ）。",
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "mp の枠を押す",
        "body": "次に、下の **mp** の枠を押して、**ファイルを選択** を押します。",
        "image": "gbox_guide/06.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "「.mobileprovision」を選ぶ",
        "body": "同じフォルダの、もう1つのファイル（名前の最後が「**.mobileprovision**」。p12じゃない方）を選びます。",
        "image": "gbox_guide/07.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "パスワードを入れて「署名」",
        "body": (
            "① 「**p12証明書のパスワードを入力してください**」の欄に「**{password}**」と入れる\n"
            "② **署名** を押す"
        ),
        "image": "gbox_guide/08.jpg", "image_note": STEPS_NOTE,
        "links": [],
    },
    {
        "section": "GBoxを入れる",
        "title": "GBoxをインストール",
        "body": (
            "**ダウンロードしてインストール** を押します。\n"
            "ダウンロードの確認が出たら、**ダウンロード** を押すだけです。\n"
            "ホーム画面に **GBox**（緑のアイコン）が出ればOKです。"
        ),
        "image": "gbox_guide/09.jpg", "image_note": GLOW_NOTE,
        "tip": (
            "GBoxが開けないとき：**設定** → **プライバシーとセキュリティ** → **デベロッパモード** を"
            "オンにしてください（画面の緑の字にも書いてあります）。"
        ),
        "links": [],
    },
    {
        "section": "GBoxに証明書を入れる",
        "title": "「設定」→「証明書管理」",
        "body": "**GBox** を開いて、右下の **設定** → いちばん上の **証明書管理** を押します。",
        "image": "gbox_guide/10.jpg", "image_note": STEPS_NOTE,
        "links": [],
    },
    {
        "section": "GBoxに証明書を入れる",
        "title": "「証明書をインポートする」→「同意」",
        "body": "**証明書をインポートする** を押して、「警告」が出たら **同意** を押します。",
        "image": "gbox_guide/11.jpg", "image_note": STEPS_NOTE,
        "links": [],
    },
    {
        "section": "GBoxに証明書を入れる",
        "title": "p12 を入れる",
        "body": (
            "**p12証明書をインポートする** を押して、さっきと同じように「**.p12**」のファイルを選びます。\n"
            "パスワードを聞かれたら「**{password}**」と入れてください。"
        ),
        "image": "gbox_guide/12.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "GBoxに証明書を入れる",
        "title": "mobileprovision を入れる",
        "body": (
            "もう一度 **証明書をインポートする** → **同意** を押して、"
            "今度は **mobileprovision 説明ファイルをインポートする** を押し、「**.mobileprovision**」のファイルを選びます。\n"
            "「**私の証明書**」に、緑のチェックが付いた証明書が出ればOKです。"
        ),
        "image": "gbox_guide/13.jpg", "image_note": GLOW_NOTE,
        "links": [],
    },
    {
        "section": "アプリにする",
        "title": "{ipa} を GBox に入れる",
        "body": (
            "① 左上の **＜** で戻って、下の **ファイル** を押す\n"
            "② 右上の **四角に矢印のマーク**（「編集」の左）を押して、保存した {ipa} を選ぶ\n"
            "一覧に {ipa} が出ればOKです。"
        ),
        "image": "gbox_guide/14.jpg", "image_note": STEPS_NOTE,
        "tip": "{ipa} は「**このiPhone内**」に保存してあります。",
        "links": [],
    },
    {
        "section": "アプリにする",
        "title": "{ipa} を押して「辞任」",
        "body": "一覧の {ipa} を押して、赤い字の **辞任**（「署名」のことです）を押します。",
        "image": "gbox_guide/15.jpg", "image_note": STEPS_NOTE,
        "links": [],
    },
    {
        "section": "アプリにする",
        "title": "「サイン」を押す",
        "body": (
            "「**サイン設定**」が開いたら、何も変えずに、いちばん下の緑の **サイン** を押します。\n"
            "終わったら、画面の案内どおりにインストールしてください。\n"
            "ホーム画面にアプリが出れば完了です。"
        ),
        "image": "gbox_guide/16.jpg", "image_note": GLOW_NOTE,
        "tip": "インストールの画面が出ないとき：一覧の {ipa} をもう一度押して、**署名済みアプリをインストールする** を押してください。",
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
    "title": "bsre の ipa を保存",
    "body": (
        "購入が終わると、REGeared（Telegram）で **bsre** のファイル（名前の最後が **.ipa**）を受け取れます。\n"
        "ファイルを開いて、共有ボタン → **\"ファイル\"に保存** → **このiPhone内** を選んで、右上の **保存** を押してください。"
    ),
    "tip": "ファイルの受け取り方が分からないときは「うまくいかない」を押してください。スタッフがご案内します。",
    "links": [],
}
BS_STEPS = [
    *[step for step in SHOP_STEPS["regear"] if not step.get("handoff")],
    BS_IPA_STEP,
    *CERT_SAVE_STEPS,
    *GBOX_STEPS,
]


# チケットの案内の最初：証明書（UDID）。証明書は zip で届き、保存のしかたは CERT_SAVE_STEPS で案内する
TALE_CERT_STEP = {
    **CERT_STEP,
    "body": CERT_STEP["body"] + "\n-# 証明書は **zip** のファイルで届きます。保存のしかたは、届いたあとに案内します。",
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
    "title": "UDIDを送る",
    "body": (
        "iPhoneの **UDID**（iPhone1台ごとに違う番号）が必要です。次の順に調べて送ってください。\n"
        "① 下の **UDIDを調べる** を **Safari** で開き、サイトの案内どおりにプロファイルをダウンロードします"
        "（「許可」を押します）\n"
        "② **設定** アプリを開き、上の方に出る **プロファイルがダウンロードされました** を押して、"
        "**インストール** を押します（パスコードを聞かれたら入れます）\n"
        "③ サイトに戻ると `00000000-0000000000000000` のような英数字（これがUDID）が出るので、コピーします\n"
        "④ 下の **UDIDを送る** を押して、コピーしたものを貼り付けて送ります\n\n"
        "送ったら、スタッフからの案内をお待ちください。"
    ),
    "links": [("UDIDを調べる", UDID_SITE_URL)],
    "udid": True,       # 「できた」の代わりに「UDIDを送る」ボタンを出す
    "tip": CERT_STEP["tip"],
}

COMMAND_GUIDES = {
    "udid": {
        "label": "UDID", "what": "送り方", "steps": [UDID_ONLY_STEP], "ios_only": True,
        "done": "UDIDを受け取りました。スタッフからの案内をお待ちください。",
    },
    "bsre": {
        # チケットの注文と同じ手順（買い方 → GBox で入れる）。証明書は先に「UDID」で送ってもらっておく
        "label": "bsre", "what": "買い方・入れ方", "search": "bsre", "ios_only": True,
        "steps": BS_STEPS, "ipa": "bsre の ipa", "number": True,
        "done": "bsre のアプリ化まで終わりました。ホーム画面にアプリが出ているか確かめてください。スタッフも確認します。",
    },
    "tale": {
        "label": "tale", "what": "入れ方", "steps": TALE_IPA_STEPS, "ios_only": True,
        "ipa": "tale の ipa", "number": True,
        "done": "tale のアプリ化まで終わりました。ホーム画面にアプリが出ているか確かめてください。スタッフも確認します。",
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


def guide_steps(product_key, device=None, *, legacy=False):
    """商品と端末に合わせた手順の一覧を返す。空なら、チケットに案内を出さない。

    - tale（iPhone）     ：証明書を作る（UDID）→ （届いたら）ipa のダウンロード → 証明書の保存 → GBox で入れる
    - tale（Android）    ：スタッフに引き継ぐ
    - bsre（iPhone）     ：証明書を作る（UDID）→ （届いたら）REGeared での買い方 → ipa・証明書の保存 → GBox で入れる
                           legacy=True は GBox にする前に始めた注文（REGeared での買い方 → スタッフに引き継ぐ）
    - bsre（Android）・bsクラック：案内はまだ作っていないので、何も出さない（スタッフが案内する）
    """
    product = PRODUCTS.get(product_key) or PRODUCTS["bs"]
    if product.get("guide") == "regear_gbox":
        if is_android(device):
            return []
        search = product.get("search") or "商品"
        if legacy:
            return _fill(SHOP_STEPS["regear"], device, search, "ファイル")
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


def guide_text_for_order(product_key, device, *, legacy=False):
    """購入した商品・端末の手順だけを、AIに渡す文にする。"""
    product = PRODUCTS.get(product_key) or PRODUCTS["bs"]
    device_label = "Android" if is_android(device) else "iPhone"
    lines = [f"### {product['label']} の導入手順（{device_label}）"]
    steps = guide_steps(product_key, device, legacy=legacy)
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
