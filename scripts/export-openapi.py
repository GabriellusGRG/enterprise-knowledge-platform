"""Write version-controlled copies of the two runtime API contracts."""
import argparse
import json
from pathlib import Path

from ekp.api import app
from ekp.sources import create_source_app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    for name, spec in {"company": app.openapi(), "source": create_source_app().openapi()}.items():
        output = root / "docs" / f"openapi-{name}.json"
        content = json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if args.check:
            if output.read_text() != content:
                raise SystemExit(f"OpenAPI drift: {output.name}")
        else:
            output.write_text(content)


if __name__ == "__main__":
    main()
