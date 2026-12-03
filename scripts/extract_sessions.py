"""하루 동안의 Claude Code 세션 기록(jsonl)에서 사용자 질문과 Claude 응답을 뽑아 JSON 하나로 저장한다.

graph 모드가 이 결과를 읽고 단계와 갈래를 나눈다. 원본 jsonl은 도구 호출 결과까지 담겨 있어
Claude가 직접 읽기에는 너무 크므로, 이 스크립트가 질문 단위(turn)로 줄여 준다.

사용법:
    python extract_sessions.py [--date YYYY-MM-DD] [--out 경로]
"""
import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path

HOME = Path.home()
PROJECTS = HOME / ".claude" / "projects"
RECAP_DIR = HOME / ".claude" / "savepoint"

USER_MAX = 2000      # 사용자 질문은 원문 인용이 필요하므로 길게 둔다
CLAUDE_HEAD = 400    # Claude 응답 앞부분: 무엇을 하려 했는지
CLAUDE_TAIL = 1200   # Claude 응답 뒷부분: 결론이 주로 여기에 있다
EDIT_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}


def local_time(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone()


def clip_middle(text: str, head: int, tail: int) -> str:
    if len(text) <= head + tail:
        return text
    return text[:head] + "\n…(중략)…\n" + text[-tail:]


def prompt_text(content) -> str:
    """사용자 메시지를 읽을 수 있는 문자열로 바꾼다. 슬래시 명령은 '/이름 인자'로 줄인다."""
    if isinstance(content, list):
        content = "\n".join(b.get("text", "") for b in content if b.get("type") == "text")
    name = re.search(r"<command-name>(.*?)</command-name>", content, re.S)
    if name:
        args = re.search(r"<command-args>(.*?)</command-args>", content, re.S)
        return (name.group(1).strip() + " " + (args.group(1).strip() if args else "")).strip()
    return content.strip()


def is_human_prompt(r: dict) -> bool:
    if r.get("type") != "user" or r.get("isMeta") or r.get("isSidechain"):
        return False
    if r.get("turnOrigin") != "human":
        return False
    content = r.get("message", {}).get("content")
    if isinstance(content, list) and any(b.get("type") == "tool_result" for b in content):
        return False
    return True


def read_session(path: Path, day: dt.date) -> dict | None:
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    cwd, title, ai_title = None, None, None
    turns, cur = [], None
    for r in rows:
        cwd = cwd or r.get("cwd")
        if r.get("type") == "custom-title" and r.get("customTitle"):
            title = r["customTitle"]
        if r.get("type") == "ai-title" and r.get("aiTitle"):
            ai_title = r["aiTitle"]

        if is_human_prompt(r):
            t = local_time(r["timestamp"])
            if t.date() != day:
                cur = None
                continue
            text = prompt_text(r["message"]["content"])
            if len(text) > USER_MAX:
                text = text[:USER_MAX] + "…(잘림)"
            cur = {
                "uuid": r.get("uuid"),
                # 같은 질문이 다른 파일에 복사됐는지 가릴 때 쓴다. 복사본은 uuid가 바뀌어도 보낸 시각과 글은 같다.
                "_key": (r.get("timestamp"), text),
                "time": t.strftime("%H:%M"),
                "user": text,
                "_texts": [], "_tools": Counter(), "_files": [], "_cmds": [], "_end": t,
            }
            turns.append(cur)
            continue

        if cur is None or r.get("isSidechain"):
            continue
        if r.get("timestamp"):
            cur["_end"] = max(cur["_end"], local_time(r["timestamp"]))
        if r.get("type") != "assistant":
            continue
        for b in r.get("message", {}).get("content", []) or []:
            if b.get("type") == "text" and b.get("text", "").strip():
                cur["_texts"].append(b["text"].strip())
            elif b.get("type") == "tool_use":
                name = b.get("name", "?")
                cur["_tools"][name] += 1
                inp = b.get("input") or {}
                fp = inp.get("file_path") or inp.get("notebook_path")
                if name in EDIT_TOOLS and fp and fp not in cur["_files"]:
                    cur["_files"].append(fp)
                desc = inp.get("description")
                if name in ("Bash", "PowerShell") and desc and len(cur["_cmds"]) < 8:
                    cur["_cmds"].append(desc)

    if not turns:
        return None

    out_turns = []
    for i, t in enumerate(turns, 1):
        claude = "\n\n".join(t["_texts"])
        out_turns.append({
            "n": i,
            "_key": t["_key"],
            "uuid": t["uuid"],
            "time": t["time"],
            "user": t["user"],
            "claude": clip_middle(claude, CLAUDE_HEAD, CLAUDE_TAIL),
            "tools": dict(t["_tools"]),
            "edited_files": t["_files"],
            "commands": t["_cmds"],
        })
    start = turns[0]["time"]
    end = max(t["_end"] for t in turns).strftime("%H:%M")
    project = Path(cwd).name if cwd else path.parent.name
    return {
        "sessionId": path.stem,
        "project": project,
        "cwd": cwd,
        "title": title or ai_title,
        "start": start,
        "end": end,
        "turns": out_turns,
    }


def is_save_turn(turn: dict) -> bool:
    words = turn["user"].split()
    # recap-my-session은 savepoint의 옛 이름이다. 이름을 바꾸기 전 세션 기록도 찾는다.
    return bool(words) and words[0].lstrip("/") in ("savepoint", "recap-my-session") and (len(words) == 1 or words[1] == "save")


def attach_recaps(day: dt.date, sessions: list[dict]) -> None:
    """그날 저장된 recap 파일마다, 그 파일을 저장한 세션을 하나 골라 붙인다.

    recap 파일 이름의 시각 직전(30분 안)에 save 명령을 실행한 세션을 고른다.
    그런 세션이 없으면 세션 시간 안에 파일 시각이 들어가는 세션 중 질문이 가장 많은 세션에 붙인다.
    """
    for s in sessions:
        s["recaps"] = []
    if not RECAP_DIR.is_dir():
        return
    for p in sorted(RECAP_DIR.glob(f"{day:%Y-%m-%d}-*_*.md")):
        m = re.match(r"\d{4}-\d{2}-\d{2}-(\d{2})(\d{2})_(.+)\.md$", p.name)
        if not m:
            continue
        hhmm = f"{m.group(1)}:{m.group(2)}"
        saved = dt.datetime.combine(day, dt.time(int(m.group(1)), int(m.group(2))))
        same = [s for s in sessions if s["project"] == m.group(3)]

        def save_gap(s):
            gaps = []
            for t in s["turns"]:
                if is_save_turn(t):
                    tt = dt.datetime.combine(day, dt.time.fromisoformat(t["time"]))
                    gap = (saved - tt).total_seconds()
                    if 0 <= gap <= 1800:
                        gaps.append(gap)
            return min(gaps) if gaps else None

        by_save = [(save_gap(s), s) for s in same if save_gap(s) is not None]
        if by_save:
            owner = min(by_save, key=lambda x: x[0])[1]
        else:
            inside = [s for s in same if s["start"] <= hhmm <= s["end"]]
            owner = max(inside, key=lambda s: len(s["turns"])) if inside else None
        if owner:
            owner["recaps"].append(str(p))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="YYYY-MM-DD, 기본값은 오늘(로컬 시간)")
    ap.add_argument("--out", help="저장 경로, 기본값은 ~/.claude/savepoint/graph/<date>_extract.json")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    day = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    day_start = dt.datetime.combine(day, dt.time.min).timestamp()

    sessions = []
    for f in PROJECTS.glob("*/*.jsonl"):  # 하위 폴더(subagents)는 제외
        if f.stat().st_mtime < day_start:
            continue  # 그날 이전에 마지막으로 수정된 파일에는 그날 메시지가 없다
        s = read_session(f, day)
        if s:
            st = f.stat()
            s["_created"] = getattr(st, "st_birthtime", st.st_ctime)  # Windows에서 st_ctime은 만든 시각
            sessions.append(s)

    # `claude --resume <id> --fork-session`(화면의 '세션 분리하기')은 원래 세션의 대화를 새 파일에 복사한다.
    # 먼저 만들어진 파일이 질문을 갖고, 나중 파일에서는 복사된 질문을 빼고 어느 세션에서 왔는지 남긴다.
    owner = {}
    for s in sorted(sessions, key=lambda s: s["_created"]):
        kept = []
        for t in s["turns"]:
            if t["_key"] in owner:
                s.setdefault("continuedFrom", owner[t["_key"]])
            else:
                owner[t["_key"]] = s["sessionId"]
                kept.append(t)
        s["turns"] = kept
    sessions = [s for s in sessions if s["turns"]]
    for s in sessions:
        del s["_created"]
        for i, t in enumerate(s["turns"], 1):
            t["n"] = i
            del t["_key"]
        s["start"] = s["turns"][0]["time"]
    sessions.sort(key=lambda s: s["start"])
    attach_recaps(day, sessions)

    out = Path(args.out) if args.out else RECAP_DIR / "graph" / f"{day:%Y-%m-%d}_extract.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"date": day.isoformat(), "sessions": sessions},
                              ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"저장: {out}")
    print(f"세션 {len(sessions)}개, 질문 {sum(len(s['turns']) for s in sessions)}개")
    for s in sessions:
        rc = f" / recap {len(s['recaps'])}개" if s["recaps"] else ""
        fk = f" / {s['continuedFrom'][:8]}에서 분리" if s.get("continuedFrom") else ""
        print(f"- {s['start']}~{s['end']} {s['project']} ({s['sessionId'][:8]}) 질문 {len(s['turns'])}개{rc}{fk}")


if __name__ == "__main__":
    main()
