# Windows entry point for the shared desktop build.
& python -B (Join-Path $PSScriptRoot 'build_desktop.py') @args
exit $LASTEXITCODE
