"""graph JSON을 검사하고 viewer/template.html에 넣어 HTML 파일 하나를 만든다.

브라우저는 file://로 연 HTML에서 옆 JSON 파일을 fetch로 읽지 못하므로, 데이터를 HTML 안에 넣는다.

사용법:
    python build_viewer.py <graph JSON 경로> [--out HTML 경로] [--open]
"""
import argparse
import json
import os
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "viewer" / "template.html"
PLACEHOLDER = "/*__RECAP_DATA__*/null"
LANE_STATUS = {"main", "진행 중", "멈춤", "버림", "채택"}


def validate(data: dict) -> list[str]:
    errs = []
    if not isinstance(data.get("sessions"), list):
        return ["sessions 배열이 없다"]
    for si, s in enumerate(data["sessions"]):
        where = f"sessions[{si}] ({s.get('project')})"
        for k in ("project", "start", "end", "goal", "nodes", "lanes"):
            if k not in s:
                errs.append(f"{where}: {k} 필드가 없다")
        lanes = {l.get("name") for l in s.get("lanes", [])}
        for l in s.get("lanes", []):
            if l.get("status") not in LANE_STATUS:
                errs.append(f"{where}: 갈래 {l.get('name')}의 status '{l.get('status')}'는 {sorted(LANE_STATUS)} 중 하나여야 한다")
        ids = [n.get("id") for n in s.get("nodes", [])]
        if len(ids) != len(set(ids)):
            errs.append(f"{where}: 단계 id가 겹친다")
        seen = set()
        for n in s.get("nodes", []):
            nid = n.get("id")
            if n.get("lane") not in lanes:
                errs.append(f"{where} {nid}: lane '{n.get('lane')}'이 lanes에 없다")
            if n.get("by") not in ("user", "claude"):
                errs.append(f"{where} {nid}: by는 user 또는 claude여야 한다")
            for p in n.get("parents", []):
                if p not in seen:
                    errs.append(f"{where} {nid}: 부모 {p}가 이 단계보다 앞에 없다")
            seen.add(nid)
        if s.get("head") and s["head"] not in ids:
            errs.append(f"{where}: head {s['head']}가 nodes에 없다")
        drift = s.get("drift") or {}
        if drift.get("status") == "off" and drift.get("from") not in ids:
            errs.append(f"{where}: drift.from {drift.get('from')}가 nodes에 없다")
    return errs


def render(data: dict, out: Path) -> None:
    """data를 template에 넣어 out에 HTML로 쓴다. delete_session.py도 이 함수로 화면을 다시 만든다."""
    # </script>나 줄 구분 문자가 데이터에 있어도 script 태그가 깨지지 않게 한다
    payload = (json.dumps(data, ensure_ascii=False)
               .replace("</", "<\\/")
               .replace(" ", "\\u2028")
               .replace(" ", "\\u2029"))
    html = TEMPLATE.read_text(encoding="utf-8")
    if PLACEHOLDER not in html:
        sys.exit(f"template에 {PLACEHOLDER} 자리가 없다: {TEMPLATE}")
    out.write_text(html.replace(PLACEHOLDER, payload, 1), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json_path")
    ap.add_argument("--out")
    ap.add_argument("--open", action="store_true", help="만든 뒤 기본 브라우저로 연다")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    src = Path(args.json_path)
    data = json.loads(src.read_text(encoding="utf-8"))
    errs = validate(data)
    if errs:
        print("JSON 검사 실패:")
        for e in errs:
            print(" -", e)
        sys.exit(1)

    out = Path(args.out) if args.out else src.with_suffix(".html")
    render(data, out)

    n_nodes = sum(len(s["nodes"]) for s in data["sessions"])
    print(f"저장: {out}")
    print(f"세션 {len(data['sessions'])}개, 단계 {n_nodes}개")
    if args.open:
        if sys.platform == "win32":
            os.startfile(out)  # noqa: S606
        else:
            import webbrowser
            webbrowser.open(out.as_uri())


if __name__ == "__main__":
    main()
