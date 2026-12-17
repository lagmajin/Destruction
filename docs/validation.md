# 検証とモデルの範囲

各段階の入口と主な回帰テストをまとめます。数値は映像用のモデル値です。

| Phase | 実装 | 検証 | 主な制約 |
| --- | --- | --- | --- |
| 1 | `impact.py`、`sphere3d.py` | `test_impact`、`test_sphere3d` | 板と球は事前分割。3D球体は中心部と外殻の接合で破断 |
| 2 | `crack_network.py`、`brittle_lattice.py` | `test_crack_network`、`test_brittle_lattice` | 格子の双対線で亀裂を表示。節点の分離は扱わない |
| 3 | `hollow.py`、`vessel3d.py` | `test_hollow`、`test_vessel3d` | 3Dセルは凸形状。接触力積または拘束反力で結合を解除 |
| 4 | `fracture.py`、`brittle_lattice.py` | `test_anisotropy`、`test_brittle_lattice` | 繊維方向を距離・剛性・破断ひずみに反映。完全な材料構成則は扱わない |
| 5 | `composite.py` | `test_composite` | 断面の層内破断と層間剥離を離散化 |
| 6 | `ductile.py` | `test_ductile` | 塑性ばねで残留変形を近似。実金属への校正は未実施 |
| 7 | `structure.py`、`dynamic_structure.py` | `test_structure`、`test_dynamic_structure` | 平面軸力モデル。座屈、部材接触、曲げは扱わない |
| 8 | `secondary.py`、`airborne.py`、`fatigue.py` | `test_secondary`、`test_airborne`、`test_fatigue` | 粒子と煙は描画用。繰り返し損傷はエネルギー比の加算 |

## 実行

```sh
python -m pip install -r requirements.txt
python verify.py
python verify.py --stress 300
```

3Dとブラウザを含める場合は次を実行します。

```sh
python -m pip install -r requirements-3d.txt playwright
python -m playwright install chromium
python verify.py --browser --3d
```

3D球体の検証には閉じたセルの体積、共有面、自由落下、破断後の連結成分を含みます。GLB の座標変換と回転の連続性は `test_vessel_gltf` で確認します。GLB は書き出した姿勢を補間するため、再生先で物理計算は行いません。

構造物の動的モデルでは、初期平衡、支持解除、強度による破断数の違い、有限値と床面の制約を確認します。実構造物の安全性評価には利用できません。
