"""Export the FastAPI OpenAPI schema to openapi.json."""

import json
from pathlib import Path

from app.main import app


def main() -> None:
    schema = app.openapi()
    output_path = Path("openapi.json")
    output_path.write_text(json.dumps(schema, indent=2), encoding="utf-8")
    print(f"Wrote {output_path} ({len(schema.get('paths', {}))} paths).")


if __name__ == "__main__":
    main()
