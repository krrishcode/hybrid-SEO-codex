#!/usr/bin/env bash
set -euo pipefail

resolve_python() {
    if command -v python3 >/dev/null 2>&1; then
        printf '%s\n' "python3"
        return
    fi
    if command -v python >/dev/null 2>&1; then
        printf '%s\n' "python"
        return
    fi
    return 1
}

is_truthy() {
    case "${1:-}" in
        1|true|TRUE|yes|YES|on|ON) return 0 ;;
        *) return 1 ;;
    esac
}

make_temp_dir() {
    local temp_dir
    if temp_dir="$(mktemp -d 2>/dev/null)"; then
        printf '%s\n' "${temp_dir}"
        return 0
    fi
    if temp_dir="$(mktemp -d "${TMPDIR:-/tmp}/codex-seo.XXXXXX" 2>/dev/null)"; then
        printf '%s\n' "${temp_dir}"
        return 0
    fi
    if temp_dir="$(mktemp -d -t codex-seo 2>/dev/null)"; then
        printf '%s\n' "${temp_dir}"
        return 0
    fi
    return 1
}

print_bootstrap_diagnostics() {
    local payload="${1:-}"
    [ -n "${payload}" ] || return 0
    printf '%s' "${payload}" | "${PYTHON_BIN}" -c '
import json
import sys

try:
    payload = json.load(sys.stdin)
except Exception:
    sys.exit(0)

notes = payload.get("verification", {}).get("notes", [])
for note in notes[:5]:
    print(f"[ERROR] {note}")

for step in payload.get("steps", []):
    if step.get("required") and not step.get("ok"):
        group = step.get("group") or "unknown"
        print(f"[ERROR] Failed bootstrap step: {group}.")
        lines = (step.get("stderr") or step.get("stdout") or "").strip().splitlines()
        if lines:
            print(f"[ERROR] {lines[-1][:1000]}")
        break
'
}

print_bootstrap_log_tail() {
    local log_file="${1:-}"
    [ -f "${log_file}" ] || return 0
    echo "[ERROR] Bootstrap output tail:"
    tail -n 25 "${log_file}" | sed 's/^/[ERROR] /'
}

main() {
    CODEX_ROOT="${CODEX_HOME:-${HOME}/.codex}"
    SKILLS_ROOT="${CODEX_ROOT}/skills"
    AGENT_DIR="${CODEX_ROOT}/agents"
    SKILL_DIR="${SKILLS_ROOT}/seo"
    REPO_URL="${CODEX_SEO_REPO:-https://github.com/AgriciDaniel/codex-seo}"
    REPO_REF="${CODEX_SEO_REF:-v1.9.6-codex.5}"
    PYTHON_BIN="$(resolve_python)" || { echo "[ERROR] Python 3 is required but not installed."; exit 1; }
    SUITE_SKILL_DIRS=(
        seo
        seo-audit
        seo-backlinks
        seo-cluster
        seo-competitor-pages
        seo-content
        seo-content-brief
        seo-dataforseo
        seo-drift
        seo-ecommerce
        seo-flow
        seo-firecrawl
        seo-geo
        seo-google
        seo-hreflang
        seo-image-gen
        seo-images
        seo-local
        seo-maps
        seo-page
        seo-performance
        seo-plan
        seo-programmatic
        seo-refuter
        seo-schema
        seo-sitemap
        seo-sxo
        seo-technical
        seo-visual
    )

    echo "========================================"
    echo "  Codex SEO - Installer"
    echo "  Codex Skill Suite"
    echo "========================================"
    echo ""

    command -v git >/dev/null 2>&1 || { echo "[ERROR] Git is required but not installed."; exit 1; }

    PYTHON_VERSION="$("${PYTHON_BIN}" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
    PYTHON_OK="$("${PYTHON_BIN}" -c 'import sys; print(1 if sys.version_info >= (3, 10) else 0)')"
    if [ "${PYTHON_OK}" = "0" ]; then
        echo "[ERROR] Python 3.10+ is required but ${PYTHON_VERSION} was found."
        exit 1
    fi
    echo "[OK] Python ${PYTHON_VERSION} detected"

    mkdir -p "${SKILLS_ROOT}" "${AGENT_DIR}"

    TEMP_DIR="$(make_temp_dir)" || { echo "[ERROR] Unable to create a temporary directory."; exit 1; }
    DEPLOYED=0
    INSTALL_COMPLETE=0
    cleanup() {
        local exit_code=$?
        if [ "${DEPLOYED}" = "1" ] && [ "${INSTALL_COMPLETE}" != "1" ] && [ -f "${SKILL_DIR}/scripts/install_manager.py" ]; then
            echo "[WARN] Installation did not complete; restoring the previous managed state."
            "${PYTHON_BIN}" "${SKILL_DIR}/scripts/install_manager.py" rollback --codex-root "${CODEX_ROOT}" --json >/dev/null 2>&1 ||
                "${PYTHON_BIN}" "${SKILL_DIR}/scripts/install_manager.py" uninstall --codex-root "${CODEX_ROOT}" --json >/dev/null 2>&1 ||
                true
        fi
        rm -rf "${TEMP_DIR}"
        return "${exit_code}"
    }
    trap cleanup EXIT

    echo "[INFO] Downloading Codex SEO (${REPO_REF})..."
    if ! git clone --depth 1 --branch "${REPO_REF}" "${REPO_URL}" "${TEMP_DIR}/codex-seo" 2>/dev/null; then
        echo "[ERROR] Unable to download ref ${REPO_REF}. Confirm the branch/tag exists and your Git credentials can access ${REPO_URL}."
        exit 1
    fi

    INSTALLED_COMMIT="$(git -C "${TEMP_DIR}/codex-seo" rev-parse HEAD)"

    echo "[INFO] Installing transactionally with file-integrity tracking..."
    INSTALL_MANAGER="${TEMP_DIR}/codex-seo/scripts/install_manager.py"
    INSTALL_JSON_FILE="${TEMP_DIR}/install-result.json"
    if [ ! -f "${INSTALL_MANAGER}" ]; then
        echo "[ERROR] Transactional install manager is missing from the selected release."
        exit 1
    fi
    if ! "${PYTHON_BIN}" "${INSTALL_MANAGER}" install \
        --source "${TEMP_DIR}/codex-seo" \
        --codex-root "${CODEX_ROOT}" \
        --json-output "${INSTALL_JSON_FILE}"; then
        echo "[ERROR] Transactional deployment failed; the previous install was restored."
        exit 1
    fi
    DEPLOYED=1

    BOOTSTRAP_SCRIPT="${SKILL_DIR}/scripts/bootstrap_environment.py"
    if [ ! -f "${BOOTSTRAP_SCRIPT}" ]; then
        echo "[ERROR] Bootstrap script was not installed to ${BOOTSTRAP_SCRIPT}."
        exit 1
    fi

    echo "[INFO] Bootstrapping Python runtime..."
    BOOTSTRAP_JSON_FILE="${TEMP_DIR}/bootstrap-result.json"
    BOOTSTRAP_LOG_FILE="${TEMP_DIR}/bootstrap-output.log"
    BOOTSTRAP_ARGS=(
        "${BOOTSTRAP_SCRIPT}"
        "--venv" "${SKILL_DIR}/.venv"
        "--json"
        "--json-output" "${BOOTSTRAP_JSON_FILE}"
    )
    if is_truthy "${CODEX_SEO_SKIP_PLAYWRIGHT_BROWSER:-}"; then
        BOOTSTRAP_ARGS+=("--skip-playwright-browser")
    fi
    if is_truthy "${CODEX_SEO_PLAYWRIGHT_WITH_DEPS:-}"; then
        BOOTSTRAP_ARGS+=("--with-deps")
    fi

    if ! "${PYTHON_BIN}" "${BOOTSTRAP_ARGS[@]}" >"${BOOTSTRAP_LOG_FILE}" 2>&1; then
        echo "[ERROR] Codex SEO runtime bootstrap failed."
        if [ -s "${BOOTSTRAP_JSON_FILE}" ]; then
            BOOTSTRAP_JSON="$(<"${BOOTSTRAP_JSON_FILE}")"
            print_bootstrap_diagnostics "${BOOTSTRAP_JSON:-}"
        else
            print_bootstrap_log_tail "${BOOTSTRAP_LOG_FILE}"
        fi
        exit 1
    fi

    if [ ! -s "${BOOTSTRAP_JSON_FILE}" ]; then
        echo "[ERROR] Bootstrap script did not produce JSON output."
        print_bootstrap_log_tail "${BOOTSTRAP_LOG_FILE}"
        exit 1
    fi
    BOOTSTRAP_JSON="$(<"${BOOTSTRAP_JSON_FILE}")"

    BOOTSTRAP_OK="$(printf '%s' "${BOOTSTRAP_JSON}" | "${PYTHON_BIN}" -c 'import json, sys; print("1" if json.load(sys.stdin).get("ok") else "0")')" || {
        echo "[ERROR] Bootstrap script produced invalid JSON output."
        print_bootstrap_log_tail "${BOOTSTRAP_LOG_FILE}"
        exit 1
    }
    if [ "${BOOTSTRAP_OK}" != "1" ]; then
        echo "[ERROR] Codex SEO runtime bootstrap reported an invalid state."
        print_bootstrap_diagnostics "${BOOTSTRAP_JSON:-}"
        exit 1
    fi
    INSTALL_COMPLETE=1

    FULL_READY="$(printf '%s' "${BOOTSTRAP_JSON}" | "${PYTHON_BIN}" -c 'import json, sys; print("1" if json.load(sys.stdin).get("full_ready") else "0")')"
    OPTIONAL_FAILED_GROUPS="$(printf '%s' "${BOOTSTRAP_JSON}" | "${PYTHON_BIN}" -c 'import json, sys; print(", ".join(json.load(sys.stdin).get("optional_failed_groups", [])))')"
    VENV_PYTHON="$(printf '%s' "${BOOTSTRAP_JSON}" | "${PYTHON_BIN}" -c 'import json, sys; print(json.load(sys.stdin).get("python", ""))')"
    if [ "${FULL_READY}" != "1" ] || [ -n "${OPTIONAL_FAILED_GROUPS}" ]; then
        echo "[WARN] Core SEO workflows are ready, but one or more extended capabilities are limited. Run the verifier below for details."
    fi
    if [ -n "${OPTIONAL_FAILED_GROUPS}" ]; then
        echo "[WARN] Optional bootstrap groups failed: ${OPTIONAL_FAILED_GROUPS}"
    fi

    echo ""
    echo "[OK] Codex SEO installed successfully!"
    echo ""
    echo "Commit: ${INSTALLED_COMMIT}"
    echo "Installed to: ${SKILL_DIR}"
    echo "Agents installed to: ${AGENT_DIR}"
    echo "Python runtime: ${VENV_PYTHON}"
    echo ""
    echo "Next steps:"
    echo "  1. Restart Codex CLI if it is already running"
    echo "  2. Verify the runtime: ${VENV_PYTHON} ${SKILL_DIR}/scripts/verify_environment.py"
    echo "  3. Ask Codex to use the SEO skill for an audit or content task"
    echo ""
}

main "$@"
