PYTHON ?= python3
UV ?= uv
CLI := ./tape-deck
DEV_PORT ?= 5173
# Targets use the checkout as the data folder, so running them never moves a developer's
# real ~/.ace-music-studio into ~/.tape-deck.
TAPE_DECK_HOME ?= $(CURDIR)
export TAPE_DECK_HOME
# The dev app keeps its Electron profile in the checkout too, so it never moves the
# "ACE Music Studio" / "Tape Deck" profiles under ~/.config (or %APPDATA%).
DEV_USER_DATA := "--user-data-dir=$(CURDIR)/.dev-user-data"

.PHONY: help dev dev-hot dev-demo bootstrap build-ui test e2e pack clean \
        deploy start stop restart status hardware presets showcase review serve-review

help:
	@echo "SG-03 Tape Deck — Local Music Workshop (Powered by ACE-Music-V1-Flash)"
	@echo ""
	@echo "Desktop Development:"
	@echo "  make dev           Build desktop UI and launch the Electron app in dev mode"
	@echo "  make dev-hot       Launch Vite HMR server + Electron app with live reload"
	@echo "  make dev-demo      Launch Electron dev app in offline demo/fixture mode (no GPU needed)"
	@echo "  make bootstrap     Install desktop Node dependencies and kakunouko (desktop/kit)"
	@echo "  make build-ui      Type-check and build desktop UI bundle"
	@echo "  make test          Run Python backend unit tests"
	@echo "  make e2e           Build UI and run headless Electron Playwright E2E tests"
	@echo "  make pack          Package desktop installers (Linux AppImage/tar.gz or Windows NSIS/zip)"
	@echo "  make clean         Remove local UI build and packaging artifacts"
	@echo ""
	@echo "Local GPU Engine & CLI:"
	@echo "  make deploy        Install official acemusic binary, Python/GPU runtime & HF weights"
	@echo "  make start         Start the local ACE Music background inference service"
	@echo "  make stop          Stop the local ACE Music service and free GPU VRAM"
	@echo "  make restart       Restart the local ACE Music service"
	@echo "  make status        Check local service readiness and GPU launch config"
	@echo "  make hardware      Show detected GPU and recommended precision"
	@echo "  make presets       List built-in curated music presets"
	@echo "  make showcase      Generate all 16 tracks (8 genres x generic/ambient) and build review page"
	@echo "  make review        Rebuild review/index.html from outputs/showcase/manifest_results.json"
	@echo "  make serve-review  Launch local HTTP review server at http://127.0.0.1:8788"

bootstrap:
	npm --prefix desktop ci
	$(PYTHON) desktop/package.py kit

build-ui:
	@if [ ! -d desktop/node_modules ]; then npm --prefix desktop ci; fi
	npm --prefix desktop run build

dev: build-ui
	env -u ELECTRON_RUN_AS_NODE npm --prefix desktop start -- $(DEV_USER_DATA)

dev-demo: build-ui
	env -u ELECTRON_RUN_AS_NODE TAPE_DECK_TEST_MODE=fixture npm --prefix desktop start -- $(DEV_USER_DATA)

dev-hot:
	@if [ ! -d desktop/node_modules ]; then npm --prefix desktop ci; fi
	@set -eu; \
	npm --prefix desktop run dev -- --host 127.0.0.1 --port $(DEV_PORT) --strictPort & \
	VITE_PID=$$!; \
	trap 'kill $$VITE_PID 2>/dev/null || true' EXIT INT TERM; \
	for i in $$(seq 1 60); do \
		if $(PYTHON) -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$(DEV_PORT)', timeout=1)" >/dev/null 2>&1; then break; fi; \
		sleep 0.25; \
	done; \
	env -u ELECTRON_RUN_AS_NODE VITE_DEV_SERVER_URL="http://127.0.0.1:$(DEV_PORT)" npm --prefix desktop start -- $(DEV_USER_DATA)

test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

e2e: build-ui
	npm --prefix desktop test

pack: build-ui
	$(PYTHON) desktop/package.py desktop --uv $(UV)
	CSC_IDENTITY_AUTO_DISCOVERY=false npm --prefix desktop run pack
	$(PYTHON) desktop/package.py checksums

clean:
	rm -rf dist build *.egg-info src/*.egg-info desktop/dist desktop/resources desktop/release

deploy:
	$(CLI) deploy --source huggingface

start:
	$(CLI) service start

stop:
	$(CLI) service stop

restart:
	$(CLI) service restart

status:
	$(CLI) service status

hardware:
	$(CLI) service hardware

presets:
	$(CLI) presets

showcase:
	$(CLI) batch configs/showcase_8genres.json --skip-existing --build-review

review:
	$(CLI) review --build

serve-review:
	$(CLI) review --build --serve --port 8788
