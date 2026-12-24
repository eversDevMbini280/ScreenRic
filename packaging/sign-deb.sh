#!/bin/bash
# Signe le paquet Ubuntu au nom de MUPUNU InformatiX, puis vérifie avec la seule clé publique.
set -euo pipefail
deb=$1
here=$(cd "$(dirname "$0")" && pwd)
private=$(mktemp -d) public=$(mktemp -d)
trap 'rm -rf "$private" "$public"' EXIT
printf '%s\n' "$SIGNING_GPG" | gpg --homedir "$private" --batch --quiet --import
gpg --homedir "$private" --batch --yes --armor --detach-sign --output "$deb.asc" "$deb"
gpg --homedir "$public" --batch --quiet --import "$here/ubuntu-key.asc"
gpg --homedir "$public" --batch --status-fd 1 --verify "$deb.asc" "$deb" | grep "GOODSIG .* MUPUNU InformatiX"
