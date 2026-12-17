# 材料破壊の実験

ラボの「材料破壊の実験」から4種類を開けます。すべて映像用の正規化モデルです。実物の耐力、温度、燃焼時間の予測には使用できません。

## 圧縮破壊

三角格子のばねを圧板で押し、圧縮と引張で異なる限界ひずみを使います。側面拘束を切り替えると横方向の膨張と破断の違いを観察できます。破断後は近距離の節点に反発力を加えます。粒子形状や粉砕粒度は解きません。

## ねじり破壊

棒を軸方向の断面に分け、隣接断面の角度差からトルクを計算します。脆性モデルは角度差、延性モデルは塑性回転の蓄積でも結合を解除します。断面のワーピングや実際のらせん状破面は解きません。色は弾性ねじれの大きさを示します。

## 熱衝撃破壊

板の温度を0〜1に正規化し、縁または左面を加熱・冷却します。連結領域の平均温度より低い部分を引張応力の指標で表示します。限界を超えた隣接結合を解除し、その結合を通る熱交換も停止します。分離した領域では平均温度を再計算します。実測の熱物性や亀裂先端の応力場は扱いません。

## 燃焼劣化

紙と木の断面を層に分け、正規化した熱の拡散から炭化と灰化を進めます。上下層の炭化差で曲率を変え、炭化と灰化で長さを縮めます。灰の粒子は描画用の軌道です。実際の着火条件、燃焼反応、火炎の流体計算は扱いません。

## 参考資料

- [Oxford DoITPoMS Thermal Shock](https://www.doitpoms.ac.uk/tlplib/ceramics/thermal_shock.php)
- [University Physics のねじりと主応力](https://mochizuki-tus.github.io/UnivPhys_Textbook_EN/ch20_multiaxial_bending_torsion.html)
- [USDA Wood Products Thermal Degradation and Fire](https://research.fs.usda.gov/treesearch/50041)

## 検証

`python -m unittest test_failure_modes` で破断の不可逆性、方向差、温度範囲、灰化と収縮を確認します。ラボ起動後の `python check_failure_modes.py` で各画面の再生を検証できます。
