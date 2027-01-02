"""Use every audio function of a built app with nothing but what the app contains: no system ffmpeg, no other Python packages.

    python desktop/verify_audio.py STUDIO --models DIR

STUDIO is `resources/studio` of an installed or unpacked app, or `desktop/resources`. DIR keeps the analysis model (20 MB),
which the app downloads itself when it is missing. 0.4.3 was released with Song Reverse failing on every computer, because
the tests used the packages and the ffmpeg of the build machine.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

WIN = sys.platform == "win32"


def outside() -> int:
    studio, models = Path(sys.argv[1]).resolve(), Path(sys.argv[sys.argv.index("--models") + 1]).resolve()
    models.mkdir(parents=True, exist_ok=True)
    python = studio / ("python/python.exe" if WIN else "python/bin/python3")
    with tempfile.TemporaryDirectory(prefix="tape-deck 歌曲-") as tmp:
        home = Path(tmp)
        for name in ("AppData/Roaming", "AppData/Local", "Temp"):
            (home / name).mkdir(parents=True)
        system = os.environ.get("SYSTEMROOT", "")
        env = {
            "PATH": f"{system}\\System32;{system}" if WIN else "/nowhere",
            "HOME": tmp, "SLASSGEAR_HOME": tmp, "TAPE_DECK_HOME": str(home / "deck"),
            "PYTHONPATH": str(studio / "source"), "PYTHONUTF8": "1", "PYTHONNOUSERSITE": "1",
        }
        if WIN:
            env |= {"SYSTEMROOT": system, "USERPROFILE": tmp, "APPDATA": str(home / "AppData/Roaming"),
                    "LOCALAPPDATA": str(home / "AppData/Local"), "TEMP": str(home / "Temp"), "TMP": str(home / "Temp")}
        return subprocess.run([python, "-s", "-B", __file__, "--inside", str(studio), str(models)], cwd=tmp, env=env).returncode


def inside(studio: Path, models: Path) -> None:
    import array
    import math
    import shutil
    import wave

    import numpy
    import onnxruntime

    from tape_deck import audio_tagger, bundled_tools, nes_synth, qa, segmented, stems, style_reverse, video_export

    for module in (numpy, onnxruntime, bundled_tools):
        assert Path(module.__file__).is_relative_to(studio), module.__file__
    if WIN:
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetModuleHandleW.restype = ctypes.c_void_p
        for name in ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
            buffer = ctypes.create_unicode_buffer(1024)
            handle = kernel.GetModuleHandleW(name)
            assert handle, f"{name} is not loaded"
            kernel.GetModuleFileNameW(ctypes.c_void_p(handle), buffer, 1024)
            assert Path(buffer.value).is_relative_to(studio), f"{name} comes from {buffer.value!r}, so a PC without it fails"
    assert shutil.which("ffmpeg") is None
    system_path = os.environ["PATH"]
    bundled_tools.use_bundled_tools()
    for name in ("ffmpeg", "ffprobe"):
        assert Path(shutil.which(name)).is_relative_to(studio), name

    here, rate, seconds = Path.cwd(), 48000, 20
    left, right = here / "左 a.wav", here / "b.wav"
    for path, root in ((left, 220.0), (right, 110.0)):
        # Chords with a decaying attack twice a second: enough for tempo, key and instruments.
        samples = array.array("h")
        for i in range(rate * seconds):
            t = i / rate
            chord = root * (1.0, 1.335, 1.498, 1.0)[int(t / 2) % 4]
            value = sum(math.sin(2 * math.pi * chord * step * t) for step in (1, 1.26, 1.5)) * math.exp(-5 * (t % 0.5))
            samples.extend((int(7000 * value),) * 2)
        with wave.open(str(path), "wb") as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(samples.tobytes())

    made = []
    for fmt in ("mp3", "flac", "ogg", "wav"):
        mix = stems.mix_stems_ffmpeg([(left, 1.0), (right, 0.5)], here / f"mix.{fmt}", audio_format=fmt)
        assert len(segmented._decode_audio_stereo_f32(mix)) > 44100 * 2 * (seconds - 1), fmt
        made.append(fmt)
    print("stems mixed:", *made)

    for style in video_export.SUPPORTED_STYLES:
        done = video_export.export_track_mp4(here / "mix.mp3", here / f"{style}.mp4", style=style, resolution="1920x1080")
        assert abs(done["duration_seconds"] - seconds) < 1 and done["size_bytes"] > 50000, done
    print("MP4 exported:", *video_export.SUPPORTED_STYLES)

    # The tool the user starts has to find FFmpeg on its own.
    subprocess.run([sys.executable, "-s", "-B", "-m", "tape_deck.cli", "export-mp4", str(here / "mix.mp3"), "-o", str(here / "cli.mp4")], check=True,
                   env=os.environ | {"PATH": system_path})
    assert (here / "cli.mp4").stat().st_size > 50000

    if not audio_tagger.get_tagger_status(models)["onnx_ready"]:
        audio_tagger.install_local_audio_tagger(models)
    score = "X:1\nT:t\nM:4/4\nL:1/8\nQ:1/4=150\nK:Am\n" + "A2c2e2a2|g2e2c2A2|" * 8 + "\n"
    nes_synth.render_abc_to_nes_2a03(score, here / "nes.mp3")
    for record in ({"audio_path": str(here / "mix.mp3"), "creation_mode": "music"},
                   {"audio_path": str(here / "nes.mp3"), "creation_mode": "music", "genre_key": "chiptune", "template_id": "8bit-bgm"},
                   {"audio_path": str(here / "mix.flac"), "creation_mode": "sfx", "duration": seconds}):
        card = qa.evaluate_track_record_qa(record, models_dir=models)
        assert card, record
        # Without numpy it still gives a score, and only these words say that it means little.
        assert "forensics skipped" not in json.dumps(card), card
    print("NES rendered, three kinds of track scored")

    for song in (left, here / "mix.mp3", here / "mix.flac"):
        found = style_reverse.analyze_reference_audio(song, models_dir=models, require_onnx=True)
        assert found["tagger_engine"] == "onnx-panns", found["tagger_engine"]
    print("songs analysed with", found["tagger_engine"])


if __name__ == "__main__":
    if sys.argv[1] == "--inside":
        inside(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        sys.exit(outside())
