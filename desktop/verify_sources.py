"""Ask every download address in data/components.json for one byte, and compare the size it reports with the pinned one.

    python desktop/verify_sources.py                                  every address
    python desktop/verify_sources.py --host modelscope.cn slassgear.com
    python desktop/verify_sources.py acemusic uv                      only these components

Run it by hand before a release and after uploading files. It needs the internet and downloads no file whole, so it does
not prove the content: the app checks the SHA-256 of what it downloads.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
import urllib.error
from urllib.parse import urlsplit
import urllib.request

COMPONENTS = Path(__file__).resolve().parents[1] / "src/tape_deck/data/components.json"


def address(source, file):
    """Where kakunouko downloads `file` from; its public mirrors of GitHub and Hugging Face are left out."""
    kind = source["type"]
    if kind == "url":
        return source["base"] + file["name"]
    if kind == "github":
        return f"https://github.com/{source['repo']}/releases/download/{source['tag']}/{file['name']}"
    site = {"modelscope": "https://modelscope.cn/models/", "huggingface": "https://huggingface.co/"}[kind]
    return f"{site}{source['repo']}/resolve/{source['revision']}/{source['file']}"


def addresses(components):
    """(component, file, address) for each file at each of its sources."""
    return [(row, file, address(source, file)) for row in components for source in row["sources"] for file in row["files"]]


def problem(url, size, timeout=60):
    """What is wrong with this address, or None. ModelScope answers a range of a small file wrongly, so those are read whole."""
    request = urllib.request.Request(url, headers={"User-Agent": "TapeDeck"} | ({"Range": "bytes=0-0"} if size >= 1 << 20 else {}))
    try:
        # Leaving the block closes the connection, so a server that ignores the range does not send the whole file.
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if size < 1 << 20:
                got = len(response.read(size + 1))
                return None if got == size else f"{got} bytes instead of {size}"
            if response.status != 206:
                return f"no ranges (HTTP {response.status}), so a download cannot be resumed"
            total = re.fullmatch(r"bytes 0-0/(\d+)", response.headers.get("Content-Range", ""))
            if not total:
                return "no usable Content-Range"
            return None if int(total[1]) == size else f"{total[1]} bytes instead of {size}"
    except urllib.error.HTTPError as error:
        return f"HTTP {error.code}"
    except OSError as error:
        return str(getattr(error, "reason", error))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("component", nargs="*", help="Ids of components (default: all)")
    parser.add_argument("--host", nargs="+", help="Only addresses on these hosts")
    args = parser.parse_args()
    components = json.loads(COMPONENTS.read_text(encoding="utf-8"))["components"]
    if unknown := set(args.component) - {row["id"] for row in components}:
        parser.error(f"Unknown component: {', '.join(sorted(unknown))}")
    rows = [(row, file, url) for row, file, url in addresses(components)
            if (not args.component or row["id"] in args.component) and (not args.host or urlsplit(url).hostname in args.host)]
    if not rows:
        parser.error("No address matches")
    with ThreadPoolExecutor(max_workers=8) as pool:
        found = list(pool.map(lambda item: problem(item[2], item[1]["size"]), rows))
    for (row, file, url), wrong in zip(rows, found):
        print(f"{'FAIL' if wrong else 'ok':4}  {row['id']}  {row['platform']}  {file['size']}  {url}" + (f"  {wrong}" if wrong else ""))
    failed = sum(wrong is not None for wrong in found)
    print(f"{len(rows) - failed} of {len(rows)} addresses answer with the pinned size")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
