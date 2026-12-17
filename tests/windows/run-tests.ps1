# Runs the tests. With -Chrome it also checks that Claude controls Chrome.
param([switch]$Chrome)
$results = "$PSScriptRoot\..\..\results"
New-Item -ItemType Directory -Force $results | Out-Null
$results = (Resolve-Path $results).ProviderPath
$base = "$env:USERPROFILE\job-hunter-test"
robocopy (Resolve-Path "$PSScriptRoot\..\..").ProviderPath "$base\app" /MIR /XD results venv /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -ge 8) { throw "The program could not be copied (robocopy $LASTEXITCODE)" }
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
Set-Location $base
if (-not $Chrome) {
    Write-Host 'Updating the dependencies...'
    & "$base\venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r "$base\app\backend\requirements-dev.txt" -r "$base\app\runner\requirements.txt"
}
$extra = @(); if ($Chrome) { $extra += '--chrome' }
& "$base\venv\Scripts\python.exe" "$base\app\tests\windows\run_tests.py" $results @extra
