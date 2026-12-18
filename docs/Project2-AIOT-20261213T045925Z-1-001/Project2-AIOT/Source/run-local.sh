#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

service=${1:-}
if [[ "$service" != firmware && ( ! -f .env || ! -x .venv/bin/python ) ]]; then
    echo 'Create .env and install the root .venv first; see README.md.' >&2
    exit 1
fi
if [[ -f .env ]]; then
    set -a
    source .env
    set +a
fi

if [[ $# -gt 0 ]]; then shift; fi
case "$service" in
    api) exec .venv/bin/python -m host.api "$@" ;;
    web) exec .venv/bin/python -m host.web "$@" ;;
    viewer) exec .venv/bin/python -m host.viewer "$@" ;;
    manage) exec .venv/bin/python web/manage.py "$@" ;;
    retention) exec .venv/bin/python web/manage.py expire_images --watch "$@" ;;
    firmware)
        if [[ ! -f .tools/esp-idf/export.sh ]]; then
            echo 'Install the local ESP-IDF tools first; see README.md.' >&2
            exit 1
        fi
        export IDF_TOOLS_PATH="$PWD/.tools/espressif"
        # Match the installed IDF environment, which may use a different Python than the host.
        idf_envs=("$IDF_TOOLS_PATH"/python_env/idf6.1_py*_env)
        if [[ -z "${IDF_PYTHON_ENV_PATH:-}" && ${#idf_envs[@]} -eq 1 && -x "${idf_envs[0]}/bin/python" ]]; then
            export IDF_PYTHON_ENV_PATH="${idf_envs[0]}"
        fi
        set +u
        if [[ -n "${IDF_PYTHON_ENV_PATH:-}" && -f "$IDF_PYTHON_ENV_PATH/bin/activate" ]]; then
            source "$IDF_PYTHON_ENV_PATH/bin/activate"
        fi
        source .tools/esp-idf/export.sh
        set -u
        cd esp32s3-firmware
        exec idf.py "$@"
        ;;
    *) echo 'Usage: ./run-local.sh {api|web|viewer|manage|retention|firmware} [arguments...]' >&2; exit 2 ;;
esac
