"""bsre のマイページ（verify_site/bsre.html）を作る。

    python3 tools/bsre_site/build.py                  … 本番用（verify_site/bsre.html）を作る
    python3 tools/bsre_site/build.py --sample 出力先   … 見本（見本の数字が出る。送っても何も起きない）も作る

元になるファイル（このフォルダ）：
  page.html     … 外側（見た目と、各ページの文）
  scene.js      … ブラックホールの絵・最初の演出・ページの切りかえ
  app.js        … 期限・コード・延長（本番ではサイトに聞く。見本では見本の数字）と、機能のページの「種類でしぼる」
  features.json … 機能のページに出す、機能の一覧（名前・種類・説明）
page.html の <!--sample-->〜<!--/sample--> は見本だけ、<!--live-->〜<!--/live--> は本番だけに入る。
<!--FEATURES--> の所に、features.json から作った機能の一覧が入る（見本・本番のどちらにも同じものが入る）。
見た目を直すときは、見本を作ってブラウザで確かめてから、本番用を作り直す。
"""
import html as html_lib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
LIVE_OUT = HERE.parent.parent / "verify_site" / "bsre.html"


MEDIA_TAGS = {"VIDEO", "PICTURE"}     # 元のページに動画・写真が付いている印。こちらのページには動画・写真がないので出さない
TAG_CLASS = {"RISKY": "risk", "EXCLUSIVE": "excl"}
TAG_NOTE = {"RISKY": "リスクあり"}    # 大事な印だけ、日本語も添える


def load_features():
    """features.json を読んで、おかしな所があれば止める。(種類の並び, 種類ごとの機能, 全部の数, いつの一覧か)"""
    data = json.loads((HERE / "features.json").read_text(encoding="utf-8"))
    cats = [tuple(c) for c in data["categories"]]
    keys = [key for key, _ in cats]
    feats = data["features"]
    names = [f["name"] for f in feats]
    assert len(set(names)) == len(names), "同じ名前の機能が2つあります"
    assert len(set(keys)) == len(keys), "同じ種類が2つあります"
    grouped = {key: [] for key in keys}
    for f in feats:
        assert f["name"].strip() and f["ja"].strip() and f["tags"], f
        assert f["tags"][0] in grouped, f"{f['name']}：種類 {f['tags'][0]} が categories にありません"
        grouped[f["tags"][0]].append(f)
    assert all(grouped.values()), "機能が1つもない種類があります"
    return cats, grouped, len(feats), data["asof"]


def features_html():
    """機能のページの中身（一言・種類のバー・機能の一覧）。"""
    esc = html_lib.escape
    cats, grouped, total, asof = load_features()
    pad = "      "
    out = [f'{pad}<p class="lead up" style="--i:0">bsre でできることの一覧です。<br>全部で <b class="n">{total}</b> の機能があります。</p>',
           f'{pad}<i id="f-mark" aria-hidden="true"></i>',
           f'{pad}<div class="rail up" style="--i:1" id="f-rail" role="group" aria-label="種類でしぼる"><div class="rail-in">',
           f'{pad}  <button type="button" class="rc on" data-cat="" aria-pressed="true"><span class="e">ALL</span><span class="j">すべて</span></button>']
    for key, label in cats:
        out.append(f'{pad}  <button type="button" class="rc" data-cat="{esc(key)}" aria-pressed="false">'
                   f'<span class="e">{esc(key)}</span><span class="j">{esc(label)}</span></button>')
    out += [f'{pad}</div></div>', f'{pad}<div class="up" style="--i:2"><div class="flist" id="f-list">']
    number = 0
    for key, label in cats:
        out.append(f'{pad}  <section class="fg" data-cat="{esc(key)}">')
        out.append(f'{pad}    <h3 class="fh"><span class="e">{esc(key)}</span><span class="j">{esc(label)}</span>'
                   f'<span class="c" aria-label="{len(grouped[key])}個">{len(grouped[key]):02d}</span></h3>')
        for f in grouped[key]:
            number += 1
            tags = "".join(
                f'<span class="{TAG_CLASS[t]}">{esc(t)}' + (f'<small>{TAG_NOTE[t]}</small>' if t in TAG_NOTE else "") + "</span>"
                if t in TAG_CLASS else f"<span>{esc(t)}</span>"
                for t in f["tags"][1:] if t not in MEDIA_TAGS)
            out.append(f'{pad}    <article class="fr"><span class="no" aria-hidden="true">{number:02d}</span><h4>{esc(f["name"])}</h4>'
                       f'<p>{esc(f["ja"])}</p>' + (f'<p class="tg">{tags}</p>' if tags else "") + "</article>")
        out.append(f'{pad}  </section>')
    out += [f'{pad}  <p class="fine">{esc(asof)}時点の一覧です。</p>', f'{pad}</div></div>']
    return "\n".join(out)


def build(live):
    page = (HERE / "page.html").read_text(encoding="utf-8")
    assert page.count("<!--FEATURES-->") == 1
    page = page.replace("<!--FEATURES-->", features_html())
    script = (HERE / "scene.js").read_text(encoding="utf-8") + (HERE / "app.js").read_text(encoding="utf-8")
    keep, drop = ("live", "sample") if live else ("sample", "live")
    page, dropped = re.subn(rf"<!--{drop}-->\n.*?<!--/{drop}-->\n", "", page, flags=re.S)
    page, kept = re.subn(rf"<!--/?{keep}-->\n", "", page)
    assert dropped and kept and "<!--live" not in page and "<!--sample" not in page and "<!--/" not in page
    assert script.count("/*LIVE*/false") == 1 and "</script>" not in script and page.count("/*SCENE*/") == 1
    script = script.replace("/*LIVE*/false", "true" if live else "false")
    # サイト（server.js）は、<script>〜</script> の中身だけを動かしてよい命令として決める。<script> は1つだけにしておく
    html = page.replace("/*SCENE*/", script)
    assert html.count("<script>") == 1 and html.count("<script") == 1
    if live:
        assert "見本" not in page and "サンプル" not in page, "本番用のページに、見本の文が残っています"
    return html


def main(argv):
    LIVE_OUT.write_text(build(True), encoding="utf-8", newline="\n")
    print("本番用", LIVE_OUT, LIVE_OUT.stat().st_size)
    if "--sample" in argv:
        out = pathlib.Path(argv[argv.index("--sample") + 1])
        out.write_text(build(False), encoding="utf-8", newline="\n")
        print("見本", out, out.stat().st_size)


if __name__ == "__main__":
    main(sys.argv[1:])
