# Run from the same PowerShell session where GEMINI_API_KEY is set.
[CmdletBinding()]
param([switch]$ValidateOnly)
$ErrorActionPreference = 'Stop'

if (!$ValidateOnly -and [string]::IsNullOrWhiteSpace($env:GEMINI_API_KEY)) {
    throw 'GEMINI_API_KEY is missing from this shell.'
}

$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$root = Join-Path $env:TEMP 'dawak-mcp-check'
$envFile = Join-Path $root 'redesign.env'
$overlay = Join-Path $root 'redesign.compose.yaml'
if (!(Test-Path -LiteralPath $envFile -PathType Leaf) -or !(Test-Path -LiteralPath $overlay -PathType Leaf)) {
    throw 'The existing isolated MCP preview configuration is missing.'
}
$project = 'dawak-mcp-check'
$dbName = "${project}-db-1"
$docker = (Get-Command docker.exe -CommandType Application).Source
$ids = @(& $docker container ls --all --quiet --filter ('name=^/{0}$' -f $dbName))
if ($LASTEXITCODE -ne 0) {
    throw 'Docker could not list containers. Check that Docker Desktop is running and the Docker context is correct.'
}
if ($ids.Count -eq 0) {
    throw "The isolated MCP preview database container '$dbName' was not found."
}
if ($ids.Count -ne 1) {
    throw "Docker returned more than one match for '$dbName'."
}
$inspection = & $docker container inspect $ids[0]
if ($LASTEXITCODE -ne 0) {
    throw "Docker found '$dbName' but could not inspect it."
}
$details = ($inspection -join [Environment]::NewLine) | ConvertFrom-Json
if ($details.Name -ne "/$dbName" -or
    $details.Config.Labels.'com.docker.compose.project' -ne $project -or
    $details.Config.Labels.'com.docker.compose.service' -ne 'db') {
    throw "Container '$dbName' did not match the expected Compose project and service."
}
if (!$details.State.Running) {
    throw "The isolated database container '$dbName' exists but is stopped."
}
$compose = @('compose', '--env-file', $envFile, '-p', $project,
    '-f', (Join-Path $repo 'compose.yaml'), '-f', $overlay, '-f', (Join-Path $repo 'compose.mcp.yaml'))
$oldProvider = $env:LLM_PROVIDER
try {
    $env:LLM_PROVIDER = 'gemini'
    & $docker @compose config --quiet
    if ($LASTEXITCODE) { throw 'Compose configuration did not validate.' }
    if ($ValidateOnly) {
        Write-Host 'Isolated database identity, running state, and Compose configuration verified.'
        return
    }
    & $docker @compose up -d --no-deps --build --wait --wait-timeout 120 web
    if ($LASTEXITCODE) { throw 'The isolated web service did not become ready.' }
    Write-Host 'Open https://127.0.0.1:8448/assistant using the synthetic patient account.'
    Write-Host 'For a live test, ask to search for Feverelle, check availability and prepare a one-unit reservation.'
    Write-Host 'Verify search and availability steps before choosing whether to confirm.'
}
finally {
    $env:LLM_PROVIDER = $oldProvider
}
