# Abre el inicio de sesión de los dos agentes, en el navegador.
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
Write-Host 'Inicio de sesión de Claude Code'
claude auth login
Write-Host "`nInicio de sesión de Codex"
codex login
