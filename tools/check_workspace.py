"""code-starter が作った作業場の点検（読むだけ・何も書きかえない）。

使い方: python3 -I tools/check_workspace.py 作業場のフォルダ [--words ファイル] [--existing]
--words＝入ってはいけない言葉の一覧（1行1語・この置き場の外に置く）。
--existing＝もとから CLAUDE.md があった作業場（足しただけ）。CLAUDE.md の行数と見出しは見ず、
  HANDOFF の読み込みと「おわり」の決まりがあるかだけを見る。
✅ なら合格。❌ が1つでもあれば終わりのコードが1になる。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# 作る物（相対の場所）
MUST = [
    "CLAUDE.md",
    "Docs/HANDOFF.md",
    "Docs/README.md",
    "drafts/README.md",
    "tools/README.md",
    ".claude/settings.json",
]
HANDOFF_HEADINGS = ["## 今どこまで", "## 次の一手", "## 困っていること・決めていないこと", "## 最近終わったこと"]
CLAUDE_HEADINGS = ["## はじめに読む", "## やってはいけないこと", "## 話し方", "## 直しをもらったら", "## 終わるとき"]
# 作る物に入ってはいけない言葉（開発の現場の言葉）。会社ごとの言葉は --words のファイルで足す（この置き場には書かない）
INTERNAL = ["spikes", "org_id"]


def check(root: Path, words: list[str] | None = None, existing: bool = False) -> list[str]:
    errors: list[str] = []
    for rel in MUST:
        if not (root / rel).is_file():
            errors.append(f"{rel} がありません")
    if errors:
        return errors

    claude = (root / "CLAUDE.md").read_text(encoding="utf-8")
    lines = claude.splitlines()
    if existing:
        if "おわり" not in claude:
            errors.append("CLAUDE.md に「おわり」の決まりがありません")
    else:
        if len(lines) > 30:
            errors.append(f"CLAUDE.md が {len(lines)} 行（30行まで）")
        for h in CLAUDE_HEADINGS:
            if h not in claude:
                errors.append(f"CLAUDE.md に見出し「{h}」がありません")
    # @ の前に空白か行の頭が無いと読み込まれない（2026-12-18 の試験で確かめた）
    if not re.search(r"(^|\s)@Docs/HANDOFF\.md", claude, re.M):
        errors.append("CLAUDE.md に @Docs/HANDOFF.md（HANDOFF の読み込み）がありません。@ の前は空白か行の頭に")

    handoff = (root / "Docs/HANDOFF.md").read_text(encoding="utf-8")
    if len(handoff.splitlines()) > 40:
        errors.append(f"HANDOFF が {len(handoff.splitlines())} 行（40行まで）")
    for h in HANDOFF_HEADINGS:
        if h not in handoff:
            errors.append(f"HANDOFF に見出し「{h}」がありません")
    if not re.search(r"最後に書いた日：\d{4}-\d{2}-\d{2}", handoff):
        errors.append("HANDOFF の「最後に書いた日」が 2026-12-18 の形になっていません")

    for rel in MUST:
        text = (root / rel).read_text(encoding="utf-8")
        if re.search(r"\{[^}\n]{1,20}\}", text) and not rel.endswith(".json"):
            errors.append(f"{rel} に埋めていない {{…}} が残っています")
        for w in INTERNAL + (words or []):
            if w in text:
                errors.append(f"{rel} に入れない言葉「{w}」があります")

    try:
        settings = json.loads((root / ".claude/settings.json").read_text(encoding="utf-8"))
        deny = settings.get("permissions", {}).get("deny", [])
        if "Read(./.env)" not in deny:
            errors.append(".claude/settings.json に .env を読まない決まりがありません")
    except json.JSONDecodeError as e:
        errors.append(f".claude/settings.json の形が正しくありません（{e}）")
    return errors


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--words")
    ap.add_argument("--existing", action="store_true")
    a = ap.parse_args()
    words: list[str] = []
    if a.words:
        words = [w.strip() for w in Path(a.words).read_text(encoding="utf-8").splitlines() if w.strip() and not w.startswith("#")]
    errors = check(Path(a.root), words, a.existing)
    if errors:
        for e in errors:
            print(f"❌ {e}")
        print(f"❌ 作業場: {len(errors)} 件を直してください")
        return 1
    print("✅ 作業場: 問題なし")
    return 0


if __name__ == "__main__":
    sys.exit(main())
