# Runs everything inside the container. Output lands in ./output on the host.
IMAGE  ?= judol-recon
INPUT  ?= input.json
OUT    ?= $(CURDIR)/output
APPROVE ?=
DRY    ?=
ENVFILE ?= secrets.env
FLAGS  = $(if $(DOMAIN),--domain $(DOMAIN)) $(if $(APPROVE),--approve) $(if $(DRY),--dry-run)
# Keys are passed at run time (shell env or secrets.env), never baked into the image.
RUN    = docker run --rm -e NETRA_API_KEY -e URLSCAN_API_KEY -e HARNESS_DELAY $(if $(wildcard $(ENVFILE)),--env-file $(ENVFILE)) \
         -v $(OUT):/work/output -v $(CURDIR)/$(INPUT):/work/input.json:ro $(IMAGE) --input /work/input.json

.PHONY: hunt ask build recon cluster claims dossier report-draft dashboard all test serve
KEYWORD ?= gacor
DAYS    ?= 3
hunt:         ; mkdir -p $(OUT) && docker run --rm -v $(OUT):/work/output $(IMAGE) hunt --keyword $(KEYWORD) --days $(DAYS)
build:        ; docker build -t $(IMAGE) .
recon:        ; $(RUN) recon $(FLAGS)
cluster:      ; $(RUN) cluster $(FLAGS)
claims:       ; $(RUN) claims $(FLAGS)
dossier:      ; $(RUN) dossier $(FLAGS)
report-draft: ; $(RUN) report-draft $(FLAGS)
all:          ; $(RUN) all $(FLAGS)
dashboard:    ; $(RUN) dashboard $(FLAGS)
ask:          ; $(subst docker run --rm,docker run --rm -it,$(RUN)) chat $(FLAGS)
# Web UI (dashboards + DeepSeek chat), published on the VM's 127.0.0.1 only.
# From your PC: ssh -L 8000:localhost:8000 <user>@<vm>, then open http://localhost:8000/
BIND ?= 127.0.0.1
serve:        ; @if [ "$(BIND)" != "127.0.0.1" ] && [ -z "$$WEB_TOKEN" ]; then echo "LAN mode needs a token: WEB_TOKEN=$$(openssl rand -hex 16) make serve BIND=$(BIND)"; exit 1; fi
	mkdir -p $(OUT) && docker run --rm -it -p $(BIND):8000:8000 -e WEB_TOKEN -e NETRA_API_KEY $(if $(wildcard $(ENVFILE)),--env-file $(ENVFILE)) -v $(OUT):/work/output $(IMAGE) web
test:         ; docker run --rm --entrypoint python $(IMAGE) -m unittest discover -s tests -v
