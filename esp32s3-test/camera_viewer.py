"""Compatibility entry point. Prefer ./run-local.sh viewer or python -m host.viewer."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from host.viewer.app import PAGE, main, serial

if __name__ == '__main__':
    main()
