# Instala lo necesario para las pruebas, en tu usuario de Windows. winget te pedirá aceptar sus condiciones.
$ErrorActionPreference = 'Stop'
$origen = (Resolve-Path "$PSScriptRoot\..\..").ProviderPath
$destino = "$env:USERPROFILE\job-hunter-prueba"

function Instalar($id, $programa) {
    if ($programa -and (Get-Command $programa -ErrorAction SilentlyContinue)) { Write-Host "$id ya está instalado."; return }
    Write-Host "`n== $id"
    winget install --exact --id $id --source winget
}
Instalar 'Python.Python.3.13' $null
Instalar 'Google.Chrome' $null
Instalar 'Anthropic.ClaudeCode' 'claude'
Instalar 'OpenAI.Codex' 'codex'
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')

# Se copia al disco de Windows: cmd.exe no funciona en carpetas de red.
Write-Host "`n== Copia del programa"
robocopy $origen "$destino\app" /MIR /XD resultados venv /NFL /NDL /NJH /NJS | Out-Null

Write-Host "== WeasyPrint 70.0 (32 MB, GitHub de Kozea)"
if (-not (Test-Path "$destino\weasyprint")) {
    $zip = "$destino\weasyprint.zip"
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest 'https://github.com/Kozea/WeasyPrint/releases/download/v70.0/weasyprint-windows-onedir.zip' -OutFile $zip
    Expand-Archive $zip "$destino\weasyprint"
    Remove-Item $zip
}

Write-Host "== Entorno de Python"
$python = "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"
if (-not (Test-Path $python)) { $python = (Get-Command py).Source; & $python -3.13 -m venv "$destino\venv" } else { & $python -m venv "$destino\venv" }
& "$destino\venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r "$destino\app\backend\requirements-dev.txt" -r "$destino\app\runner\requirements.txt"
if ($LASTEXITCODE) { throw 'No se pudieron instalar las dependencias de Python.' }

Write-Host "`nListo. Abre una ventana nueva de PowerShell e inicia sesión con: claude auth login  y  codex login"
