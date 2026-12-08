"""Verify the installed service is serving the expected panel and public assets."""

import argparse
import json
import sys
import time
from http.client import HTTPConnection, HTTPException

from panel_http import FONTS, STATIC, STATIC_FILES


def read_response(path: str, limit: int, expected_type: str, port: int) -> bytes:
    connection = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"{path} returned HTTP {response.status}")
        if response.headers.get_content_type() != expected_type:
            raise ValueError(f"{path} returned the wrong content type")
        body = response.read(limit + 1)
        if len(body) > limit:
            raise ValueError(f"{path} exceeded the expected size")
        return body
    finally:
        connection.close()


def verify(assets: dict[str, tuple[bytes, str]], port: int = 8765) -> None:
    session = json.loads(read_response("/api/session", 4096, "application/json", port))
    if not isinstance(session, dict) or not (
        session.get("demo") is False
        and session.get("authenticated") is False
        and isinstance(session.get("features"), dict)
        and session["features"].get("self_update") is True
    ):
        raise ValueError("the panel session API does not match the installation")

    for path, (expected, content_type) in assets.items():
        if read_response(path, len(expected), content_type, port) != expected:
            raise ValueError(f"the served asset differs from the release: {path}")


def expected_assets() -> dict[str, tuple[bytes, str]]:
    assets = {
        path: ((STATIC / filename).read_bytes(), media_type.split(";", 1)[0])
        for path, (filename, media_type) in STATIC_FILES.items()
    }
    for path in FONTS:
        assets[path] = ((STATIC / path.lstrip("/")).read_bytes(), "font/woff2")
    return assets


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-only",
        action="store_true",
        help="check the release before installation",
    )
    args = parser.parse_args()
    assets = expected_assets()
    if args.source_only:
        for module in STATIC.parent.glob("*.py"):
            compile(module.read_bytes(), str(module), "exec")
        return
    for attempt in range(10):
        try:
            verify(assets)
            return
        except (OSError, HTTPException, ValueError) as error:
            if attempt == 9:
                sys.exit(
                    f"Panel verification failed: {error}. See journalctl -u paqetpanel.service -n 30."
                )
            time.sleep(1)


if __name__ == "__main__":
    main()
