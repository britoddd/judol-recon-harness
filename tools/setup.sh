#!/bin/sh
# make setup: prepare this machine for the harness. Safe to run again. Never prints secret values.
set -u
ok()   { printf '  ok    %s\n' "$1"; }
warn() { printf '  warn  %s\n' "$1"; }
fail() { printf '  FAIL  %s\n' "$1"; FAILED=1; }
FAILED=0
cd "$(dirname "$0")/.." || exit 1

echo "1/4 Checking the machine"
[ "$(uname -s)" = "Linux" ] && ok "Linux" || warn "not Linux: use the Ubuntu VM or WSL2 (see README, Requirements)"
command -v git >/dev/null 2>&1 && ok "git" || fail "git missing: sudo apt install -y git"
if ! command -v docker >/dev/null 2>&1; then
  fail "docker missing: see README, step 2 (Install Docker)"
elif ! docker info >/dev/null 2>&1; then
  fail "docker needs sudo: run  sudo usermod -aG docker \$USER  then log out and back in (or: newgrp docker)"
else
  ok "docker $(docker --version | sed 's/Docker version //; s/,.*//')"
fi
free_gb=$(df -Pk . | awk 'NR==2 {print int($4/1048576)}')
[ "${free_gb:-0}" -ge 6 ] && ok "disk: ${free_gb} GB free" || warn "disk: ${free_gb:-?} GB free, the image needs about 5 GB"
[ "$FAILED" = 0 ] || { echo; echo "Fix the FAIL lines above, then run make setup again."; exit 1; }

echo "2/4 Secrets file"
if [ -f secrets.env ]; then
  ok "secrets.env exists (not shown)"
else
  cp secrets.env.example secrets.env && ok "created secrets.env from secrets.env.example"
fi
chmod 600 secrets.env && ok "secrets.env readable by you only"
grep -q '^NETRA_API_KEY=[^[:space:]]' secrets.env && ok "NETRA_API_KEY is filled" \
  || warn "NETRA_API_KEY is empty: open secrets.env in your editor and paste the team key (README, step 5)"
git check-ignore -q secrets.env && ok "secrets.env is ignored by git" || fail "secrets.env is NOT in .gitignore: do not commit"

echo "3/4 Output folder"
mkdir -p output
owner=$(stat -c %u output 2>/dev/null || echo 1000)
if [ "$owner" = "1000" ] || [ "$(id -u)" = "1000" ]; then
  ok "output/ (the container writes as uid 1000)"
else
  warn "output/ is owned by uid $owner; the container writes as 1000: run  sudo chown -R 1000:1000 output"
fi

echo "4/4 Building the image (first time: 5-10 minutes)"
docker build -t judol-recon . >/tmp/judol-build.log 2>&1 && ok "image judol-recon built" \
  || { fail "docker build failed: last lines of /tmp/judol-build.log below"; tail -n 20 /tmp/judol-build.log; exit 1; }

echo
echo "Done. Next:"
echo "  1. Fill secrets.env in your editor (README, step 5). Do not paste keys into a chat."
echo "  2. make doctor     checks keys, tools, Netra and the team sheet"
echo "  3. make serve      then open http://localhost:8000"
