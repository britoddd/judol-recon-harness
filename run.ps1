# Windows entry point: the same targets as the Makefile, for Docker Desktop. No Ubuntu, WSL distro or make needed.
# Usage:  .\run <target> [-Domain site.com] [-Approve] [-Dry] [-Keyword gacor] [-Days 3] [-Domains "a.com b.com"] [-Sites sites.txt] [-Sheet]
param(
    [Parameter(Position = 0)][string]$Target = 'help',
    [string]$Domain, [switch]$Approve, [switch]$Dry,
    [string]$Keyword = 'gacor', [int]$Days = 3,
    [string]$Domains = '', [string]$Sites, [switch]$Sheet,
    [string]$InputFile = 'input.json', [string]$Image = 'judol-recon'
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$Out = Join-Path $PSScriptRoot 'output'
New-Item -ItemType Directory -Force $Out | Out-Null

function Invoke-Docker([string[]]$a) { & docker @a; if ($LASTEXITCODE) { exit $LASTEXITCODE } }

# Keys are passed at run time (shell env or secrets.env), never baked into the image.
$envArgs = @('-e', 'NETRA_API_KEY', '-e', 'URLSCAN_API_KEY', '-e', 'HARNESS_DELAY', '-e', 'HARNESS_UA',
             '-e', 'AI_BASE_URL', '-e', 'AI_MODEL', '-e', 'AI_API_KEY', '--add-host=host.docker.internal:host-gateway')
if (Test-Path secrets.env) { $envArgs += @('--env-file', 'secrets.env') }
$vol = @('-v', "${Out}:/work/output")
$flags = @()
if ($Domain) { $flags += @('--domain', $Domain) }
if ($Approve) { $flags += '--approve' }
if ($Dry) { $flags += '--dry-run' }
# input.json is optional; mount it only when it exists.
$inArgs = @(); $inFlag = @()
if (Test-Path $InputFile) {
    $inArgs = @('-v', "$((Resolve-Path $InputFile).Path):/work/input.json:ro")
    $inFlag = @('--input', '/work/input.json')
}

function Invoke-Setup {
    Write-Host '1/3 Checking the machine'
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'docker missing: install Docker Desktop (README, step 2)' }
    & docker info *> $null
    if ($LASTEXITCODE) { throw 'Docker Desktop is not running: start it, wait for "Engine running", then run setup again' }
    Write-Host "  ok    $(docker --version)"
    Write-Host '2/3 Secrets file'
    if (-not (Test-Path secrets.env)) { Copy-Item secrets.env.example secrets.env; Write-Host '  ok    created secrets.env from secrets.env.example' }
    else { Write-Host '  ok    secrets.env exists (not shown)' }
    if (Select-String -Path secrets.env -Pattern '^NETRA_API_KEY=\S' -Quiet) { Write-Host '  ok    NETRA_API_KEY is filled' }
    else { Write-Host '  warn  NETRA_API_KEY is empty: open secrets.env in your editor and paste the team key (README, step 5)' }
    & git check-ignore -q secrets.env
    if ($LASTEXITCODE) { throw 'secrets.env is NOT in .gitignore: do not commit' }
    Write-Host '  ok    secrets.env is ignored by git'
    Write-Host '3/3 Building the image (first time: 5-10 minutes)'
    Invoke-Docker @('build', '-t', $Image, '.')
    Write-Host "`nDone. Next: fill secrets.env in your editor, then  .\run doctor  and  .\run serve"
}

switch ($Target) {
    'setup'  { Invoke-Setup }
    'build'  { Invoke-Docker @('build', '-t', $Image, '.') }
    'doctor' { Invoke-Docker (@('run', '--rm') + $envArgs + $vol + @($Image, 'doctor')) }
    'serve'  { Invoke-Docker (@('run', '--rm', '-it', '-p', '127.0.0.1:8000:8000') + $envArgs + $vol + @($Image, 'web')) }
    'ask'    { Invoke-Docker (@('run', '--rm', '-it') + $envArgs + $vol + $inArgs + @($Image) + $inFlag + @('chat') + $flags) }
    'hunt'   { Invoke-Docker (@('run', '--rm') + $vol + @($Image, 'hunt', '--keyword', $Keyword, '--days', "$Days")) }
    'triage' {
        $s = @(); $l = @(); $sh = @()
        if ($Sites) { $s = @('-v', "$((Resolve-Path $Sites).Path):/work/sites.txt:ro"); $l = @('--list', '/work/sites.txt') }
        if ($Sheet) { $sh = @('--sheet') }
        Invoke-Docker (@('run', '--rm') + $envArgs + $vol + $s + @($Image, 'triage', '--domains', $Domains) + $l + $sh)
    }
    'test'   { Invoke-Docker @('run', '--rm', '--entrypoint', 'python', $Image, '-m', 'unittest', 'discover', '-s', 'tests', '-v') }
    { $_ -in 'recon', 'cluster', 'claims', 'dossier', 'report-draft', 'all', 'dashboard' } {
        Invoke-Docker (@('run', '--rm') + $envArgs + $vol + $inArgs + @($Image) + $inFlag + @($Target) + $flags)
    }
    default {
        Write-Host 'Targets: setup build doctor serve all recon cluster claims dossier report-draft dashboard ask hunt triage test'
        Write-Host 'Example: .\run all -Domain site.com    .\run recon -Domain site.com -Dry'
    }
}
