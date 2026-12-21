"""bsre の最後のステップ（「ログイン失敗」の画面で「コピー」を押す）の写真を作る。

使い方: python3 make_activate_image.py <ゲームの画面だけを切り出した画像>
お客様のスクリーンショットから作るので、リンクの後ろの文字（その端末だけのコード）はぼかす。
切り出した画像は 985x470（ゲームの画面は 15,15〜968,452）のものに合わせてある。
"""
import os
import sys

from PIL import Image

from make_images import OUT, make

GAME = (15, 15, 968, 452)           # ゲームの画面
COPY = (497, 270, 648, 322)         # 「コピー」のボタン
CODE = (390, 226, 570, 250)         # 「start=」のあとの文字（ぼかす）
SCALE = 2


def main():
    im = Image.open(sys.argv[1]).convert("RGB")
    im = im.resize((im.width * SCALE, im.height * SCALE), Image.LANCZOS)
    up = lambda box: tuple(v * SCALE for v in box)
    im = make(im, [up(COPY)], [up(CODE)])
    im = im.crop(up(GAME))
    path = os.path.join(OUT, "17.jpg")
    im.save(path, quality=88)
    print(path, im.size)


if __name__ == "__main__":
    main()
