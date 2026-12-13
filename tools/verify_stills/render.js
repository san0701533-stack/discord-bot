// 認証ページ（verify_site/page.html）の、3Dが出せない端末用の絵（夜と朝の2枚）を作り直す。
//   node tools/verify_stills/render.js
// ページの景色（鳥居・空・海の色や形。page.html の SCENE）を変えたら作り直す。
// ページを本物の3Dで開いて、夜（開いたとき）と朝（認証できたとき）を1枚ずつ撮り、page.html の中の絵（.still の img）を入れ替える。
// 絵の大きさ・水平線の位置・鳥居の高さ（下の W・H・HZ・T）は、page.html の ST_A・ST_HZ・ST_T と同じ数にする。
const fs = require("fs");
const path = require("path");
const { spawn } = require("child_process");
const { chromium } = require("playwright");

const W = 900, H = 825, HZ = 0.465, T = 0.27, QUALITY = 0.74;
const PORT = 3987;
const site = path.join(__dirname, "..", "..", "verify_site");
const file = path.join(site, "page.html");

(async () => {
  // サイトを、この場だけの合言葉で立てる（リンクの印がなくても、ページは「期限切れ」の形で開く。景色は同じ）
  const srv = spawn("node", [path.join(site, "server.js")], { env: { ...process.env, VERIFY_SECRET: "stills-only", PORT: String(PORT) }, stdio: "ignore" });
  await new Promise(r => setTimeout(r, 800));
  const urls = {};
  try {
    // GPUのない機械でも撮れるように、ソフトウェアで描く
    const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
    const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
    await page.goto(`http://127.0.0.1:${PORT}/verify#gl`);
    await page.waitForTimeout(1500);
    for (const [name, el] of [["night", "EL_IDLE"], ["day", "EL_OK"]]) {
      urls[name] = await page.evaluate(([W, H, HZ, T, el, q]) => {
        if (!SCENE) throw new Error("3Dで描けませんでした");
        SCENE.lost = true;                                   // ふだんの描くループを止めて、ここで1コマだけ描く
        SCENE.pin(1); SCENE.fit(W, H, H * HZ, H * T);
        SCENE.el = SCENE.to = el === "EL_OK" ? EL_OK : EL_IDLE; SCENE.vel = 0;
        SCENE.bad = SCENE.badTo = 0; SCENE.cloud = SCENE.cloudTo = el === "EL_OK" ? 0.44 : 0.6; SCENE.cx = SCENE.cy = 0; SCENE.t0 = 311.7;
        tiltX = tiltY = 0;
        SCENE.frame(0, 0);
        return $("scene").toDataURL("image/webp", q);
      }, [W, H, HZ, T, el, QUALITY]);
      if (!urls[name].startsWith("data:image/webp;base64,")) throw new Error("WebPで書き出せませんでした");
      console.log(name, Math.round(urls[name].length * 3 / 4 / 1024) + "KB");
    }
    await browser.close();
  } finally { srv.kill(); }
  const html = fs.readFileSync(file, "utf8");
  const re = /(<div class="still" id="still"><img alt="" src=")[^"]*("><img class="d" alt="" src=")[^"]*(">)/;
  if (!re.test(html)) throw new Error("page.html の中に、絵を入れるところ（.still）が見つかりません");
  fs.writeFileSync(file, html.replace(re, (m, a, b, c) => a + urls.night + b + urls.day + c));
  console.log("verify_site/page.html の絵を入れ替えました");
})().catch(e => { console.error(e.message || e); process.exit(1); });
