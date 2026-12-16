# Build optional Rust accelerator wheel and install into current Python.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\native")
python -m pip install -U maturin -q
maturin build --release
$wheel = Get-ChildItem -Recurse -Filter "forkcast_native-*.whl" |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 1
if (-not $wheel) { throw "wheel not found" }
python -m pip install --force-reinstall $wheel.FullName
python -c "from forkcast import accel; print(accel.probe())"
