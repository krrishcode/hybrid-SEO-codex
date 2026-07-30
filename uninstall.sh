#!/usr/bin/env bash
set -euo pipefail

main() {
    CODEX_ROOT="${CODEX_HOME:-${HOME}/.codex}"
    SKILLS_ROOT="${CODEX_ROOT}/skills"
    echo "[INFO] Uninstalling Codex SEO..."

    if [ -f "${SKILLS_ROOT}/seo/scripts/install_manager.py" ] &&
       [ -f "${CODEX_ROOT}/.codex-seo/install-manifest.json" ]; then
        PYTHON_BIN="$(command -v python3 || command -v python || true)"
        [ -n "${PYTHON_BIN}" ] || { echo "[ERROR] Python 3 is required for a manifest-safe uninstall."; exit 1; }
        "${PYTHON_BIN}" "${SKILLS_ROOT}/seo/scripts/install_manager.py" uninstall \
            --codex-root "${CODEX_ROOT}" --json
        echo "[OK] Codex SEO uninstalled; user-owned files and rollback backups were preserved."
        return
    fi

    echo "[WARN] Legacy install detected; removing only the historical fixed target list."
    rm -rf "${SKILLS_ROOT}/seo"

    for skill in seo-audit seo-backlinks seo-cluster seo-competitor-pages seo-content seo-content-brief seo-dataforseo seo-drift seo-ecommerce seo-flow seo-firecrawl seo-geo seo-google seo-hreflang seo-image-gen seo-images seo-local seo-maps seo-page seo-performance seo-plan seo-programmatic seo-refuter seo-schema seo-sitemap seo-sxo seo-technical seo-visual; do
        rm -rf "${SKILLS_ROOT}/${skill}"
    done

    for agent in seo-backlinks seo-cluster seo-competitor-pages seo-content seo-content-brief seo-dataforseo seo-drift seo-ecommerce seo-flow seo-firecrawl seo-geo seo-google seo-hreflang seo-image-gen seo-images seo-local seo-maps seo-performance seo-plan seo-programmatic seo-refuter seo-schema seo-sitemap seo-sxo seo-technical seo-visual; do
        rm -f "${CODEX_ROOT}/agents/${agent}.toml"
        rm -f "${CODEX_ROOT}/agents/${agent}.md"
    done

    echo "[OK] Codex SEO uninstalled."
}

main "$@"
