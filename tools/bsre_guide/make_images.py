"""bsre の買い方の案内の画像を、オーナーの画面録画から作る。

使い方: python3 tools/bsre_guide/make_images.py <画面録画.mp4>
→ assets/bsre_guide/01.jpg 〜 を作る（ffmpeg と Pillow が必要）

各画像は、録画の決まった時間のコマを取り出して、
・押すところ（BOXES）を赤く光らせ、まわりを少し暗くする
・名前や関係ないところ（BLUR）をぼかす
座標は録画の大きさ（588x1280）のもの。
"""
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "assets", "bsre_guide")

# ※ 09・10・13 は、録画（Signify Pro を付けたとき）から作ったあと、Signify Pro なし・2000スターに手で直してある。
#   作り直すと Signify Pro を押す写真に戻るので、作り直すときは新しい録画で。
# (ファイル名, 録画の秒, 押すところ [(x0, y0, x1, y1), ...], ぼかすところ [...])
# 押すところが2つ以上なら ①② の番号を付ける
SHOTS = [
    ("01", 2.25, [(60, 752, 528, 808)],
     [(0, 60, 588, 356), (0, 922, 588, 1280), (0, 356, 24, 922), (566, 356, 588, 922)]),   # Discord の画面はぼかす
    ("02", 5.75, [(210, 776, 378, 838)], []),
    ("03", 7.25, [(470, 714, 538, 758)], []),
    ("04", 11.75, [(300, 1168, 412, 1242)],
     [(14, 212, 150, 260), (0, 996, 588, 1160)]),     # 名前と、前に買ったものはぼかす
    ("05", 14.75, [(24, 648, 564, 1010)], []),
    ("06", 17.75, [(57, 952, 286, 1012)], []),
    ("07", 23.75, [(60, 642, 523, 716), (60, 1020, 528, 1083)], []),
    ("08", 25.50, [(72, 702, 517, 780)], []),
    ("09", 27.25, [(74, 798, 514, 880)], []),
    ("10", 29.75, [(302, 892, 517, 960)], []),
    ("11", 33.75, [(74, 818, 514, 888)], []),
    ("12", 35.75, [(304, 778, 514, 846)], []),
    ("13", 48.25, [(302, 783, 562, 878), (36, 1173, 552, 1243)], []),
    ("14", 53.50, [(52, 782, 540, 852)], []),
    ("15", 55.75, [(53, 1115, 534, 1188)], []),
    ("16", 60.00, [(24, 497, 564, 572)], []),
]

GLOW = (255, 59, 48)
DIM = 0.55          # まわりの明るさ
PAD = 8             # 枠を押すところより少し大きく


def frame(video, sec, tmp):
    path = os.path.join(tmp, f"{sec:.2f}.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{sec}", "-i", video,
                    "-frames:v", "1", path], check=True)
    return Image.open(path).convert("RGB")


def font(size):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def make(im, boxes, blurs):
    w, h = im.size
    for box in blurs:
        region = im.crop(box).filter(ImageFilter.GaussianBlur(18))
        im.paste(region, box)
    boxes = [(x0 - PAD, y0 - PAD, x1 + PAD, y1 + PAD) for x0, y0, x1, y1 in boxes]
    # まわりを暗くして、押すところだけ元の明るさ
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    for box in boxes:
        md.rounded_rectangle(box, radius=18, fill=255)
    dark = im.point(lambda v: int(v * DIM))
    im = Image.composite(im, dark, mask)
    # 赤い光（ぼかした太い枠）＋ くっきりした枠
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for box in boxes:
        gd.rounded_rectangle(box, radius=18, outline=GLOW + (255,), width=14)
    glow = glow.filter(ImageFilter.GaussianBlur(9))
    im = Image.alpha_composite(im.convert("RGBA"), glow)
    im = Image.alpha_composite(im, glow)
    d = ImageDraw.Draw(im)
    for box in boxes:
        d.rounded_rectangle(box, radius=18, outline=GLOW + (255,), width=5)
    if len(boxes) > 1:      # ①② の番号
        f = font(26)
        for n, (x0, y0, x1, y1) in enumerate(boxes, 1):
            cx, cy = x0 + 6, y0 + 6
            d.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=GLOW + (255,), outline=(255, 255, 255, 255), width=3)
            d.text((cx, cy), str(n), font=f, fill=(255, 255, 255, 255), anchor="mm")
    return im.convert("RGB")


def main():
    video = sys.argv[1]
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name, sec, boxes, blurs in SHOTS:
            make(frame(video, sec, tmp), boxes, blurs).save(os.path.join(OUT, f"{name}.jpg"), quality=88)
            print(name)


if __name__ == "__main__":
    main()
