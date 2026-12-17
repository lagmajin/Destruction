# 描画色の置き場所

`palette.py` は複数の描画系で共有する色を持つ。材質（`MATERIALS`）、球（`BALL`）、ドミノ（`DOMINO`）、粉塵・火花（`DUST`、`SPARK_BASES`、`SPARK_ACCENTS`）、リム（`RIMS`）、破片の線と閃光（`EFFECTS`、`FLASH`）、文字破砕（`LETTERING`）、3D スタジオ（`STUDIO_PROPS`、`studio_materials()`）、場面の背景（`BACKGROUND`）、分割ラベル（`SPLIT_LABELS`）。

各ムービースクリプトに残っているローカル色は、そのレイアウト固有の **chrome（額縁）** として意図的にローカルに置いている。

| 場所 | ローカル色の例 | 役割 |
| --- | --- | --- |
| `render.py` | 格子 `#223245`、柱 `#1d2c40` / `#546982` / `#45566c`、速度ラベル `#ff975c`、球の影 `#071422`（`EFFECTS`） | 単板ムービーの額縁（背景は共有の `BACKGROUND`） |
| `compare_movie.py` | 外周 `#0e1925`、目盛り `#344a60`、ラベル `#95edfc` / `#a5b6c9` / `#dde6ef` | 2面比較の額縁・軸・文字 |
| `rebound_movie.py` | ラベル、区切り線 | 再衝突リプレイの見出し |
| `secondary_movie.py` | 見出し、数値、凡例 | 二次破砕の解説レイアウト |
| `chain_movie.py` | 段番号、強度ラベル、区切り線 | 3段の比較レイアウト |
| `bend_movie.py` | 梁の下地 `#334b60`、上面ハイライト `#e7fcff`、支持三角形、参照線、タイトル | 曲げ実験の解説レイアウト。梁の色そのものは `MATERIALS` の elastic / plastic |
| `lab.html` | UI の文字色、ボタン | 操作パネル |
| `lettering.html` | パネル `#151c24` / 枠 `#313941`、操作部 `#222d39` / `#3b4652`、ラベル `#bbc9d7`、強調 `#bdff72` | 文字破砕エディタの UI |

## 機械的な棚卸し

各ファイルの hex リテラルを抽出し、`palette.py` に同じ値があるかを照合した（一時スクリプトで実行し、コミットはしない）。一致したものは共有パレットから読むべき重複なので、つぎを修正した。

- リングのフォールバック `#adf6ff`（`render.py`、`secondary_movie.py`）→ ガラスの縁色
- ドミノのラベル色 `#bdff72`（`render.py`）→ `DOMINO["dark"]`
- ドミノのタイル縁の対応表（`lab.html`）→ `materials[...][2]`

残りは `palette.py` に無い値で、上の表の UI chrome・シーン配置色、またはつぎの演出色。

| 場所 | 色 | 分類 |
| --- | --- | --- |
| `lab.html`（粉塵の粒） | `DUST.rgb` を白へ 20% 持ち上げた色 | 材質別粉塵の粒ストローク（パレットから導出） |
| `lab.html`（ドミノ火花） | `DOMINO.spark`（`#d2fbff`） | 接触火花の演出色。パレットから参照 |
| `lab.html`（キャンバス演出） | ドミノ粉塵 `#c4bcae`、コンクリートの窪み `#e4e8ee` / `#7d8794`、ヒンジ `#fa7944`、球のひびのハロー `#ffb35c` | 演出色 |
| `chain_movie.py` / `closeup.py` | ラベルのアクセント `#bafa78` | 見出し文字。ドミノ色と同値だが別の役割 |

同じ照合を RGB タプル `(r, g, b)` にも行った。座標などの誤検出を避けるため、`palette.py` が定義する色と完全一致するものだけを報告する。

- `bend_movie` の `(10, 18, 30)`（2箇所）→ `BACKGROUND`
- `render` / `chain_movie` / `closeup` の `(107, 58, 30)` / `(201, 208, 216)` / `(234, 255, 255)` → `RIMS` の wood / concrete / glass
- `render` の `(210, 251, 255)` → `DOMINO.spark`

HTML 側（`lab.html`、`lettering.html`）も `rgb()` 文字列と配列リテラルについて同じ照合を行い、パレットとの重複は無かった。`lettering.html` に残る hex は単体表示用の既定値で、バンドル時は `palette.py` の値で上書きされる。

以上をパレット参照に置き換えた結果、パレットと同値の RGB リテラルは残っていない。hex・RGB のどちらについても、材質の同一性に関わる重複はもう無い。残るローカル色は役割が異なる chrome・演出色なので統合しない。

## 判別の基準

- 材質・破片・球・粉塵・火花・場面の背景を表す色 → `palette.py`
- 画面の枠・軸・区切り線・文字・特定の動画だけの装飾 → ローカル（chrome）

内側のリプレイ映像の背景は共有色 (`BACKGROUND`) を使い、外周の額縁だけがローカル、という区別を `compare_movie.py` のコメントにも残している。

## UI アクセント

`lab.html` と `lettering.html` は、それぞれの `<style>` 先頭で `:root{--accent:#bdff72}` を定義し、ボタン・ホバー・マーク・強調文字は `var(--accent)` を参照する。値は各ファイルのローカルな UI chrome で、キャンバスの色（`palette.py`）とは独立している。

## 文字破砕エディタ

`lettering.html` のキャンバスに描く色（インク・背景・グロー・火花）は `LETTERING` として `palette.py` から注入する。一方、上の表にあるパネル・ボタン・ラベル・強調色は CSS の UI chrome で、`<style>` にローカルに置いている。キャンバスの色を変えたいときは `palette.py` を、画面の見た目を変えたいときは CSS を編集する。
