# Runs everything inside the container. Output lands in ./output on the host.
# New here? Read README.md, then: make setup, fill secrets.env, make doctor, make serve.
IMAGE  ?= judol-recon
INPUT  ?= input.json
OUT    ?= $(CURDIR)/output
APPROVE ?=
DRY    ?=
ENVFILE ?= secrets.env
FLAGS  = $(if $(DOMAIN),--domain $(DOMAIN)) $(if $(APPROVE),--approve) $(if $(DRY),--dry-run)
ENVARGS = -e NETRA_API_KEY -e URLSCAN_API_KEY -e HARNESS_DELAY -e HARNESS_UA -e AI_BASE_URL -e AI_MODEL -e AI_API_KEY --add-host=host.docker.internal:host-gateway $(if $(wildcard $(ENVFILE)),--env-file $(ENVFILE))
# input.json is optional (the web UI keeps team + per-seed input in output/); mount it only when it exists,
# otherwise Docker would create an empty folder named input.json.
INARGS = $(if $(wildcard $(INPUT)),-v $(CURDIR)/$(INPUT):/work/input.json:ro)
INFLAG = $(if $(wildcard $(INPUT)),--input /work/input.json)
# Keys are passed at run time (shell env or secrets.env), never baked into the image.
RUN    = docker run --rm $(ENVARGS) -v $(OUT):/work/output $(INARGS) $(IMAGE) $(INFLAG)

.PHONY: setup doctor hunt triage ask build recon cluster claims dossier report-draft dashboard all test serve
KEYWORD ?= gacor
DAYS    ?= 3
setup:        ; @sh tools/setup.sh
doctor:       ; @mkdir -p $(OUT) && docker run --rm $(ENVARGS) -v $(OUT):/work/output $(IMAGE) doctor
hunt:         ; mkdir -p $(OUT) && docker run --rm -v $(OUT):/work/output $(IMAGE) hunt --keyword $(KEYWORD) --days $(DAYS)
# Quick score triage of many sites: make triage DOMAINS="a.com b.com"  or  make triage SITES=sites.txt
# or every team-sheet row still to check, locked per row so teammates' scanners never repeat one: make triage SHEET=1
DOMAINS ?=
SITES   ?=
SHEET   ?=
triage:       ; mkdir -p $(OUT) && docker run --rm $(ENVARGS) -v $(OUT):/work/output \
                $(if $(SITES),-v $(CURDIR)/$(SITES):/work/sites.txt:ro) $(IMAGE) triage \
                --domains "$(DOMAINS)" $(if $(SITES),--list /work/sites.txt) $(if $(SHEET),--sheet)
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
serve:        ; mkdir -p $(OUT) && docker run --rm -it -p 127.0.0.1:8000:8000 $(ENVARGS) -v $(OUT):/work/output $(IMAGE) web
test:         ; docker run --rm --entrypoint python $(IMAGE) -m unittest discover -s tests -v
