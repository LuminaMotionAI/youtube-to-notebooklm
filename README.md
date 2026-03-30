# YouTube → NotebookLM → Notion 자동화

유튜브 영상 하나의 URL만 입력하면, Google NotebookLM에 등록하고 AI가 분석한 결과물(오디오 개요, 동영상 개요, 슬라이드 덱)을 자동 생성한 뒤, 모든 데이터를 노션(Notion) 데이터베이스로 내보내는 **올인원 자동화 도구**입니다.

## 주요 기능

- NotebookLM 노트북 자동 생성 및 유튜브 소스 등록
- AI 아티팩트 3종 자동 생성 (오디오 / 동영상 / 슬라이드)
- 노션 데이터베이스에 자동 내보내기 (Upsert 지원)
- 브라우저 기반 로컬 Web UI 제공 (실시간 로그 확인)

---

## 사전 준비 (Prerequisites)

### 1. nlm CLI 설치 및 로그인

[notebooklm-mcp](https://github.com/nichochar/notebooklm-mcp)를 설치하고 구글 계정으로 로그인합니다.

```bash
npm install -g notebooklm-mcp-cli
nlm login
```

### 2. Python 의존성 설치

```bash
pip install -r requirements.txt
```

### 3. 환경 변수 설정

`.env.example` 파일을 복사한 뒤, 본인의 Notion API 키와 데이터베이스 ID를 입력합니다.

```bash
cp .env.example .env.local
```

`.env.local` 파일을 열어서 값을 채워 넣거나, 셸 설정 파일(`.bashrc`, `.zshrc` 등)에 직접 export 합니다.

```bash
export NOTION_API_KEY="your_notion_api_key_here"      # 노션 API 키
export NOTION_DATABASE_ID="your_database_id_here"     # 노션 데이터베이스 ID
```

> **Notion API 키 발급**: https://www.notion.so/my-integrations 에서 새 Integration을 만들고, 해당 데이터베이스에 연결(Connection)해 주세요.

---

## 사용법

### 1. `process_video.sh` — 전체 자동화 (추천)

새로운 유튜브 영상 하나를 처음부터 끝까지 처리해주는 **올인원(All-in-One)** 스크립트입니다.

**워크플로우:**
1. NotebookLM에 새 노트북 생성
2. 유튜브 URL을 소스로 추가
3. 영상 제목으로 노트북 이름 변경
4. 3가지 AI 아티팩트 생성 요청 (오디오 개요, 동영상 개요, 슬라이드 덱)
5. 생성 완료 대기 (타임아웃 설정됨)
6. 모든 데이터를 노션으로 자동 내보내기

```bash
# 실행 권한 부여 (최초 1회)
chmod +x scripts/process_video.sh

# 스크립트 실행
./scripts/process_video.sh "https://youtu.be/영상_ID"
```

### 2. Web UI로 실행하기

터미널 명령어 대신 브라우저에서 사용할 수 있는 로컬 웹 화면도 지원합니다.

1. 터미널을 열고 서버를 실행합니다:
   ```bash
   python3 notebooklm_web_ui/app.py
   ```
2. 웹 브라우저에서 `http://127.0.0.1:5001` 주소로 접속합니다.
3. 다크모드 화면에서 유튜브 주소만 입력하면 실시간으로 처리 과정을 볼 수 있습니다.

### 3. `export_to_notion.py` — 수동 내보내기

이미 존재하는 노트북을 노션으로 내보낼 때 사용합니다.

```bash
# 기본 사용 (정보 자동 추출, 기존 페이지가 있으면 자동 업데이트)
python3 scripts/export_to_notion.py "노트북_UUID"

# 유튜브 URL 직접 지정
python3 scripts/export_to_notion.py "노트북_UUID" \
  --youtube "유튜브_URL"

# 전체 수동 링크 주입
python3 scripts/export_to_notion.py "노트북_UUID" \
  --youtube "유튜브_URL" \
  --audio "오디오_URL" \
  --video "비디오_URL" \
  --slides "슬라이드_URL"
```

> **Upsert 기능**: 타임아웃으로 인해 비디오/오디오 링크 없이 노션 페이지가 먼저 생성된 경우, 나중에 위 명령어를 **다시 실행**하면 중복 페이지를 만들지 않고 기존 페이지의 빈 링크만 업데이트합니다.

---

## 프로젝트 구조

```
youtube-to-notebooklm/
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── scripts/
│   ├── process_video.sh      # 올인원 자동화 스크립트
│   └── export_to_notion.py   # 노션 내보내기
└── notebooklm_web_ui/
    ├── app.py                # Flask 로컬 서버
    └── templates/
        └── index.html        # Web UI
```

---

## 문제 해결 (Troubleshooting)

- **노션에 아티팩트 링크가 안 보이나요?**
  `nlm` CLI가 생성된 아티팩트 링크를 제대로 반환하지 못할 때가 있습니다. `export_to_notion.py`의 수동 주입 옵션(`--audio` 등)을 사용하여 직접 링크를 넣어주세요.

- **노션 권한 오류가 발생하나요?**
  `NOTION_API_KEY`가 해당 데이터베이스에 접근 권한이 있는지 확인해주세요. Notion Integration을 DB에 연결(Connection)해야 합니다.

---

## 라이선스

MIT License
