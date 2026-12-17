# Tests the installer: install, open from the shortcut, create a PDF, update, uninstall and install again.
$root = (Resolve-Path "$PSScriptRoot\..\..").ProviderPath
$folder = "$root\results\$(Get-Date -Format yyyyMMdd-HHmmss)-installer"
New-Item -ItemType Directory -Force $folder | Out-Null
$program = "$env:LOCALAPPDATA\Programs\Job Hunter"
$data = "$env:LOCALAPPDATA\JobHunter"
$menu = [Environment]::GetFolderPath('Programs') + '\Job Hunter'
$report = [ordered]@{}

function Note($name, $block) {
    Write-Host "== $name"
    $start = Get-Date
    try { $r = & $block } catch { $r = "ERROR: $_" }
    $report[$name] = "$r ($([math]::Round(((Get-Date) - $start).TotalSeconds, 1)) s)"
    Write-Host "   $($report[$name])"
    $report | ConvertTo-Json | Set-Content -Encoding UTF8 "$folder\report.json"
}
function Responds { try { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:3000/api/health).StatusCode -eq 200 } catch { $false } }
function Wait-For($condition, $seconds) {
    $limit = (Get-Date).AddSeconds($seconds)
    while (-not (& $condition)) { if ((Get-Date) -gt $limit) { throw 'timed out' }; Start-Sleep 1 }
}
function Install-App {
    $p = Start-Process $exe -ArgumentList '/S' -PassThru -Wait
    if ($p.ExitCode) { throw "exit code $($p.ExitCode)" }
    (Get-Content "$program\VERSION" -TotalCount 1)
}
function Open-App { Start-Process "$menu\Job Hunter.lnk"; Wait-For { Responds } 90; 'responds' }

$source = Get-ChildItem "$root\installers\JobHunter-*-setup.exe" | Sort-Object LastWriteTime | Select-Object -Last 1
$exe = "$env:TEMP\$($source.Name)"
Copy-Item $source.FullName $exe -Force

Note 'close the test copy' {
    $p = "$env:USERPROFILE\job-hunter-test"
    if ((Responds) -and (Test-Path "$p\venv")) { & "$p\venv\Scripts\python.exe" "$p\app\launcher.py" close }
    if (Responds) { throw 'port 3000 is still in use' }; 'correct'
}
Note 'install' { Install-App }
Note 'shortcuts' { (Get-ChildItem $menu, ([Environment]::GetFolderPath('Desktop')) -Filter '*Job Hunter.lnk').Name -join ', ' }
Note 'open' { Open-App }
Note 'own window' {
    Wait-For { $script:v = Get-Process chrome, msedge -ErrorAction SilentlyContinue | Where-Object MainWindowTitle -eq 'Job Hunter'; $v } 30
    $v.ProcessName -join ', '
}
Note 'runner' { Wait-For { (Invoke-RestMethod http://127.0.0.1:3000/api/search).runner_connected } 30; 'connected' }
Note 'diagnostics' {
    # The application starts it by itself on its first launch.
    try { Invoke-RestMethod http://127.0.0.1:3000/api/tasks -Method Post -ContentType 'application/json' -Body '{"type":"diagnostics"}' | Out-Null } catch { }
    Wait-For { $script:t = (Invoke-RestMethod http://127.0.0.1:3000/api/tasks) | Where-Object type -eq 'diagnostics'; $t.status -in 'completed', 'error' } 60
    "$($t.status) $($t.error) $($t.result.agents | ConvertTo-Json -Compress)"
}
Note 'PDF' {
    $py = "$env:TEMP\jh_pdf.py"
    Set-Content -Encoding UTF8 $py @'
import os, sys
from pathlib import Path
os.environ["WEASYPRINT_DLL_DIRECTORIES"] = str(Path(sys.executable).parents[1] / "pango")
from weasyprint import HTML
import pdf
target = Path(sys.argv[1])
HTML(string="<h1>Íñigo Peña</h1><p>Test CV with fi, fl and €").write_pdf(target)
assert "Íñigo Peña" in pdf.extract_text(target)
print("correct")
'@
    $s = & "$program\python\python.exe" $py "$folder\test.pdf" 2>&1 | Out-String
    $s.Trim()
}
Note 'update with the program open' { Install-App }
Note 'closing the window closes the program' {
    Open-App | Out-Null
    Wait-For { $script:v = Get-Process chrome, msedge -ErrorAction SilentlyContinue | Where-Object MainWindowTitle -eq 'Job Hunter'; $v } 30
    Start-Sleep 12  # the initial check of the agents finishes
    $v | ForEach-Object { $_.CloseMainWindow() } | Out-Null
    Wait-For { -not (Responds) } 40; 'correct'
}
Note 'uninstall' {
    Start-Process "$program\uninstall.exe" -ArgumentList '/S' -Wait
    Wait-For { -not (Test-Path $program) } 60
    if (-not (Test-Path "$data\data\preferences.json")) { throw 'the data is not kept' }
    if (Test-Path $menu) { throw 'shortcuts remain in the menu' }
    'correct; the data is kept'
}
Note 'install again' { Install-App }
Note 'open again' { Open-App }
if (Test-Path "$data\runtime\launcher.log") { Get-Content "$data\runtime\launcher.log" -Tail 40 | Set-Content -Encoding UTF8 "$folder\launcher.log" }
Write-Host "`nDone. Job Hunter is installed and open."
