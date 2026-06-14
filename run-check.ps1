$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$python = Join-Path $root '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    throw "Python not found at $python. Create the virtual environment first."
}

& $python scripts\generate_sample_policy_pdf.py
& $python src\rag_compliance_checker.py --policy-pdf policies\sample_policy.pdf --text-file samples\sample_input.txt
