"""Validate the checksummed M3 fix publication locally or over HTTPS."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path, PurePosixPath
import re
from urllib.parse import quote, urlsplit
from urllib.request import urlopen


def digest(data):
    return sha256(data).hexdigest()


def parse_manifest(data):
    entries = {}
    for line in data.decode("utf-8").splitlines():
        checksum, path = line.split("  ", 1)
        relative = PurePosixPath(path)
        if (not re.fullmatch(r"[0-9a-f]{64}", checksum) or relative.is_absolute()
                or ".." in relative.parts or path in entries or relative.as_posix() != path):
            raise ValueError(f"Invalid checksum entry: {line}")
        entries[path] = checksum
    return entries


def download(base, name, expected):
    url = f"{base.rstrip('/')}/{quote(name)}?sha256={expected}"
    with urlopen(url, timeout=15) as response:
        if urlsplit(response.url).netloc != urlsplit(base).netloc:
            raise ValueError(f"Unexpected host redirect for {name}")
        if digest(response.read()) != expected:
            raise ValueError(f"Served digest mismatch for {name}")
    return name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--served", help="Public HTTPS directory to verify after checking the local files")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest = (root / "SHA256SUMS").read_bytes()
    entries = parse_manifest(manifest)
    expected_names = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if expected_names != set(entries) | {"SHA256SUMS"}:
        raise ValueError("File inventory differs from checksum manifest")
    for name, expected in entries.items():
        if digest((root / name).read_bytes()) != expected:
            raise ValueError(f"Local digest mismatch for {name}")
    print(f"Local: {len(entries)} evidence files match SHA256SUMS")
    if args.served:
        if urlsplit(args.served).scheme != "https":
            raise ValueError("Use an HTTPS evidence directory")
        expected = {**entries, "SHA256SUMS": digest(manifest)}
        with ThreadPoolExecutor(max_workers=8) as pool:
            pending = [pool.submit(download, args.served, name, checksum)
                       for name, checksum in expected.items()]
            for result in pending:
                result.result()
        print(f"Served: all {len(expected)} files match local bytes")


if __name__ == "__main__":
    main()
