"""A small world for the real kakunouko: components of a few bytes, a server that has them, and folders of its own."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import tarfile
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from tape_deck import kit_store, stems
from tape_deck.client import AceMusicManager, ProjectPaths, binary_name

WINDOWS = os.name == "nt"
SERVER = b"audiocpp server " * 4096
ENGINE_ARCHIVE = "acemusic-windows-amd64.zip" if WINDOWS else "acemusic-linux-x86_64.tar.gz"


def engine(version: str) -> bytes:
    """An acemusic that says its version, except on Windows, where a script cannot pose as a program."""
    return f"#!/bin/sh\necho acemusic {version}\n".encode()


def engine_archive(version: str) -> bytes:
    return archive("acemusic.exe" if WINDOWS else "acemusic", engine(version))


def archive(name: str, content: bytes) -> bytes:
    out = io.BytesIO()
    if name.endswith(".exe"):
        with zipfile.ZipFile(out, "w") as zf:
            zf.writestr(name, content)
    else:
        with tarfile.open(fileobj=out, mode="w:gz") as tf:
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(content), 0o755
            tf.addfile(info, io.BytesIO(content))
    return out.getvalue()


class KitWorld(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="tape-deck-kit-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        lock = json.loads(kit_store.COMPONENTS_FILE.read_text(encoding="utf-8"))
        self.files: dict[str, bytes] = {}
        for row in lock["components"]:
            name = row["files"][0]["name"]
            key = row["path"] if row["kind"] == "model" else name
            if row["id"] == "acemusic":
                data = engine_archive("0.4.1") if name == ENGINE_ARCHIVE else name.encode()
            elif row["id"] == "uv":
                data = archive(row["checks"][0], b"uv " * 4096)
            elif row["id"] == "audiocpp-server":
                data = gzip.compress(SERVER, mtime=0)
            elif row["kind"] == "model" and row["path"].startswith(f"{kit_store.MUSIC_MODEL_PREFIX}/"):
                data = hashlib.sha256(key.encode()).digest() * 2_000  # 64 KB: fast in tests, large enough for resume checks.
            else:
                data = hashlib.sha256(key.encode()).digest() * 40_000  # More than the smallest tagger model that counts.
            self.files[key] = data
            if row["kind"] == "model":
                row["sources"] = [{"type": "huggingface", "repo": "tape-deck/tests", "revision": "0" * 40, "file": key}]
            else:
                row["sources"] = [source for source in row["sources"] if source["type"] == "github"]
            row["files"] = [{"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}]
        self.lock = self.tmp / "components.json"
        self.lock.write_text(json.dumps(lock), encoding="utf-8")
        self.requests: list[tuple[str, str | None]] = []
        self.cut: dict[str, int] = {}  # Name of a file -> how much of it the server sends before it hangs up, once.
        self.start_server()

        home = self.tmp / "user"
        home.mkdir()
        digest = {name: hashlib.sha256(SERVER).hexdigest() for name in stems.AUDIOCPP_SERVER_SHA256}
        env = {k: v for k, v in os.environ.items() if k not in ("ACEMUSIC_AUDIOCPP_SERVER", "XDG_DATA_HOME", "TAPE_DECK_HOME", "PATH")}
        env |= {"HOME": str(home), "USERPROFILE": str(home), "SLASSGEAR_HOME": str(self.tmp / "slassgear"), "PATH": os.defpath}
        env |= {"HTTPS_PROXY": "http://127.0.0.1:9"}  # Nothing may come from the real sources.
        for patch in (
            mock.patch.object(kit_store, "COMPONENTS_FILE", self.lock),
            mock.patch.object(stems, "AUDIOCPP_SERVER_SHA256", digest),
            mock.patch.dict(os.environ, env, clear=True),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        kit_store.close()
        kit_store.components.cache_clear()
        self.addCleanup(kit_store.components.cache_clear)
        self.addCleanup(kit_store.close)
        kit_store.kit().set_mirrors(models=self.address, packs=self.address)
        self.home = self.tmp / "home"
        self.manager = AceMusicManager(paths=ProjectPaths.discover(root=self.home))
        self.weights = self.manager.paths.models_dir
        self.program = self.home / "bin" / binary_name()

    def start_server(self) -> None:
        world = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                req_path = self.path.partition("?")[0].lstrip("/")
                if "/resolve/" in req_path:
                    after = req_path.split("/resolve/", 1)[1]
                    key = after.split("/", 1)[1] if "/" in after else after
                else:
                    key = req_path.rpartition("/")[2]
                data, begin = world.files.get(key), 0
                world.requests.append((key, self.headers.get("Range")))
                if data is None:
                    self.send_error(404)
                    return
                if wanted := self.headers.get("Range"):
                    begin = int(wanted.removeprefix("bytes=").partition("-")[0])
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {begin}-{len(data) - 1}/{len(data)}")
                else:
                    self.send_response(200)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("ETag", f'"{hashlib.md5(data).hexdigest()}"')
                self.send_header("Content-Length", str(len(data) - begin))
                self.end_headers()
                self.wfile.write(data[begin:begin + world.cut.pop(key, len(data))])
                self.close_connection = True

            def log_message(self, *_args: object) -> None:
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.address = f"http://127.0.0.1:{server.server_port}/"

    def put(self, path: Path, data: bytes) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def asked(self, name: str) -> int:
        return sum(1 for got, _ in self.requests if got == name)
