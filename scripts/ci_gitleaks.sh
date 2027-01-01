#!/usr/bin/env bash
# Download pinned gitleaks 8.30.1, verify SHA256, then scan the working tree
# and git history. Secrets are never printed: --redact is mandatory.
set -euo pipefail

GITLEAKS_VERSION="8.30.1"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG="${ROOT}/.gitleaks.toml"
TMP_BASE="${RUNNER_TEMP:-${TMPDIR:-/tmp}}"
WORKDIR="$(mktemp -d "${TMP_BASE%/}/gitleaks.${GITLEAKS_VERSION}.XXXXXX")"

cleanup() {
  rm -rf "${WORKDIR}"
}
trap cleanup EXIT

die() {
  echo "gitleaks gate: $*" >&2
  exit 1
}

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

need_cmd curl
need_cmd tar
need_cmd sha256sum
need_cmd uname

[[ -f "${CONFIG}" ]] || die "missing config: ${CONFIG}"

ARCH="$(uname -m)"
case "${ARCH}" in
  x86_64|amd64)
    ASSET="linux_x64"
    EXPECTED_SHA256="551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"
    ;;
  aarch64|arm64)
    ASSET="linux_arm64"
    EXPECTED_SHA256="e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080"
    ;;
  *)
    die "unsupported architecture: ${ARCH}"
    ;;
esac

ARCHIVE="gitleaks_${GITLEAKS_VERSION}_${ASSET}.tar.gz"
URL="https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/${ARCHIVE}"
ARCHIVE_PATH="${WORKDIR}/${ARCHIVE}"

echo "gitleaks gate: downloading ${ARCHIVE}"
curl -fsSL --retry 3 --retry-delay 2 -o "${ARCHIVE_PATH}" "${URL}"

ACTUAL_SHA256="$(sha256sum "${ARCHIVE_PATH}" | awk '{print $1}')"
if [[ "${ACTUAL_SHA256}" != "${EXPECTED_SHA256}" ]]; then
  die "SHA256 mismatch for ${ARCHIVE}"
fi

tar -xzf "${ARCHIVE_PATH}" -C "${WORKDIR}" gitleaks
BIN="${WORKDIR}/gitleaks"
chmod +x "${BIN}"

VERSION_OUT="$("${BIN}" version 2>/dev/null || true)"
[[ "${VERSION_OUT}" == *"${GITLEAKS_VERSION}"* ]] || die "unexpected gitleaks version"

run_scan() {
  local label="$1"
  shift
  echo "gitleaks gate: scanning ${label}"
  # --redact keeps secret values out of logs; --exit-code 1 fails the job.
  if ! "${BIN}" detect \
      --source "${ROOT}" \
      --config "${CONFIG}" \
      --redact \
      --exit-code 1 \
      --no-banner \
      --no-color \
      "$@"; then
    die "${label} scan found leaks or failed"
  fi
}

# Working tree (uncommitted + checked-out files), then full git history.
run_scan "working tree" --no-git
run_scan "git history"

echo "gitleaks gate: working tree and git history are clean"
