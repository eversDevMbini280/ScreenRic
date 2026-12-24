#!/bin/bash
# Fait d'un dossier contenant ScreenRic-Ubuntu.deb un dépôt apt signé : Packages et InRelease.
set -euo pipefail
cd "$1"
private=$(mktemp -d)
trap 'rm -rf "$private"' EXIT
printf '%s\n' "$SIGNING_GPG" | gpg --homedir "$private" --batch --quiet --import
apt-ftparchive packages ScreenRic-Ubuntu.deb > Packages
apt-ftparchive -o APT::FTPArchive::Release::Origin=ScreenRic -o APT::FTPArchive::Release::Label=ScreenRic \
  -o APT::FTPArchive::Release::Architectures="all amd64 arm64" release . > "$private/Release"
gpg --homedir "$private" --batch --yes --clearsign --output InRelease "$private/Release"
