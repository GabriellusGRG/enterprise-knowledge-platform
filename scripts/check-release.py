"""Check the public footprint, known private markers and embedded synthetic originals."""

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import zlib
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
TEXT = {".md", ".py", ".js", ".cjs", ".json", ".sh", ".css", ".html", ".toml", ".yaml", ".yml", ".sql", ".lock", ".txt"}
PATHS = {".dockerignore", ".gitignore", ".github", ".github/workflows"}
PAGES = {
    "index.html", "assets/app.js", "assets/styles.css",
    "assets/fixture-base.json", "assets/fixture-updated.json",
    "ATTRIBUTION.txt", "LICENSE-MIT.txt", "LICENSE-CC-BY-4.0.txt",
}
INVENTORY = "versionable-files.txt"
SKIP = {".git", ".venv", "__pycache__", "node_modules", ".pytest_cache", "test-results", "playwright-report", "backups"}
PRIVATE = [
    re.compile(r"\b(?:tailscale|homelab|reactive resume|smb|data server)\b", re.I),
    re.compile(r"/(?:Users|Volumes|mnt|home)/", re.I),
    re.compile(r"\.home" + r"\.arpa\b|\.ts" + r"\.net\b|\b100\.64\.\d{1,3}\.\d{1,3}\b", re.I),
    re.compile(r"\b(?:192\.168\.\d{1,3}|10\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2[0-9]|3[01])\.\d{1,3})\.\d{1,3}\b"),
    re.compile(r"[\w.+-]+@[\w.-]+\.(?:com|org|net|it)\b", re.I),
]


def check_png(path):
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid PNG")
    offset = 8
    while offset < len(data):
        size, kind = struct.unpack(">I4s", data[offset:offset + 8])
        if kind not in {b"IHDR", b"IDAT", b"IEND", b"sRGB", b"gAMA", b"cHRM", b"pHYs"}:
            raise ValueError("Unexpected PNG metadata")
        end = offset + 8 + size
        expected = struct.unpack(">I", data[end:end + 4])[0]
        if zlib.crc32(data[offset + 4:end]) != expected:
            raise ValueError("PNG chunk checksum mismatch")
        offset = end + 4
        if kind == b"IEND":
            if offset != len(data):
                raise ValueError("Trailing bytes in PNG")
            return
    raise ValueError("Incomplete PNG")


def inspect_fixtures():
    for phase, versions in (("base", 34), ("updated", 36)):
        fixture = json.loads((ROOT / "demo" / "assets" / f"fixture-{phase}.json").read_text())
        if fixture["seed"] != 48175 or fixture["overview"]["searchable_versions"] != versions:
            raise ValueError("Unexpected public dataset")
        for row in fixture["documents"]:
            item = str(row["version_id"])
            blob = base64.b64decode(fixture["originals"][item], validate=True)
            if hashlib.sha256(blob).hexdigest() != row["sha256"] or len(blob) != row["byte_count"]:
                raise ValueError("Public original failed integrity verification")
            if any(pattern.search(blob.decode("latin1")) for pattern in PRIVATE):
                raise ValueError("Potential private reference in a fixture original")
            if row["format"] == "pdf" and any(marker in blob for marker in (
                b"/Author", b"/Creator", b"/Producer", b"/Metadata", b"/EmbeddedFile", b"/JavaScript",
            )):
                raise ValueError("Unexpected generated PDF metadata or active content")
            for source in fixture["documentSources"][item]:
                if source["sha256"] != row["sha256"]:
                    raise ValueError("Public provenance digest differs from the document")
        # Only application projections belong in the fixture envelope.
        if set(fixture) != {"seed", "overview", "customers", "assets", "sites", "work_orders", "documents", "jobs",
                            "review", "audit", "customerDetails", "assetDetails", "orderDetails", "documentSources",
                            "originals"}:
            raise ValueError("Unexpected fixture field")


def check_index(paths):
    listing = subprocess.check_output(["git", "ls-files", "--stage", "-z"], cwd=ROOT).decode()
    staged = set()
    for entry in filter(None, listing.split("\0")):
        metadata, name = entry.split("\t", 1)
        mode, _, stage = metadata.split()
        if mode not in {"100644", "100755"} or stage != "0":
            raise ValueError(f"Unexpected Git index entry: {name}")
        staged.add(name)
    match_files(paths, staged, "Git index")
    if subprocess.run(["git", "diff", "--quiet", "--"], cwd=ROOT).returncode:
        raise ValueError("Tracked working files differ from the Git index")


def match_files(expected, actual, source):
    if expected != actual:
        raise ValueError(f"{source}: missing {sorted(expected - actual)}; unexpected {sorted(actual - expected)}")


def headings(doc):
    for title in re.findall(r"^#{1,6} (.+)$", doc.read_text(encoding="utf-8"), re.M):
        yield re.sub(r"[^\w -]", "", title.strip().lower()).replace(" ", "-")


def verify_links(paths):
    count = 0
    for name in sorted(paths):
        doc = ROOT / name
        if doc.suffix != ".md":
            continue
        for value in re.findall(r"\]\(([^\s()<>]+)\)", doc.read_text(encoding="utf-8")):
            url = urlsplit(value)
            if url.scheme or url.netloc:
                continue
            target = (doc.parent / unquote(url.path)).resolve() if url.path else doc
            if not target.is_relative_to(ROOT):
                raise ValueError(f"Link escapes the public tree in {name}: {value}")
            relative = target.relative_to(ROOT).as_posix()
            directory = any(item.startswith(relative + "/") for item in paths)
            if relative not in paths and not directory:
                raise ValueError(f"Link target is absent from the inventory in {name}: {value}")
            if url.fragment and target.suffix == ".md" and unquote(url.fragment) not in headings(target):
                raise ValueError(f"Markdown fragment not found in {name}: {value}")
            count += 1
    return count


class StaticEntry(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = set()
        self.static = False

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "html":
            self.static = attrs.get("data-mode") == "static"
        for key in ("src", "href"):
            value = attrs.get(key)
            if value and not value.startswith("#"):
                if not value.startswith("./assets/") and value != "./ATTRIBUTION.txt":
                    raise ValueError(f"Non-relative static entry dependency: {value}")
                self.assets.add(value[2:])


def verify_pages(paths, output):
    candidates = {name.removeprefix("demo/") for name in paths if name.startswith("demo/")}
    match_files(PAGES, candidates, "Pages source")
    entry = StaticEntry()
    entry.feed((ROOT / "demo/index.html").read_text(encoding="utf-8"))
    if not entry.static or entry.assets != {"assets/app.js", "assets/styles.css", "ATTRIBUTION.txt"}:
        raise ValueError("Unexpected Pages entry point")
    if (ROOT / "LICENSE").read_bytes() != (ROOT / "demo/LICENSE-MIT.txt").read_bytes():
        raise ValueError("Root and Pages MIT texts differ")
    if output is not None:
        output = output.resolve()
        if output.is_relative_to(ROOT):
            raise ValueError("Use a staging directory outside the public tree")
        output.mkdir()
        for name in sorted(PAGES):
            dst = output / name
            dst.parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / "demo" / name, dst)
    return len(PAGES)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", action="store_true", help="Require the Git index to match the release inventory")
    parser.add_argument("--pages", type=Path, help="Write only validated static demo files to a new directory")
    args = parser.parse_args()
    totals = {"source": 0, "screenshots": 0, "filesystem_artifacts_ignored": 0}
    paths = set()
    for directory, names, files in os.walk(ROOT):
        base = Path(directory)
        for name in names[:]:
            if (base / name).is_symlink():
                raise ValueError("Unexpected symbolic link")
            if name in SKIP:
                names.remove(name)
            elif name.startswith(".") and (base / name).relative_to(ROOT).as_posix() not in PATHS:
                raise ValueError(f"Unexpected hidden directory: {name}")
        for name in files:
            path = base / name
            relative = path.relative_to(ROOT).as_posix()
            if name == ".DS_Store" or name.startswith("._"):
                totals["filesystem_artifacts_ignored"] += 1
                continue
            if path.is_symlink() or (name.startswith(".") and relative not in PATHS):
                raise ValueError(f"Unexpected file: {relative}")
            paths.add(relative)
            if path.suffix == ".png" and relative.startswith("docs/screenshots/"):
                check_png(path)
                totals["screenshots"] += 1
            elif path.suffix in TEXT or name in {"Dockerfile", "LICENSE"} or relative in PATHS:
                if path != Path(__file__) and any(pattern.search(path.read_text(encoding="utf-8")) for pattern in PRIVATE):
                    raise ValueError(f"Potential private reference in {relative}")
                totals["source"] += 1
            else:
                raise ValueError(f"Unexpected artifact: {relative}")
    entries = (ROOT / INVENTORY).read_text(encoding="utf-8").splitlines()
    if sorted(set(entries)) != entries or INVENTORY not in entries:
        raise ValueError("Release inventory must be sorted, unique and self-inclusive")
    match_files(set(entries), paths, "Working tree")
    if args.index:
        check_index(paths)
    inspect_fixtures()
    totals["links"] = verify_links(paths)
    totals["pages_files"] = verify_pages(paths, args.pages)
    totals["versionable_files"] = len(paths)
    print(json.dumps(totals, sort_keys=True))


if __name__ == "__main__":
    main()
