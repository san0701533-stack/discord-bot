"""GBox のアプリで、証明書を入れて tale の ipa に署名する手順の画面録画から、案内用の動画を作る。

    python3 tools/gbox_sign_guide/make_app_video.py <録画.mp4> [出力.mp4]

（gbox.run のサイトで GBox を入れるところまでは make_video.py の動画）

- いらないところ（フォルダを行ったり来たりしているところ・検索・待っているだけの時間・最後の音楽の表示）を切る
- UDID・ほかの ipa の名前・証明書の名前をぼかす。tale の ipa（TaleStars…）の名前は残す
- 証明書を選ぶ「ファイル」の画面は、フォルダ名（UDID）とファイル名をぼかす。「.p12」「…vision」とアイコンは残す
- ipa を選ぶ「ファイル」の画面は、中身を全部ぼかす
- 音は入れない

切る時刻・ぼかす場所は、オーナーの録画（588x1280・75秒）に合わせて決めてある。別の録画を使うときは直すこと。
"""
import subprocess
import sys

import numpy as np

from make_video import H, OUT_FPS, PICKER_BOXES, SRC_FPS, W, blur

# ぼかす場所（x1, y1, x2, y2）
FILES = [(110, 252, 560, 332), (110, 428, 560, 682)]    # GBoxの「ファイル」：tale 以外の行（名前・大きさ・日付）
UDID = [(40, 294, 400, 326)]                            # 「設定」：証明書管理の下の UDID
CERT = [(118, 404, 552, 496)]                           # 「証明書管理」：証明書の名前・期限（緑のチェックは残す）
CERT_SHEET = [(118, 404, 552, 468)]                     # 同じ。メニューが出ている間（メニューの見出しはぼかさない）
PICK_ALL = [(0, 120, W, 1150)]                          # ipa を選ぶ「ファイル」の画面：中身を全部
SHEET = [(110, 252, 560, 332), (522, 440, 566, 690)]    # ipa を押したあとのメニュー：うしろに見えるほかの行
SIGN = [(40, 610, 420, 672)]                            # 「サイン設定」：証明書の名前

# 残すところ（秒）と、その間にぼかす場所
KEEP = [
    (0.90, 1.74, FILES),          # GBox を開いたところ（ファイル）
    (1.74, 1.82, FILES + UDID),   # 下の「設定」を押す（2つの画面が重なって見える間）
    (1.82, 2.90, UDID),           # 設定
    (3.40, 3.80, UDID),           # 「証明書管理」を押す
    (4.30, 5.30, CERT),           # 証明書管理
    (6.60, 8.00, CERT),           # 「証明書をインポートする」→ 警告
    (8.40, 9.20, CERT),           # 「同意」
    (9.20, 10.88, CERT_SHEET),    # 「p12証明書をインポートする」
    (10.88, 11.20, CERT),
    (12.20, 13.70, PICKER_BOXES),  # .p12 を選ぶ
    (18.30, 20.55, CERT),         # もう一度「証明書をインポートする」→「同意」
    (20.55, 22.42, CERT_SHEET),   # 「mobileprovision 説明ファイルをインポートする」
    (23.55, 24.55, PICKER_BOXES),  # mobileprovision を選ぶ
    (29.45, 30.60, CERT),         # 「私の証明書」に出た
    (33.30, 34.10, UDID),         # 設定にもどる
    (34.10, 34.20, UDID + FILES),  # 下の「ファイル」を押す（2つの画面が重なって見える間）
    (34.20, 35.20, FILES),        # ファイル
    (38.10, 38.75, FILES),        # 右上のマーク（取り込む）を押す
    (39.40, 40.60, PICK_ALL),     # tale の ipa を選ぶ
    (53.00, 55.15, FILES),        # tale の ipa を押す
    (55.50, 57.30, SHEET),        # メニュー
    (59.20, 59.75, SHEET),        # 「辞任」（赤い字。署名のこと）を押す
    (61.00, 62.30, SIGN),         # サイン設定
    (65.00, 66.20, SIGN),         # 下の緑の「サイン」を押す
]
END_HOLD = 1.5       # 最後の画面を止めておく秒数


def boxes_at(t):
    for start, end, boxes in KEEP:
        if start <= t < end:
            return boxes
    return None


def main(src, dst):
    reader = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", src, "-vf", f"fps={SRC_FPS}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE)
    writer = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(OUT_FPS),
         "-i", "-", "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", dst],
        stdin=subprocess.PIPE)
    step = SRC_FPS // OUT_FPS
    index, last = 0, None
    while True:
        raw = reader.stdout.read(W * H * 3)
        if len(raw) < W * H * 3:
            break
        boxes = boxes_at(index / SRC_FPS)
        if index % step == 0 and boxes is not None:
            frame = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
            last = blur(frame, boxes).tobytes()
            writer.stdin.write(last)
        index += 1
    if last:
        for _ in range(int(END_HOLD * OUT_FPS)):
            writer.stdin.write(last)
    writer.stdin.close()
    writer.wait()
    reader.wait()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "assets/gbox_app_guide.mp4")
