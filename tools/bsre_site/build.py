"""bsre のマイページ（verify_site/bsre.html）を作る。

    python3 tools/bsre_site/build.py                  … 本番用（verify_site/bsre.html）を作る
    python3 tools/bsre_site/build.py --sample 出力先   … 見本（見本の数字が出る。送っても何も起きない）も作る

元になるファイル（このフォルダ）：
  page.html … 外側（見た目と、各ページの文）
  scene.js  … ブラックホールの絵・最初の演出・ページの切りかえ
  app.js    … 期限・コード・延長（本番ではサイトに聞く。見本では見本の数字）
page.html の <!--sample-->〜<!--/sample--> は見本だけ、<!--live-->〜<!--/live--> は本番だけに入る。
見た目を直すときは、見本を作ってブラウザで確かめてから、本番用を作り直す。
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
LIVE_OUT = HERE.parent.parent / "verify_site" / "bsre.html"


def build(live):
    page = (HERE / "page.html").read_text(encoding="utf-8")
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
