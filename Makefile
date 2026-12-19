.PHONY: deploy start stop restart status hardware presets showcase review serve-review help

CLI := ./acemusic-cli

help:
	@echo "ACE Music Studio — Local ACE-Music-V1-Flash Deployment"
	@echo ""
	@echo "  make deploy        Install official acemusic binary, Python/GPU runtime & HF weights"
	@echo "  make start         Start the local ACE Music background inference service"
	@echo "  make stop          Stop the local ACE Music service and free GPU VRAM"
	@echo "  make status        Check local service readiness and GPU launch config"
	@echo "  make hardware      Show detected GPU and recommended precision"
	@echo "  make presets       List built-in curated music presets"
	@echo "  make showcase      Generate all 16 tracks (8 genres x generic/ambient) and build review page"
	@echo "  make review        Rebuild review/index.html from outputs/showcase/manifest_results.json"
	@echo "  make serve-review  Launch local HTTP review server at http://127.0.0.1:8788"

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
