# Abre o cierra Job Hunter con lo instalado para las pruebas.
param([string]$Orden)
$base = "$env:USERPROFILE\job-hunter-prueba"
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
$dll = Get-ChildItem "$base\weasyprint" -Recurse -Filter 'libgobject-2.0-0.dll' | Select-Object -First 1
$env:WEASYPRINT_DLL_DIRECTORIES = $dll.DirectoryName
Set-Location $base
& "$base\venv\Scripts\python.exe" "$base\app\programa.py" $Orden
