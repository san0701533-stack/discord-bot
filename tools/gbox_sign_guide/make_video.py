"""GBox（gbox.run）で証明書を入れて署名する手順の画面録画から、案内用の動画を作る。

    python3 tools/gbox_sign_guide/make_video.py <録画.mp4> [出力.mp4]

- いらないところ（最初のDiscordの画面・待っているだけの時間・最後のタブの一覧）を切る
- ファイル名・フォルダ名（UDID）をぼかす。ただし「.p12」「…vision」とアイコンは、どちらのファイルか分かるように残す
- 音は入れない（録画に通話の音が入るため）

切る時刻・ぼかす場所は、オーナーの録画（588x1280・40秒）に合わせて決めてある。別の録画を使うときは直すこと。
"""
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

W, H, SRC_FPS, OUT_FPS = 588, 1280, 60, 30

# 残すところ（秒）。静止している間をつないでいるので、つなぎ目は目立たない
KEEP = [
    (2.00, 2.90),    # 「Discordを退出」→ サイトを見る
    (3.30, 5.30),    # gbox.run が開く → 右下のコンパスで Safari に切り替える
    (6.00, 10.50),   # 下にスクロールして「GBoxに署名」を探す
    (11.80, 12.40),  # 「GBoxに署名」を押す
    (12.50, 13.50),  # GBoxの署名の画面
    (15.90, 17.00),  # p12 の枠を押す → メニュー
    (17.80, 18.20),  # ファイルを選択
    (18.80, 19.90),  # ファイルの一覧
    (22.40, 22.90),  # .p12 を選ぶ
    (23.35, 24.00),  # p12 が入った
    (24.85, 26.00),  # mp の枠を押す → ファイルを選択
    (26.55, 27.30),  # ファイルの一覧
    (27.90, 28.40),  # mobileprovision を選ぶ
    (28.80, 31.20),  # 2つとも入った → 下にスクロール → パスワードの欄を押す
    (31.70, 33.20),  # 1 を入れる
    (34.50, 38.00),  # 上に戻して確かめる（このあと「署名」を押す）
]
END_HOLD = 1.5       # 最後の画面を止めておく秒数

PICKER = [(18.25, 23.30), (26.10, 28.75)]   # ファイルの一覧が出ている間
P12_CHOSEN_AT = 23.0                          # これ以降、p12 の枠の下にファイル名が出る
MP_CHOSEN_AT = 28.4                           # これ以降、mp の枠の下にファイル名が出る

# ファイルの一覧でぼかす場所（x1, y1, x2, y2）
PICKER_BOXES = [
    (95, 135, 445, 190),    # フォルダ名（UDID）
    (10, 444, 200, 477),    # 左のファイル名 1行目
    (10, 477, 117, 508),    # 左のファイル名 2行目（最後の「vision」は残す）
    (208, 444, 382, 477),   # 右のファイル名 1行目
    (208, 477, 321, 508),   # 右のファイル名 2行目（最後の「.p12」は残す）
]

GREEN = np.array([21, 179, 143])   # 「p12」の札の色
BLUE = np.array([61, 137, 198])    # 「mp」の札の色
BADGE_X = (262, 328)               # 札のある横の範囲
STATUS_BAR_BOTTOM = 76             # 時計・カメラのある、いちばん上の帯の下のはし


def badge_y(frame, color):
    """色の札のまんなかの高さ。画面になければ None。"""
    band = frame[:, BADGE_X[0]:BADGE_X[1]].astype(int)
    hit = (np.abs(band - color).max(axis=2) < 28).sum(axis=1)
    rows = np.nonzero(hit > 40)[0]
    if not len(rows):
        return None
    # いちばん長く続いているところが札（「署名」ボタンのふちなど、似た色の行が少しまじるため）
    runs = np.split(rows, np.nonzero(np.diff(rows) > 1)[0] + 1)
    run = max(runs, key=len)
    if len(run) < 8:
        return None
    return int(run.mean())


def boxes_for(frame, t):
    if any(a <= t < b for a, b in PICKER):
        return PICKER_BOXES
    boxes = []
    if t < P12_CHOSEN_AT:
        return boxes
    green, blue = badge_y(frame, GREEN), badge_y(frame, BLUE)
    if green is not None:
        boxes.append((95, green + 96, 495, green + 130))        # p12 のファイル名
    if t >= MP_CHOSEN_AT and blue is not None:
        boxes.append((95, blue + 98, 495, blue + 132))          # mobileprovision のファイル名
        if green is None:
            # 画面の上に隠れかけた p12 のファイル名（いちばん上の時計・カメラのところは、隠れて見えないのでぼかさない）
            top, bottom = max(blue - 152, STATUS_BAR_BOTTOM), blue - 118
            if bottom - top >= 6:
                boxes.append((95, top, 495, bottom))
    return boxes


def blur(frame, boxes):
    if not boxes:
        return frame
    image = Image.fromarray(frame)
    for x1, y1, x2, y2 in boxes:
        y1, y2 = max(0, y1), min(H, y2)
        if y2 - y1 < 2:
            continue
        part = image.crop((x1, y1, x2, y2)).filter(ImageFilter.GaussianBlur(9))
        image.paste(part, (x1, y1))
    return np.asarray(image)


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
        t = index / SRC_FPS
        if index % step == 0 and any(a <= t < b for a, b in KEEP):
            frame = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
            last = blur(frame, boxes_for(frame, t)).tobytes()
            writer.stdin.write(last)
        index += 1
    if last:
        for _ in range(int(END_HOLD * OUT_FPS)):
            writer.stdin.write(last)
    writer.stdin.close()
    writer.wait()
    reader.wait()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "assets/gbox_sign_guide.mp4")
