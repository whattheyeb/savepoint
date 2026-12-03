"""Claude Code 세션 하나의 기록과 그 세션의 recap 기록을 모두 지운다.

graph 화면의 "세션 삭제하기" 버튼이 이 명령을 만들어 클립보드에 복사한다.
브라우저는 file://로 연 화면에서 파일을 지울 수 없기 때문이다.

지우는 것:
  - 세션 기록: ~/.claude/projects/*/<id>.jsonl, 같은 이름의 폴더(subagent 기록, 도구 결과)
  - 세션 부속 기록: ~/.claude/file-history/<id>, ~/.claude/session-env/<id>
  - 입력 기록: ~/.claude/history.jsonl에서 이 세션의 줄 (↑ 키로 불러오는 이전 질문)
  - recap 파일: ~/.claude/savepoint/<날짜>-<시각>_<프로젝트>.md 중 이 세션에 붙은 것
  - graph 기록: ~/.claude/savepoint/graph/<날짜>.json, <날짜>_extract.json에서 이 세션 항목.
    <날짜>.html은 남은 세션으로 다시 만든다.

지우지 않는 것:
  - 이 세션에서 "세션 분리하기"로 나온 세션. 대화가 복사되어 있지만 다른 세션이므로 이름만 알려 준다.

사용법:
    python delete_session.py <sessionId 36자> [--yes]
"""
import argparse
import ctypes
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_viewer import render  # noqa: E402

CLAUDE = Path.home() / ".claude"
PROJECTS = CLAUDE / "projects"
RECAP_DIR = CLAUDE / "savepoint"
GRAPH_DIR = RECAP_DIR / "graph"
HISTORY = CLAUDE / "history.jsonl"
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


def pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        # os.kill(pid, 0)은 Windows에서 Ctrl+C를 보내므로 쓰지 않는다
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def read_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def find_targets(sid: str) -> dict:
    t = {"paths": [], "history": 0, "graphs": [], "recaps": [], "forks": set(), "live": [], "stale": []}

    for p in PROJECTS.glob(f"*/{sid}.jsonl"):
        t["paths"].append(p)
    for p in PROJECTS.glob(f"*/{sid}"):
        if p.is_dir():
            t["paths"].append(p)
    for name in ("file-history", "session-env"):
        p = CLAUDE / name / sid
        if p.exists():
            t["paths"].append(p)

    # 실행 중인 Claude Code가 이 세션을 열고 있으면 지워도 다시 쓰므로 멈춘다
    for p in (CLAUDE / "sessions").glob("*.json"):
        d = read_json(p)
        if isinstance(d, dict) and d.get("sessionId") == sid:
            (t["live"] if pid_alive(int(d.get("pid", 0))) else t["stale"]).append(p)

    if HISTORY.exists():
        with HISTORY.open(encoding="utf-8") as f:
            t["history"] = sum(1 for line in f if f'"{sid}"' in line and _history_sid(line) == sid)

    # recap 파일은 graph JSON(recap 이름)과 extract JSON(recaps 경로) 양쪽에서 찾는다.
    # 다른 세션도 같은 recap을 가리키면 지우지 않는다.
    mine, others = set(), set()
    for p in sorted(GRAPH_DIR.glob("*.json")) if GRAPH_DIR.is_dir() else []:
        d = read_json(p)
        if not isinstance(d, dict) or not isinstance(d.get("sessions"), list):
            continue
        hit = False
        for s in d["sessions"]:
            names = list(s.get("recaps") or []) + ([s["recap"]] if s.get("recap") else [])
            names = {Path(n).name for n in names}
            if s.get("sessionId") == sid:
                hit = True
                mine |= names
            else:
                others |= names
                if s.get("continuedFrom") == sid:
                    t["forks"].add(s.get("sessionId"))
        if hit:
            t["graphs"].append(p)
    for name in sorted(mine - others):
        p = RECAP_DIR / name
        if p.is_file():
            t["recaps"].append(p)
    t["shared_recaps"] = sorted(mine & others)
    return t


def _history_sid(line: str):
    try:
        return json.loads(line).get("sessionId")
    except (json.JSONDecodeError, AttributeError):
        return None


def remove_history(sid: str) -> None:
    lines = HISTORY.read_text(encoding="utf-8").splitlines(keepends=True)
    kept = [l for l in lines if _history_sid(l) != sid]
    tmp = HISTORY.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(kept), encoding="utf-8")
    os.replace(tmp, HISTORY)


def remove_from_graph(sid: str, p: Path) -> Path | None:
    """graph JSON에서 세션 항목을 빼고, 화면용 JSON이면 HTML을 다시 만든다. 다시 만든 HTML 경로를 돌려준다."""
    d = read_json(p)
    d["sessions"] = [s for s in d["sessions"] if s.get("sessionId") != sid]
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2 if not p.stem.endswith("_extract") else 1),
                 encoding="utf-8")
    html = p.with_suffix(".html")
    if p.stem.endswith("_extract") or not html.exists():
        return None
    render(d, html)
    return html


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("session_id")
    ap.add_argument("--yes", action="store_true", help="묻지 않고 지운다")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    sid = args.session_id.strip()
    if not UUID.match(sid):
        sys.exit(f"sessionId는 36자 UUID여야 한다: {sid}")

    t = find_targets(sid)
    if t["live"]:
        print(f"세션 {sid[:8]}이 아직 열려 있다. Claude Code가 기록을 다시 쓰므로 지우지 않았다.")
        print("그 터미널에서 Claude Code를 종료한 뒤 이 명령을 다시 실행한다.")
        sys.exit(1)

    deletable = t["paths"] + t["recaps"] + t["stale"]
    if not (deletable or t["history"] or t["graphs"]):
        print(f"세션 {sid[:8]}의 기록을 찾지 못했다. 이미 지웠거나 sessionId가 다르다.")
        return

    print(f"세션 {sid}에서 지울 것:")
    for p in deletable:
        print(f"  - {p}{os.sep if p.is_dir() else ''}")
    if t["history"]:
        print(f"  - {HISTORY} 안의 이 세션 입력 기록 {t['history']}줄")
    for p in t["graphs"]:
        print(f"  - {p} 안의 이 세션 항목" + (" (HTML은 다시 만든다)" if not p.stem.endswith("_extract") and p.with_suffix('.html').exists() else ""))
    if t["shared_recaps"]:
        print("다른 세션도 쓰는 recap이라 남기는 것: " + ", ".join(t["shared_recaps"]))
    if t["forks"]:
        print("이 세션에서 분리한 세션(대화 복사본이 있음, 지우지 않음): " + ", ".join(sorted(x[:8] for x in t["forks"])))

    if not args.yes:
        ans = input("되돌릴 수 없다. 지울까? (y/N) ").strip().lower()
        if ans not in ("y", "yes"):
            print("취소했다. 아무것도 지우지 않았다.")
            return

    failed, removed = [], 0
    for p in deletable:
        try:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
            removed += 1
        except OSError as e:
            failed.append(f"{p}: {e}")
    if t["history"]:
        try:
            remove_history(sid)
        except OSError as e:
            failed.append(f"{HISTORY}: {e}")
    rebuilt = []
    for p in t["graphs"]:
        try:
            html = remove_from_graph(sid, p)
            if html:
                rebuilt.append(html)
        except OSError as e:
            failed.append(f"{p}: {e}")

    print(f"지웠다: 파일·폴더 {removed}개, 입력 기록 {t['history']}줄, graph 기록 {len(t['graphs'])}개")
    for h in rebuilt:
        print(f"다시 만든 화면: {h} (브라우저에서 새로 고침한다)")
    if failed:
        print("지우지 못한 것:")
        for f in failed:
            print("  - " + f)
        sys.exit(1)


if __name__ == "__main__":
    main()
