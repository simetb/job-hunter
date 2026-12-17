# Installs what the tests need, for your Windows user. winget will ask you to accept its terms.
$ErrorActionPreference = 'Stop'
$source = (Resolve-Path "$PSScriptRoot\..\..").ProviderPath
$target = "$env:USERPROFILE\job-hunter-test"

function Install-Package($id, $program) {
    if ($program -and (Get-Command $program -ErrorAction SilentlyContinue)) { Write-Host "$id is already installed."; return }
    Write-Host "`n== $id"
    winget install --exact --id $id --source winget
}
Install-Package 'Python.Python.3.13' $null
Install-Package 'Google.Chrome' $null
Install-Package 'Anthropic.ClaudeCode' 'claude'
Install-Package 'OpenAI.Codex' 'codex'
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')

# Copied to the Windows disk: cmd.exe does not work in network folders.
Write-Host "`n== Program copy"
robocopy $source "$target\app" /MIR /XD results venv /NFL /NDL /NJH /NJS | Out-Null

Write-Host "== WeasyPrint 70.0 (32 MB, Kozea GitHub)"
if (-not (Test-Path "$target\weasyprint")) {
    $zip = "$target\weasyprint.zip"
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest 'https://github.com/Kozea/WeasyPrint/releases/download/v70.0/weasyprint-windows-onedir.zip' -OutFile $zip
    Expand-Archive $zip "$target\weasyprint"
    Remove-Item $zip
}

Write-Host "== Python environment"
$python = "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"
if (-not (Test-Path $python)) { $python = (Get-Command py).Source; & $python -3.13 -m venv "$target\venv" } else { & $python -m venv "$target\venv" }
& "$target\venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r "$target\app\backend\requirements-dev.txt" -r "$target\app\runner\requirements.txt"
if ($LASTEXITCODE) { throw 'The Python dependencies could not be installed.' }

Write-Host "`nDone. Open a new PowerShell window and log in with: claude auth login  and  codex login"
