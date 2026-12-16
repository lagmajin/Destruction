# 描画色の置き場所

`palette.py` は複数の描画系で共有する色を持つ。材質（`MATERIALS`）、球（`BALL`）、ドミノ（`DOMINO`）、粉塵・火花（`DUST`、`SPARK_BASES`、`SPARK_ACCENTS`）、リム（`RIMS`）、破片の線と閃光（`EFFECTS`、`FLASH`）、文字破砕（`LETTERING`）、3D スタジオ（`STUDIO_PROPS`、`studio_materials()`）、場面の背景（`BACKGROUND`）、分割ラベル（`SPLIT_LABELS`）。

各ムービースクリプトに残っているローカル色は、そのレイアウト固有の **chrome（額縁）** として意図的にローカルに置いている。

| 場所 | ローカル色の例 | 役割 |
| --- | --- | --- |
| `compare_movie.py` | 外周 `#0e1925`、目盛り `#344a60`、ラベル `#95edfc` / `#a5b6c9` / `#dde6ef` | 2面比較の額縁・軸・文字 |
| `rebound_movie.py` | ラベル、区切り線 | 再衝突リプレイの見出し |
| `secondary_movie.py` | 見出し、数値、凡例 | 二次破砕の解説レイアウト |
| `chain_movie.py` | 段番号、強度ラベル、区切り線 | 3段の比較レイアウト |
| `bend_movie.py` | タイトル、凡例、支持三角形、参照線 | 曲げ実験の解説レイアウト |
| `lab.html` | UI の文字色、ボタン | 操作パネル |

## 判別の基準

- 材質・破片・球・粉塵・火花・場面の背景を表す色 → `palette.py`
- 画面の枠・軸・区切り線・文字・特定の動画だけの装飾 → ローカル（chrome）

内側のリプレイ映像の背景は共有色 (`BACKGROUND`) を使い、外周の額縁だけがローカル、という区別を `compare_movie.py` のコメントにも残している。
