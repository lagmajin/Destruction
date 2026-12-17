# 亀裂進展の格子実験

三角格子の節点に質量を置き、辺を軸方向のばねと減衰で結びます。上下の端を引き、各辺の引張ひずみが設定値を超えると、その辺の力を以後無効にします。左右の切欠きは初期状態で除いた辺です。強度のばらつきはシード付き乱数で再現できます。

表示する亀裂は、破断辺を横切る双対格子の線分です。三角形の重心を共有する線分を結び、次数1を先端、次数3以上を分岐点として表示します。別の連結成分を結ぶ線分の完成を合流として数えます。同時刻の線分は座標順に処理するため、合流数にはその順序の影響があります。

格子の長さ、質量、時間はモデル内の単位です。表示は演出用の近似で、節点を複製しないため、破断後の面の開口や破片接触は解きません。ばねの方向による格子依存性があり、材料試験の破壊靱性への校正も行っていません。

研究の参考資料

- [A state-of-the-art review of crack branching](https://www.sciencedirect.com/science/article/pii/S0013794421004550)
- [An assessment of phase field fracture: crack initiation and growth](https://mechmat.web.ox.ac.uk/sites/default/files/mechmat/documents/media/ptrsa2021.pdf)

位相場法は亀裂の分岐や合流を扱う別の手法です。この実験では計算量を抑えるため離散ばねを採用しました。

検証は `python -m unittest test_brittle_lattice test_crack_network` を実行します。ラボ起動後の `python check_brittle.py` は再生画面を検証します。
