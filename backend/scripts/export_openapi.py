"""Write the API's OpenAPI schema to frontend/src/api/openapi.json.

The frontend generates its TypeScript types from this file (`npm run gen:api`),
so API types are never written by hand.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from wardrobe_lab.main import create_app

OUT = Path(__file__).resolve().parents[2] / "frontend" / "src" / "api" / "openapi.json"


def main() -> int:
    schema = create_app().openapi()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
