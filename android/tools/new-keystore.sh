#!/usr/bin/env bash
# 앱 서명 키스토어를 만든다 (한 번만). 비밀번호는 이 자리에서 직접 정하고, 화면에 남기지 않는다.
set -e
cd "$(dirname "$0")/.."
mkdir -p keystore
KS=keystore/posaeng-release.jks

if [ -e "$KS" ]; then
  echo "이미 키스토어가 있습니다: $KS"
  echo "덮어쓰면 이후 업데이트를 올릴 수 없습니다. 그대로 둡니다."
  exit 1
fi

read -r -s -p "키스토어 비밀번호 (8자 이상, 직접 정하세요): " P1; echo
read -r -s -p "한 번 더: " P2; echo
if [ "$P1" != "$P2" ]; then echo "두 번이 다릅니다."; exit 1; fi
if [ ${#P1} -lt 8 ]; then echo "8자 이상으로 정해 주세요."; exit 1; fi

read -r -p "이름(영문, 예: Kim Juhwan): " CN
CN=${CN:-Posaeng}

P="$P1" keytool -genkeypair -v \
  -keystore "$KS" -alias posaeng \
  -storepass:env P -keypass:env P \
  -keyalg RSA -keysize 4096 -validity 10000 \
  -dname "CN=$CN, O=TodayConvenience, C=KR"

echo
echo "만들었습니다: $KS"
echo "★ 이 파일을 잃으면 앱을 업데이트할 수 없습니다. 안전한 곳에 백업하세요."
echo "★ 비밀번호는 피클 앱 금고(Vault)에 POSAENG_KEYSTORE_PASS 로 저장해 두세요."
