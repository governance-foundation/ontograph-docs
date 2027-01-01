"""Replace a workstation path in a text-only evidence bundle and record both digests."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import tarfile


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("published", type=Path)
    parser.add_argument("custody", type=Path)
    parser.add_argument("--workspace", required=True)
    args = parser.parse_args()
    original = args.original.read_bytes()
    rows = {}
    rewritten = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(original), mode="r:gz") as source:
        with gzip.GzipFile(fileobj=rewritten, mode="wb", filename="", mtime=0) as zipped:
            with tarfile.open(fileobj=zipped, mode="w") as published:
                for member in source:
                    relative = PurePosixPath(member.name)
                    if member.isdir():
                        continue
                    if not member.isfile() or relative.is_absolute() or ".." in relative.parts or member.name in rows:
                        raise ValueError(f"Unexpected archive member {member.name}")
                    raw = source.extractfile(member).read()
                    text = raw.decode("utf-8")
                    portable = text.replace(args.workspace, "<evidence-runtime>").encode("utf-8")
                    if b"/home/" in portable:
                        raise ValueError(f"Unexpected workstation path in {member.name}")
                    item = tarfile.TarInfo(member.name)
                    item.mode = 0o644
                    item.size = len(portable)
                    published.addfile(item, io.BytesIO(portable))
                    rows[member.name] = {"nativeSha256": sha(raw), "publishedSha256": sha(portable)}
    data = rewritten.getvalue()
    args.published.write_bytes(data)
    custody = {"nativeArchiveSha256": sha(original), "publishedArchiveSha256": sha(data), "files": rows}
    args.custody.write_text(json.dumps(custody, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
