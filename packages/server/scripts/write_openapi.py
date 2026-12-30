"""Write the OpenAPI description of the server to ``openapi.json``.

The web interface generates its types from that file. A test compares it
with the code. Run this script after a change to the API:

    uv run python packages/server/scripts/write_openapi.py
"""

from __future__ import annotations

import json
from pathlib import Path

from benethos_officina_server.web.app import describe

FILE = Path(__file__).resolve().parent.parent / "openapi.json"

if __name__ == "__main__":
    text = json.dumps(describe(), indent=2, ensure_ascii=False)
    FILE.write_text(text + "\n", encoding="utf-8", newline="\n")
