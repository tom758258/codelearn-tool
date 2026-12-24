# Windows entry point for shared release acceptance.
& python -B (Join-Path $PSScriptRoot 'release_acceptance.py') @args
exit $LASTEXITCODE
