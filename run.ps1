$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$python = Join-Path $root '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    throw "Python not found at $python. Create the virtual environment first."
}

& $python scripts\generate_sample_policy_pdf.py
& $python -m streamlit run src\streamlit_app.py
