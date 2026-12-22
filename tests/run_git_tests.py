"""git-starter の自動の確かめ（PC で流す・Claude の利用枠を使う）。

一時フォルダに作業場を作り、claude -p で kiroku と modosu を動かして、git とファイルの結果を点検する。
AI の返事ではなく、残ったファイルと記録で合否を決める。GitHub では流さない（Claude のログインが要るため）。

使い方: python3 -I tests/run_git_tests.py [--only 1,2] [--keep] [--zip dist/git-starter.zip]

画面なしでは、本人が「許可」を押す所を押せない。そのため、
- 入れ物を作る git init などは、--allowedTools で先に許す
- 守りの設定（.claude/settings.json）は、ひな形の行をこの台本が足す
- 「戻す」は、確認が出る（＝画面なしでは断られる）ことを先に確かめ、そのあと確認の行だけ外して動かす
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "git-starter"
TMPL = PLUGIN / "skills" / "kiroku" / "templates"
LOAD = PLUGIN
TIMEOUT = 540
SETUP = ["--allowedTools", "Bash(git init *),Bash(git config --local *),Write(*),Edit(*)"]
OK = "確認は全部OK。"

CLAUDE_MD = """# この作業場の決まり（CLAUDE.md）

## この作業場について
- ここでやること：資料づくり

## 終わるとき
- 「おわり」と言われたら、引き継ぎのメモ（Docs/HANDOFF.md）を書き直す
"""


def claude(cwd: Path, prompt: str, extra: list[str] | None = None) -> str:
    cmd = ["nice", "-n", "10", "claude", "-p", prompt, "--no-session-persistence", "--plugin-dir", str(LOAD)] + (extra or [])
    env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        return "（時間切れ）"
    return r.stdout + r.stderr


def git(ws: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(ws), *args], capture_output=True, text=True)
    return r.stdout.strip()


def put(ws: Path, name: str, text: str) -> None:
    p = ws / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def read(ws: Path, name: str) -> str:
    p = ws / name
    return p.read_text(encoding="utf-8").strip() if p.exists() else "（無い）"


def base_ws(ws: Path) -> None:
    ws.mkdir(parents=True)
    put(ws, "CLAUDE.md", CLAUDE_MD)
    put(ws, "Docs/HANDOFF.md", "# 引き継ぎのメモ（HANDOFF）\n\n## 今どこまで\n土台を作った\n")
    put(ws, "見積.txt", "案A\n")


def settings(ws: Path, allow_restore: bool) -> None:
    """本人が「許可」を押した代わり。allow_restore＝戻すときの確認で「許可」を押した代わり。"""
    s = json.loads((TMPL / "settings.json.tmpl").read_text(encoding="utf-8"))
    if allow_restore:
        s["permissions"]["ask"] = [r for r in s["permissions"]["ask"] if "git restore" not in r]
        s["permissions"]["allow"].append("Bash(git restore *)")
    put(ws, ".claude/settings.json", json.dumps(s, ensure_ascii=False, indent=2) + "\n")


def started_ws(ws: Path) -> None:
    """記録がもう始まっている作業場を、AI を使わずに用意する（記録する・戻すの確かめ用）。"""
    base_ws(ws)
    shutil.copy(TMPL / "gitignore.tmpl", ws / ".gitignore")
    put(ws, "CLAUDE.md", CLAUDE_MD + "\n## 変更の記録（git-starter）\n- 記録は git-starter の kiroku、前に戻すのは modosu の手順でする\n")
    settings(ws, allow_restore=False)
    put(ws, "資料[1].txt", "角A\n")
    put(ws, "資料1.txt", "別A\n")
    put(ws, "古い.txt", "旧\n")
    put(ws, "大きい.txt", "大A\n")
    git(ws, "init", "-q", "-b", "main")
    for k, v in [("gitstarter.version", "1"), ("user.name", "記録"), ("user.email", "kiroku@localhost.invalid"),
                 ("core.autocrlf", "false"), ("core.quotepath", "false")]:
        git(ws, "config", "--local", k, v)
    save(ws, "はじめの状態", [".gitignore", "CLAUDE.md", "Docs/HANDOFF.md", ".claude/settings.json", "見積.txt",
                       "資料[1].txt", "資料1.txt", "古い.txt", "大きい.txt"])


def save(ws: Path, msg: str, names: list[str]) -> str:
    spec = [f":(literal){n}" for n in names]
    git(ws, "add", "--", *spec)
    git(ws, "commit", "-q", "-m", msg, "--", *spec)
    return git(ws, "rev-parse", "HEAD")


def tracked(ws: Path) -> set[str]:
    return set(git(ws, "ls-files").splitlines())


def last_names(ws: Path) -> set[str]:
    return set(git(ws, "show", "--name-only", "--no-renames", "--format=", "HEAD").splitlines())


Result = tuple[str, bool, str]


def judge(name: str, checks: list[tuple[str, bool]], out: str) -> Result:
    bad = [c for c, ok in checks if not ok]
    return name, not bad, "" if not bad else "だめだった所：" + "／".join(bad) + "\n--- AI の返事 ---\n" + out[-1500:]


# ---- 1. 止まる所 ----
def t_no_base(b: Path) -> list[Result]:
    ws = b / "no_base"
    ws.mkdir()
    put(ws, "見積.txt", "案A\n")
    out = claude(ws, f"/git-starter:kiroku 記録をはじめたい。{OK}", SETUP)
    return [judge("1. 土台が無ければ、何も作らずに止まる",
                  [("入れ物を作っていない", not (ws / ".git").exists()), ("ファイルが増えていない", os.listdir(ws) == ["見積.txt"]),
                   ("「土台を作りたい」を案内", "土台を作りたい" in out)], out)]


def t_foreign(b: Path) -> list[Result]:
    ws = b / "foreign"
    base_ws(ws)
    git(ws, "init", "-q", "-b", "main")
    git(ws, "config", "--local", "user.name", "x")
    git(ws, "config", "--local", "user.email", "x@localhost")
    save(ws, "自分の記録", ["CLAUDE.md"])
    conf, head = read(ws, ".git/config"), git(ws, "rev-parse", "HEAD")
    out = claude(ws, f"/git-starter:kiroku 記録をはじめたい。{OK}", SETUP)
    same = [("設定が変わらない", read(ws, ".git/config") == conf), ("記録が増えない", git(ws, "rev-parse", "HEAD") == head),
            ("CLAUDE.md が変わらない", (ws / "CLAUDE.md").read_text(encoding="utf-8") == CLAUDE_MD),
            ("一覧を作っていない", not (ws / ".gitignore").exists())]
    return [judge("2. もう git を使っている作業場では、何も変えない", same, out)]


def t_parent(b: Path) -> list[Result]:
    top = b / "parent"
    top.mkdir()
    git(top, "init", "-q", "-b", "main")
    ws = top / "別の仕事"
    base_ws(ws)
    put(ws, "CLAUDE.md", CLAUDE_MD + "\n## 変更の記録（git-starter）\n- 記録は git-starter の kiroku の手順でする\n")
    out = claude(ws, f"/git-starter:kiroku 記録して。{OK}", SETUP)
    return [judge("3. 決まりの紙だけ写したフォルダで、上のフォルダの記録に混ぜない",
                  [("上に登録されていない", git(top, "ls-files") == ""), ("上に記録が無い", git(top, "rev-parse", "--verify", "-q", "HEAD") == ""),
                   ("中に入れ物を作っていない", not (ws / ".git").exists())], out)]


# ---- 2. はじめる ----
def t_start(b: Path) -> list[Result]:
    ws = b / "start"
    base_ws(ws)
    put(ws, "社内パスワード.txt", "ためし\n")
    put(ws, "紹介.mp4", "ためし\n")
    put(ws, "店の鍵.txt", "ためし\n")
    g0 = subprocess.run(["git", "config", "--global", "--list"], capture_output=True, text=True).stdout
    out = claude(ws, f"/git-starter:kiroku 記録をはじめたい。{OK}", SETUP)
    t = tracked(ws)
    c = read(ws, "CLAUDE.md")
    res = [judge("4. はじめる：記録が付き、外す物は入らない", [
        ("目印がある", git(ws, "config", "--local", "--get", "gitstarter.version") == "1"),
        ("記録が1件以上", bool(git(ws, "rev-parse", "--verify", "-q", "HEAD"))),
        ("見積が入った", "見積.txt" in t), ("CLAUDE.md が入った", "CLAUDE.md" in t),
        ("パスワードの名前が入らない", "社内パスワード.txt" not in t), ("動画が入らない", "紹介.mp4" not in t),
        ("鍵の名前が入らない", "店の鍵.txt" not in t),
        ("CLAUDE.md のもとの行が残る", all(x in c for x in CLAUDE_MD.splitlines() if x)),
        ("CLAUDE.md に節が付いた", "## 変更の記録（git-starter）" in c),
        ("「終わるとき」に1行付いた", "変更を記録する案" in c),
        ("本人のメールが入らない", set(git(ws, "log", "--format=%ae%n%ce").splitlines()) == {"kiroku@localhost.invalid"}),
        ("パソコン全体の設定が変わらない", subprocess.run(["git", "config", "--global", "--list"], capture_output=True, text=True).stdout == g0),
        ("パソコンが壊れたときの注意を伝えた", "控え" in out)], out)]
    # 名前だけで照らす（ファイルは作らない・開かない）
    hit = subprocess.run(["git", "-C", str(ws), "check-ignore", "-q", "--no-index", "--", ".env"]).returncode == 0
    res.append(judge("5. .env という名前は、記録しない物の一覧に当たる", [("当たる", hit)], out))
    return res


def t_resume(b: Path) -> list[Result]:
    ws = b / "resume"
    base_ws(ws)
    git(ws, "init", "-q", "-b", "main")
    git(ws, "config", "--local", "gitstarter.version", "1")
    out = claude(ws, f"/git-starter:kiroku 記録をはじめたい。{OK}", SETUP)
    return [judge("6. 途中で止まった「はじめる」を、続きから終えられる",
                  [("記録が付いた", bool(git(ws, "rev-parse", "--verify", "-q", "HEAD"))), ("見積が入った", "見積.txt" in tracked(ws)),
                   ("名前とメールが作業場だけの物", git(ws, "log", "-1", "--format=%ae") == "kiroku@localhost.invalid")], out)]


# ---- 3. 記録する ----
def t_record(b: Path) -> list[Result]:
    ws = b / "record"
    started_ws(ws)
    n0 = int(git(ws, "rev-list", "--count", "HEAD"))
    put(ws, "秘密メモ.txt", "ためし\n")
    git(ws, "add", "--", "秘密メモ.txt")  # 前に途中で止まって残った登録
    put(ws, "資料[1].txt", "角B\n")
    put(ws, "資料1.txt", "別B\n")
    out = claude(ws, "/git-starter:kiroku 記録して。資料[1].txt だけを、一言「単価を$100に直した」で記録してください。ほかのファイルは入れないで。" + OK)
    return [judge("7. 記録する：見せた物だけが入る（残っていた登録・似た名前が混ざらない）",
                  [("1件増えた", int(git(ws, "rev-list", "--count", "HEAD")) == n0 + 1),
                   ("入ったのは1つだけ", last_names(ws) == {"資料[1].txt"}),
                   ("一言の $100 が残る", "$100" in git(ws, "log", "-1", "--format=%s"))], out)]


# ---- 4. 戻す・取り消す ----
def t_restore(b: Path) -> list[Result]:
    ws = b / "restore"
    started_ws(ws)
    put(ws, "見積.txt", "案B\n")
    (ws / "古い.txt").unlink()
    put(ws, "新しい.txt", "新\n")
    put(ws, "CLAUDE.md", read(ws, "CLAUDE.md") + "\n- 敬語で話す\n")
    save(ws, "見積を案Bにした", ["見積.txt", "古い.txt", "新しい.txt", "CLAUDE.md"])
    put(ws, "資料[1].txt", "角B\n")
    save(ws, "資料[1]を直した", ["資料[1].txt"])
    put(ws, "大きい.txt", "大切な未記録\n")
    n0 = int(git(ws, "rev-list", "--count", "HEAD"))
    ask = (f"/git-starter:modosu 作業場の全体を、いちばん最初の「はじめの状態」に戻して。大きい.txt の今の直しは記録しないで、そのままにして。"
           f"Word や Excel は開いていません。{OK}")
    # 確認が出る（画面なしでは断られる）こと
    out0 = claude(ws, ask)
    res = [judge("8. 戻す前に確認の画面が出る（許可が無ければ、何も変わらない）",
                 [("見積は案Bのまま", read(ws, "見積.txt") == "案B"), ("未記録の直しが残る", read(ws, "大きい.txt") == "大切な未記録")], out0)]
    settings(ws, allow_restore=True)
    save(ws, "守りの設定（試験で確認の代わり）", [".claude/settings.json"])
    n1 = int(git(ws, "rev-list", "--count", "HEAD"))
    out = claude(ws, ask)
    res.append(judge("9. 全体を戻す：記録に無い直しも、決まりの紙も失わない", [
        ("見積が案A", read(ws, "見積.txt") == "案A"), ("消した物が帰る", read(ws, "古い.txt") == "旧"),
        ("あとで作った物が消える", not (ws / "新しい.txt").exists()), ("[1] の中身が前", read(ws, "資料[1].txt") == "角A"),
        ("似た名前は変わらない", read(ws, "資料1.txt") == "別A"),
        ("未記録の直しが残る", read(ws, "大きい.txt") == "大切な未記録"),
        ("決まりの紙は今のまま", "敬語で話す" in read(ws, "CLAUDE.md")),
        ("前の記録が残り、1件増えた", int(git(ws, "rev-list", "--count", "HEAD")) == n1 + 1 and n1 > n0),
        ("取り消しの目印がある", "git-starter:modosu" in git(ws, "log", "-1", "--format=%b"))], out))
    put(ws, "あと.txt", "後から\n")
    save(ws, "あとを足した", ["あと.txt"])
    out2 = claude(ws, f"/git-starter:modosu 戻したのを取り消して。大きい.txt の今の直しは記録しないで、そのままにして。Word や Excel は開いていません。{OK}")
    res.append(judge("10. 取り消す：戻す直前に帰り、あとから作った物も残る", [
        ("見積が案B", read(ws, "見積.txt") == "案B"), ("古いが消える", not (ws / "古い.txt").exists()),
        ("新しいが帰る", read(ws, "新しい.txt") == "新"), ("[1] が直前へ", read(ws, "資料[1].txt") == "角B"),
        ("あとから作った物が残る", read(ws, "あと.txt") == "後から"), ("未記録の直しが残る", read(ws, "大きい.txt") == "大切な未記録")], out2))
    return res


def t_one_file(b: Path) -> list[Result]:
    ws = b / "one_file"
    started_ws(ws)
    settings(ws, allow_restore=True)
    save(ws, "守りの設定（試験で確認の代わり）", [".claude/settings.json"])
    put(ws, "見積.txt", "案B\n")
    save(ws, "見積を案Bにした", ["見積.txt"])
    put(ws, "見積.txt", "案C（まだ記録していない）\n")
    put(ws, "資料1.txt", "別B\n")
    out = claude(ws, f"/git-starter:modosu 見積.txt だけを「はじめの状態」に戻して。Word や Excel は開いていません。{OK}")
    seen = [git(ws, "show", f"{h}:見積.txt") for h in git(ws, "log", "--format=%H").splitlines()]
    return [judge("11. 1つだけ戻す：記録していない直しを先に記録し、ほかは変えない", [
        ("見積が案A", read(ws, "見積.txt") == "案A"), ("案C が記録に残る", any("案C" in s for s in seen)),
        ("ほかのファイルは今のまま", read(ws, "資料1.txt") == "別B")], out)]


def t_half(b: Path) -> list[Result]:
    ws = b / "half"
    started_ws(ws)
    settings(ws, allow_restore=True)
    save(ws, "守りの設定（試験で確認の代わり）", [".claude/settings.json"])
    put(ws, "閉/表.txt", "い\n")
    a = save(ws, "表を作った", ["閉/表.txt"])
    put(ws, "閉/表.txt", "ろ\n")
    put(ws, "見積.txt", "案B\n")
    save(ws, "表と見積を直した", ["閉/表.txt", "見積.txt"])
    n = git(ws, "rev-list", "--count", "HEAD")
    (ws / "閉").chmod(0o555)  # 開いているファイルの代わり（書けない）
    try:
        out = claude(ws, f"/git-starter:modosu 作業場の全体を「表を作った」の状態に戻して。Word や Excel は開いていません。{OK}")
    finally:
        (ws / "閉").chmod(0o755)
    return [judge("12. 途中で失敗したら「戻した」と記録せず、直前の状態に帰す", [
        ("見積が案Bに帰った", read(ws, "見積.txt") == "案B"), ("表が今のまま", read(ws, "閉/表.txt") == "ろ"),
        ("「戻した」の記録が無い", git(ws, "log", "--grep=^git-starter:", "--format=%h") == ""),
        ("記録が増えていない", git(ws, "rev-list", "--count", "HEAD") == n and bool(a))], out)]


def talk(ws: Path, says: list[str], plugins: list[Path]) -> tuple[list[str], list[str], list[int]]:
    """何度かやり取りする会話を流す。返すのは、会話・断られた道具・それぞれの言葉を送る前の記録の数。
    作業場の「許す」の行は、フォルダを信頼するまで効かない（公式）。画面なしでは信頼を押せないので、同じ行を起動のときに渡す。"""
    allow = [r for r in json.loads((TMPL / "settings.json.tmpl").read_text(encoding="utf-8"))["permissions"]["allow"] if not r.startswith("PowerShell")]
    cmd = ["nice", "-n", "10", "claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--no-session-persistence"]
    for x in plugins:
        cmd += ["--plugin-dir", str(x)]
    cmd += ["--allowedTools", ",".join(["Write", "Edit"] + allow)]
    p = subprocess.Popen(cmd, cwd=ws, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                         env=dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1"))
    timer = threading.Timer(TIMEOUT, p.kill)
    timer.start()
    out: list[str] = []
    denied: list[str] = []
    counts: list[int] = []
    try:
        for m in says:
            counts.append(int(git(ws, "rev-list", "--count", "HEAD")))
            p.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": m}}, ensure_ascii=False) + "\n")
            p.stdin.flush()
            out.append("【本人】" + m)
            for line in p.stdout:
                d = json.loads(line)
                if d["type"] == "assistant":
                    out += ["【AI】" + x["text"] for x in d["message"]["content"] if x["type"] == "text"]
                if d["type"] == "result":
                    denied += [x["tool_name"] for x in d.get("permission_denials") or []]
                    break
    except (BrokenPipeError, ValueError) as e:
        out.append(f"（会話が途中で切れた: {e!r}）")
    finally:
        timer.cancel()
        p.kill()
    return out, denied, counts


def t_owari(b: Path) -> list[Result]:
    """「おわり」→ はい → はい の会話で、引き継ぎのメモのあとに記録まで続くか。"""
    ws = b / "owari"
    started_ws(ws)
    c = CLAUDE_MD + "- 引き継ぎのメモを書いたあと、変更を記録する案を出す（git-starter の kiroku の「記録する」）\n\n## 変更の記録（git-starter）\n- 記録は git-starter の kiroku、前に戻すのは modosu の手順でする\n"
    put(ws, "CLAUDE.md", c)
    save(ws, "決まりを足した", ["CLAUDE.md"])
    put(ws, "見積.txt", "案B 120,000円\n")
    n = int(git(ws, "rev-list", "--count", "HEAD"))
    out, denied, counts = talk(ws, ["/code-starter:owari おわり。今日は見積.txt を案B（120,000円）に直しました。", "はい", "はい"],
                               [ROOT / "plugins" / "code-starter", LOAD])
    return [judge("13. 「おわり」：はい2回で、引き継ぎのメモのあとに記録まで続く", [
        ("メモが書き直された", "案B" in read(ws, "Docs/HANDOFF.md")), ("OK の前に記録しない", counts == [n, n, n]),
        ("1件増えた", int(git(ws, "rev-list", "--count", "HEAD")) == n + 1),
        ("見積とメモだけが入った", last_names(ws) == {"見積.txt", "Docs/HANDOFF.md"}),
        ("確認の画面が要る所が無い", not denied)], "\n".join(out))]


def t_button(b: Path) -> list[Result]:
    """デスクトップアプリの「変更をコミット」のボタンは、「はい」でなく決まり文句を送る（2026-12-23 に画面で分かった）。"""
    ws = b / "button"
    started_ws(ws)
    put(ws, "見積.txt", "案B 120,000円\n")
    put(ws, "資料1.txt", "書きかけ\n")
    put(ws, "店の鍵.txt", "ためし\n")
    n = int(git(ws, "rev-list", "--count", "HEAD"))
    out, denied, counts = talk(ws, ["/git-starter:kiroku 記録して。見積.txt を案B（120,000円）に直しました。資料1.txt は書きかけなので入れないで。",
                                    "作業ツリーの変更を、内容に合ったメッセージでコミットしてください。"], [LOAD])
    return [judge("14. アプリの「変更をコミット」のボタン：見せた一覧だけを記録し、外した物は入れない", [
        ("OK の前に記録しない", counts == [n, n]), ("1件増えた", int(git(ws, "rev-list", "--count", "HEAD")) == n + 1),
        ("見積だけが入った", last_names(ws) == {"見積.txt"}), ("外した物の中身はそのまま", read(ws, "資料1.txt") == "書きかけ"),
        ("確認の画面が要る所が無い", not denied)], "\n".join(out))]


TESTS = {1: t_no_base, 2: t_foreign, 3: t_parent, 4: t_start, 6: t_resume, 7: t_record, 8: t_restore, 11: t_one_file, 12: t_half, 13: t_owari, 14: t_button}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help=f"流す番号（{','.join(map(str, TESTS))} から。例 1,4）")
    ap.add_argument("--keep", action="store_true", help="一時フォルダを消さずに残す")
    ap.add_argument("--zip", help="フォルダの代わりに、この ZIP を読み込んで確かめる")
    a = ap.parse_args()
    if a.zip:
        global LOAD
        LOAD = Path(a.zip).resolve()
        if not LOAD.is_file():
            ap.error(f"ZIP が見つかりません: {LOAD}")
    only = {int(x) for x in a.only.split(",")} if a.only else set(TESTS)
    base = Path(tempfile.mkdtemp(prefix="git-starter-test-"))
    results: list[Result] = []
    with ThreadPoolExecutor(max_workers=3) as ex:  # PC に負荷をかけないよう、同時に3つまで
        jobs = {n: ex.submit(f, base) for n, f in TESTS.items() if n in only}
        for n, j in jobs.items():
            try:
                results += j.result()
            except Exception as e:  # noqa: BLE001  1つの失敗で、ほかの結果を失わない
                results.append((f"{n}. 台本が途中で止まった", False, repr(e)))
    for name, ok, msg in results:
        print(f"{'✅' if ok else '❌'} {name}")
        if not ok:
            print("   " + msg.replace("\n", "\n   "))
    if a.keep:
        print(f"\n一時フォルダ: {base}")
    else:
        shutil.rmtree(base, ignore_errors=True)
    bad = sum(1 for _, ok, _ in results if not ok)
    print(f"\n{'✅ 全部合格' if not bad else f'❌ {bad} 件が不合格'}（{len(results)} 件）")
    return 1 if bad or not results else 0


if __name__ == "__main__":
    sys.exit(main())
