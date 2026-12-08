"""源码方式启动图形界面：python run_gui.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gui.app import run  # noqa: E402

if __name__ == "__main__":
    config = sys.argv[1] if len(sys.argv) > 1 else "config.yml"
    raise SystemExit(run(config))