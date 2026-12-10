// 常連・VIPの案内（/貼る 常連）に出すカードの画像を作る。
//   node tools/loyalty_cards/render.js <フォントのフォルダ> [常連の%] [VIPの%]
// フォントのフォルダには、npm の @fontsource/cinzel・@fontsource/noto-serif-jp を
// それぞれ cinzel・noto-serif-jp という名前で置く（npm pack して解凍したもの）。
// できた画像は assets/loyalty/regular.jpg・vip.jpg。割引の%を変えたら作り直す。
const path = require("path");
const { pathToFileURL } = require("url");
const { chromium } = require("playwright");

const [fonts, regular = "5", vip = "10"] = process.argv.slice(2);
if (!fonts) {
  console.error("使い方: node render.js <フォントのフォルダ> [常連の%] [VIPの%]");
  process.exit(1);
}
const CSS = [
  "cinzel/600.css", "cinzel/700.css", "cinzel/800.css", "cinzel/900.css",
  "noto-serif-jp/japanese-600.css", "noto-serif-jp/japanese-700.css", "noto-serif-jp/japanese-900.css",
];
const out = path.join(__dirname, "..", "..", "assets", "loyalty");

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1600, height: 600 }, deviceScaleFactor: 1 });
  for (const [tier, percent] of [["regular", regular], ["vip", vip]]) {
    const url = pathToFileURL(path.join(__dirname, "card.html"));
    url.search = `?tier=${tier}&percent=${percent}`;
    await page.goto(url.href);
    for (const css of CSS) {
      await page.addStyleTag({ url: pathToFileURL(path.resolve(fonts, css)).href });
    }
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(300);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: path.join(out, `${tier}.jpg`), type: "jpeg", quality: 93 });
    console.log(`${tier}.jpg（${percent}%）`);
  }
  await browser.close();
})();
