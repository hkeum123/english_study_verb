# System Architecture

영어 암기 앱의 C4 모델 기반 시스템 아키텍처 문서입니다.

---

## Level 1 — System Context

시스템 전체와 외부 요소의 관계를 나타냅니다.

```mermaid
C4Context
    title System Context — 영어 암기 앱

    Person(user, "사용자", "iPhone으로 영어 문장을 등록하고 퀴즈를 푼다")

    System(app, "영어 암기 앱", "음성으로 한국어/영어 문장을 등록하고\n퀴즈로 복습한다. Mac Mini에서 실행.")

    System_Ext(hf, "HuggingFace Hub", "Whisper small 모델 파일 제공\n(최초 실행 시 1회 다운로드)")

    Rel(user, app, "사용", "HTTPS / LAN Wi-Fi")
    Rel(app, hf, "모델 다운로드", "HTTPS / 인터넷\n(최초 1회만)")
```

**핵심 제약**: 모델 다운로드 이후 모든 동작은 인터넷 없이 LAN 내에서만 이루어진다.

---

## Level 2 — Container

시스템을 구성하는 실행 단위(컨테이너)와 기술 스택을 나타냅니다.

```mermaid
C4Container
    title Container Diagram — 영어 암기 앱

    Person(user, "사용자", "iPhone Safari")

    System_Boundary(macmini, "Mac Mini (로컬 서버)") {
        Container(frontend, "PWA Frontend", "HTML / CSS / Vanilla JS",
            "단일 index.html 파일.\n5개 탭(등록·목록·퀴즈·히스토리·캘린더) UI")

        Container(api, "FastAPI Server", "Python 3 / FastAPI / uvicorn",
            "REST API 제공.\nWhisper 모델 관리.\nmTLS(mkcert) HTTPS")

        Container(whisper, "Whisper Model", "faster-whisper / CTranslate2 / ONNX Runtime",
            "small 모델, CPU int8.\n서버 시작 시 메모리에 로드.\n한국어·영어 STT")

        ContainerDb(db, "SQLite DB", "SQLite 3",
            "sentences, quiz_history 테이블.\nbackend/sentences.db")
    }

    Rel(user, frontend, "접속", "HTTPS :8000 / LAN Wi-Fi")
    Rel(frontend, api, "API 호출", "HTTPS REST / JSON, FormData")
    Rel(api, whisper, "음성 인식 요청", "In-process 함수 호출")
    Rel(api, db, "데이터 읽기/쓰기", "sqlite3 (표준 라이브러리)")
    Rel(api, frontend, "정적 파일 서빙", "StaticFiles Mount /")
```

### 컨테이너 기술 스택 요약

| 컨테이너 | 기술 | 역할 |
|---|---|---|
| PWA Frontend | Vanilla JS, MediaRecorder API, Web Speech API | UI, 녹음, TTS |
| FastAPI Server | Python 3.10, FastAPI 0.95, uvicorn 0.24 | REST API, 라우팅, 정적 서빙 |
| Whisper Model | faster-whisper 1.1.0, CTranslate2, ONNX Runtime | 오프라인 STT |
| SQLite DB | sqlite3 (표준 라이브러리) | 문장·퀴즈 기록 영구 저장 |

---

## Level 3 — Component

각 컨테이너 내부 컴포넌트를 나타냅니다.

### FastAPI Server 컴포넌트

```mermaid
C4Component
    title Component Diagram — FastAPI Server

    Container_Ext(frontend, "PWA Frontend", "HTML/JS")
    ContainerDb_Ext(db, "SQLite DB", "sentences.db")
    Container_Ext(whisper, "Whisper Model", "faster-whisper")

    Container_Boundary(api, "FastAPI Server") {
        Component(lifespan, "Lifespan Manager", "asynccontextmanager",
            "서버 시작 시 Whisper 모델 로드.\n서버 종료 시 모델 해제.\ninit_db() 호출.")

        Component(stt, "STT Component", "POST /transcribe\nPOST /transcribe/multi",
            "오디오 파일을 임시 저장 후 Whisper 실행.\n단일 언어 및 한국어/영어 혼합 지원.")

        Component(sentences, "Sentence CRUD", "GET·POST /sentences\nPUT·DELETE /sentences/{id}\nGET /categories",
            "문장 등록·조회·수정·삭제.\n카테고리 목록 제공.")

        Component(quiz, "Quiz Component", "GET /quiz/next\nPOST /quiz/check",
            "랜덤 문제 출제.\n음성 답변 채점 (≥75점 정답).\n결과를 quiz_history에 저장.")

        Component(history, "History Component", "GET /quiz/history",
            "오답 횟수 기준 내림차순 정렬.\nGROUP_CONCAT으로 오답 텍스트 집계.")

        Component(calendar, "Calendar Component", "GET /calendar/stats",
            "연·월 기준 일별 문장 입력 수,\n퀴즈 횟수, 평균 점수 집계.")

        Component(util, "Utility", "normalize()\nscore_similarity()\nsave_upload_to_tmp()\ntranscribe_audio()",
            "텍스트 정규화, 유사도 계산,\n오디오 임시 파일 관리.")

        Component(static, "Static File Server", "StaticFiles /",
            "index.html 서빙.\nAPI 라우트보다 낮은 우선순위로 마운트.")
    }

    Rel(frontend, stt, "오디오 업로드", "FormData")
    Rel(frontend, sentences, "문장 CRUD", "JSON")
    Rel(frontend, quiz, "퀴즈 요청/채점", "FormData / JSON")
    Rel(frontend, history, "오답 조회", "JSON")
    Rel(frontend, calendar, "일별 통계 조회", "JSON")
    Rel(frontend, static, "페이지 로드", "HTTP GET")

    Rel(lifespan, whisper, "모델 로드", "WhisperModel()")
    Rel(stt, util, "임시 파일 / 인식", "함수 호출")
    Rel(stt, whisper, "STT 실행", "model.transcribe()")
    Rel(quiz, util, "채점", "score_similarity()")
    Rel(quiz, whisper, "답변 인식", "model.transcribe()")

    Rel(sentences, db, "SQL CRUD", "sqlite3")
    Rel(quiz, db, "문장 조회 / 기록 저장", "sqlite3")
    Rel(history, db, "오답 집계 쿼리", "sqlite3")
    Rel(calendar, db, "일별 집계 쿼리", "sqlite3")
```

### PWA Frontend 컴포넌트

```mermaid
C4Component
    title Component Diagram — PWA Frontend

    Container_Ext(api, "FastAPI Server", "REST API")

    Container_Boundary(fe, "PWA Frontend (index.html)") {
        Component(tabmgr, "Tab Manager", "switchTab()",
            "5개 탭 전환.\n탭 활성화 시 데이터 로드 트리거.")

        Component(apiclient, "API Client", "apiFetch()",
            "fetch() 래퍼.\nnon-2xx → Error throw.\n204 → null 반환.")

        Component(recorder, "Recorder Factory", "createRecorder()",
            "MediaRecorder 래퍼.\nwebm/opus → mp4 순 포맷 우선순위.\nstart() / stop() 인터페이스.")

        Component(register, "Register Tab", "handleRegRecord()\nsaveRegister()",
            "카테고리·한국어·영어 각각 녹음.\n텍스트 수동 수정 가능(contenteditable).\n저장 시 lastCategory localStorage 유지.")

        Component(list, "List Tab", "loadList()\nrenderList()\nsaveCardEdit()",
            "카테고리별 그룹핑.\n인라인 편집(blur 이벤트 → PUT).\n삭제 애니메이션.")

        Component(quiztab, "Quiz Tab", "loadNextQuiz()\nhandleQuizRecord()\nshowQuizResult()",
            "랜덤 문제 출제.\n채점 결과 표시.\nwordDiff()로 오답 단어 강조.")

        Component(historytab, "History Tab", "loadHistory()",
            "오답 횟수 순 카드 렌더링.\n각 카드에 최근 오답 5개 표시.")

        Component(calendartab, "Calendar Tab", "loadCalendar()\nrenderCalendar()\nshowCalDetail()",
            "이번 달 그리드 렌더링.\n활동일 파란 원 표시.\n날짜 탭 → 상세 통계.")

        Component(diff, "Word Diff", "wordDiff()",
            "LCS 알고리즘으로 단어 단위 diff.\n불일치 단어 빨간 밑줄 HTML 생성.")

        Component(tts, "TTS", "speak()",
            "Web Speech API speechSynthesis.\n한국어(ko-KR) / 영어(en-US) 재생.")
    }

    Rel(tabmgr, register, "탭 전환")
    Rel(tabmgr, list, "탭 전환 + loadList()")
    Rel(tabmgr, quiztab, "탭 전환")
    Rel(tabmgr, historytab, "탭 전환 + loadHistory()")
    Rel(tabmgr, calendartab, "탭 전환 + loadCalendar()")

    Rel(register, recorder, "녹음 생성")
    Rel(quiztab, recorder, "녹음 생성")
    Rel(quiztab, diff, "결과 렌더링")

    Rel(register, apiclient, "/transcribe, /sentences POST")
    Rel(list, apiclient, "/sentences GET·PUT·DELETE")
    Rel(quiztab, apiclient, "/quiz/next, /quiz/check")
    Rel(historytab, apiclient, "/quiz/history")
    Rel(calendartab, apiclient, "/calendar/stats")

    Rel(apiclient, api, "HTTPS REST")
```

---

## Level 4 — Code

핵심 데이터 구조와 주요 처리 흐름을 나타냅니다.

### 데이터베이스 스키마

```mermaid
erDiagram
    sentences {
        INTEGER id PK
        TEXT english
        TEXT korean
        TEXT category
        TEXT created_at
    }

    quiz_history {
        INTEGER id PK
        INTEGER sentence_id FK
        TEXT user_text
        INTEGER score
        INTEGER is_correct
        TEXT created_at
    }

    sentences ||--o{ quiz_history : "1 sentence → N quiz attempts"
```

### 핵심 클래스/함수 구조

```mermaid
classDiagram
    class WhisperModel {
        +transcribe(path, beam_size, vad_filter, language) segments
    }

    class FastAPIApp {
        +lifespan(app) asynccontextmanager
        +transcribe(audio, language) text
        +transcribe_multi(audio) pairs[]
        +list_sentences() sentences[]
        +create_sentence(body) sentence
        +update_sentence(id, body) sentence
        +delete_sentence(id) 204
        +quiz_next() id, korean
        +quiz_check(sentence_id, audio) correct, score, user_text, answer
        +get_quiz_history() history[]
        +calendar_stats(year, month) dict
    }

    class Utility {
        +normalize(text) str
        +score_similarity(user, correct) int
        +save_upload_to_tmp(upload) path
        +transcribe_audio(path, language) str
    }

    FastAPIApp --> WhisperModel : transcribe_audio()
    FastAPIApp --> Utility : score_similarity(), save_upload_to_tmp()
```

---

## 데이터 플로우

### 플로우 1: 문장 등록

```mermaid
sequenceDiagram
    actor User as 사용자 (iPhone)
    participant FE as Frontend
    participant API as FastAPI
    participant W as Whisper
    participant DB as SQLite

    User->>FE: 🎙️ 한국어 녹음 시작/중지
    FE->>API: POST /transcribe (FormData: audio, language=ko)
    API->>W: transcribe(path, language="ko", vad_filter=True)
    W-->>API: "나는 그에게 도움을 요청했다"
    API-->>FE: { text: "나는 그에게..." }
    FE-->>User: 텍스트 표시 (수동 수정 가능)

    User->>FE: 🎙️ 영어 녹음 시작/중지
    FE->>API: POST /transcribe (FormData: audio, language=en)
    API->>W: transcribe(path, language="en", vad_filter=True)
    W-->>API: "I asked him for help"
    API-->>FE: { text: "I asked him for help" }

    User->>FE: 💾 저장
    FE->>API: POST /sentences (JSON: english, korean, category)
    API->>DB: INSERT INTO sentences
    DB-->>API: id, created_at
    API-->>FE: 201 Created { id, english, korean, category, created_at }
    FE-->>User: ✅ 저장됨 Toast + 목록 탭 이동
```

### 플로우 2: 퀴즈 채점

```mermaid
sequenceDiagram
    actor User as 사용자 (iPhone)
    participant FE as Frontend
    participant API as FastAPI
    participant W as Whisper
    participant DB as SQLite

    User->>FE: 다음 문제
    FE->>API: GET /quiz/next
    API->>DB: SELECT id, korean ORDER BY RANDOM() LIMIT 1
    DB-->>API: { id: 3, korean: "나는 그에게..." }
    API-->>FE: { id: 3, korean: "나는 그에게..." }
    FE-->>User: 한국어 문장 표시

    User->>FE: 🎙️ 영어로 말하기 → 녹음 중지
    FE->>API: POST /quiz/check (FormData: sentence_id=3, audio)
    API->>DB: SELECT english WHERE id=3
    API->>W: transcribe(path, language="en")
    W-->>API: "I ask him for help"
    Note over API: score_similarity("I ask him for help",<br/>"I asked him for help") = 82
    API->>DB: INSERT INTO quiz_history (sentence_id=3, score=82, is_correct=1)
    API-->>FE: { correct: true, score: 82,<br/>user_text: "I ask him for help",<br/>answer: "I asked him for help" }
    FE-->>User: ✅ 정답 82점<br/>answer diff: "I <u>ask</u> him for help"
```

### 플로우 3: 오디오 처리 내부 흐름

```mermaid
flowchart LR
    A[iPhone MediaRecorder\naudio/mp4 or webm] -->|FormData| B[FastAPI\nsave_upload_to_tmp]
    B -->|suffix .mp4/.webm/.ogg| C[tempfile\n/tmp/tmpXXX.mp4]
    C -->|path| D[faster-whisper\ntranscribe\nvad_filter=True\nbeam_size=5]
    D -->|segments| E[text join\nseg.text.strip]
    E -->|transcript| F[os.unlink\ntmp 파일 삭제]
    F --> G[응답 반환]
```

---

## 통신 방식 정리

| 구간 | 프로토콜 | 형식 | 비고 |
|---|---|---|---|
| iPhone ↔ Mac Mini | HTTPS (TLS 1.2+) | REST JSON / FormData | mkcert 인증서, LAN Wi-Fi |
| FastAPI ↔ Whisper | In-process | Python 함수 호출 | 동기, 단일 스레드 |
| FastAPI ↔ SQLite | File I/O | sqlite3 Row | 요청마다 연결 생성·해제 |
| FastAPI → 임시파일 | File I/O | binary | 처리 후 즉시 삭제 |
| Mac Mini → HuggingFace | HTTPS | Binary (모델 가중치) | 최초 1회만 |
