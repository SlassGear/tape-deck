# Third-Party Components and Licenses

Tape Deck's own code is licensed under [`FSL-1.1-MIT`](LICENSE). It orchestrates or bundles the following third-party software and models. Each stays under its own license; FSL-1.1-MIT does not apply to them.

| Component | Source | License |
| --- | --- | --- |
| ACE Music V1 Flash (code & CLI/service) | https://github.com/ACE-Music/ACE-Music-V1-Flash | Apache License 2.0 |
| ACE Music V1 Flash (model weights) | https://huggingface.co/ACE-Music/ACE-Music-V1-Flash | ACE Music v1 Flash Community License |
| Qwen3.5-2B-Base (upstream LM base) | https://huggingface.co/Qwen/Qwen3.5-2B-Base | Apache License 2.0 |
| [kakunouko](https://github.com/SlassGear/kakunouko), the program, its Python, Electron and React clients | https://github.com/SlassGear/kakunouko | FSL-1.1-MIT; notices of its parts, among them electron-updater (MIT), ship as `kakunouko-THIRD_PARTY.txt` and `kakunouko-electron-THIRD_PARTY.txt` |
| Electron | https://www.electronjs.org/ | MIT |
| React & React DOM | https://react.dev/ | MIT |
| Tailwind CSS | https://tailwindcss.com/ | MIT |
| Lucide Icons | https://lucide.dev/ | ISC |
| abcjs (sheet music) | https://www.abcjs.net/ | MIT |
| uv (installs the GPU environment; also in offline bundles) | https://github.com/astral-sh/uv | MIT or Apache License 2.0 |
| [FFmpeg](https://github.com/BtbN/FFmpeg-Builds), LGPL build `n8.1.4-18-g22b33bc196`, in the desktop app | https://ffmpeg.org/ | LGPL-3.0 (sources LGPL-2.1-or-later); contains OpenH264 (BSD-2-Clause) and LAME (LGPL), not x264 or x265 |
| ONNX Runtime, in the desktop app | https://github.com/microsoft/onnxruntime | MIT; notices of its parts ship next to it |
| NumPy, in the desktop app | https://numpy.org/ | BSD-3-Clause; notices of its parts ship next to it |
| Microsoft Visual C++ runtime, in the Windows app | https://pypi.org/project/msvc-runtime/ | Microsoft Visual Studio redistributable terms |
| CPython (standalone relocatable seed) | https://www.python.org/ | PSF-2.0 |

## ACE Music v1 Flash

ACE Music v1 Flash is licensed under the ACE Music v1 Flash Community License Agreement, Copyright © 2026 TimeDomain, Inc. All Rights Reserved.

- Made by [ACE Music](https://acemusic.ai). The source code is Apache-2.0; the model weights use the Community License.
- Full texts are in `licenses/ace-music/`: `LICENSE` (Community License with its Acceptable Use Policy), `LICENSE-APACHE-2.0.txt` and `NOTICE`. They ship with the installers and with every offline bundle that carries the weights.
- Using the weights means accepting the Community License and its Acceptable Use Policy. Commercial use has conditions, among them a revenue threshold (Section 4.2) and a separate license for services built mainly for music generation (Section 4.3).
- The language model is derived from Qwen3.5-2B-Base (Apache-2.0).

## FFmpeg

The app starts FFmpeg as separate programs, in `studio/ffmpeg/bin` of the installation. You may replace them with your own build of the same version; unpack the AppImage first, or use the tar.gz.

- FFmpeg's own source is commit [`22b33bc196`](https://github.com/FFmpeg/FFmpeg/commit/22b33bc196), built by the scripts of [BtbN/FFmpeg-Builds at `572b5a81`](https://github.com/BtbN/FFmpeg-Builds/tree/572b5a81cf03f3b5cee8763e21d8bac1201edf0b).
- [`licenses/ffmpeg/NOTICES.txt`](licenses/ffmpeg/NOTICES.txt) names the libraries it is made from, their submodules and Rust crates, with the source, version and license text of each. It ships beside the programs with `LICENSE.txt` (LGPL-3.0) and `COPYING.GPLv3`.
