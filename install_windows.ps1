$ErrorActionPreference = 'Stop'
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$dst = Join-Path $env:USERPROFILE ".gemini\config\skills\continuous-take"

if ((Resolve-Path $src).Path -ne (Resolve-Path $dst -ErrorAction SilentlyContinue).Path) {
  New-Item -ItemType Directory -Force -Path $dst | Out-Null
  robocopy $src $dst /E /XD .git __pycache__ /XF *.pyc | Out-Null
  Write-Host "Installed 一镜到底 (CineFlow v2.0) to $dst" -ForegroundColor Green
} else {
  Write-Host "Already located at global skill path: $dst" -ForegroundColor Cyan
}

Write-Host "Checking Python dependencies..."
python -m pip install -q playwright numpy scipy pillow matplotlib fonttools brotli opencv-python
python -m playwright install chromium
node (Join-Path $dst "scripts\test_cineflow.js")
Write-Host "All ready! Restart Antigravity or invoke skill '一镜到底'." -ForegroundColor Green
