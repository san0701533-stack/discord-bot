const body = document.body, $ = id => document.getElementById(id);
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const PAGES = ['kigen', 'kino', 'settei', 'reseller'];

// ═════════ 宇宙：ブラックホールを、本物と同じ決まりで描く ═════════
// ・光は重力で曲がる（1ピクセルずつ、光の道すじを計算する）
// ・星は点。光が曲がっても点のままで、明るさだけが変わる（線に伸びたりしない）
// ・ガスの円盤は、内側ほど熱く速い。色は温度で決まり、こちらへ向かって回る側が明るく白い
// ・後ろの文字は、ブラックホールの奥に本当に立っている板。文字からの光も重力で曲がるので、ブラックホールに近い字ほど、
//   たてに伸びて、ブラックホールを囲むように曲がって見える。手前の円盤にはかくれ、奥の円盤はかくす
// ・カメラのように、とても明るい所だけ光がにじみ、明るさに合わせて絞りが変わる
// 長さの単位は「ブラックホールの半径＝1」。
const TANF = .58, D_REST = 36;
// 後ろの文字の板は、ブラックホールの8だけ奥（シェーダーの LPLANE）。奥に置くほど、文字からの光が大きく曲がって、文字が強くゆがむ
// （3＝ほとんどまっすぐ、8＝ブラックホールを囲むように曲がる、11＝字がくずれて見える）。
// TEXT_GAP＝板の上で、真ん中をどれだけ空けるか（板の幅＝1）。奥行きを変えるときは、画面の上で文字が同じ場所に見えるように、これも変える
// （3 なら .27、8 なら .184、11 なら .127）
const TEXT_GAP = .184;
const SPIN = 2.2, DRIFT = .05;                        // ガスの回る速さ／内側へ流れこむ速さ（シェーダーの KSPIN＝SPIN÷(1.5×DRIFT×2π) と合わせる）
const SCENE = `
precision highp float;
uniform vec2 uRes, uHole;
uniform vec3 uRo, uRight, uUp, uFwd, uTR, uTU, uTF, uG, uC;
uniform float uFlow, uUnit, uPix, uText, uSlide;
uniform sampler2D uTex;
const float TANF = .58, RIN = 3., ROUT = 12., LPLANE = 8., PI2 = 6.2831853;
const float PI = 3.14159265, HS = .2, CH = .98006658, SH = .19866933;   // HS＝光の道すじを解くときの1歩（角度）。CH・SH はその cos・sin
const float KSPIN = 4.6686, EDGE = 6.2;     // KSPIN＝ガスの回る速さ÷内側へ流れこむ速さで決まる数／EDGE＝ここから外は、ガスがうすくなっていく
const vec2 TEXT = vec2(8.709, 4.3545);    // 後ろの文字の板の大きさの半分（横・縦）

float hash12(vec2 p){ vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
vec2 hash22(vec2 p){ vec3 q = fract(vec3(p.xyx) * vec3(.1031, .1030, .0973)); q += dot(q, q.yzx + 33.33); return fract((q.xx + q.yz) * q.zy); }
// 温度（ケルビン）から、熱いものが出す光の色を決める
vec3 blackbody(float T){
  float t = T / 100.;
  float r = t <= 66. ? 1. : clamp(1.292936 * pow(t - 60., -.1332048), 0., 1.);
  float g = t <= 66. ? clamp(.3900816 * log(t) - .6318414, 0., 1.) : clamp(1.129891 * pow(t - 60., -.0755148), 0., 1.);
  float b = t >= 66. ? 1. : (t <= 19. ? 0. : clamp(.5432068 * log(t - 10.) - 1.196254, 0., 1.));
  return pow(vec3(r, g, b), vec3(2.2));
}

// ---------- ガスの円盤 ----------
// ガスは、ブラックホールのまわりを回りながら、ゆっくり内側へ流れこむ。
// 模様は「同じ半径の輪」を何本も重ねて作る。輪は1本ずつ、その半径に合った速さで回り、内側へ動いていく。
// （模様を波うたせたり、2枚の絵を入れかえたりはしない。斜めから見たときに、不自然なギザギザになるため）
// F＝輪の細かさ（半径が約2.7倍になるあいだに何本か）、per＝1周に入る明暗の数、seed＝模様の種
float ring(float a, float lr, float F, float per, float seed){
  float Y = F * lr + mod(F * uFlow, 251.), iy = floor(Y), fy = Y - iy;
  float tA = KSPIN * exp(-1.5 * (lr - fy / F)), tB = tA * exp(-1.5 / F);      // その輪が、今までに回った分
  float xA = (a + tA) * per, xB = (a + tB) * per, iA = floor(xA), iB = floor(xB), fA = xA - iA, fB = xB - iB;
  fA = fA * fA * (3. - 2. * fA); fB = fB * fB * (3. - 2. * fB); fy = fy * fy * (3. - 2. * fy);
  float rA = mod(iy, 251.) + seed, rB = mod(iy + 1., 251.) + seed;
  return mix(mix(hash12(vec2(mod(iA, per), rA)), hash12(vec2(mod(iA + 1., per), rA)), fA),
             mix(hash12(vec2(mod(iB, per), rB)), hash12(vec2(mod(iB + 1., per), rB)), fB), fy);
}
// c＝光が円盤の面を通った所、dir＝光の向き、jx・jy＝となりのピクセルでは c がどれだけずれるか
// 返す色は、うすさ（alpha）を掛けたあとのもの
vec4 disk(vec2 c, vec3 dir, vec2 jx, vec2 jy){
  float r = length(c), a = atan(c.y, c.x) / PI2 + .5, mu = abs(dir.y);
  vec2 rh = c / r, th = vec2(-rh.y, rh.x);
  // 1ピクセルに入る広さ（fr＝半径の向き、fa＝回る向き）。ピクセルより細かい模様は、ちらつくので描かない
  float fr = min(length(vec2(dot(jx, rh), dot(jy, rh))) / r, 1.2), fa = min(length(vec2(dot(jx, th), dot(jy, th))) / (r * PI2), 1.);
  // 輪は、ほんの少しだけ円からずれている（まんまるの輪を重ねると、レコード盤のように見えてしまうため）
  float l0 = log(r), lr = l0 + .026 * sin(PI2 * a + 1.3 + 2.2 * l0) + .011 * sin(2. * PI2 * a + 4.1 - 5. * l0);
  // 細い筋：回る向きに長くのびた筋を、太いものから髪の毛のようなものまで重ねる
  float s = 0., nn = 0., F = 14., per = 5.;
  for (int k = 0; k < 5; k++){
    float w = (1. - smoothstep(.3, .75, max(per * fa, F * fr))) * (k == 0 ? .7 : 1.);
    if (w > .004) { s += w * (ring(a, lr, F, per, 37. + 13. * float(k)) - .5); nn += w * w; }
    F = floor(F * 2.05 + .5); per = floor(per * 1.5 + .5);
  }
  float fine = .85 * s / sqrt(max(nn, .3));
  float wb1 = 1. - smoothstep(.3, .75, 3. * fr), wb2 = 1. - smoothstep(.3, .75, 7. * fr);
  // こちらへ向かってくるガスは明るく白く、遠ざかるガスは暗く赤く見える（向きの分。速さは下で半径ごとに掛ける）
  float side = dot(vec3(c.y, 0., -c.x) / r, -dir);
  // 円盤を斜めから見る所や、ブラックホールのふちで細く押しつぶされて映る所では、1ピクセルの中に輪が何本も入る。
  // そこは半径を少しずつずらして3回調べ、平均する（1回だけだと、細い輪が点々にちぎれて見える）
  vec4 acc = vec4(0.);
  float taps = fr > .012 ? 3. : 1.;
  for (int j = 0; j < 3; j++){
    if (taps < 2. && j != 1) continue;
    float o = (float(j) - 1.) * .34 * fr, rj = r * exp(o), lj = lr + o;
    if (rj <= RIN || rj >= ROUT) continue;
    // 太い帯（明るい帯と、暗いすき間）＋細い筋 ＝ ガスの濃さの模様（0〜1）
    float pat = clamp(.5 + wb1 * .62 * (ring(a, lj, 3., 2., 11.) - .5) + wb2 * .38 * (ring(a, lj, 7., 3., 23.) - .5) + fine, 0., 1.);
    // 温度：いちばん内側の少し外がいちばん熱い
    float x = RIN / rj, Tn = pow(x, .75) * pow(1. - sqrt(x), .25) / .488;
    float g = sqrt(1. - 1.5 / rj) / (1. - .6 * sqrt(.5 / (rj - 1.)) * side);
    // ガスの量：内側は切れ目のない面。外へ行くほどうすくなり、濃い筋だけが細い弧になって残り、最後は消える。
    // いちばん内側も、ブラックホールへ落ちていくので、うすくなる
    float edge = smoothstep(EDGE, ROUT, rj), env = 1. - edge;
    float tau = 4. * env * env * pow(2. * mix(.3 + .7 * pat, pat, edge), mix(.6, 3.2, edge)) * smoothstep(RIN, RIN + .9, rj);
    float al = (1. - exp(-tau / (mu + .3))) * smoothstep(.004, .03, mu);
    // 明るさと色：熱い内側ほど白く、強く光る。外側は急に暗くなり、金色からこはく色、暗い銅色へ変わる
    float heat = Tn * (.9 + .2 * pat), z = heat * g, z2 = z * z;
    float T = 1900. + 1100. * z2 + 1300. * z2 * z2 * z2 - 250. * edge;
    // 外側の冷たいガスは、後ろの光を全部はかくさない（かくしすぎると、明るい所の手前で黒いしみのように見える）
    acc += vec4(blackbody(clamp(T, 1500., 5000.)) * (11. * pow(heat, 4.) * g * g * g * x * x * x * (.42 + 1.1 * pat * sqrt(pat)) * al), al * (1. - .4 * smoothstep(0., .6, edge)));
  }
  return acc / taps;
}

// ---------- 星 ----------
// 空を立方体の6面に分けて、面ごとのマス目に星を1つずつ置く。
// 星の大きさは画面の上で決めるので、光が曲がっても、いつも丸い点になる
// cp＝見ている向きの、面の上での場所（0〜1）、gx・gy＝となりのピクセルでは cp がどれだけずれるか、idet＝その2つで作る面積の逆数、
// reach＝星の光が届く広さ（6ピクセル分）
vec3 starLayer(vec2 cp, vec2 gx, vec2 gy, float idet, float reach, float face, float sc, float seed, float dens){
  vec2 P = cp * sc, base = floor(P - .5);
  float R = reach * sc, R2 = R * R;
  vec3 col = vec3(0.);
  for (int j = 0; j < 4; j++){
    vec2 id = base + vec2(mod(float(j), 2.), floor(float(j) * .5));
    if (id.x < 0. || id.y < 0. || id.x >= sc || id.y >= sc) continue;
    vec2 off = max(max(id - P, P - id - 1.), 0.);                         // このマスの星は、どこにあっても届かない
    if (dot(off, off) > R2) continue;
    vec2 key = id + vec2(face * 71.7 + seed * 13.1, seed * 5.3);
    if (hash12(key + 3.1) > dens) continue;
    vec2 dl = (id + hash22(key) - P) / sc;
    vec2 px = vec2(gy.y * dl.x - gy.x * dl.y, gx.x * dl.y - gx.y * dl.x) * idet;   // 星までの、画面の上でのずれ（ピクセル）
    float q = dot(px, px);
    if (!(q < 36.)) continue;
    float flux = .024 / (1. - .9945 * hash12(key + 7.7));                // 暗い星がほとんどで、明るい星は少しだけ
    vec3 tint = mix(vec3(1.), blackbody(mix(3200., 11500., hash12(key + 11.3))), .72);
    col += tint * flux * (exp(-q / .8) + .02 * exp(-q / 7.));
  }
  return col;
}
vec3 sky(vec3 d, vec3 jx, vec3 jy, float c3){
  vec3 m = vec3(dot(jx, jx), dot(jx, jy), dot(jy, jy));
  float det = max(m.x * m.z - m.y * m.y, 1e-18);
  float mag = clamp(uPix * uPix * c3 / sqrt(det), 0., 4.);             // 重力レンズで、星が明るく見える所がある
  // 真後ろの星は、光が輪のように引き伸ばされる。粗い画面だとその輪がギザギザに光って見えるので、
  // 引き伸ばしが強すぎる所（輪の上の細い帯）では星を出さない
  float tr = m.x + m.z, iso = 4. * det / max(tr * tr, 1e-30), vis = mag * smoothstep(.014, .075, iso);
  if (vis <= 0.) return vec3(0.);
  // 見ている向きが、立方体のどの面の、どこに当たるか（3つの星の層で同じものを使う）
  vec3 ad = abs(d); vec2 uv, ja, jb; float face, dm, sa, sb;
  if (ad.x >= ad.y && ad.x >= ad.z) { dm = ad.x; uv = d.yz / dm; face = d.x > 0. ? 0. : 1.; ja = jx.yz; jb = jy.yz; sa = sign(d.x) * jx.x; sb = sign(d.x) * jy.x; }
  else if (ad.y >= ad.z) { dm = ad.y; uv = d.xz / dm; face = d.y > 0. ? 2. : 3.; ja = jx.xz; jb = jy.xz; sa = sign(d.y) * jx.y; sb = sign(d.y) * jy.y; }
  else { dm = ad.z; uv = d.xy / dm; face = d.z > 0. ? 4. : 5.; ja = jx.xy; jb = jy.xy; sa = sign(d.z) * jx.z; sb = sign(d.z) * jy.z; }
  vec2 cp = atan(uv) * .6366198 + .5, k = .6366198 / ((1. + uv * uv) * dm);
  vec2 gx = k * (ja - uv * sa), gy = k * (jb - uv * sb);
  float dg = gx.x * gy.y - gy.x * gx.y, idet = 1. / (abs(dg) > 1e-20 ? dg : 1e-20);
  float t2 = dot(gx, gx) + dot(gy, gy), reach = 6. * sqrt(.5 * (t2 + sqrt(max(t2 * t2 - 4. * dg * dg, 0.))));
  // 天の川は、もやではなく「星がたくさん集まった帯」として描く
  float lat = dot(d, uG), band = exp(-lat * lat / .05);
  vec3 col = starLayer(cp, gx, gy, idet, reach, face, 46., 1., min(1., .5 + .5 * band)) + .55 * starLayer(cp, gx, gy, idet, reach, face, 104., 2., min(1., .3 + .7 * band));
  if (band > .06) col += .3 * starLayer(cp, gx, gy, idet, reach, face, 190., 3., band * (.55 + .45 * dot(normalize(d - lat * uG), uC)));
  return col * vis;
}

// ---------- 後ろの文字 ----------
float word(vec2 uv){                    // 文字の左半分は左から、右半分は右から入ってくる
  vec2 ul = uv + vec2(uSlide * .95, 0.), ur = uv - vec2(uSlide * .95, 0.);
  float l = texture2D(uTex, ul).r * step(0., ul.x) * step(ul.x, .5) * step(0., ul.y) * step(ul.y, 1.);
  float r = texture2D(uTex, ur).r * step(.5, ur.x) * step(ur.x, 1.) * step(0., ur.y) * step(ur.y, 1.);
  return max(l, r);
}
// 円盤の光に照らされた銀色の文字。画面の上でブラックホールに近い所ほど明るく、あたたかい色
// （hh＝光がブラックホールの中心からどれだけ外れた所を通ったか。式の数字は、ゆがみを変えても字の明るさが前と同じになるように決めた）
vec4 letters(vec2 w, float hh){
  float d = length(vec2(max(1.2185 * hh - 2.249, 0.), 3.)) / 5.2, near = 1. / (1. + d * d * d);
  vec3 c = mix(vec3(.76, .82, .94), vec3(1., .90, .76), min(1., near * 2.4)) * (.06 + 2.6 * pow(near, 1.5));
  return vec4(c, word(w / TEXT * .5 + .5) * uText);
}

// 歩の中の t（0〜1）での「近さ u」と、その変わり方
vec2 herm(float ua, float wa, float ub, float wb, float t){
  float t2 = t * t, t3 = t2 * t;
  return vec2((2. * t3 - 3. * t2 + 1.) * ua + (t3 - 2. * t2 + t) * HS * wa + (3. * t2 - 2. * t3) * ub + (t3 - t2) * HS * wb,
              (6. * t2 - 6. * t) * (ua - ub) / HS + (3. * t2 - 4. * t + 1.) * wa + (3. * t2 - 2. * t) * wb);
}
void main(){
  vec2 p = (gl_FragCoord.xy - .5 * uRes) / (.5 * uRes.y);
  vec2 q = (p - uHole) / uUnit;                       // ブラックホールを中心にした位置
  vec3 v0 = normalize(uRight * q.x * TANF + uUp * q.y * TANF + uFwd);
  // 光は、ブラックホールの中心を通る1枚の平面の上を進む。その平面の上で、
  // 「中心のまわりを回った角度 φ」と「中心への近さ u＝1÷距離」の関係（重力で曲がる光の式）を、少しずつ解いていく
  float r0 = length(uRo); vec3 e1 = uRo / r0;
  float cps = dot(v0, e1); vec3 ev = v0 - cps * e1; float sps = max(length(ev), 1e-5); vec3 e2 = ev / sps;
  float hh = r0 * sps;                                // 光が、中心からどれだけ外れた所をねらっているか
  vec3 nrm = cross(e1, e2);
  float u = 1. / r0, w = -u * cps / sps, phi = 0., cph = 1., sph = 0.;
  float a1 = dot(e1, uTF), a2 = dot(e2, uTF), G = a1 - LPLANE * u;
  float pc = atan(-e1.y, e2.y); if (pc <= 0.) pc += PI;                         // 円盤の面を通る角度（そのあとは半周ごとに通る）
  // 円盤の面を通った所は、通った順に3つまで覚える（円盤の外を通ったときも覚える。
  // 「円盤に当たった順」で覚えると、円盤のふちを境に中身が入れかわり、となりのピクセルとの差がこわれて、点々が出る）
  float n = 0., fell = 1., tHit = 0., tPhi = 0., pc0 = pc;
  vec2 c1 = vec2(1e4), c2 = vec2(1e4), c3 = vec2(1e4), tw = vec2(1e4);
  vec3 d1 = vec3(0., 1., 0.), d2 = d1, d3 = d1, tp = vec3(1e3), d = v0;
  for (int i = 0; i < 44; i++){
    float k1 = -u + 1.5 * u * u;
    float ua = u + .5 * HS * w, k2 = -ua + 1.5 * ua * ua;
    float ub = u + .5 * HS * (w + .5 * HS * k1), k3 = -ub + 1.5 * ub * ub;
    float uc = u + HS * (w + .5 * HS * k2), k4 = -uc + 1.5 * uc * uc;
    float un = u + HS * (w + HS / 6. * (k1 + k2 + k3)), wn = w + HS / 6. * (k1 + 2. * k2 + 2. * k3 + k4);
    float cn = cph * CH - sph * SH, sn = sph * CH + cph * SH;
    if (pc < phi + HS) {                                                        // この1歩の中で、円盤の面を通る
      vec2 k = herm(u, w, un, wn, (pc - phi) / HS);
      if (k.x > .002 && k.x < 1.) {
        float cc = cos(pc), sc = sin(pc); vec3 er = cc * e1 + sc * e2, ep = cc * e2 - sc * e1;
        vec2 c = er.xz / k.x; vec3 dd = k.x * ep - k.y * er;
        if (n < .5) { c1 = c; d1 = dd; } else if (n < 1.5) { c2 = c; d2 = dd; } else if (n < 2.5) { c3 = c; d3 = dd; }
      }
      pc += PI; n += 1.;
    }
    float Gn = cn * a1 + sn * a2 - LPLANE * un;
    if (tHit < .5 && G < 0. && Gn >= 0.) {                                      // この1歩の中で、文字の板を通る
      float ta = 0., tb = 1., ga = G, gb = Gn, t = G / (G - Gn), ct, st; vec2 k;
      for (int j = 0; j < 2; j++){
        k = herm(u, w, un, wn, t); ct = cos(phi + t * HS); st = sin(phi + t * HS);
        float g = ct * a1 + st * a2 - LPLANE * k.x;
        if (g < 0.) { ta = t; ga = g; } else { tb = t; gb = g; }
        t = ta + (tb - ta) * ga / (ga - gb);
      }
      k = herm(u, w, un, wn, t); ct = cos(phi + t * HS); st = sin(phi + t * HS);
      if (k.x > 0.) { tp = (ct * e1 + st * e2) / k.x; tw = vec2(dot(tp, uTR), dot(tp, uTU)); tHit = 1.; tPhi = phi + t * HS; }
    }
    if (un >= 1.) break;                                                        // 吸いこまれた光は、二度と出てこない
    if (un <= 0.) {                                                             // 遠くへ出ていった：最後に向かう向きを求める
      float t = u / (u - un);
      vec2 k = herm(u, w, un, wn, t); t -= k.x / (k.y * HS);
      k = herm(u, w, un, wn, t); t -= k.x / (k.y * HS);
      float pe = phi + t * HS; d = cos(pe) * e1 + sin(pe) * e2; fell = 0.; break;
    }
    u = un; w = wn; phi += HS; cph = cn; sph = sn; G = Gn;
  }
#ifdef DERIV
  float calm = 1.;
  vec3 jx = dFdx(d), jy = dFdy(d);
  vec2 ax = dFdx(c1), ay = dFdy(c1), bx = dFdx(c2), by = dFdy(c2), ex = dFdx(c3), ey = dFdy(c3);
#else
  // となりのピクセルとの差が使えない端末：光の曲がり方の式から、星の形のゆがみを求める（ブラックホールから遠い所で合う式）
  vec3 cd = -normalize(uRo);
  float cth = dot(v0, cd), kk = length(cross(v0, d)) / max(length(cross(v0, cd)), 1e-3);
  vec3 et = cross(cd, d), er = d * dot(cd, d) - cd;
  et /= max(length(et), 1e-4); er /= max(length(er), 1e-4);
  vec2 rq = q / max(length(q), 1e-4);
  vec3 jx = uPix * (rq.x * cth * cth * (1. + kk) * er - rq.y * cth * (1. - kk) * et);
  vec3 jy = uPix * (rq.y * cth * cth * (1. + kk) * er + rq.x * cth * (1. - kk) * et);
  float calm = 1. - smoothstep(.5, .8, kk);                           // 光が強く曲がる所は式が合わないので、星を描かない
  // 円盤の模様の細かさは、カメラからの道のりと光の向きから求める：1ピクセルは、円盤の上では光の進む向きに長くのびる
  // （回りこんで届く光は、細く押しつぶされて映るので広めにとる）
  vec3 n1 = normalize(d1), n2 = normalize(d2);
  vec2 h1 = normalize(n1.xz + 1e-5), h2 = normalize(n2.xz + 1e-5);
  float f1 = uPix * distance(uRo, vec3(c1.x, 0., c1.y)), f2 = 5. * uPix * (r0 + 6.);
  vec2 ax = vec2(-h1.y, h1.x) * f1, ay = h1 * f1 / max(abs(n1.y), .06), bx = vec2(-h2.y, h2.x) * f2, by = h2 * f2 / max(abs(n2.y), .06), ex = 4. * bx, ey = 4. * by;
#endif
  // 手前にある物から順に重ねる
  vec3 col = vec3(0.); float A = 0.;
  vec2 qw = q.x * vec2(dot(uRight, uTR), dot(uRight, uTU)) + q.y * vec2(dot(uUp, uTR), dot(uUp, uTU));
  vec4 tx = letters(tw, hh) * step(.5, tHit) * step(0., dot(tw, qw));   // 反対側を回ってきた光は、細い点線に見えるので描かない
  float tOrd = floor((tPhi - pc0) / PI) + 1.;                           // 文字の板より手前で、円盤の面を何回通ったか
  float q1 = dot(c1, c1), q2 = dot(c2, c2), q3 = dot(c3, c3);
  if (tOrd < .5) { col = tx.rgb * tx.a; A = tx.a; }
  if (q1 > RIN * RIN && q1 < ROUT * ROUT) { vec4 k = disk(c1, normalize(d1), ax, ay); col += (1. - A) * k.rgb; A += (1. - A) * k.a; }
  if (tOrd > .5 && tOrd < 1.5) { col += (1. - A) * tx.rgb * tx.a; A += (1. - A) * tx.a; }
  if (q2 > RIN * RIN && q2 < ROUT * ROUT) { vec4 k = disk(c2, normalize(d2), bx, by); col += (1. - A) * k.rgb; A += (1. - A) * k.a; }
  if (tOrd > 1.5 && tOrd < 2.5) { col += (1. - A) * tx.rgb * tx.a; A += (1. - A) * tx.a; }
  if (q3 > RIN * RIN && q3 < ROUT * ROUT) { vec4 k = disk(c3, normalize(d3), ex, ey); col += (1. - A) * k.rgb; A += (1. - A) * k.a; }
  if (tOrd > 2.5) { col += (1. - A) * tx.rgb * tx.a; A += (1. - A) * tx.a; }
  // 光の輪：ブラックホールのふちを何周も回ってから届く光。髪の毛のように細い（太さは1ピクセルに合わせる）
  float pxb = uPix * r0, ringD = (hh - 2.607) / max(.95 * pxb, .012);
  if (abs(ringD) < 3.) {
    float gr = .816 / (1. + .26 * nrm.y);                               // こちらへ回ってくる側が明るく、白い
    col += (1. - A) * blackbody(clamp(5200. * gr, 900., 12000.)) * (2.3 * pow(gr / 1.1, 3.2) * exp(-ringD * ringD) * min(1., .03 / pxb));
  }
  if (fell < .5 && A < .995) col += (1. - A) * calm * sky(d, jx, jy, pow(1. + TANF * TANF * dot(q, q), -1.5));
  col = pow(clamp(col, 0., 16.) / 16., vec3(1. / 3.));                      // 明るさをたたんで次の工程へ渡す
  gl_FragColor = vec4(col + (hash12(gl_FragCoord.xy + 7.) - .5) / 255., 1.);
}`;
// とても明るい所から光がにじむ（カメラのレンズと同じ）。小さくして、ぼかして、あとで重ねる
const DEC = 'vec3 dec(vec4 c){ return c.rgb * c.rgb * c.rgb * 16.; } vec4 enc(vec3 c){ return vec4(pow(clamp(c, 0., 16.) / 16., vec3(1. / 3.)), 1.); }';
const DOWN = `precision highp float;
uniform sampler2D uTex; uniform vec2 uInv, uSrc; uniform float uBright, uExp;
${DEC}
void main(){
  vec2 uv = gl_FragCoord.xy * uInv;
  vec3 s = (dec(texture2D(uTex, uv + uSrc * vec2(-1., -1.))) + dec(texture2D(uTex, uv + uSrc * vec2(1., -1.)))
          + dec(texture2D(uTex, uv + uSrc * vec2(-1., 1.))) + dec(texture2D(uTex, uv + uSrc * vec2(1., 1.)))) * .25;
  s *= mix(1., smoothstep(.6, 2.6, max(s.r, max(s.g, s.b)) * uExp), uBright);
  gl_FragColor = enc(s);
}`;
const BLUR = `precision highp float;
uniform sampler2D uTex; uniform vec2 uInv, uDir;
${DEC}
void main(){
  vec2 uv = gl_FragCoord.xy * uInv;
  vec3 s = dec(texture2D(uTex, uv)) * .227027;
  s += (dec(texture2D(uTex, uv + uDir * 1.384615)) + dec(texture2D(uTex, uv - uDir * 1.384615))) * .316216;
  s += (dec(texture2D(uTex, uv + uDir * 3.230769)) + dec(texture2D(uTex, uv - uDir * 3.230769))) * .070270;
  gl_FragColor = enc(s);
}`;
// 仕上げ：絞り（明るさ）→ フィルムのような明るさのつぶれ方（色みは保ち、とても明るい所だけ白くとぶ）→ 四すみを少し暗く → フィルムの粒
const FINAL = `precision highp float;
uniform sampler2D uScene, uB1, uB2; uniform vec2 uInv; uniform float uExp, uFade, uT;
${DEC}
float hash12(vec2 p){ vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
void main(){
  vec2 uv = gl_FragCoord.xy * uInv;
  vec3 c = dec(texture2D(uScene, uv)) + dec(texture2D(uB1, uv)) * .42 + dec(texture2D(uB2, uv)) * .15;
  c *= uExp;
  c = mix(c, vec3(dot(c, vec3(.3333))), .07);                              // 強い色は、ほかの色へ少しもれる（どぎつい色にならない）
  // 色ごとに明るさをたたむ（フィルムと同じで、強く光る所ほど金色から白へ寄る）。色みを保つたたみ方も少しまぜて、黄色くなりすぎないようにする
  float L = max(c.r, max(c.g, c.b)), Lt = L * (2.51 * L + .03) / (L * (2.43 * L + .59) + .14);
  vec3 pc = c * (2.51 * c + .03) / (c * (2.43 * c + .59) + .14);
  c = clamp(mix(c * (Lt / max(L, 1e-4)), pc, .7), 0., 1.);
  c = pow(c, vec3(.4545));
  vec2 v = uv - .5; c *= 1. - .3 * dot(v, v);
  float l = dot(c, vec3(.3333));
  c += (hash12(gl_FragCoord.xy + fract(uT) * vec2(37., 91.)) - .5) * .03 * smoothstep(0., .12, l) * (1. - .6 * l);
  gl_FragColor = vec4(max(c * uFade, 0.), 1.);
}`;

const cvs = $('space');
const gl = cvs.getContext('webgl', {antialias: false, alpha: false, powerPreference: 'high-performance'});
let P = null, tex = null, T = null;
function program(frag, names) {
  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
  const p = gl.createProgram();
  gl.attachShader(p, sh(gl.VERTEX_SHADER, 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}'));
  gl.attachShader(p, sh(gl.FRAGMENT_SHADER, frag));
  gl.bindAttribLocation(p, 0, 'a'); gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const u = {}; for (const n of names) u[n] = gl.getUniformLocation(p, n);
  return {p, u};
}
function target(w, h) {
  const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  const f = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, f);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
  return {t, f, w, h};
}
(function setup() {
  if (!gl) return body.classList.add('no-gl');
  try {
    // となりのピクセルとの差を使えると、星を点のまま描ける（使えない端末では、近い形で描く）
    const head = gl.getExtension('OES_standard_derivatives') && !new URLSearchParams(location.search).get('nd') ? '#extension GL_OES_standard_derivatives : enable\n#define DERIV\n' : '';
    P = {
      scene: program(head + SCENE, ['uRes', 'uHole', 'uRo', 'uRight', 'uUp', 'uFwd', 'uTR', 'uTU', 'uTF', 'uG', 'uC', 'uFlow', 'uUnit', 'uPix', 'uText', 'uSlide', 'uTex']),
      down: program(DOWN, ['uTex', 'uInv', 'uSrc', 'uBright', 'uExp']),
      blur: program(BLUR, ['uTex', 'uInv', 'uDir']),
      final: program(FINAL, ['uScene', 'uB1', 'uB2', 'uInv', 'uExp', 'uFade', 'uT']),
    };
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    tex = gl.createTexture(); drawWord();
    if (document.fonts && document.fonts.load) document.fonts.load('400 100px "League Gothic"').then(drawWord, () => {});
  } catch (e) { console.warn(e); P = null; body.classList.add('no-gl'); }
  cvs.addEventListener('webglcontextlost', e => { e.preventDefault(); P = null; body.classList.add('no-gl'); });
})();

// 後ろの文字「BS　　RE」を1枚の絵にする（背の高い字。真ん中はブラックホールのために空ける）。
// 板を奥に置いたぶん、真ん中の空きをせまくして、字を横に広げておく（重力で曲がった光で見ると、字は横につぶれて、ちょうどよい場所・幅に見える）
function drawWord() {
  if (!gl || !tex) return;
  const W = 2048, H = 1024, c = document.createElement('canvas'); c.width = W; c.height = H;
  const x = c.getContext('2d'), room = W / 2 - W * .27 - 16, track = .035, gap = W * TEXT_GAP, sx = (W / 2 - gap - 16) / room;
  const font = px => `400 ${px}px "League Gothic", "Oswald", Impact, "Arial Narrow", sans-serif`;
  const width = (s, px) => { x.font = font(px); return [...s].reduce((w, ch) => w + x.measureText(ch).width, 0) + px * track * (s.length - 1); };
  const cap = px => { x.font = font(px); return x.measureText('B').actualBoundingBoxAscent || px * .72; };
  let px = 1520; while (px > 120 && (Math.max(width('BS', px), width('RE', px)) > room || cap(px) > H * .92)) px -= 12;
  x.font = font(px); x.fillStyle = '#fff'; x.textBaseline = 'alphabetic';
  const base = H / 2 + cap(px) / 2;
  const put = (s, left) => { let cx = left; for (const ch of s) { x.fillText(ch, cx, base); cx += x.measureText(ch).width + px * track; } };
  x.save(); x.translate(W / 2 - gap - sx * width('BS', px), 0); x.scale(sx, 1); x.font = font(px); put('BS', 0); x.restore();
  x.save(); x.translate(W / 2 + gap, 0); x.scale(sx, 1); x.font = font(px); put('RE', 0); x.restore();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c);
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
  gl.generateMipmap(gl.TEXTURE_2D);                                    // 小さく映るときに、ふちがギザギザしないように
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  // ゆがんだ字は、横につぶれて・たてに伸びて映る。ふつうの縮め方だと、たての向きまでぼやけるので、向きごとに縮める（使える端末だけ）
  const af = gl.getExtension('EXT_texture_filter_anisotropic');
  if (af) gl.texParameterf(gl.TEXTURE_2D, af.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, gl.getParameter(af.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
}

const fixedQ = +new URLSearchParams(location.search).get('q') || 0;   // 確かめる用：?q=1 で細かさを固定
let quality = fixedQ || Math.min(devicePixelRatio || 1, 2), W = 0, H = 0, slow = 0, slowSum = 0, drew = false;
// ブラックホールの場所と大きさ：最初の画面では真ん中より少し上に大きく、各ページを開いているあいだは上のほうに小さく
const HOME = {hy: .05, zoom: 1, dim: 1}, DETAIL = {hy: .70, zoom: .36, dim: .8};
const unitOf = () => Math.min(innerWidth / innerHeight / .462, 1.15, innerHeight / 620);
const mark = document.querySelector('.mark');
function place() {                                   // RSGY を、ブラックホールのすぐ上に置く（画面の形が変わっても、同じ間隔になるように）
  const half = innerHeight / 2, u = unitOf() * half;                    // u＝ブラックホールの大きさの目安（px）
  const fs = parseFloat(getComputedStyle(mark).fontSize) || 74;
  const size = Math.min(Math.max(.0806 * u, 26), 40);                   // RSGY の文字の大きさ（px）
  const top = half * (1 - HOME.hy) - .52 * u;                           // 円盤のいちばん上
  const y = Math.max(46, top - Math.max(14, .09 * u) - .36 * size);
  body.style.setProperty('--logo-y', y.toFixed(1) + 'px'); body.style.setProperty('--logo-s', (size / fs).toFixed(4));
  // ページを開いているとき：小さくしたブラックホールを、上の RSGY とページの上の線のあいだに収める
  const sheet = document.querySelector('.sheet'), line = sheet ? sheet.offsetTop : 172;
  const under = 40 + .14 * fs + 8;                                      // 小さくなった RSGY のすぐ下
  DETAIL.zoom = Math.min(Math.max((line - 6 - under) / (.69 * u), .14), .65);
  DETAIL.hy = 1 - (under + .52 * u * DETAIL.zoom) / half;
}
function fit() {
  W = Math.max(16, Math.round(innerWidth * quality)); H = Math.max(16, Math.round(innerHeight * quality));
  cvs.width = W; cvs.height = H; place();
  if (!P) return;
  if (T) for (const k in T) { gl.deleteTexture(T[k].t); gl.deleteFramebuffer(T[k].f); }
  // にじみ用の小さな絵は、画面の大きさで決める（細かさを変えても、にじみの広さは同じに見える）
  const q = n => Math.max(2, Math.ceil(n * .375)), s = n => Math.max(2, Math.ceil(n * .09375));
  const aw = q(innerWidth), ah = q(innerHeight), bw = s(innerWidth), bh = s(innerHeight);
  T = {scene: target(W, H), a1: target(aw, ah), a2: target(aw, ah), b1: target(bw, bh), b2: target(bw, bh)};
}
addEventListener('resize', fit); fit();

// ---------- カメラ ----------
const rad = d => d * Math.PI / 180, cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
function camera(D, incl, az, roll) {                 // 距離・見下ろす角度・回り込む角度・かたむき
  const ci = Math.cos(rad(incl)), si = Math.sin(rad(incl)), ca = Math.cos(rad(az)), sa = Math.sin(rad(az)), cr = Math.cos(rad(roll)), sr = Math.sin(rad(roll));
  const f = [-sa * ci, -si, -ca * ci], r0 = [ca, 0, -sa], u0 = cross(r0, f);
  return {pos: [D * sa * ci, D * si, D * ca * ci], f, R: r0.map((v, i) => cr * v + sr * u0[i]), U: r0.map((v, i) => -sr * v + cr * u0[i])};
}
const seg = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a))), ease = x => x * x * (3 - 2 * x), ln = Math.log;
// 開いたときの流れ：真っ黒な画面で RSGY が左右からつながる → RSGY が上へ → その下に、宇宙とブラックホールが静かに浮かび上がる
// → 後ろの文字が左右から来てつながる。カメラは最初から最後まで同じ場所にいる（近づいたり引いたりはしない）
const LIFT = 1.5;                                    // RSGY が、ブラックホールの上の場所へ動きはじめる時刻（秒）
const T0 = 1.8;                                      // 宇宙が見えはじめる時刻。それまでは真っ黒な画面に RSGY だけ
const SHOW = 3.1, END = T0 + SHOW;                   // 宇宙が見えはじめてから落ち着くまでの長さ／演出ぜんぶの長さ
const REST = {logD: ln(D_REST), incl: 6, az: 0, roll: 65, hx: 0, hy: HOME.hy, exp: 1, text: 1, slide: 0, fade: 1};
const S = {...REST, ...HOME, idle: 0}, V = {};       // 今の場面と、その変わる速さ
function introAt(t) {                                // 宇宙が見えはじめてから t 秒のとき（t が 0 より前は、まだ真っ黒）
  Object.assign(S, REST, HOME);
  S.fade = ease(seg(t, 0, 1.7));                                            // 暗やみから、ゆっくり浮かび上がる
  S.exp = .55 + .45 * ease(seg(t, 0, 2.5));                                 // 円盤の光は、少しおくれて強くなる
  S.text = seg(t, 1.1, 1.9); S.slide = Math.pow(1 - seg(t, 1.1, SHOW), 4);  // 文字が左右から来て、静かにつながる
  S.idle = 0;
}
const GAL = (() => { const n = v => { const l = Math.hypot(...v); return v.map(x => x / l); };
  const G = n([.45, .35, -.82]), c = [-.9, .35, -.1], d = G[0] * c[0] + G[1] * c[1] + G[2] * c[2];
  return {G, C: n(c.map((v, i) => v - d * G[i]))}; })();                        // 天の川の向き

// 指でなぞる・マウスを動かすと、少しだけ回り込める（はなすと、ゆっくり元の向きへ戻る）
const ptr = {x: 0, y: 0, tx: 0, ty: 0, down: false, moved: false, sx: 0, sy: 0, id: 0};
const hero = $('hero'), lim = v => Math.max(-1.3, Math.min(1.3, v)), soft = (v, m) => m * Math.tanh(v / m);
hero.addEventListener('pointerdown', e => {
  if (e.pointerType === 'mouse') return;
  ptr.down = true; ptr.moved = false; ptr.id = e.pointerId; ptr.sx = e.clientX; ptr.sy = e.clientY;
});
addEventListener('pointermove', e => {
  const h = innerWidth / 2, far = Math.max(innerWidth, innerHeight) / 2;
  if (e.pointerType === 'mouse') { ptr.tx = (e.clientX - h) / far * .3; ptr.ty = (e.clientY - innerHeight / 2) / far * .3; }   // マウスは、ほんの少しだけ
  else if (ptr.down && e.pointerId === ptr.id) {
    ptr.tx = lim((e.clientX - ptr.sx) / h); ptr.ty = lim((e.clientY - ptr.sy) / h);
    if (Math.hypot(e.clientX - ptr.sx, e.clientY - ptr.sy) > 8) ptr.moved = true;
  }
});
const letGo = e => { if (e.pointerType !== 'mouse' && e.pointerId === ptr.id) { ptr.down = false; ptr.tx = ptr.ty = 0; } };
addEventListener('pointerup', letGo); addEventListener('pointercancel', letGo);
document.documentElement.addEventListener('mouseleave', () => { ptr.tx = ptr.ty = 0; });

let t0 = 0, playing = false, frozen = null, fake = null, prev = performance.now(), visible = true, skip = false;   // frozen・fake は確かめる用
document.addEventListener('visibilitychange', () => { visible = !document.hidden; });
const TAU = Math.PI * 2;
function draw(now) {
  if (!P || !T) return;
  // 止まっているあいだも、カメラはゆっくりただよう（いくつかの周期を重ねて、同じ動きのくり返しに見えないように）。
  // 星は流れ、円盤は開いたり閉じたりして見える。後ろの文字は、ただようカメラにいつも正面を向けるので、ブラックホールとの並びはくずれない
  const idle = reduce ? 0 : S.idle, tt = now / 1000, cr = Math.cos(rad(S.roll)), sr = Math.sin(rad(S.roll));
  const swAz = idle * (4.2 * Math.sin(tt * TAU / 27) + 1.4 * Math.sin(tt * TAU / 11.3 + 1.3));
  const swIn = idle * (1.3 * Math.sin(tt * TAU / 17 + .7) + .45 * Math.sin(tt * TAU / 7.1 + 2.4));
  // 指やマウスの分は、画面のかたむきに合わせて回す（なぞった向きへ星が動く）。この分だけは、文字もずれて見える
  const cam = camera(Math.exp(S.logD), S.incl + swIn + idle * soft(9 * (sr * ptr.x - cr * ptr.y), 3), S.az + swAz + idle * soft(9 * (cr * ptr.x + sr * ptr.y), 11), S.roll);
  const TXT = camera(D_REST, REST.incl + swIn, REST.az + swAz, REST.roll);
  const unit = unitOf() * S.zoom * (1 + idle * .012 * Math.sin(tt * TAU / 19 + .4)), time = reduce ? 20 : tt;
  const run = (prog, to, w, h) => { gl.bindFramebuffer(gl.FRAMEBUFFER, to); gl.viewport(0, 0, w, h); gl.useProgram(prog.p); };
  const bind = (unitNo, t) => { gl.activeTexture(gl.TEXTURE0 + unitNo); gl.bindTexture(gl.TEXTURE_2D, t); };
  // 1. 宇宙を描く
  let u = P.scene.u; run(P.scene, T.scene.f, W, H);
  gl.uniform2f(u.uRes, W, H); gl.uniform2f(u.uHole, S.hx, S.hy);
  gl.uniform3fv(u.uRo, cam.pos); gl.uniform3fv(u.uRight, cam.R); gl.uniform3fv(u.uUp, cam.U); gl.uniform3fv(u.uFwd, cam.f);
  gl.uniform3fv(u.uTR, TXT.R); gl.uniform3fv(u.uTU, TXT.U); gl.uniform3fv(u.uTF, TXT.f); gl.uniform3fv(u.uG, GAL.G); gl.uniform3fv(u.uC, GAL.C);
  gl.uniform1f(u.uFlow, (DRIFT * time) % 251); gl.uniform1f(u.uUnit, unit); gl.uniform1f(u.uPix, 2 * TANF / (H * unit));
  gl.uniform1f(u.uText, S.text); gl.uniform1f(u.uSlide, S.slide);
  bind(0, tex); gl.uniform1i(u.uTex, 0);
  gl.drawArrays(gl.TRIANGLES, 0, 3);
  // 2. とても明るい所だけを小さく写して、ぼかす（近いにじみと、遠くまで広がるうすいにじみ）
  const ex = S.exp * S.dim;
  const down = (src, dst, bright) => { u = P.down.u; run(P.down, dst.f, dst.w, dst.h); bind(0, src.t); gl.uniform1i(u.uTex, 0);
    const k = Math.max(.25, src.w / dst.w / 4);                         // 何分の1に小さくするかに合わせて、まわりを見る広さを変える
    gl.uniform2f(u.uInv, 1 / dst.w, 1 / dst.h); gl.uniform2f(u.uSrc, k / src.w, k / src.h); gl.uniform1f(u.uBright, bright); gl.uniform1f(u.uExp, ex); gl.drawArrays(gl.TRIANGLES, 0, 3); };
  const blur = (src, dst, dx, dy) => { u = P.blur.u; run(P.blur, dst.f, dst.w, dst.h); bind(0, src.t); gl.uniform1i(u.uTex, 0);
    gl.uniform2f(u.uInv, 1 / dst.w, 1 / dst.h); gl.uniform2f(u.uDir, dx / src.w, dy / src.h); gl.drawArrays(gl.TRIANGLES, 0, 3); };
  down(T.scene, T.a1, 1); blur(T.a1, T.a2, 1, 0); blur(T.a2, T.a1, 0, 1);
  down(T.a1, T.b1, 0); blur(T.b1, T.b2, 1, 0); blur(T.b2, T.b1, 0, 1);
  // 3. 仕上げて画面に出す
  u = P.final.u; run(P.final, null, W, H);
  bind(0, T.scene.t); bind(1, T.a1.t); bind(2, T.b1.t);
  gl.uniform1i(u.uScene, 0); gl.uniform1i(u.uB1, 1); gl.uniform1i(u.uB2, 2);
  gl.uniform2f(u.uInv, 1 / W, 1 / H); gl.uniform1f(u.uExp, ex); gl.uniform1f(u.uFade, S.fade); gl.uniform1f(u.uT, time);
  gl.drawArrays(gl.TRIANGLES, 0, 3);
}
const STIFF = 5;                                     // 場面が移るときの速さ（大きいほど速い）
function frame(now) {
  requestAnimationFrame(frame);
  const gap = (now - prev) / 1000, real = Math.min(gap, .1); prev = now;
  // 重い端末では、細かさを下げる。1つ前のコマを描いたときだけ、次のコマまでの時間を見る（描かなかったコマは速いので、数に入れない）。
  // かかる時間はピクセルの数（細かさの2乗）に比例するので、どれだけ遅いかから、ちょうどよい細かさまで一度に下げる
  if (drew && !fixedQ) {
    if (gap > .036) {
      slowSum += Math.min(gap, .3);
      if (++slow > 8 && quality > .5) {
        const want = quality * Math.sqrt(.03 / (slowSum / slow));
        quality = Math.max(.5, Math.min(quality - .25, Math.round(want * 4) / 4)); slow = slowSum = 0; fit();
      }
    } else if (slow) { slowSum *= (slow - 1) / slow; slow--; }
  }
  drew = false;
  const goal = {...REST, ...(body.classList.contains('in-detail') ? DETAIL : HOME)};
  if (playing) {
    const t = frozen != null ? frozen : (now - t0) / 1000, was = {...S};
    introAt(Math.min(t, END) - T0);
    for (const n in goal) V[n] = gap > 0 && gap < .25 ? (S[n] - was[n]) / gap : 0;      // 途中で飛ばされても、今の速さのまま続けられるように
    if (t > LIFT) body.classList.add('lift');
    if (t >= END) toHome();
  } else if (reduce) Object.assign(S, goal, {idle: 0});
  else {
    // 演出のあと・途中で飛ばしたあと・ページを開け閉めしたとき：ばねのように、今の動きから切れ目なく、決まった形へ落ち着く
    for (let left = real; left > 1e-4; left -= 1 / 60) {
      const dt = Math.min(left, 1 / 60);
      for (const n in goal) { V[n] = (V[n] || 0) + (-STIFF * STIFF * (S[n] - goal[n]) - 2 * STIFF * (V[n] || 0)) * dt; S[n] += V[n] * dt; }
    }
    S.idle += (1 - S.idle) * (1 - Math.exp(-real * .9));
  }
  const kp = Math.min(1, real * (ptr.down ? 9 : 2.2));
  ptr.x += (ptr.tx - ptr.x) * kp; ptr.y += (ptr.ty - ptr.y) * kp;
  if (!visible) return;
  // 落ち着いているあいだは、1コマおきに描く（動きがゆっくりなので、見た目は変わらない。電池のため）
  const still = !playing && S.idle > .9 && Math.abs(S.zoom - goal.zoom) < .004 && !ptr.down && Math.abs(ptr.tx - ptr.x) + Math.abs(ptr.ty - ptr.y) < .004;
  if (still && (skip = !skip)) return;
  draw(fake != null ? fake : now); drew = true;
}

// ═════════ ページ ═════════
const views = [...document.querySelectorAll('.view')], tabs = $('tabs'), links = [...tabs.querySelectorAll('a')];
views.forEach(v => {
  const chars = [...v.dataset.title], mid = Math.ceil(chars.length / 2);
  v.querySelector('.head').innerHTML = `<div class="no">${v.dataset.no}</div><h2 aria-label="${v.dataset.title}">`
    + `<span class="tl" aria-hidden="true">${chars.slice(0, mid).join('')}</span><span class="tr" aria-hidden="true">${chars.slice(mid).join('')}</span></h2>`;
});
let cur = null, token = 0;
function show(id) {                                  // id が空なら、ブラックホールだけの最初の画面
  const next = id ? $('p-' + id) : null;
  links.forEach(a => { const on = a.dataset.id === id; a.classList.toggle('on', on); if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  tabs.classList.toggle('has', !!id);
  if (id) tabs.style.setProperty('--sel', PAGES.indexOf(id));
  if (next === cur) return;
  const prevView = cur, my = ++token; cur = next;
  body.classList.toggle('in-detail', !!id);
  const enter = () => {                              // 今のページが左右に分かれて消えてから、次のページが左右からつながる
    if (my !== token) return;
    views.forEach(v => { if (v !== next) { v.hidden = true; v.classList.remove('enter', 'out'); } });
    if (!next) return;
    next.hidden = false; next.classList.remove('out'); void next.offsetWidth; next.classList.add('enter');
    $('content').scrollTop = 0;
  };
  if (prevView && !reduce) { prevView.classList.remove('enter'); prevView.classList.add('out'); setTimeout(enter, 400); } else enter();
}
const route = () => { const h = location.hash.slice(1); show(PAGES.includes(h) ? h : ''); };
addEventListener('hashchange', () => { if (body.classList.contains('home')) route(); });
tabs.addEventListener('click', e => {                // 選んでいる所をもう一度押すと、閉じる
  const a = e.target.closest('a');
  if (a && a.classList.contains('on')) { e.preventDefault(); location.hash = ''; }
});

function toHome() {                                  // 途中で飛ばしても、場面は切らずに、今の所からなめらかに最後の形へ行く
  if (body.classList.contains('home')) return;
  playing = false; frozen = null;
  body.classList.add('lift', 'home');
  route();
  document.dispatchEvent(new Event('rsgy-home'));    // 最初の演出が終わった（下の「期限・コードの状態・延長」が使う）
}
function play() {
  token++; cur = null;
  views.forEach(v => { v.hidden = true; v.classList.remove('enter', 'out'); });
  links.forEach(a => { a.classList.remove('on'); a.removeAttribute('aria-current'); }); tabs.classList.remove('has');
  body.classList.remove('play', 'lift', 'home', 'in-detail'); body.classList.add('pre'); void body.offsetWidth;
  body.classList.remove('pre');
  for (const n in V) V[n] = 0;
  if (reduce) { Object.assign(S, REST, HOME); return toHome(); }
  body.classList.add('play');
  t0 = performance.now(); playing = true; introAt(-T0);
}
hero.addEventListener('click', () => {
  if (ptr.moved) { ptr.moved = false; return; }      // なぞったあとの指を上げただけ
  if (!body.classList.contains('home')) toHome(); else if (location.hash.length > 1) location.hash = '';
});
$('replay').addEventListener('click', () => { if (location.hash.length > 1) history.replaceState(null, '', location.pathname + location.search); play(); });
