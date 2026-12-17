# 全描画系の一斉確認

`palette.py` への色の集約が一通り終わった時点で、代表フレームを全系統から1枚ずつ描き、並べて確認した記録です。生成画像は [作業ルール](../AGENTS.md) に従いリポジトリへ追加せず、手元の一時ディレクトリにだけ保存しています。

## 描いたフレーム

| 系統 | 条件 | 見たもの |
| --- | --- | --- |
| `chain_movie` | 3段（ガラス・木材・コンクリート）、強度0.45、600 tick | 各段のパネル、材質別リム、破片 |
| `secondary_movie` | ガラス破片＋接触バースト | 材質色の塗り・リム・バースト |
| `closeup` | 木材、質量36、330 tick、等倍 | パネルセル、亀裂、破片 |
| `bend_movie` | 降伏角0.045、560 tick | 曲率色、ヒンジ、球 |
| `rebound_movie` | 最初のフレーム | 2面リプレイの額縁と内側の背景 |
| `compare_movie` | 最初のフレーム | 同上（外周は chrome） |
| `lab.html` | 質量24、接触55 tick 後 | キャンバス全体 |

## 確認したこと

- パネル・破片・球・粉塵・火花の色が全系統で同じファミリーに見える。
- 内側のリプレイ背景は全系統で `BACKGROUND`（`#0a121e`）、`compare_movie` の外周だけが chrome（`#0e1925`）。
- 例外や欠けは見つからなかった。

## 単体 lettering.html の確認

`lettering.html` を `file://` で直接開き（replay.html 経由でなく）、インラインの既定値だけで動くことを確認した。

- `inkStyle` は既定値 `#baff66` / `#101624` / `#eaffff` / `#d2fbff` のまま
- UI アクセントは `--accent = #bdff72`
- 「時空 O」で破片 171 個、透明背景での描画画素はフレーム0が 135,418、フレーム10が 158,847
- ページエラーなし

lab.py 経由の注入は上書きとして働き、単体表示では既定値が使われる。

## 未使用コードの扱い

`fracture.Front` は本体の破砕パイプライン（`Impact` → `Panel.wave`）では使われておらず、`test_front_advances` だけが参照している。状態を持ちながら塞がれたセルを避けて前線を進めるための実験用ソルバーとして意図的に残し、クラスの docstring に「本体からは引退」と明記した。パイプラインへ組み込むと亀裂の到達時刻の式が変わり、校正済みの表示と一致しなくなるため、今回の範囲では統合しない。

## Blender の studio 経路

`studio.py` は Blender 内でしか動かず、この環境には Blender がないため実行できない。確認できるのは `studio_materials()` と `STUDIO_PROPS` の対応を固定した単体テスト（`test_studio_material_mapping`、`test_studio_props`）だけで、実際のレンダリング結果は未確認のまま。studio の色を変える場合は Blender のある環境で `movie3d.sh` を回す必要がある。

## 全描画系の最終確認（2026-12-17、21f6ff4）

7系統（`chain_movie`、`secondary_movie`、`closeup`、`bend_movie`、`rebound_movie`、`compare_movie`、`lab.html`）の代表フレームを1枚に合成して並べ、色の不整合や欠けがないことを確認した。

```
stress.py --count 300 --workers 2
PASS 300 runs; 267 with separation
Total splits 11217, floor 3597

python -m unittest -q
Ran 44 tests ... OK

check_browser.py（サーバー版と replay.html）
PASS server
PASS replay.html
```

## HEAD での再検証（2026-12-17、5e3eca0）

```
stress.py --count 300 --workers 2
PASS 300 runs; 267 with separation
Total splits 11217, floor 3597

python -m unittest -q
Ran 44 tests ... OK

check_browser.py（サーバー版と replay.html）
PASS server
PASS replay.html
```

## HEAD での再検証（2026-12-17、04ee563）

```
stress.py --count 300 --workers 2
PASS 300 runs; 267 with separation
Total splits 11217, floor 3597

python -m unittest -q
Ran 44 tests ... OK

check_browser.py（サーバー版と replay.html）
PASS server
PASS replay.html
```

## 実行した検証

```
python -m unittest -q
Ran 44 tests ... OK

check_browser.py（サーバー版と replay.html）
PASS server
PASS replay.html
```
