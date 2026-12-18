# Destruction の作業ルール

## 生成画像・動画の整理

- 実装やレンダリングのたびに、作業終了前に今回と過去の生成物を見直す。不要になった画像・動画はその場で削除する。試し撮り、比較用の一時出力、確認用スクリーンショット、旧版、重複コピー、連番フレームも対象とする。
- 新版は最後まで再生またはデコードできることを確認してから旧版を削除する。今回渡す成果物、作業中・再開用のデータ、ユーザーが保存を指定したものは残す。役割を終えたら次の整理対象にする。
- このプロジェクトで生成したと確認できるファイルだけを削除する。ユーザーの入力素材、共有ノート、ソース、テスト、再生成に必要な設定は保護する。拡張子だけで一括削除しない。
- 中間ファイルは専用の一時ディレクトリに置く。生成画像や動画を Git に追加しない。動画の再生成手順を README に残す。

## 開発の入口

- `replay.html` は約13MBの生成物です。調査・編集・全文検索から除外し、元の `lab.html` と `lettering.html` を参照してください。配布版の更新は `python lab.py --bundle replay.html` で行います。
- 文字破砕は `lettering.html` 単体で動きます。文字片同士と床との剛体衝突は `lettering.html` 内で120フレーム分を事前計算し、設定で従来の演出軌道にも切り替えられます。
- 物理は `impact.py`、板の亀裂は `fracture.py`、二次破砕は `secondary.py`、球のひびは `ball_damage.py` にあります。
- Python 3.12 で `python -m pip install -r requirements.txt`、`python lab.py` で起動、`python -m unittest -q` で検証できます。ブラウザ確認手順は README.md を参照してください。

## Git

- `main` への force push（`--force` / `--force-with-lease` を含む非 fast-forward 更新）と `main` ブランチの削除を禁止します。通常の fast-forward push はそのまま許可します。
- 共有 pre-push フック `githooks/pre-push` がこの規則をローカルでも拒否します。clone 後に一度だけ有効化してください: `git config core.hooksPath githooks`
- フックを `--no-verify` で迂回しないでください。やむを得ず履歴を書き換える場合は main ではなく別ブランチで行い、リモートの branch protection / ruleset（GitHub: Settings → Rules / Branches）の管理者変更には明示的な合意と記録を残します。
- リモート側でも `main` の ruleset / branch protection で force push と削除を無効化します（サーバ側の強制）。
