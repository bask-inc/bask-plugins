"""公開の前の点検（読むだけ・何も書きかえない）。

この置き場は誰でも見られる。秘密・メールアドレス・Google ドライブの ID らしき文字・
社内の言葉が入っていないかを、置き場の全部のファイルで確かめる。

使い方:
  python3 -I tools/check_public.py                     # GitHub でも流す点検
  python3 -I tools/check_public.py --words <ファイル>   # PC でだけ。お客様の名前など、
                                                        # 公開の置き場に置けない言葉の一覧（1行1語）で照らす
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "__pycache__", "node_modules"}
SKIP_FILES = {"check_public.py", "check_workspace.py"}  # 言葉の一覧を中に持つ道具そのもの

SECRETS = [
    (r"sk-ant-[A-Za-z0-9_-]{10,}", "Claude の API キー"),
    (r"sk-[A-Za-z0-9]{20,}", "API キーらしき文字"),
    (r"AKIA[0-9A-Z]{16}", "AWS の鍵"),
    (r"AIza[0-9A-Za-z_-]{35}", "Google の API キー"),
    (r"gh[pousr]_[A-Za-z0-9]{30,}", "GitHub の鍵"),
    (r"xox[abposr]-[A-Za-z0-9-]{10,}", "Slack の鍵"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "秘密鍵"),
]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EMAIL_OK = {"noreply@anthropic.com",
            "kiroku@localhost.invalid"}  # git-starter が記録に付ける、実在しないメール
# 記録（コミット）に付く名前のメールは、伏せ字のアドレスだけにする（2026-12-19 個人のメールが付いていた）
COMMIT_EMAIL_OK = re.compile(r"(.+@users\.noreply\.github\.com|noreply@github\.com|noreply@anthropic\.com)$")
# Google ドライブ・ドキュメントの ID（1 で始まる長い英数字）
DRIVE_ID = re.compile(r"(?<![A-Za-z0-9_-])1[A-Za-z0-9_-]{27,43}(?![A-Za-z0-9_-])")
# 開発の現場の言葉。会社・お客様・人の名前は --words のファイルで照らす（この置き場には書かない）
INTERNAL = ["spikes/", "org_id"]


def files() -> list[Path]:
    out = []
    for p in ROOT.rglob("*"):
        if p.is_file() and not any(part in SKIP_DIRS for part in p.parts) and p.name not in SKIP_FILES:
            out.append(p)
    return out


def commit_emails() -> list[str]:
    """これまでの記録（コミット）に付いた作った人・入れた人・一緒に作った人のメール。Git が無ければ空。"""
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "log", "--all", "--format=%ae%n%ce%n%(trailers:key=Co-Authored-By,valueonly)"],
                           capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return []
    out = set()
    for line in r.stdout.splitlines():
        m = EMAIL.search(line)
        if m:
            out.add(m.group(0))
    return sorted(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", help="公開できない言葉の一覧（1行1語・この置き場の外に置く）")
    args = ap.parse_args()
    extra: list[str] = []
    if args.words:
        extra = [w.strip() for w in Path(args.words).read_text(encoding="utf-8").splitlines() if w.strip() and not w.startswith("#")]

    errors: list[str] = []
    for p in files():
        rel = p.relative_to(ROOT)
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # 画像など
        for pat, name in SECRETS:
            if re.search(pat, text):
                errors.append(f"{rel}: {name}")
        for m in EMAIL.findall(text):
            if m not in EMAIL_OK:
                errors.append(f"{rel}: メールアドレス {m}")
        for m in DRIVE_ID.findall(text):
            errors.append(f"{rel}: Google ドライブの ID らしき文字 {m[:8]}…")
        for w in INTERNAL + extra:
            if w in text:
                errors.append(f"{rel}: 公開しない言葉「{w}」")

    for m in commit_emails():
        if not COMMIT_EMAIL_OK.match(m):
            errors.append(f"記録（コミット）に付いたメールアドレス {m}（伏せ字の …@users.noreply.github.com にする）")

    if errors:
        for e in errors:
            print(f"❌ {e}")
        print(f"❌ 公開の点検: {len(errors)} 件を直すまで公開できません")
        return 1
    print(f"✅ 公開の点検: 問題なし（{len(files())} ファイル{'・言葉の一覧 ' + str(len(extra)) + ' 語も照らした' if extra else ''}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
