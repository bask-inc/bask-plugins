"""パッケージを、アプリの画面から入れられる ZIP にする（git が無いパソコンの人に渡す用）。

使い方: python3 -I tools/make_zip.py code-starter     → dist/code-starter.zip

名前に版を入れないのは、README のダウンロードのリンク（releases/latest/download/…）を変えずに済ませるため。

ファイルの名前に英数字以外があると、Windows で開いたときに文字化けし、スキルがひな形を
見つけられなくなるおそれがある。見つけたら ZIP を作らずに止まる（中身は日本語でよい）。
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {".DS_Store", "__pycache__"}


def main() -> int:
    if len(sys.argv) != 2:
        print("使い方: python3 -I tools/make_zip.py <パッケージの名前>")
        return 2
    src = ROOT / "plugins" / sys.argv[1]
    manifest = src / ".claude-plugin" / "plugin.json"
    if not manifest.exists():
        print(f"❌ パッケージが見つかりません: {src}")
        return 1
    meta = json.loads(manifest.read_text(encoding="utf-8"))
    files = [p for p in sorted(src.rglob("*")) if p.is_file() and not SKIP & set(p.parts)]
    names = {p: f"{meta['name']}/{p.relative_to(src).as_posix()}" for p in files}

    bad = [n for n in names.values() if not n.isascii()]
    if bad:
        for n in bad:
            print(f"❌ 名前を英数字にする: {n}")
        return 1

    out = ROOT / "dist" / f"{meta['name']}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            # 日付を固定する（中身が同じなら、いつ作っても同じ ZIP になる）
            info = zipfile.ZipInfo(names[p], date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, p.read_bytes())

    with zipfile.ZipFile(out) as z:
        ok = z.testzip() is None and all(z.read(names[p]) == p.read_bytes() for p in files)
    if not ok:
        print("❌ ZIP の中身が元のファイルと違います")
        return 1
    print(f"✅ {out.relative_to(ROOT)}（版 {meta['version']}・{len(files)} ファイル・{out.stat().st_size / 1024:.1f} KB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
