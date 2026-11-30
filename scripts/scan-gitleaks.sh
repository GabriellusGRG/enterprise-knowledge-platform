#!/bin/sh
set -eu
root=${1:-.}
version=8.30.1
case "$(uname -s)/$(uname -m)" in
  Linux/x86_64) platform=linux_x64 ;;
  Linux/aarch64) platform=linux_arm64 ;;
  Darwin/arm64) platform=darwin_arm64 ;;
  Darwin/x86_64) platform=darwin_x64 ;;
  *) printf '%s\n' 'Unsupported Gitleaks platform' >&2; exit 1 ;;
esac
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
file="gitleaks_${version}_$platform.tar.gz"
base="https://github.com/gitleaks/gitleaks/releases/download/v$version"
curl -fsSL "$base/$file" -o "$scratch/$file"
curl -fsSL "$base/gitleaks_${version}_checksums.txt" -o "$scratch/checksums"
(
  cd "$scratch"
  awk -v file="$file" '$2 == file' checksums > selected
  test -s selected
  if command -v sha256sum >/dev/null 2>&1; then sha256sum -c selected; else shasum -a 256 -c selected; fi
  tar -xzf "$file" gitleaks
)
"$scratch/gitleaks" dir --no-banner --redact=100 "$root"
if git -C "$root" rev-parse --verify HEAD >/dev/null 2>&1; then
  "$scratch/gitleaks" git --no-banner --redact=100 --log-opts='--all' "$root"
fi
if git -C "$root" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
  && ! git -C "$root" diff --cached --quiet; then
  "$scratch/gitleaks" git --no-banner --redact=100 --staged "$root"
fi
