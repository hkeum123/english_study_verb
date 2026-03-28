# Getting Started — 영어 암기 앱

Mac Mini에서 서버를 실행하고 iPhone에서 접속하는 완전 로컬 영어 학습 앱입니다.
인터넷 없이 같은 Wi-Fi 공유기에 연결된 기기끼리만 동작합니다.

---

## 시스템 요구사항

| 항목 | 최소 사양 |
|---|---|
| OS | macOS (Mac Mini 권장) |
| Python | 3.9 이상 |
| 저장공간 | 약 2GB (Whisper small 모델 포함) |
| 네트워크 | Mac과 iPhone이 같은 Wi-Fi에 연결 |
| iPhone | iOS 14.3 이상, Safari 브라우저 |

---

## 설치 과정

### 1단계: 저장소 클론 또는 파일 준비

```bash
cd /path/to/english-study
```

### 2단계: Homebrew 설치 확인

```bash
which brew || /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

### 3단계: setup.sh 실행

모든 의존성 설치, 인증서 생성, 서버 시작을 한 번에 처리합니다.

```bash
bash setup.sh
```

setup.sh가 자동으로 처리하는 항목:
- `ffmpeg` 설치 (오디오 처리)
- Python 가상환경(`.venv`) 생성 및 패키지 설치
- `mkcert` 설치 및 로컬 CA 인증서 생성
- macOS 방화벽에 Python 예외 추가
- uvicorn 서버 시작 (포트 8000, HTTPS)

---

## 환경 설정

### iPhone 최초 1회 설정 (필수)

iPhone에서 마이크를 사용하려면 HTTPS가 필요합니다. setup.sh 실행 후 출력되는 안내를 따라 진행하세요.

**Mac에서 CA 인증서 AirDrop 전송:**

```bash
# setup.sh 실행 후 출력된 CAROOT 경로 확인
mkcert -CAROOT
# 예: /Users/irene/Library/Application Support/mkcert

# Finder로 해당 폴더 열기
open "$(mkcert -CAROOT)"
# rootCA.pem 파일을 iPhone으로 AirDrop 전송
```

**iPhone 설정:**

1. AirDrop으로 받은 `rootCA.pem` 파일 → **설치** 탭하기
2. **설정** → **일반** → **VPN 및 기기 관리** → rootCA 프로파일 → **설치**
3. **설정** → **일반** → **정보** → **인증서 신뢰 설정** → mkcert 항목 **활성화**

> 이 설정은 기기당 최초 1회만 필요합니다.

---

## 첫 실행

### 서버 접속 확인

setup.sh가 성공적으로 실행되면 다음과 같은 메시지가 출력됩니다:

```
Loading Whisper model (small, CPU, int8)…
Whisper model ready.
INFO:     Started server process
INFO:     Uvicorn running on https://0.0.0.0:8000
```

> Whisper 모델 로딩에 약 10~30초 소요됩니다. "Whisper model ready" 메시지 이후에 사용 가능합니다.

### 접속 주소

| 기기 | 주소 |
|---|---|
| Mac | `https://localhost:8000` |
| iPhone | `https://<Mac의 LAN IP>:8000` |

LAN IP 확인 방법:
```bash
ipconfig getifaddr en0   # Wi-Fi
ipconfig getifaddr en1   # 유선 LAN
```

---

## 기본 사용 예제

### 문장 등록하기

1. **📝 등록** 탭 선택
2. **카테고리** — 🎙️ 녹음 버튼을 눌러 카테고리 이름을 한국어로 말하기 (예: "동사 ask")
3. **한국어** — 🎙️ 녹음 버튼을 눌러 한국어 문장 말하기 (예: "나는 그에게 도움을 요청했다")
4. **영어** — 🎙️ 녹음 버튼을 눌러 영어 문장 말하기 (예: "I asked him for help")
5. **💾 저장** 버튼 클릭

> 녹음 후 텍스트가 잘못 인식된 경우 텍스트를 직접 탭해서 수정할 수 있습니다.

### 퀴즈 풀기

1. **🧠 퀴즈** 탭 선택
2. **다음 문제** 버튼 클릭 → 한국어 문장 표시
3. **🎙️ 영어로 말하기** 버튼을 눌러 영어 문장 말하기
4. 녹음 중지 후 자동 채점 (75점 이상 정답)
5. 결과에서 틀린 단어는 빨간색 밑줄로 표시

### 오답 히스토리 확인

- **📊 히스토리** 탭: 많이 틀린 문장 순으로 오답 목록 표시

### 학습 캘린더 확인

- **📅 캘린더** 탭: 활동한 날짜에 파란 원 표시, 날짜 탭하면 입력 문장 수·퀴즈 횟수·평균 점수 확인

---

## 자주 발생하는 문제와 해결 방법

### 서버가 시작되지 않음 — `ModuleNotFoundError`

```
ModuleNotFoundError: No module named 'fastapi'
```

**원인**: 가상환경이 활성화되지 않았거나 패키지가 설치되지 않음

**해결**:
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

### iPhone에서 접속 불가 — `ERR_CONNECTION_REFUSED`

**원인 1**: macOS 방화벽이 외부 접속 차단

**해결**:
```bash
# 방화벽 상태 확인
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate

# Python 허용 추가
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --add $(which python3)
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --unblockapp $(which python3)
```

**원인 2**: 서버가 `127.0.0.1`로만 바인딩됨

**해결**: `--host 0.0.0.0` 옵션으로 시작되었는지 확인 (`setup.sh` 사용 시 자동 처리)

---

### iPhone Safari에서 "연결이 비공개가 아닙니다" 경고

**원인**: mkcert CA 인증서가 iPhone에 설치되지 않았거나 신뢰 설정 누락

**해결**: [iPhone 최초 1회 설정](#iphone-최초-1회-설정-필수) 섹션을 다시 진행

---

### 마이크 접근 실패 — `NotAllowedError`

**원인**: HTTPS가 아닌 환경에서 접속하거나 iPhone 마이크 권한 거부

**해결**:
- `https://` 주소로 접속하고 있는지 확인 (http:// 불가)
- **설정** → **Safari** → **마이크** → 해당 사이트 허용

---

### 음성 인식 결과가 비어 있거나 이상함

**원인 1**: 녹음 시간이 너무 짧음 (1초 미만)

**해결**: 말하기 시작 후 최소 1~2초 뒤에 중지

**원인 2**: 배경 소음이 큼

**해결**: 조용한 환경에서 마이크에 가까이 대고 명확하게 발음

---

### `RuntimeWarning: divide by zero encountered in matmul`

**원인**: 무음 오디오 구간에서 Whisper 내부 연산 오류

**해결**: 이미 `vad_filter=True` 로 처리되어 있어 결과에는 영향 없음. 경고는 무시해도 됩니다.

---

### LAN IP가 변경된 후 iPhone 접속 불가

**원인**: IP 변경으로 기존 TLS 인증서가 무효화됨

**해결**: `setup.sh`를 다시 실행해서 새 IP로 인증서 재생성
```bash
cd backend
rm -f cert.pem key.pem
cd ..
bash setup.sh
```

---

### Whisper 모델 다운로드 안 됨 (오프라인 환경)

**원인**: 첫 실행 시 HuggingFace에서 모델 다운로드 필요

**해결**: 최초 1회는 인터넷 연결 상태에서 `bash setup.sh` 실행. 이후에는 오프라인 사용 가능.

모델 캐시 위치:
```bash
ls ~/.cache/huggingface/hub/
```

---

## 서버 재시작 방법

```bash
# 서버 종료: Ctrl+C

# 재시작 (인증서가 이미 있으면 빠르게 시작)
bash setup.sh
```
