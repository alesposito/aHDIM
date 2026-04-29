$workspace = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $workspace
python .\run_app.py
