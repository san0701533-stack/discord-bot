"""GBox のサイトで「署名」を押したあとの画面（スクリーンショット）に、押すところのオレンジの枠を付ける。

    python3 tools/gbox_sign_guide/make_install_image.py <スクリーンショット.png> [出力.jpg]

枠の場所は、オーナーのスクリーンショット（1206x2622）の「ダウンロードしてインストール」のボタンに合わせてある。
"""
import sys

from PIL import Image, ImageDraw, ImageFilter

SIZE = (720, 1566)                  # assets/tale_ipa_guide のほかの画像と同じ大きさ
BUTTON = (88, 996, 638, 1102)       # 枠の場所（小さくしたあと。x1, y1, x2, y2）
ORANGE = (255, 106, 0)


def main(src, dst):
    image = Image.open(src).convert("RGB").resize(SIZE, Image.LANCZOS)
    # ぼんやり光る枠を下に、はっきりした枠を上に重ねる
    glow = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle(BUTTON, radius=30, outline=ORANGE + (255,), width=14)
    glow = glow.filter(ImageFilter.GaussianBlur(10))
    image = Image.alpha_composite(image.convert("RGBA"), glow)
    ImageDraw.Draw(image).rounded_rectangle(BUTTON, radius=30, outline=ORANGE + (255,), width=5)
    image.convert("RGB").save(dst, quality=88)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "assets/tale_ipa_guide/06.jpg")
