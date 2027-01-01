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
| CPython (standalone relocatable seed) | https://www.python.org/ | PSF-2.0 |

## ACE Music v1 Flash

ACE Music v1 Flash is licensed under the ACE Music v1 Flash Community License Agreement, Copyright © 2026 TimeDomain, Inc. All Rights Reserved.

- Made by [ACE Music](https://acemusic.ai). The source code is Apache-2.0; the model weights use the Community License.
- Full texts are in `licenses/ace-music/`: `LICENSE` (Community License with its Acceptable Use Policy), `LICENSE-APACHE-2.0.txt` and `NOTICE`. They ship with the installers and with every offline bundle that carries the weights.
- Using the weights means accepting the Community License and its Acceptable Use Policy. Commercial use has conditions, among them a revenue threshold (Section 4.2) and a separate license for services built mainly for music generation (Section 4.3).
- The language model is derived from Qwen3.5-2B-Base (Apache-2.0).
