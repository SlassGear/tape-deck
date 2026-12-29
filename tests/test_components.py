"""acemusic, the stem models and the tagger through the real kakunouko, and Tape Deck's own offline bundles."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import unittest
from pathlib import Path

from kit_world import ENGINE_ARCHIVE, SERVER, WINDOWS, KitWorld, engine, engine_archive
from tape_deck import kit_store, offline_bundle, stems
from tape_deck.audio_tagger import get_tagger_status, install_local_audio_tagger
from tape_deck.client import AceMusicError
from tape_deck.kit_service import KitService, settle
from tape_deck.worker import StudioWorker

SIX, FOUR, TAGGER = "htdemucs-6stems-q8_0.gguf", "htdemucs-q8_0.gguf", "panns_mnv2.onnx"


class PinTests(unittest.TestCase):
    def test_everything_is_pinned_to_one_state_of_its_source(self) -> None:
        rows = json.loads(kit_store.COMPONENTS_FILE.read_text(encoding="utf-8"))["components"]
        for row in rows:
            for source in row["sources"]:
                self.assertRegex(source.get("tag") or source["revision"], r"^(v\d+\.\d+\.\d+|[0-9a-f]{40})$")
        servers = {row["files"][0]["name"] for row in rows if row["id"] == "audiocpp-server"}
        # The project names each file after the SHA-256 of the program inside.
        self.assertEqual({re.search(r"[0-9a-f]{64}", name)[0] for name in servers}, set(stems.AUDIOCPP_SERVER_SHA256.values()))
        for ident, meta in stems.STEM_MODELS.items():
            row = next(r for r in rows if r["id"] == ident)
            self.assertEqual((row["path"], row["files"][0]["size"]), (f"audio.cpp/{meta['filename']}", meta["size_bytes"]))


class InstallTests(KitWorld):
    def test_an_interrupted_download_goes_on(self) -> None:
        self.cut[SIX] = 300_000
        said: list[str] = []
        status = stems.install_stem_model(self.weights, "htdemucs-6s", progress_cb=said.append)
        self.assertEqual(status["installed_models"], ["htdemucs-6s"])
        self.assertIn("Installed stem model htdemucs-6s", said)
        ranges = [wanted for name, wanted in self.requests if name == SIX]
        self.assertGreater(int(re.match(r"bytes=(\d+)-", ranges[-1] or "")[1]), 0)

        server = stems.audiocpp_server_path()
        self.assertEqual(server.read_bytes(), SERVER)
        self.assertEqual(json.loads((server.parent / "build.json").read_text()), {"backend": "cpu", "families": "htdemucs,htdemucs_6stems"})
        folder = self.weights / "audio.cpp"
        self.assertEqual(json.loads((folder / "htdemucs-6s.json").read_text()), {
            "family": "htdemucs_6stems", "kind": "sep", "backend": "cpu", "path": SIX, "license": "MIT (Meta Demucs)",
        })
        self.assertEqual((folder / SIX).read_bytes(), self.files[SIX])
        self.assertTrue(os.path.samefile(folder / SIX, kit_store.usable()["htdemucs-6s"]))  # No second copy.
        self.assertEqual([*folder.glob("*.tmp"), *server.parent.glob("*.tmp")], [])

    def test_a_download_with_other_bytes_is_not_installed(self) -> None:
        self.files[FOUR] = b"x" * len(self.files[FOUR])
        with self.assertRaises(Exception) as caught:
            stems.install_stem_model(self.weights, "htdemucs")
        self.assertTrue(caught.exception.key)
        self.assertEqual(stems.get_stems_install_status(self.weights)["installed_models"], [])

    def test_what_is_in_the_weights_folder_is_used(self) -> None:
        self.put(self.weights / "audio.cpp" / FOUR, self.files[FOUR])
        self.put(self.weights / "audio-tagger" / TAGGER, b"damaged")
        stems.install_stem_model(self.weights, "htdemucs")
        self.assertTrue(install_local_audio_tagger(self.weights)["onnx_ready"])
        self.assertEqual((self.asked(FOUR), self.asked(TAGGER)), (0, 1))
        self.assertEqual((self.weights / "audio-tagger" / TAGGER).read_bytes(), self.files[TAGGER])
        self.assertTrue((self.weights / "audio-tagger" / "audioset_music_labels.json").is_file())

    @unittest.skipIf(WINDOWS or os.geteuid() == 0, "Needs folders that refuse to be written")
    def test_a_complete_folder_need_not_be_writable(self) -> None:
        stems.install_stem_model(self.weights, "htdemucs-6s")
        install_local_audio_tagger(self.weights)
        folders = [self.weights / "audio.cpp", self.weights / "audio-tagger"]
        for folder in folders:
            folder.chmod(0o555)
            self.addCleanup(folder.chmod, 0o755)
        stems.install_stem_model(self.weights, "htdemucs-6s")
        install_local_audio_tagger(self.weights)

    def test_the_engine_program(self) -> None:
        self.assertEqual(self.manager.install_binary(progress_cb=lambda _m: None), self.program)
        self.assertEqual(self.program.read_bytes(), engine("0.4.1"))
        self.put(self.program, b"damaged")
        self.assertEqual(self.manager.install_binary().read_bytes(), b"damaged")
        self.manager.install_binary(force=True, progress_cb=lambda _m: None)
        self.assertEqual(self.program.read_bytes(), engine("0.4.1"))
        self.assertEqual(self.asked(ENGINE_ARCHIVE), 1)

    @unittest.skipIf(WINDOWS, "a script cannot pose as acemusic.exe")
    def test_a_newer_engine_stays(self) -> None:
        self.put(self.program, engine("0.4.3")).chmod(0o755)
        said: list[str] = []
        self.manager.install_binary(force=True, progress_cb=said.append)
        self.assertEqual(self.program.read_bytes(), engine("0.4.3"))
        self.assertIn("Keeping", said[0])

    def test_an_unpacked_server_too_large_or_wrong_is_refused(self) -> None:
        archive = self.put(self.tmp / "server.gz", self.files[next(n for n in self.files if n.startswith("audio-cpu"))])
        dest = stems.audiocpp_server_path()
        for name, value, message in (("MAX_AUDIOCPP_BINARY_BYTES", 1024, "exceeds"), ("AUDIOCPP_SERVER_SHA256", dict.fromkeys(stems.AUDIOCPP_SERVER_SHA256, "0" * 64), "mismatch")):
            with self.subTest(name), unittest.mock.patch.object(stems, name, value), self.assertRaisesRegex(RuntimeError, message):
                stems._unpack_audiocpp_server(archive)
            self.assertEqual([p for p in dest.parent.iterdir()], [])


class PageTests(KitWorld):
    """The calls of the environment page."""

    def setUp(self) -> None:
        super().setUp()
        self.busy = False
        self.service = KitService(lambda: self.manager, lambda folder: None, lambda: self.busy)

    def call(self, method: str, **params: object) -> dict:
        self.steps: list[dict] = []
        return self.service.call(1, method, params, self.steps.append)

    def test_install_repair_and_move(self) -> None:
        self.assertEqual(self.call("install", feature="htdemucs-6s"), {"result": {}})
        self.assertTrue(self.steps)
        used = self.weights / "audio.cpp" / SIX
        kept = kit_store.usable()["htdemucs-6s"]
        for seen, options in (("as it was", {}), ("changed", {"replace": True})):
            with self.subTest(seen):
                info = kept.stat()
                kept.write_bytes(b"y" * len(self.files[SIX]))
                if options:  # By somebody, not by the disk, so it is only replaced on demand.
                    self.assertEqual(self.call("repair", feature="htdemucs-6s")["problem"]["key"], "file.wrong")
                else:
                    os.utime(kept, ns=(info.st_atime_ns, info.st_mtime_ns))
                self.assertEqual(self.call("repair", feature="htdemucs-6s", **options), {"result": {}})
                self.assertEqual((kept.read_bytes(), used.read_bytes()), (self.files[SIX],) * 2)

        target = self.tmp / "other disk"
        target.mkdir()
        self.assertEqual(self.call("locations.move", kind="models", path=str(target), own=False), {"result": {}})
        self.assertTrue(kit_store.usable()["htdemucs-6s"].is_relative_to(target))
        self.assertEqual(used.read_bytes(), self.files[SIX])

    def test_files_of_an_older_version_count_as_installed(self) -> None:
        self.put(self.weights / "audio-tagger" / TAGGER, self.files[TAGGER])
        self.assertEqual(self.call("install", feature="tagger"), {"result": {}})
        self.assertEqual((self.call("status", feature="tagger")["result"][0]["state"], self.requests), ("ready", []))

    def test_files_in_the_weights_folder_are_never_chosen_for_all_tools(self) -> None:
        file = self.put(self.weights / "audio-tagger" / TAGGER, self.files[TAGGER])
        self.assertEqual(self.call("status", feature="tagger")["result"][0]["state"], "ready")
        file.unlink()
        self.assertEqual(self.call("status", feature="tagger")["result"][0]["state"], "ready")
        self.assertEqual(self.call("install", feature="tagger"), {"result": {}})
        self.assertTrue(file.is_file())
        self.assertEqual(self.requests, [])

    def test_a_file_the_user_chose_stays_chosen_when_it_is_deleted(self) -> None:
        file = self.put(self.tmp / "mine" / "models" / TAGGER, self.files[TAGGER])
        self.call("model.choose", component="panns-mnv2", path=str(file))
        file.unlink()
        (self.weights / "audio-tagger" / TAGGER).unlink()
        row = lambda: self.call("status", feature="tagger")["result"][0]  # noqa: E731
        self.assertEqual((row()["state"], row()["chosen"], self.requests), ("missing", True, []))
        self.assertEqual(self.call("install", feature="tagger"), {"result": {}})
        self.assertEqual((row()["state"], row()["chosen"], file.exists()), ("ready", True, False))
        self.assertEqual(self.call("model.choose", component="panns-mnv2", path=""), {"result": {}})
        self.assertNotIn("chosen", row())

    def test_the_check_up_agrees_with_the_status(self) -> None:
        self.put(self.weights / "audio.cpp" / SIX, self.files[SIX])
        self.put(stems.audiocpp_server_path(), SERVER)
        self.call("status", feature="htdemucs-6s")
        found = [row for row in self.call("checkup", feature="htdemucs-6s")["result"] if row["key"].startswith("component.")]
        self.assertEqual({(row["values"]["component"], row["key"]) for row in found}, {("audiocpp-server", "component.ready"), ("htdemucs-6s", "component.ready")})
        self.assertIn("component.missing", {row["key"] for row in self.call("checkup", feature="tagger")["result"]})

    def away(self) -> tuple[Path, Path]:
        """The models are on a disk that is not connected any more; an empty mount point may be left of it."""
        disk = self.tmp / "disk"
        disk.mkdir()
        self.assertEqual(self.call("locations.set", kind="models", path=str(disk / "models"), keep=False), {"result": {}})
        self.assertEqual(self.call("install", feature="tagger"), {"result": {}})
        shutil.rmtree(self.weights / "audio-tagger")
        self.requests.clear()
        disk.rename(self.tmp / "unplugged")
        return disk, disk / "models"

    def test_a_disk_that_is_away_is_named_and_nothing_is_fetched(self) -> None:
        for mounted in (False, True):
            with self.subTest(mounted=mounted):
                disk, models = self.away()
                if mounted:
                    models.mkdir(parents=True)
                place = self.call("locations.get")["result"]["models"][0]
                self.assertEqual((place["path"], place["connected"]), (str(models), False))
                self.assertEqual(self.call("status", feature="tagger")["result"][0]["state"], "offline")
                self.assertIn("component.offline", {row["key"] for row in self.call("checkup", feature="tagger")["result"]})
                for method, params in (
                    ("install", {"feature": "tagger"}), ("locations.check", {"kind": "models", "path": str(models)}),
                    ("locations.set", {"kind": "models", "path": str(models), "keep": True}),
                    ("locations.set", {"kind": "models", "path": str(models), "read_only": True}),
                    ("locations.move", {"kind": "models", "path": str(models), "own": False}),
                ):
                    self.assertEqual(self.call(method, **params)["problem"]["key"], "location.offline", method)
                self.assertEqual([*disk.rglob("*")] if disk.exists() else [], [models] if mounted else [])

                worker = StudioWorker(home_dir=self.home, fixture_mode=True)  # The next start of the app.
                try:
                    self.assertTrue(worker.state()["home_dir"])
                    rows = worker.kit_service.call(1, "status", {"feature": "tagger"}, lambda _step: None)["result"]
                    self.assertEqual(rows[0]["state"], "offline")
                finally:
                    worker.shutdown()
                self.assertEqual(self.requests, [])
                if disk.exists():
                    shutil.rmtree(disk)
                (self.tmp / "unplugged").rename(disk)
                self.assertEqual(self.call("status", feature="tagger")["result"][0]["state"], "ready")
                self.assertEqual(self.call("locations.set", kind="models", path=str(self.tmp / "slassgear" / "models"), keep=False), {"result": {}})
                shutil.rmtree(disk)

    def test_models_of_a_folder_that_is_only_read_are_used(self) -> None:
        other = self.tmp / "other"
        self.put(other / kit_store.components()["panns-mnv2"]["path"], self.files[TAGGER])
        before = self.call("locations.get")["result"]["models"][0]["path"]
        self.assertEqual(self.call("locations.set", kind="models", path=str(other), read_only=True), {"result": {}})
        self.assertEqual([p["path"] for p in self.call("locations.get")["result"]["models"]], [before, str(other)])
        self.assertEqual((self.weights / "audio-tagger" / TAGGER).read_bytes(), self.files[TAGGER])
        self.assertEqual(self.requests, [])

    def test_a_chosen_file_on_a_missing_disk_stays_chosen(self) -> None:
        disk = self.tmp / "disk"
        file = self.put(disk / "models" / "mine" / TAGGER, self.files[TAGGER])
        self.call("model.choose", component="panns-mnv2", path=str(file))
        disk.rename(self.tmp / "unplugged")
        (self.weights / "audio-tagger" / TAGGER).unlink()
        self.assertEqual(self.call("status", feature="tagger")["result"][0]["state"], "offline")
        self.assertEqual(self.call("install", feature="tagger")["problem"]["key"], "location.offline")

    @unittest.skipIf(WINDOWS, "a script cannot pose as acemusic.exe")
    def test_what_an_earlier_version_installed_is_not_fetched_again(self) -> None:
        self.put(self.weights / "audio.cpp" / SIX, self.files[SIX])
        self.put(stems.audiocpp_server_path(), SERVER)
        for version in ("0.4.1", "0.4.3"):
            self.put(self.program, engine(version)).chmod(0o755)
            for feature in ("engine", "htdemucs-6s"):
                self.assertNotIn("missing", {row["state"] for row in self.call("status", feature=feature)["result"]})
                self.assertEqual(self.call("install", feature=feature), {"result": {}})
                self.assertEqual({row["state"] for row in self.call("status", feature=feature)["result"]}, {"ready"})
            self.assertEqual(self.program.read_bytes(), engine(version))
        self.assertEqual(self.call("repair", feature="htdemucs-6s"), {"result": {}})
        self.assertEqual(stems.get_stems_install_status(self.weights)["installed_models"], ["htdemucs-6s"])
        self.assertEqual(self.requests, [])
        self.put(self.program, engine("0.4.0")).chmod(0o755)
        self.assertEqual(self.call("status", feature="engine")["result"][0]["state"], "missing")

    def test_the_kit_comes_back_after_it_died(self) -> None:
        kit = kit_store.kit()
        kit._process.kill()
        kit._reader.join()
        self.assertIn("result", self.call("status", feature="tagger"))

    def test_the_gpu_service_stops_before_the_kit(self) -> None:
        worker, order = StudioWorker(home_dir=self.home, fixture_mode=True), []
        worker.fixture_mode = False
        with unittest.mock.patch.object(kit_store, "close", lambda: order.append("kit")), \
                unittest.mock.patch.object(worker.manager, "cleanup_owned_service", lambda: order.append("service")):
            worker.shutdown()
        self.assertEqual(order, ["service", "kit"])

    def test_refusals(self) -> None:
        self.assertEqual(self.call("model.fetch", urls=[])["problem"]["key"], "app.failed")
        self.busy = True
        self.assertIn("Wait", self.call("clean", paths=[])["problem"]["detail"])

    def test_cancel(self) -> None:
        self.service.begin(1)
        self.service.cancel(1)
        self.assertEqual(self.call("install", feature="tagger")["problem"]["key"], "cancelled")
        self.assertFalse(self.service.active)


class BundleTests(KitWorld):
    def bundle(self, *, engine_version: str = "0.4.1", parts: tuple[str, ...] = (), **changes: object) -> Path:
        """As desktop/package.py makes it, and as the versions before kakunouko did."""
        root = self.tmp / "disk" / "tape-deck-offline"
        archive = self.files[ENGINE_ARCHIVE] if engine_version == "0.4.1" else engine_archive(engine_version)
        files = {f"models/{part}/x.safetensors": part.encode() for part in ("lm-int8", "dit", "decoder")}
        rows = kit_store.components()
        files |= {f"models/{rows[part]['path']}": self.files[rows[part]["files"][0]["name"]] for part in parts}
        for name, data in {**files, ENGINE_ARCHIVE: archive}.items():
            self.put(root / name, data)
        row = lambda name, data: {"path": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}  # noqa: E731
        manifest = {
            "schema": "tape-deck-offline-bundle", "schema_version": 1, "release": "v0.3.2", "platform": "linux-x64", "models_dir": "models",
            "binary": row(ENGINE_ARCHIVE, archive), "models": [row(n, d) for n, d in files.items()], **changes,
        }
        return self.put(root / "tape-deck-offline-v0.3.2-linux-x64.json", json.dumps(manifest).encode())

    def worker(self) -> StudioWorker:
        worker = StudioWorker(home_dir=self.home, fixture_mode=True)
        self.addCleanup(worker.shutdown)
        return worker

    def test_import_without_a_network(self) -> None:
        kit_store.kit().set_mirrors(models="http://127.0.0.1:9/", packs="http://127.0.0.1:9/")
        path, worker = self.bundle(parts=("audiocpp-server", "htdemucs-6s", "panns-mnv2")), self.worker()
        state = worker.handle("setup.importOfflineBundle", {"manifest_path": str(path)})
        models = path.parent / "models"
        self.assertEqual(state["settings"]["models_dir"], str(models))
        self.assertTrue(state["setup"]["models_ready"])
        self.assertEqual(self.program.read_bytes(), engine("0.4.1"))
        self.assertEqual(stems.get_stems_install_status(models)["installed_models"], ["htdemucs-6s"])
        self.assertTrue(stems.audiocpp_server_path().is_file())
        self.assertTrue(get_tagger_status(models)["onnx_ready"])
        self.assertEqual(self.requests, [])
        self.assertEqual(state["jobs"][0]["status"], "complete")

    @unittest.skipIf(WINDOWS, "a script cannot pose as acemusic.exe")
    def test_a_bundle_with_another_engine(self) -> None:
        path = self.bundle(engine_version="0.4.0")
        offline_bundle.load(path, self.manager)
        self.assertEqual(self.program.read_bytes(), engine("0.4.0"))
        self.put(self.program, engine("0.4.1")).chmod(0o755)
        offline_bundle.load(path, self.manager)
        self.assertEqual(self.program.read_bytes(), engine("0.4.1"))

    def test_the_page_takes_the_weights_too(self) -> None:
        path, worker = self.bundle(engine_version="0.4.0 of an older bundle"), self.worker()
        call = lambda method, **params: worker.kit_service.call(1, method, params, lambda _s: None)  # noqa: E731
        for chosen in (path, path.parent, path.parent.parent):
            report = call("bundle.inspect", path=str(chosen))["result"]
            self.assertTrue(report["ready"])
            self.assertEqual([i["id"] for i in report["items"] if i["included"] and not i["present"]], [offline_bundle.WEIGHTS])
        self.assertEqual(call("bundle.import", path=report["folder"], reference=True, model_folder=report["model_folder"]), {"result": None})
        self.assertEqual(worker.settings["models_dir"], str(path.parent / "models"))
        self.assertTrue(call("bundle.inspect", path=str(path))["result"]["items"][-1]["present"])

    def test_a_bundle_that_was_unplugged_does_not_stop_other_installs(self) -> None:
        for number, (reference, version) in enumerate(((False, "0.4.1"), (True, "0.4.1"), (True, "0.4.0"))):
            with self.subTest(reference=reference, version=version):
                path, worker = self.bundle(engine_version=version, parts=("audiocpp-server", "htdemucs-6s")), self.worker()
                self.assertEqual(worker.kit_service.call(1, "bundle.import", {"path": str(path), "reference": reference, "model_folder": ""}, lambda _s: None), {"result": None})
                chosen, own = worker.settings["models_dir"], self.home / "models"
                self.assertEqual(chosen, str(path.parent / "models") if reference else "")
                self.assertEqual((own / "dit" / "x.safetensors").is_file(), not number)
                kept = kit_store.usable()["htdemucs-6s"]
                self.assertFalse(kept.is_relative_to(path.parent))
                path.parent.rename(self.tmp / f"unplugged-{number}")
                kit_store.kit().install("tagger")
                self.assertTrue(kept.is_file())
                self.assertEqual({p["connected"] for p in kit_store.kit().locations()["models"]}, {True})
                self.assertTrue(worker.state()["setup"]["models_ready"] or reference)
                (self.home / "studio_settings.json").unlink()
                shutil.rmtree(own / "dit", ignore_errors=True)

    def test_a_bundle_of_kakunouko(self) -> None:
        stems.install_stem_model(self.weights, "htdemucs")
        made = kit_store.kit().create_bundle(self.tmp / "made", ["htdemucs"])
        self.assertIsNone(offline_bundle.find(Path(made)))
        settle(self.manager)

    def test_damage_changes_nothing(self) -> None:
        path, worker = self.bundle(), self.worker()
        weights = path.parent / "models" / "dit" / "x.safetensors"
        for data, message in ((b"dix", "damaged"), (b"d", "size mismatch"), (None, "missing model file")):
            weights.write_bytes(data) if data else weights.unlink()
            with self.subTest(message), self.assertRaisesRegex(AceMusicError, message):
                worker.handle("setup.importOfflineBundle", {"manifest_path": str(path)})
        self.assertEqual(worker.settings["models_dir"], "")
        self.assertFalse(self.program.exists())

    def test_a_list_may_not_name_files_outside(self) -> None:
        for change in ({"models_dir": "../.."}, {"models": [{"path": "../../x"}]}):
            with self.subTest(change), self.assertRaisesRegex(AceMusicError, "outside"):
                offline_bundle.load(self.bundle(**change), self.manager)


if __name__ == "__main__":
    unittest.main()
