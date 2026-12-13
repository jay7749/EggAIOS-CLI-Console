# Compatibility entry point for operators using PowerShell.
$ErrorActionPreference = 'Stop'
$installer = Join-Path $PSScriptRoot 'install_clis.py'
& py -3.12 $installer
exit $LASTEXITCODE
