# CLAUDE.md — bask-plugins（Claude Code パッケージの棚）

> この置き場は**公開**です。ここに書く物は、すべて誰でも読めます。

## 最初に読む

1. `README.md` — 棚に何があり、どう入れるか
2. `Docs/スターターの作り方.md` — スターター同士の約束。新しいスターターを作る・直す前に必ず読む

## 決まり

- **社内の情報を入れない**：お客様・会社・人の名前、社内の決まり、Google ドライブの ID、メールアドレス、秘密。公開できない言葉の一覧はこの置き場の外にある（作った会社の PC の中）
- **出す前に点検を通す**：`python3 -I tools/check_public.py`（PC では `--words <一覧>` も付ける）と `python3 -I tests/run_tests.py`（git-starter は `tests/run_git_tests.py`）。❌ が1つでもあれば出さない
- **直して出すたびに版を上げる**：そのパッケージの `.claude-plugin/plugin.json` の `version` と、`README.md` の変更の記録
- **使う人は Claude Code を初めて使う人**：スキルの文・説明は、IT が苦手な人に分かる言葉で書く。ターミナルのコマンドを使わせない
- 試しに入れるときは `claude --plugin-dir ./plugins/code-starter`（ほかのパッケージはその名前に変える）。形の点検は `claude plugin validate --strict .`。人が画面で確かめる手順は `tests/画面で確かめること.md`
- 人に渡す ZIP は `python3 -I tools/make_zip.py code-starter` で作り（`dist/`・Git には入れない）、`python3 -I tests/run_tests.py --zip dist/…` で ZIP そのものを確かめる。版を出すときは、同じ ZIP を GitHub の Releases に `code-starter.zip` の名前で付ける（README のリンクが指している）。リンクは「いちばん新しい Release」を見るので、**どのパッケージの版を出すときも、棚の ZIP を全部付ける**
- 人に渡すコマンドは、そのまま貼れる形で書く（`<…>` の「ここを入れ替える」書き方はしない＝ターミナルでは `<` が特別な記号）

## Git

- `git add -A` / `git add .` は使わない（ファイルを1つずつ指定）
- force push はしない。main は上書き・削除の禁止
