"""Regression tests for LM precision & low-VRAM staged launch resolution."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tape_deck.client import AceMusicManager, ProjectPaths  # noqa: E402


GIB = 1024**3


def _make_models_dir(root: Path, lm_dirs: tuple[str, ...]) -> Path:
    models = root / "models"
    for sub in ("dit", "decoder", *lm_dirs):
        folder = models / sub
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "config.json").write_text("{}", encoding="utf-8")
        (folder / "model.safetensors").write_bytes(b"stub")
    return models


def _hw(
    *,
    vram_gib: float | None = 8.0,
    vendor: str = "nvidia",
    name: str = "NVIDIA GeForce RTX 4060",
    runtime: str = "vllm",
    precision: str | None = "fp8",
    staged: bool = False,
    gpus: list[dict] | None = None,
) -> dict:
    if gpus is None:
        gpus = []
        if vram_gib is not None:
            gpus.append(
                {
                    "index": 0,
                    "vendor": vendor,
                    "name": name,
                    "total_bytes": int(vram_gib * GIB),
                    "free_bytes": None,
                }
            )
    recommended = None
    if runtime or precision:
        recommended = {
            "runtime": runtime,
            "supported": True,
            "precision": precision,
            "staged": staged,
        }
    return {
        "hardware": {"os": "windows", "arch": "x86_64", "gpus": gpus},
        "recommended": recommended,
    }


class LaunchPrecisionResolutionTests(unittest.TestCase):
    def _capture_start_cmd(
        self,
        *,
        lm_dirs: tuple[str, ...],
        hw_payload: dict | None,
        precision: str | None = None,
        staged: bool = False,
        env_patch: dict[str, str] | None = None,
        extra_env: dict[str, str] | None = None,
    ) -> tuple[list[str], AceMusicManager]:
        with tempfile.TemporaryDirectory(prefix="td-launch-prec-") as tmp:
            base = Path(tmp)
            models = _make_models_dir(base, lm_dirs)
            paths = ProjectPaths.discover(root=base / "home", models_dir=models)
            paths.ensure_dirs()
            fake_bin = paths.acemusic_bin
            fake_bin.parent.mkdir(parents=True, exist_ok=True)
            fake_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_bin.chmod(0o755)
            mgr = AceMusicManager(paths=paths)

            class FakeProc:
                def wait(self, timeout=None):
                    return 0

                def poll(self):
                    return 0

                def terminate(self):
                    pass

            clean_env = {k: v for k, v in os.environ.items() if k != "TAPE_DECK_ALLOW_UNSTAGED_LOW_VRAM"}
            if env_patch:
                clean_env.update(env_patch)
            hw_mock = (
                mock.patch.object(mgr, "hardware_info", side_effect=RuntimeError("probe failed"))
                if hw_payload is None
                else mock.patch.object(mgr, "hardware_info", return_value=hw_payload)
            )
            with mock.patch.dict(os.environ, clean_env, clear=True), \
                 mock.patch.object(mgr, "detect_binary", return_value=fake_bin), \
                 mock.patch.object(mgr, "service_status", return_value={"running": False, "host": "http://127.0.0.1:23765"}), \
                 hw_mock, \
                 mock.patch("subprocess.Popen", return_value=FakeProc()) as popen_mock:
                mgr.start_service(precision=precision, staged=staged, extra_env=extra_env, managed=True)
                return list(popen_mock.call_args.args[0]), mgr

    def test_rtx_4060_8gb_auto_falls_back_to_installed_int8_and_enables_staged(self) -> None:
        cmd, mgr = self._capture_start_cmd(
            lm_dirs=("lm-int8",),
            hw_payload=_hw(vram_gib=8.0, precision="fp8", staged=False),
        )
        self.assertIn("--precision", cmd)
        self.assertEqual(cmd[cmd.index("--precision") + 1], "int8")
        self.assertIn("--staged", cmd)
        self.assertTrue(mgr.is_staged_active())

    def test_6gb_and_8gb_int4_tier_auto_falls_back_to_installed_int8_and_enables_staged(self) -> None:
        for vram in (6.0, 8.0):
            cmd, mgr = self._capture_start_cmd(
                lm_dirs=("lm-int8",),
                hw_payload=_hw(vram_gib=vram, name="NVIDIA GeForce RTX 3060 Ti", precision="int4", staged=(vram < 8.0)),
            )
            self.assertIn("--precision", cmd)
            self.assertEqual(cmd[cmd.index("--precision") + 1], "int8")
            self.assertIn("--staged", cmd)
            self.assertTrue(mgr.is_staged_active())

    def test_rtx_4060_8gb_explicit_int8_and_bf16_auto_enable_staged_unless_opted_out(self) -> None:
        for req_prec, lm_dirs in (("int8", ("lm-int8",)), ("bf16", ("lm",)), ("bf16", ("lm-int8",))):
            cmd, _ = self._capture_start_cmd(
                lm_dirs=lm_dirs,
                hw_payload=_hw(vram_gib=8.0, precision="fp8", staged=False),
                precision=req_prec,
                staged=False,
            )
            self.assertIn("--staged", cmd)

        cmd_opt_out_env, _ = self._capture_start_cmd(
            lm_dirs=("lm-int8",),
            hw_payload=_hw(vram_gib=8.0, precision="fp8", staged=False),
            precision="int8",
            staged=False,
            env_patch={"TAPE_DECK_ALLOW_UNSTAGED_LOW_VRAM": "1"},
        )
        self.assertNotIn("--staged", cmd_opt_out_env)

        cmd_opt_out_extra, _ = self._capture_start_cmd(
            lm_dirs=("lm-int8",),
            hw_payload=_hw(vram_gib=8.0, precision="fp8", staged=False),
            precision="int8",
            staged=False,
            extra_env={"TAPE_DECK_ALLOW_UNSTAGED_LOW_VRAM": "1"},
        )
        self.assertNotIn("--staged", cmd_opt_out_extra)

    def test_rtx_4060_8gb_explicit_missing_fp8_falls_back_to_installed_int8_staged(self) -> None:
        cmd, _ = self._capture_start_cmd(
            lm_dirs=("lm-int8",),
            hw_payload=_hw(vram_gib=8.0, precision="fp8", staged=False),
            precision="fp8",
            staged=False,
        )
        self.assertEqual(cmd[cmd.index("--precision") + 1], "int8")
        self.assertIn("--staged", cmd)

    def test_fp8_and_mxfp8_exact_downgrade_chains_do_not_false_match(self) -> None:
        # 12 GB recommending int8 with ONLY lm-fp8 installed: acemusic int8->int4 chain does NOT accept fp8
        cmd_12g_fp8, _ = self._capture_start_cmd(
            lm_dirs=("lm-fp8",),
            hw_payload=_hw(vram_gib=12.0, precision="int8", staged=False),
        )
        self.assertIn("--precision", cmd_12g_fp8)
        self.assertEqual(cmd_12g_fp8[cmd_12g_fp8.index("--precision") + 1], "fp8")
        self.assertNotIn("--staged", cmd_12g_fp8)

        # 8 GB Ada recommending fp8 with ONLY lm-mxfp8 installed: acemusic fp8->int4 does NOT accept mxfp8
        cmd_8g_mxfp8, _ = self._capture_start_cmd(
            lm_dirs=("lm-mxfp8",),
            hw_payload=_hw(vram_gib=8.0, precision="fp8", staged=False),
        )
        self.assertIn("--precision", cmd_8g_mxfp8)
        self.assertEqual(cmd_8g_mxfp8[cmd_8g_mxfp8.index("--precision") + 1], "mxfp8")

        # 8 GB Ampere recommending int4 with (lm-fp8, lm-int8) prefers universal lm-int8 over arch-gated lm-fp8
        cmd_ampere, _ = self._capture_start_cmd(
            lm_dirs=("lm-fp8", "lm-int8"),
            hw_payload=_hw(vram_gib=8.0, name="NVIDIA GeForce RTX 3060 Ti", precision="int4", staged=False),
        )
        self.assertEqual(cmd_ampere[cmd_ampere.index("--precision") + 1], "int8")
        self.assertIn("--staged", cmd_ampere)

    def test_hybrid_igpu_plus_nvidia_dgpu_uses_nvidia_vram_not_igpu(self) -> None:
        hybrid_hw = _hw(
            precision="int8",
            staged=False,
            gpus=[
                {"index": 0, "vendor": "amd", "name": "AMD Radeon Graphics", "total_bytes": 2 * GIB},
                {"index": 1, "vendor": "nvidia", "name": "NVIDIA GeForce RTX 4070", "total_bytes": 12 * GIB},
            ],
        )
        cmd, mgr = self._capture_start_cmd(lm_dirs=("lm-int8",), hw_payload=hybrid_hw)
        self.assertNotIn("--precision", cmd)
        self.assertNotIn("--staged", cmd)
        self.assertFalse(mgr.is_staged_active())

    def test_rtx_5070_12gb_mxfp8_tier_falls_back_to_int8_without_forcing_staged(self) -> None:
        cmd, mgr = self._capture_start_cmd(
            lm_dirs=("lm-int8",),
            hw_payload=_hw(vram_gib=12.0, name="NVIDIA GeForce RTX 5070", precision="mxfp8", staged=False),
        )
        self.assertIn("--precision", cmd)
        self.assertEqual(cmd[cmd.index("--precision") + 1], "int8")
        self.assertNotIn("--staged", cmd)
        self.assertFalse(mgr.is_staged_active())

    def test_12gb_int8_and_24gb_bf16_tiers_preserve_native_auto_selection(self) -> None:
        for vram, prec in ((12.0, "int8"), (24.0, "bf16")):
            cmd, _ = self._capture_start_cmd(
                lm_dirs=("lm-int8",),
                hw_payload=_hw(vram_gib=vram, precision=prec, staged=False),
            )
            self.assertNotIn("--precision", cmd)
            self.assertNotIn("--staged", cmd)

    def test_8gb_with_matching_fp8_or_int4_installed_keeps_streamed_auto(self) -> None:
        for lm_dir, rec_prec in (("lm-fp8", "fp8"), ("lm-int4", "int4")):
            cmd, mgr = self._capture_start_cmd(
                lm_dirs=(lm_dir, "lm-int8"),
                hw_payload=_hw(vram_gib=8.0, precision=rec_prec, staged=False),
            )
            self.assertNotIn("--precision", cmd)
            self.assertNotIn("--staged", cmd)
            self.assertFalse(mgr.is_staged_active())

    def test_apple_mlx_and_hardware_probe_failure_are_not_overridden(self) -> None:
        cmd_mlx, _ = self._capture_start_cmd(
            lm_dirs=("lm-int8",),
            hw_payload=_hw(vram_gib=16.0, vendor="apple", name="Apple M3", runtime="mlx", precision=None),
        )
        self.assertNotIn("--precision", cmd_mlx)
        self.assertNotIn("--staged", cmd_mlx)

        cmd_err, _ = self._capture_start_cmd(lm_dirs=("lm-int8",), hw_payload=None)
        self.assertNotIn("--precision", cmd_err)
        self.assertNotIn("--staged", cmd_err)

    def test_amd_16gb_without_bf16_selects_installed_int8_without_staged(self) -> None:
        cmd, _ = self._capture_start_cmd(
            lm_dirs=("lm-int8",),
            hw_payload={
                "hardware": {
                    "os": "windows",
                    "arch": "x86_64",
                    "gpus": [{"index": 0, "vendor": "amd", "name": "Radeon RX 9060 XT", "total_bytes": 16 * GIB}],
                },
                "recommended": None,
            },
        )
        self.assertIn("--precision", cmd)
        self.assertEqual(cmd[cmd.index("--precision") + 1], "int8")
        self.assertNotIn("--staged", cmd)

    def test_real_acemusic_binary_accepts_resolved_8gb_int8_staged(self) -> None:
        real_bin = ROOT / "bin" / ("acemusic.exe" if sys.platform == "win32" else "acemusic")
        if not real_bin.is_file() or sys.platform == "win32":
            self.skipTest("Requires local Linux acemusic binary")
        with tempfile.TemporaryDirectory(prefix="td-real-bin-") as tmp:
            base = Path(tmp)
            models = _make_models_dir(base, ("lm-int8",))
            stub = base / "stub_py.sh"
            stub.write_text("#!/bin/sh\necho EXEC_ARGS: \"$@\" >&2\nexit 1\n", encoding="utf-8")
            stub.chmod(0o755)
            paths = ProjectPaths.discover(root=base / "home", models_dir=models)
            paths.ensure_dirs()
            mgr = AceMusicManager(paths=paths)
            env = {k: v for k, v in os.environ.items() if k != "TAPE_DECK_ALLOW_UNSTAGED_LOW_VRAM"}
            env["ACEMUSIC_SIMULATE_VRAM_GIB"] = "8"
            env["ACEMUSIC_PYTHON"] = str(stub)
            env["HOME"] = str(base)
            env["XDG_CONFIG_HOME"] = str(base / "cfg")
            env["XDG_DATA_HOME"] = str(base / "data")
            with mock.patch.dict(os.environ, env, clear=True), \
                 mock.patch.object(mgr, "detect_binary", return_value=real_bin):
                hw = mgr.hardware_info()
                if not ((hw.get("hardware") or {}).get("gpus") or []):
                    self.skipTest("Host has no GPU for simulated VRAM test")
                eff_prec, eff_staged, _note = mgr.resolve_launch_options(precision=None, staged=False)
                self.assertEqual(eff_prec, "int8")
                self.assertTrue(eff_staged)
                proc = subprocess.run(
                    [
                        str(real_bin),
                        "serve",
                        "--models",
                        str(models),
                        "--precision",
                        eff_prec,
                        *(["--staged"] if eff_staged else []),
                    ],
                    capture_output=True,
                    text=True,
                    env=env,
                    timeout=10,
                )
                combined = proc.stdout + "\n" + proc.stderr
                self.assertNotIn("No language model found", combined)
                self.assertIn("lm-int8", combined)
                self.assertIn("--staged", combined)


if __name__ == "__main__":
    unittest.main()
