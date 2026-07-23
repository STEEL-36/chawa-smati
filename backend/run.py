"""Run API server: python -m backend.run"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import uvicorn

from backend.app.main import create_api_app


def main() -> None:
    port = int(os.getenv("API_PORT", os.getenv("PORT", "8000")))
    host = os.getenv("HOST", "0.0.0.0")
    app = create_api_app()
    print(f"TibaERP API: http://127.0.0.1:{port}/api/docs")
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
