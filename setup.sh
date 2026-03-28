#!/bin/bash
# Mac Mini 로컬 실행 설정 스크립트

set -e

echo "=== 영어 암기 서비스 설정 ==="

# 1. Check Python 3
if ! command -v python3 &>/dev/null; then
  echo "Python3가 필요합니다. brew install python3 실행 후 다시 시도하세요."
  exit 1
fi

# 2. Check/install ffmpeg
if ! command -v ffmpeg &>/dev/null; then
  echo "ffmpeg 설치 중..."
  brew install ffmpeg
fi

# 3. Install Python packages in virtualenv
cd "$(dirname "$0")/backend"
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt

# 4. Get LAN IP
LAN_IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo "")
if [ -z "$LAN_IP" ]; then
  echo "❌ LAN IP를 찾을 수 없습니다. Wi-Fi 연결을 확인하세요."
  exit 1
fi

# 5. Check macOS firewall
FW_STATE=$(sudo /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate 2>/dev/null || echo "")
if echo "$FW_STATE" | grep -q "enabled"; then
  echo "⚠️  macOS 방화벽이 활성화되어 있습니다. iPhone 접속을 허용합니다..."
  sudo /usr/libexec/ApplicationFirewall/socketfilterfw --add "$(which python3)" 2>/dev/null || true
  sudo /usr/libexec/ApplicationFirewall/socketfilterfw --unblockapp "$(which python3)" 2>/dev/null || true
fi

# 6. Generate mkcert certificate (iPhone-trusted HTTPS)
if ! command -v mkcert &>/dev/null; then
  echo "mkcert 설치 중 (iPhone 신뢰 인증서 생성 도구)..."
  brew install mkcert
fi

# Install local CA (once per machine)
mkcert -install

# Generate cert for LAN IP (regenerate if not mkcert-signed)
if [ ! -f cert.pem ] || [ ! -f key.pem ] || ! openssl x509 -in cert.pem -issuer -noout 2>/dev/null | grep -q "mkcert"; then
  echo "인증서 생성 중 (${LAN_IP})..."
  mkcert -cert-file cert.pem -key-file key.pem "${LAN_IP}" localhost 127.0.0.1
fi

# 7. Print iPhone setup instructions
CAROOT=$(mkcert -CAROOT)
echo ""
echo "════════════════════════════════════"
echo " iPhone 최초 1회 설정 (아직 안 했다면)"
echo "════════════════════════════════════"
echo " 1. Mac에서 AirDrop으로 CA 인증서 전송:"
echo "    open '${CAROOT}/rootCA.pem'"
echo "    → iPhone으로 AirDrop"
echo ""
echo " 2. iPhone: 설정 → 일반 → VPN 및 기기 관리"
echo "    → rootCA 프로파일 설치"
echo ""
echo " 3. iPhone: 설정 → 일반 → 정보 → 인증서 신뢰 설정"
echo "    → mkcert 항목 활성화"
echo "════════════════════════════════════"
echo ""
echo "=== 서버 시작 ==="
echo "Mac Mini: https://localhost:8000"
echo "iPhone:   https://${LAN_IP}:8000"
echo ""

# 8. Start server
.venv/bin/uvicorn main:app \
  --host 0.0.0.0 \
  --port 8000 \
  --ssl-keyfile key.pem \
  --ssl-certfile cert.pem
