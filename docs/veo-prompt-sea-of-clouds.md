# Veo プロンプト：夜明けの雲海（縦型 9:16 / 8秒）

実写シネマティックの風景アンビエント。ドローンが尾根から上昇し、雲海が開けて朝日が差す8秒間。

---

## 1. 推奨設定

| 項目 | 値 |
|---|---|
| モデル | Veo 3.1（速度優先なら 3.1 Fast、数を撃つなら 3.1 Lite） |
| 尺 | 8秒 |
| アスペクト比 | 9:16（縦） |
| 解像度 | 1080p |

まず **A案を1080pで1本** 引いて方向性を確認し、良さそうならシード違いで数本、ズレていたら §5 のチューニング表で語句を差し替える。いきなり本数を撃たない方が結局早い。

---

## 2. A案（本命：荘厳・静か）

そのままコピーして貼れます。

```
Slow, steady drone ascent at dawn. The camera starts just above a dark pine-covered
ridgeline and rises continuously, tilting slightly down to reveal an endless sea of
clouds filling the valleys below. The cloud sea drifts and curls slowly like a silent
river, distant ridges emerging from it like islands. The first sunlight breaks over the
far horizon, raking gold and pale amber across the cloud tops while the lower valleys
stay deep blue in shadow. Live-action cinematic aerial footage, wide-angle lens,
vertical 9:16 composition with the ridgeline in the lower third and the sunrise sky
filling the upper two thirds. Natural volumetric light, gentle anamorphic flare, subtle
film grain, cool-to-warm color gradient. Ambient sound only: high-altitude wind, faint
distant birdsong. No music, no narration.
```

### 日本語訳（意味の確認用。投げるのは上の英語）

> 夜明け、ゆっくりと安定したドローンの上昇。カメラは黒々とした針葉樹の尾根のすぐ上から始まり、わずかに下向きに傾きながら連続して上昇し、眼下の谷を埋め尽くす果てしない雲海を露わにする。雲海は音のない川のようにゆっくりと流れ、渦を巻き、遠くの尾根が島のように顔を出す。最初の陽光が遠い地平線を越え、雲の上面を金と淡い琥珀色で舐めていく一方、低い谷はまだ深い青の影に沈んでいる。実写のシネマティックな空撮、広角レンズ、縦9:16構図で尾根は下1/3、朝焼けの空が上2/3を占める。自然なボリューメトリックライト、控えめなアナモルフィックフレア、微細なフィルムグレイン、寒色から暖色へのグラデーション。環境音のみ：高所の風、遠くのかすかな鳥の声。音楽・ナレーションなし。

### 構造の分解

Google公式が推奨する「カメラワーク＋被写体＋動き＋状況＋スタイル/雰囲気」の5分解に音声を足した形で書いています。作り替えるときはこの枠ごと差し替えるのが安全です。

| 要素 | 該当箇所 |
|---|---|
| カメラワーク | `Slow, steady drone ascent` / `rises continuously, tilting slightly down` / `wide-angle lens` |
| 被写体 | `an endless sea of clouds` / `dark pine-covered ridgeline` |
| 動き | `drifts and curls slowly like a silent river` / `The first sunlight breaks over the far horizon` |
| 状況 | `at dawn` / `valleys below` / `distant ridges emerging like islands` |
| スタイル・雰囲気 | `Live-action cinematic aerial footage` / `volumetric light` / `anamorphic flare` / `film grain` / `cool-to-warm` |
| 構図 | `vertical 9:16 composition, ridgeline in the lower third` |
| 音 | `Ambient sound only: high-altitude wind, faint distant birdsong. No music` |

> **なぜ冒頭にカメラワークを置くか**：Veoは文の前半ほど強く効きます。「何が映るか」より先に「カメラがどう動くか」を宣言すると、上昇のような大きな動きが崩れにくくなります。

---

## 3. ネガティブプロンプト

Veoは「〜するな」という命令形に弱く、**除外したい概念を単語で並べる／"それが無い状態"を肯定形で描写する**方が効きます。ネガティブ欄が別にあるUIならそこへ、無ければA案の末尾に足してください。

```
An untouched natural mountain wilderness with a clear empty sky. Negative: buildings,
roads, power lines, antennas, people, hikers, aircraft, the drone itself in frame,
text, watermarks, logos, warping, morphing, flickering, duplicated ridgelines,
stuttering motion, cartoon or CGI look, music track.
```

前半の1文が「肯定形での描写」、`Negative:` 以降が「除外キーワードの列挙」です。人工物が写り込むときは前半を、映像が破綻するときは後半を厚くします。

---

## 4. バリエーション

### B案（ドラマチック：光で殴る）

太陽が尾根の陰から一気に抜ける瞬間に寄せた版。SNSで最初の1秒に掴みが要るときはこちら。

```
Fast, sweeping drone ascent at sunrise. The camera rushes up from behind a jagged dark
ridgeline and cranes over the crest, suddenly revealing a vast glowing sea of clouds
below. The sun bursts out from behind the ridge directly into the lens, exploding into
warm anamorphic flare and long god rays that sweep across the churning cloud tops. The
clouds boil and pour over the ridge like a slow waterfall. Live-action cinematic aerial
footage, wide-angle lens, heavy backlight and silhouette, vertical 9:16 composition,
high dynamic range, strong contrast between blazing gold sky and deep blue shadow,
subtle film grain. Ambient sound only: rushing high-altitude wind swelling as the
camera crests the ridge. No music, no narration.
```

A案との差分は3つだけ：`Slow, steady` → `Fast, sweeping`、太陽を **レンズに直接入れる**（`directly into the lens`）、雲を **滝のように尾根を越えさせる**（`pour over the ridge like a slow waterfall`）。

### C案（タイムスタンプ演出：8秒に起承転結を作る）

1カットのまま時間を明示制御する書き方。A案が「ただ上昇するだけで単調」に出たときの本命の逃げ道です。

```
Vertical 9:16 live-action cinematic aerial footage of a mountain range at dawn.
Continuous single take, smooth drone ascent throughout.

[00:00-00:03] Low, close flight skimming just above a dark pine-covered ridgeline,
treetops rushing past below the camera, deep blue pre-dawn shadow, the sky above
already glowing faint amber. SFX: close wind rushing through pine branches.

[00:03-00:06] The drone rises and clears the ridge, tilting down to reveal an endless
sea of clouds filling every valley, drifting and curling slowly like a silent river,
distant peaks standing out of it like islands. Ambient: the wind opens out, thinner and
higher, a faint distant birdcall.

[00:06-00:08] The first sunlight breaks over the far horizon and rakes gold across the
cloud tops as the camera keeps rising into a wide high-angle view, the ridgeline now
small in the lower third of the frame. Gentle anamorphic flare, subtle film grain.

Ambient sound only, no music, no narration.
```

タイムスタンプは3ブロック程度が限界です。4つ以上に割ると1ブロックが2秒を切り、各カットが成立しなくなります。

---

## 5. チューニング表（症状 → 直す語句）

一発で決まることはまず無いので、出た映像の不満から逆引きしてください。**一度に直すのは1項目**にすると原因が分かります。

| 症状 | 直し方 |
|---|---|
| 動きが速すぎる／酔う | 冒頭を `Very slow, steady, continuous ascent` に強め、`smooth gimbal movement, no jitter, no shake` を追加 |
| 逆に動かない・静止画っぽい | `the camera rises continuously throughout the shot` を明示。雲側にも `the cloud sea keeps flowing` と能動の動詞を足す |
| CG・アニメっぽい | `live-action documentary aerial footage, real photography, natural atmospheric haze, shot on a full-frame camera` を強め、ネガティブに `cartoon, illustration, 3D render, video game` を追加 |
| 雲が固まって動かない | `drifts and billows`, `time-lapse-like slow flow`, `churning` など動きの動詞を重ねる |
| 建物・道・電線が写る | §3 の前半（肯定形の描写）を厚く。`untouched wilderness, no man-made structures anywhere` |
| 人やドローンが映り込む | ネガティブに `people, hikers, the drone itself in frame, drone shadow` |
| BGMが勝手に付く | 末尾に `Ambient sound only, no music, no soundtrack, no narration` を必ず置く（Veo 3.1は音声も生成するので明示しないと曲が乗ることがある） |
| 縦構図なのに主役が中央に寄る | `vertical 9:16 composition, ridgeline in the lower third, sky in the upper two thirds` と配置まで指定 |
| 朝日の色が弱い／昼っぽい | `at first light, low sun just above the horizon, long warm rays` と時刻を具体化。`golden hour` だけだと弱い |
| 尾根が途中で増える・歪む | ネガティブに `warping, morphing, duplicated ridgelines, geometry popping`。それでも出るならC案のタイムスタンプ版に切り替える |

---

## 6. 次の一手

- 気に入ったカットが出たら、**同じプロンプトのままシードだけ変えて3〜4本**引くと当たりが出やすい
- 8秒で足りなければ、C案の各ブロックを独立したプロンプトに分けて3本生成し、編集でつなぐ（同じスタイル記述を全プロンプトにコピーすると質感が揃う）
- 縦型のまま尺を伸ばしたい場合は、最後のフレームを次クリップの開始画像として渡す（image-to-video）と繋がりが良くなる

---

### 参考

- [Ultimate prompting guide for Veo 3.1 — Google Cloud Blog](https://cloud.google.com/blog/products/ai-machine-learning/ultimate-prompting-guide-for-veo-3-1)
- [Veo — Google DeepMind](https://deepmind.google/models/veo/)
- [Introducing Veo 3.1 and new creative capabilities in the Gemini API](https://developers.googleblog.com/introducing-veo-3-1-and-new-creative-capabilities-in-the-gemini-api/)
