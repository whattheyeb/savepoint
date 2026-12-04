# savepoint

**한국어** | [English](README.en.md)

Claude Code 세션에서 "원래 무엇을 하려 했고 지금 어디에 있는지"를 저장해 두고, 돌아와서 스스로 다시 떠올리게 하는 스킬입니다.

Claude와 오래 작업하다 보면 질문이 꼬리를 물면서 원래 목표에서 멀어지고, Claude가 꺼낸 용어를 모른 채 넘어가기 쉽습니다.
`savepoint`는 자리를 비우기 전에 생각의 흐름을 파일 하나로 저장합니다. 돌아왔을 때는 요약을 바로 보여 주지 않고, 먼저 원래 목표와 마지막 위치를 직접 떠올려 보게 합니다.

## 저장되는 내용

`/savepoint save`는 세션 대화를 읽고 아래 다섯 가지를 60줄 안으로 정리합니다.

1. **원래 목표**: 세션 첫 질문 원문. 중간에 목표가 바뀌었으면 그 질문도 원문으로 남깁니다.
2. **분기 지도**: 질문 하나를 한 단계로 보고, 그 방향을 사용자와 Claude 중 누가 꺼냈는지, 결과를 실행해서 확인했는지 표시합니다. 같은 문제를 두 가지 방식으로 시도한 곳은 갈래로 나눕니다.
3. **목표에서 벗어났는지**: 지금 하는 일이 원래 목표와 어떻게 이어지는지 한 문장으로 씁니다.
4. **넘어간 용어**: Claude는 썼지만 사용자는 한 번도 쓰지 않은 용어 중 판단에 영향을 준 것을 최대 5개 고르고, 확인 질문을 붙입니다.
5. **다음 행동**: 바로 실행할 일 한 가지와 사용자가 정해야 할 결정.

```markdown
## 2. 분기 지도
S1 [사용자 제안] 주문 목록 API가 느린 원인 찾기 → Claude가 원인 후보 3가지 제안 → (확인 안 함)
S2 [Claude 제안] 쿼리 수와 실행 시간을 재는 로그 추가 → 주문 100개에 쿼리 101번 (확인함)
S3 [사용자 제안] 캐시를 붙이면 안 되나 → 캐시 적용/인덱스 추가 두 버전 실행
  └ 분기점: 느린 쿼리를 캐시로 감출지, 쿼리 자체를 고칠지
     ├ 갈래 A: 인덱스 추가 / 진행 중 / 3초 → 1.2초  ◀ 현재 위치
     └ 갈래 B: 캐시 적용 / 멈춤 / 첫 요청은 여전히 3초
```

## 명령

| 명령 | 언제 쓰나 | 하는 일 |
|---|---|---|
| `/savepoint` 또는 `/savepoint save` | 점심, 퇴근, 주말 전 | 정리한 파일을 저장하고 다음 행동을 보여 줍니다. |
| `/savepoint resume` | 돌아온 직후 | 원래 목표와 마지막 위치를 먼저 묻고, 답한 뒤에 저장 파일과 비교해 줍니다. |
| `/savepoint branch [파일 이름]` | 저장한 맥락에서 다른 방향을 시작할 때 | 원래 목표, 마지막 위치, 정하지 않은 결정만 보여 주고 새 갈래를 묻습니다. |
| `/savepoint quiz` | 넘어간 용어만 점검할 때 | 저장 파일의 확인 질문을 하나씩 냅니다. |
| `/savepoint summary` | 업무 일지를 쓸 때 | 작업 흐름을 `A -> B -> C` 형태의 한 줄로 만들어 줍니다. 파일은 저장하지 않습니다. |
| `/savepoint graph [YYYY-MM-DD]` | 하루를 돌아볼 때 | 그날의 모든 세션을 VS Code Source Control Graph 같은 화면(HTML)으로 만들어 브라우저로 엽니다. |

`summary` 예시:

```
주문 목록 API가 3초 걸림 -> 쿼리 시간 재는 로그 추가함 -> 로그 넣다가 import 에러 발생 -> 주문마다 쿼리가 따로 나감 -> 캐시 붙여보자 했다가 인덱스부터 추가해보자 -> 1.2초까지 줄었다. 아직 목표보다 느림.
```

### graph 화면

![하루 동안의 세션 7개를 단계와 현재 위치로 보여 주는 graph 화면](images/screen.png)

- 세션마다 단계와 갈래를 선으로 그리고, 단계를 누르면 질문 원문, 한 일, 결과, 넘어간 용어를 보여 줍니다.
- **세션 이어하기**: `claude --resume <id>` 명령을 복사합니다.
- **세션 분리하기**: `claude --resume <id> --fork-session "/savepoint branch --fork <id>"` 명령을 복사합니다. 원래 세션은 그대로 두고 대화를 복사한 새 세션에서 다른 갈래를 시작합니다.
- **세션 삭제하기**: `scripts/delete_session.py` 실행 명령을 복사합니다. 이 스크립트는 Claude Code 세션 기록(`~/.claude/projects/` 아래 jsonl), 입력 기록, 해당 세션의 저장 파일을 **실제로 지웁니다**. 지울 목록을 먼저 보여 주고 `y`를 입력해야 지웁니다.

## 설치

필요한 것:

- [Claude Code](https://claude.com/claude-code)
- Python 3.10 이상 (`graph`와 세션 삭제에만 씁니다. 표준 라이브러리만 쓰므로 `pip install`은 필요 없습니다.)

스킬 폴더에 바로 받습니다.

```bash
# macOS / Linux / Git Bash
git clone https://github.com/whattheyeb/savepoint ~/.claude/skills/savepoint
```

```powershell
# Windows PowerShell
git clone https://github.com/whattheyeb/savepoint "$env:USERPROFILE\.claude\skills\savepoint"
```

Claude Code를 다시 열고 `/savepoint`를 입력하면 됩니다. 이 스킬은 `disable-model-invocation: true`라서 Claude가 알아서 부르지 않고, 사용자가 직접 입력할 때만 실행됩니다.

## 파일 위치

| 경로 | 내용 |
|---|---|
| `~/.claude/savepoint/<YYYY-MM-DD-HHMM>_<프로젝트 폴더명>.md` | `save`로 저장한 파일 |
| `~/.claude/savepoint/graph/<날짜>_extract.json` | `graph`가 세션 기록에서 뽑은 질문 목록 |
| `~/.claude/savepoint/graph/<날짜>.json`, `<날짜>.html` | `graph` 화면의 데이터와 화면 |

모든 파일은 내 컴퓨터에만 저장되고, 외부로 보내지 않습니다.

## 폴더 구성

```
savepoint/
├── SKILL.md                    # Claude가 읽는 스킬 지침
├── scripts/
│   ├── extract_sessions.py     # 하루치 세션 기록에서 질문 단위로 뽑기
│   ├── build_viewer.py         # graph JSON 검사 후 HTML 만들기
│   └── delete_session.py       # 세션 하나의 기록 지우기
└── viewer/
    └── template.html           # graph 화면 템플릿
```

## 알아 둘 점

- 지침(`SKILL.md`)과 출력은 한국어입니다.
- Windows 11에서만 실행해 봤습니다. 스크립트는 macOS/Linux도 고려해 썼지만 실행해 보지는 않았습니다.
- `~/.claude/CLAUDE.md`에 답변 작성 규칙이 있으면 저장 파일도 그 규칙을 따릅니다.
- Claude Code의 세션 기록 형식(`~/.claude/projects/*.jsonl`)을 읽어서 동작하므로, Claude Code가 이 형식을 바꾸면 `graph`가 동작하지 않을 수 있습니다.
