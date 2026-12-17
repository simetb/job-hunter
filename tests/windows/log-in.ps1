# Opens the login of both agents, in the browser.
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
Write-Host 'Claude Code login'
claude auth login
Write-Host "`nCodex login"
codex login
