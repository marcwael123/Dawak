param([string]$Image = 'dawak-web:production-local')

$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')

function Invoke-Docker {
    docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker $($args[0]) failed." }
}

function New-TestSecret {
    [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
}

function Import-TestSql($Path, $Database) {
    Get-Content -Raw $Path | docker exec -i $testId psql -Xq -v ON_ERROR_STOP=1 -U suite_owner -d $Database
    if ($LASTEXITCODE -ne 0) { throw "Import failed for $Path in $Database." }
}

$testId = 'dawak-production-suite-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$runtime = New-TestSecret
$env:POSTGRES_PASSWORD = New-TestSecret
$env:DB_APP_PASSWORD = $env:POSTGRES_PASSWORD
$env:DAWAK_TEST_RUNTIME_PASSWORD = $runtime
$env:SECRET_KEY = New-TestSecret
$containerCreated = $false
$testsPassed = $false

Invoke-Docker image inspect --format 'Test application image: {{.Id}}' $Image
Invoke-Docker network create --internal $testId | Out-Null
try {
    Invoke-Docker run -d --name $testId --network $testId --network-alias db --tmpfs /var/lib/postgresql/data -e POSTGRES_USER=suite_owner -e POSTGRES_PASSWORD -e POSTGRES_DB=dawak postgres:16-alpine | Out-Null
    $containerCreated = $true
    Invoke-Docker inspect --format 'Test PostgreSQL image: {{.Image}}' $testId
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        docker exec $testId pg_isready -h 127.0.0.1 -U suite_owner -d dawak | Out-Null
        if ($LASTEXITCODE -eq 0) {
            $ready = $true
            break
        }
        Start-Sleep -Seconds 1
    }
    if (!$ready) { throw 'Disposable PostgreSQL did not become ready.' }

    Invoke-Docker exec $testId createdb -U suite_owner dawak_bootstrap
    Invoke-Docker exec $testId createdb -U suite_owner dawak_uninitialized
    foreach ($database in 'dawak', 'dawak_bootstrap') {
        Import-TestSql database/schema.sql $database
        Import-TestSql database/provision-runtime.sql $database
    }
    Import-TestSql database/seed.sql dawak

    # Set the disposable role password through psql without putting it in command arguments.
    $runtime | docker exec -i $testId sh -c 'IFS= read -r raw; pw=$(printf %s "$raw" | tr -d "\r"); test -n "$pw" || exit 9; printf "%s\n%s\n" "$pw" "$pw" | psql -Xq -v ON_ERROR_STOP=1 -U suite_owner -d dawak -c "\password dawak_app"'
    if ($LASTEXITCODE -ne 0) { throw 'Disposable runtime password assignment failed.' }

    $tests = (Resolve-Path tests).Path
    $options = @(
        '--rm', '--network', $testId, '--mount', "type=bind,source=$tests,target=/tests,readonly",
        '-e', 'DAWAK_TEST_DATABASE=1', '-e', 'DAWAK_TEST_HARDENING=1', '-e', 'DAWAK_TEST_RUNTIME_PASSWORD',
        '-e', 'POSTGRES_USER=suite_owner', '-e', 'POSTGRES_PASSWORD', '-e', 'POSTGRES_DB=dawak',
        '-e', 'DB_HOST=db', '-e', 'DB_PORT=5432', '-e', 'SECRET_KEY',
        '-e', 'AWS_EC2_METADATA_DISABLED=true', '-e', 'PYTHONPATH=/app'
    )
    Invoke-Docker run @options -e DB_APP_USER=suite_owner -e DB_APP_PASSWORD $Image python -m unittest discover -s /tests -v
    $env:DB_APP_PASSWORD = $runtime
    Invoke-Docker run @options -e DB_APP_USER=dawak_app -e DB_APP_PASSWORD $Image python -m unittest discover -s /tests -p test_final_workflows.py -v
    $testsPassed = $true
}
finally {
    $cleanupFailed = $false
    if ($containerCreated) {
        docker rm -f $testId | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Could not remove disposable container $testId."
            $cleanupFailed = $true
        }
    }
    docker network rm $testId | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Could not remove disposable network $testId."
        $cleanupFailed = $true
    }
    if ($testsPassed -and $cleanupFailed) { throw 'Tests passed but cleanup failed.' }
}
