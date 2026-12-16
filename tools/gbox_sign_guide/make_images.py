"""GBox で署名する案内の画像を、オーナーの画面録画2本とスクリーンショットから作る。

使い方: python3 tools/gbox_sign_guide/make_images.py <サイトの録画.mp4> <アプリの録画.mp4> <インストールの画面.png>
→ assets/gbox_guide/01.jpg 〜 16.jpg を作る（ffmpeg と Pillow が必要）

- サイトの録画：gbox.run を開いて、証明書を入れて「署名」を押すまで
- アプリの録画：GBox のアプリで、証明書を入れて ipa にサインするまで
- インストールの画面：「署名」を押したあとの「ダウンロードしてインストール」の画面

作り方は bsre の画像（tools/bsre_guide/make_images.py）と同じ：押すところを赤く光らせ、まわりを暗くする。
UDID・ファイル名・証明書の名前・ほかの ipa の名前はぼかす（「.p12」「vision」と tale の ipa の名前は残す）。
座標は録画の大きさ（588x1280）のもの。別の録画を使うときは直すこと。
"""
import os
import sys
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bsre_guide"))
from make_images import frame, make  # noqa: E402  （bsre の画像と同じ作り方）

OUT = os.path.join(HERE, "..", "..", "assets", "gbox_guide")
W, H = 588, 1280

# ぼかすところ
PICKER = [                       # 「ファイル」で証明書を選ぶ画面
    (95, 135, 445, 190),         # フォルダ名（UDID）
    (10, 444, 200, 477),         # 左のファイル名 1行目
    (10, 477, 117, 508),         # 左のファイル名 2行目（最後の「vision」は残す）
    (208, 444, 382, 477),        # 右のファイル名 1行目
    (208, 477, 321, 508),        # 右のファイル名 2行目（最後の「.p12」は残す）
]
UDID = [(40, 294, 400, 326)]                            # GBox の「設定」：証明書管理の下の UDID
CERT = [(118, 404, 552, 496)]                           # 「証明書管理」：証明書の名前・期限
CERT_SHEET = [(118, 404, 552, 468)]                     # 同じ。メニューが出ている間
FILES = [(110, 252, 560, 332), (110, 428, 560, 682)]    # GBox の「ファイル」：tale 以外の行
SHEET = [(110, 252, 560, 332), (522, 440, 566, 690)]    # ipa を押したあとのメニューのうしろ
SIGN = [(40, 610, 420, 672)]                            # 「サイン設定」：証明書の名前

# (ファイル名, どれから, 秒, 押すところ [...], ぼかすところ [...])
# どれから：site（サイトの録画）・app（アプリの録画）・shot（スクリーンショット）
# 押すところが2つ以上なら ①② の番号が付く
SHOTS = [
    ("01", "site", 2.40, [(60, 752, 528, 808)], []),                       # Discordを退出 → サイトを見る
    ("02", "site", 4.10, [(492, 1180, 540, 1230)], []),                    # 右下のコンパス → Safari で開く
    ("03", "site", 12.00, [(82, 620, 506, 685)], []),                      # GBoxに署名
    ("04", "site", 13.00, [(74, 432, 514, 648)], []),                      # p12 の枠
    ("05", "site", 22.30, [(214, 318, 372, 512)], PICKER),                 # .p12 を選ぶ
    ("06", "site", 24.50, [(74, 682, 514, 898)], [(95, 612, 495, 642)]),   # mp の枠（上の p12 の名前はぼかす）
    ("07", "site", 28.20, [(22, 318, 192, 512)], PICKER),                  # mobileprovision（vision）を選ぶ
    ("08", "site", 35.50, [(44, 595, 544, 650), (232, 688, 328, 740)],     # ① パスワード ② 署名
     [(95, 290, 495, 322), (95, 540, 495, 572)]),
    ("09", "shot", None, [(82, 823, 510, 890)], []),                       # ダウンロードしてインストール
    ("10", "app", 2.50, [(452, 1168, 542, 1240), (24, 250, 564, 330)], UDID),   # ① 設定 ② 証明書管理
    ("11", "app", 7.60, [(26, 222, 562, 322), (304, 708, 500, 778)], CERT),     # ① 証明書をインポートする ② 同意
    ("12", "app", 9.60, [(52, 622, 538, 688)], CERT_SHEET),                # p12証明書をインポートする
    ("13", "app", 21.60, [(52, 705, 538, 768)], CERT_SHEET),               # mobileprovision 説明ファイルをインポートする
    ("14", "app", 38.30, [(236, 1168, 334, 1240), (392, 98, 452, 150)], FILES),  # ① ファイル ② 右上のマーク
    ("15", "app", 56.50, [(28, 342, 560, 396), (84, 592, 502, 656)], SHEET),     # ① ipa ② 辞任
    ("16", "app", 62.00, [(52, 1205, 536, 1265)], SIGN),                   # サイン
]


def main():
    site, app, shot = sys.argv[1:4]
    sources = {"site": site, "app": app}
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name, source, sec, boxes, blurs in SHOTS:
            if source == "shot":
                im = Image.open(shot).convert("RGB").resize((W, H), Image.LANCZOS)
            else:
                im = frame(sources[source], sec, tmp)
            make(im, boxes, blurs).save(os.path.join(OUT, f"{name}.jpg"), quality=88)
            print(name)


if __name__ == "__main__":
    main()
