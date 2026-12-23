import os
import sys
from pathlib import Path


BACKEND_PATH = Path(__file__).resolve().parent
CPU_SITE_PACKAGES = (
    BACKEND_PATH / "venv" / "Lib" / "site-packages"
)

if CPU_SITE_PACKAGES.is_dir():
    sys.path.append(str(CPU_SITE_PACKAGES))

os.environ["LINGUAVOICE_STT_DEVICE"] = "cpu"

from app import app


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
