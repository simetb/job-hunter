# Prueba el instalador: instalar, abrir desde el acceso, crear un PDF, actualizar, desinstalar y volver a instalar.
$raiz = (Resolve-Path "$PSScriptRoot\..\..").ProviderPath
$carpeta = "$raiz\resultados\$(Get-Date -Format yyyyMMdd-HHmmss)-instalador"
New-Item -ItemType Directory -Force $carpeta | Out-Null
$programa = "$env:LOCALAPPDATA\Programs\Job Hunter"
$datos = "$env:LOCALAPPDATA\JobHunter"
$menu = [Environment]::GetFolderPath('Programs') + '\Job Hunter'
$informe = [ordered]@{}

function Anotar($nombre, $bloque) {
    Write-Host "== $nombre"
    $inicio = Get-Date
    try { $r = & $bloque } catch { $r = "ERROR: $_" }
    $informe[$nombre] = "$r ($([math]::Round(((Get-Date) - $inicio).TotalSeconds, 1)) s)"
    Write-Host "   $($informe[$nombre])"
    $informe | ConvertTo-Json | Set-Content -Encoding UTF8 "$carpeta\informe.json"
}
function Responde { try { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:3000/api/health).StatusCode -eq 200 } catch { $false } }
function Esperar($condicion, $segundos) {
    $limite = (Get-Date).AddSeconds($segundos)
    while (-not (& $condicion)) { if ((Get-Date) -gt $limite) { throw 'se agotó el tiempo' }; Start-Sleep 1 }
}
function Instalar {
    $p = Start-Process $exe -ArgumentList '/S' -PassThru -Wait
    if ($p.ExitCode) { throw "código $($p.ExitCode)" }
    (Get-Content "$programa\VERSION" -TotalCount 1)
}
function Abrir { Start-Process "$menu\Job Hunter.lnk"; Esperar { Responde } 90; 'responde' }

$origen = Get-ChildItem "$raiz\instaladores\JobHunter-*-instalar.exe" | Sort-Object LastWriteTime | Select-Object -Last 1
$exe = "$env:TEMP\$($origen.Name)"
Copy-Item $origen.FullName $exe -Force

Anotar 'cerrar la copia de pruebas' {
    $p = "$env:USERPROFILE\job-hunter-prueba"
    if ((Responde) -and (Test-Path "$p\venv")) { & "$p\venv\Scripts\python.exe" "$p\app\programa.py" cerrar }
    if (Responde) { throw 'el puerto 3000 sigue ocupado' }; 'correcto'
}
Anotar 'instalar' { Instalar }
Anotar 'accesos' { (Get-ChildItem $menu, ([Environment]::GetFolderPath('Desktop')) -Filter '*Job Hunter.lnk').Name -join ', ' }
Anotar 'abrir' { Abrir }
Anotar 'ventana propia' {
    Esperar { $script:v = Get-Process chrome, msedge -ErrorAction SilentlyContinue | Where-Object MainWindowTitle -eq 'Job Hunter'; $v } 30
    $v.ProcessName -join ', '
}
Anotar 'ejecutor' { Esperar { (Invoke-RestMethod http://127.0.0.1:3000/api/search).ejecutor_conectado } 30; 'conectado' }
Anotar 'diagnóstico' {
    # La aplicación lo lanza sola al abrirse por primera vez.
    try { Invoke-RestMethod http://127.0.0.1:3000/api/tasks -Method Post -ContentType 'application/json' -Body '{"tipo":"diagnostico"}' | Out-Null } catch { }
    Esperar { $script:t = (Invoke-RestMethod http://127.0.0.1:3000/api/tasks) | Where-Object tipo -eq 'diagnostico'; $t.estado -in 'completada', 'error' } 60
    "$($t.estado) $($t.error) $($t.resultado.agentes | ConvertTo-Json -Compress)"
}
Anotar 'PDF' {
    $py = "$env:TEMP\jh_pdf.py"
    Set-Content -Encoding UTF8 $py @'
import os, sys
from pathlib import Path
os.environ["WEASYPRINT_DLL_DIRECTORIES"] = str(Path(sys.executable).parents[1] / "pango")
from weasyprint import HTML
import pdf
destino = Path(sys.argv[1])
HTML(string="<h1>Íñigo Peña</h1><p>CV de prueba con fi, fl y €").write_pdf(destino)
assert "Íñigo Peña" in pdf.texto(destino)
print("correcto")
'@
    $s = & "$programa\python\python.exe" $py "$carpeta\prueba.pdf" 2>&1 | Out-String
    $s.Trim()
}
Anotar 'actualizar con el programa abierto' { Instalar }
Anotar 'cerrar la ventana cierra el programa' {
    Abrir | Out-Null
    Esperar { $script:v = Get-Process chrome, msedge -ErrorAction SilentlyContinue | Where-Object MainWindowTitle -eq 'Job Hunter'; $v } 30
    Start-Sleep 12  # termina la comprobación inicial de los agentes
    $v | ForEach-Object { $_.CloseMainWindow() } | Out-Null
    Esperar { -not (Responde) } 40; 'correcto'
}
Anotar 'desinstalar' {
    Start-Process "$programa\desinstalar.exe" -ArgumentList '/S' -Wait
    Esperar { -not (Test-Path $programa) } 60
    if (-not (Test-Path "$datos\data\preferences.json")) { throw 'no se conservan los datos' }
    if (Test-Path $menu) { throw 'quedan accesos en el menú' }
    'correcto; los datos se conservan'
}
Anotar 'instalar de nuevo' { Instalar }
Anotar 'abrir de nuevo' { Abrir }
if (Test-Path "$datos\runtime\programa.log") { Get-Content "$datos\runtime\programa.log" -Tail 40 | Set-Content -Encoding UTF8 "$carpeta\programa.log" }
Write-Host "`nTerminado. Job Hunter queda instalado y abierto."
