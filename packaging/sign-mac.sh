#!/bin/bash
# Signe l'application au nom de MUPUNU InformatiX (certificat auto-signé). Prévu pour une machine jetable de GitHub.
set -euo pipefail
app=$1
here=$(cd "$(dirname "$0")" && pwd)
keychain=$RUNNER_TEMP/signature.keychain-db
printf %s "$SIGNING_P12" | base64 -D > "$RUNNER_TEMP/signature.p12"
security create-keychain -p jetable "$keychain"
security unlock-keychain -p jetable "$keychain"
security import "$RUNNER_TEMP/signature.p12" -k "$keychain" -P "$SIGNING_PASSWORD" -T /usr/bin/codesign
rm "$RUNNER_TEMP/signature.p12"
security set-key-partition-list -S apple-tool:,apple: -s -k jetable "$keychain" > /dev/null
security list-keychains -d user -s "$keychain" login.keychain-db
sudo security add-trusted-cert -d -r trustRoot -p codeSign -k /Library/Keychains/System.keychain "$here/certificate.pem"
codesign --force --deep --timestamp=none --sign "MUPUNU InformatiX" "$app"
codesign --verify --deep --strict "$app"
codesign -dvv "$app" 2>&1 | tee "$RUNNER_TEMP/signature.txt"
grep -q "^Authority=MUPUNU InformatiX$" "$RUNNER_TEMP/signature.txt"
