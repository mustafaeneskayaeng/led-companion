$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$launcher = Get-Command py -ErrorAction SilentlyContinue
$python = $null
$pythonArgs = @()

if ($launcher) {
  $python = $launcher.Source
  $pythonArgs = @("-3.14")
} else {
  $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
  $python = $pythonCommand.Source
}

if (-not $python) {
  throw "Python bulunamadi. Python 3.14 kurup PATH'e ekleyin."
}

& $python @pythonArgs --version
if ($LASTEXITCODE -ne 0) {
  throw "Python baslatilamadi."
}

& $python @pythonArgs -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) {
  throw "Gelistirme bagimliliklari kurulamadi."
}

& $python @pythonArgs -m PyInstaller `
  --clean `
  --noconfirm `
  --distpath "dist-github-release" `
  --workpath "build-github-release" `
  "LED Companion.spec"
if ($LASTEXITCODE -ne 0) {
  throw "EXE olusturma basarisiz."
}

Write-Host ""
Write-Host "EXE hazir:"
Write-Host "$PSScriptRoot\dist-github-release\LED Companion\LED Companion.exe"
