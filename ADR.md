# Architecture Decision Records

영어 암기 앱의 주요 아키텍처 결정 기록입니다.

---

## ADR-001: 완전 로컬 오프라인 아키텍처

**결정**: 모든 연산을 Mac Mini 로컬에서 수행한다. 외부 API 호출 없이 LAN 통신만 사용한다.

**맥락**: 음성/학습 데이터를 외부 서버에 전송하지 않고, 인터넷 없는 환경에서도 사용해야 한다.

**고려한 대안**

| 대안 | 탈락 이유 |
|---|---|
| 클라우드 STT (OpenAI/Google) | 음성 데이터 외부 전송, API 비용, 인터넷 필수 |
| iPhone Web Speech API | Apple 서버로 전송, 오프라인 미지원 |
| 로컬+클라우드 하이브리드 | MVP 범위 초과, 불필요한 복잡성 |

**트레이드오프**: Mac Mini가 켜져 있어야 사용 가능. 초기 설정 복잡(mkcert, 방화벽, iPhone 인증서). Whisper 모델 콜드 스타트 10~30초.

---

## ADR-002: faster-whisper STT 엔진

**결정**: `faster-whisper 1.1.0`, `small` 모델, CPU, int8 quantization을 사용한다.

```python
WhisperModel("small", device="cpu", compute_type="int8")
```

**맥락**: CPU만 있는 Mac Mini에서 한국어/영어 동시 인식이 가능한 오프라인 STT가 필요하다.

**고려한 대안**

| 대안 | 탈락 이유 |
|---|---|
| openai-whisper (원본) | CPU에서 3~4배 느림 |
| whisper.cpp | macOS 빌드 환경 복잡, Python 바인딩 불안정 |
| vosk | 한국어 모델 품질 낮음, 다국어 단일 모델 없음 |

**모델 선택**: `small`(460MB)이 속도(1~3초)와 정확도의 균형점. `vad_filter=True`로 무음 구간의 divide-by-zero 경고 억제.

**트레이드오프**: 모델 캐시 460MB. 단일 인스턴스라 동시 요청 처리 불가.

---

## ADR-003: 빌드 없는 단일 HTML 파일 프론트엔드

**결정**: `backend/static/index.html` 단일 파일에 HTML/CSS/JS를 모두 작성한다. 빌드 도구 없음.

**맥락**: Node.js 빌드 환경 없이 수정 즉시 반영되는 개발 흐름이 필요하다.

**고려한 대안**

| 대안 | 탈락 이유 |
|---|---|
| React + Vite | 빌드 단계 필요, 단일 사용자 앱에 과도 |
| Vue 3 CDN | CDN 의존으로 완전 오프라인 불가 |
| 파일 분리 (JS 모듈) | MVP에서 불필요한 구조 분리 |

**트레이드오프**: 현재 ~1,100줄로 파일이 길어질수록 유지보수 난이도 상승. 컴포넌트 재사용 불가. 전역 변수 기반 상태 관리.

---

## ADR-004: SQLite 영구 저장소

**결정**: `backend/sentences.db`에 SQLite를 사용한다. ORM 없이 `sqlite3` 표준 라이브러리를 직접 사용한다.

**맥락**: 단일 사용자 앱에서 문장 데이터와 퀴즈 기록을 저장해야 한다.

**고려한 대안**

| 대안 | 탈락 이유 |
|---|---|
| PostgreSQL | 별도 프로세스, 설치 복잡, 단일 사용자 앱에 과도 |
| JSON 파일 | SQL 집계 불가 (퀴즈 통계, 캘린더 집계 등) |
| SQLAlchemy ORM | 테이블 2개 수준에서 과도한 추상화 |

**마이그레이션 전략**: `init_db()`가 서버 시작 시마다 실행. `CREATE TABLE IF NOT EXISTS`로 멱등성 보장. 컬럼 추가는 `PRAGMA table_info` 확인 후 `ALTER TABLE ADD COLUMN`.

**트레이드오프**: 다중 사용자 확장 불가. 타임스탬프가 UTC 문자열(`datetime('now')`)로 저장.

---

## ADR-005: mkcert 로컬 신뢰 HTTPS

**결정**: mkcert로 로컬 CA를 생성하고, LAN IP 대상 인증서를 발급해 uvicorn에 적용한다.

**맥락**: iPhone Safari는 HTTPS 없이 `getUserMedia()` (마이크)를 완전 차단한다. 사설 IP에 신뢰 인증서가 필요하다.

**고려한 대안**

| 대안 | 탈락 이유 |
|---|---|
| OpenSSL 자체 서명 인증서 | Safari가 `getUserMedia` 차단 (신뢰 CA 서명 필수) |
| Let's Encrypt | 공인 도메인 필요, 사설 LAN IP 발급 불가 |
| ngrok / Cloudflare Tunnel | 음성 데이터 외부 경유, ADR-001 위반 |
| HTTP 그대로 사용 | Safari 보안 정책상 기술적으로 불가능 |

**트레이드오프**: iPhone 최초 설정 3단계 진입 장벽. LAN IP 변경 시 `setup.sh` 재실행 필요. `cert.pem`, `key.pem`은 `.gitignore` 처리 필요.
