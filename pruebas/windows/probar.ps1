# Lanza las pruebas. Con -Chrome comprueba además que Claude controla Chrome.
param([switch]$Chrome)
$resultados = "$PSScriptRoot\..\..\resultados"
New-Item -ItemType Directory -Force $resultados | Out-Null
$resultados = (Resolve-Path $resultados).ProviderPath
$base = "$env:USERPROFILE\job-hunter-prueba"
robocopy (Resolve-Path "$PSScriptRoot\..\..").ProviderPath "$base\app" /MIR /XD resultados venv /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -ge 8) { throw "No se pudo copiar el programa (robocopy $LASTEXITCODE)" }
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
Set-Location $base
if (-not $Chrome) {
    Write-Host 'Actualizando las dependencias...'
    & "$base\venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r "$base\app\backend\requirements-dev.txt" -r "$base\app\runner\requirements.txt"
}
$extra = @(); if ($Chrome) { $extra += '--chrome' }
& "$base\venv\Scripts\python.exe" "$base\app\pruebas\windows\probar.py" $resultados @extra
