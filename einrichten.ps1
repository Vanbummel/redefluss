# Richtet Redefluss in diesem Ordner ein: Python-Umgebung, Pakete, Modell, Verknüpfung.
# Start über Einrichten.bat. Kann beliebig oft wiederholt werden.
param([switch]$OhneStart)

$ordner = $PSScriptRoot
Set-Location $ordner

function Schritt($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Abbruch($text) { Write-Host "`n$text" -ForegroundColor Red; exit 1 }

function Python-Finden {
    $kandidaten = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in "3.13", "3.12", "3.14", "3.11", "3.10") {
            $pfad = & py "-$v" -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $pfad) { $kandidaten += $pfad.Trim() }
        }
    }
    $kandidaten += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python31*\python.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | ForEach-Object { $_.FullName }
    foreach ($pfad in $kandidaten) {
        & $pfad -c "import sys, tkinter; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 14) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { return $pfad }
    }
    return $null
}

Schritt "Python suchen"
$python = Python-Finden
if (-not $python) {
    Write-Host "Python 3.10 bis 3.14 fehlt auf diesem Rechner."
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Abbruch "Bitte Python von https://www.python.org/downloads/ installieren und Einrichten.bat noch einmal starten."
    }
    $antwort = Read-Host "Python 3.13 jetzt mit winget installieren? (J/n)"
    if ($antwort -and $antwort -notmatch "^[jJyY]") { Abbruch "Abgebrochen." }
    winget install -e --id Python.Python.3.13 --scope user --accept-package-agreements --accept-source-agreements
    $python = Python-Finden
    if (-not $python) { Abbruch "Python wurde installiert, aber nicht gefunden. Bitte Einrichten.bat noch einmal starten." }
}
Write-Host $python

Schritt "Python-Umgebung anlegen"
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $python -m venv .venv }
$py = Join-Path $ordner ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Abbruch "Die Python-Umgebung konnte nicht angelegt werden." }

Schritt "Pakete installieren"
& $py -m pip install --quiet --upgrade pip
& $py -m pip install --quiet -r requirements.txt
if ($LASTEXITCODE -ne 0) { Abbruch "Die Pakete konnten nicht installiert werden. Besteht eine Internetverbindung?" }

# NVIDIA-Karte mit mindestens 3 GB Speicher: Whisper läuft dann auf der Grafikkarte
$speicher = 0
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    $ausgabe = @(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>$null)
    if ($ausgabe.Count -gt 0 -and "$($ausgabe[0])".Trim() -match "^\d+$") { $speicher = [int]"$($ausgabe[0])".Trim() }
}
if ($speicher -ge 3000) {
    Schritt "NVIDIA-Grafikkarte gefunden, lade die CUDA-Bibliotheken (ca. 1,3 GB)"
    & $py -m pip install --quiet nvidia-cublas-cu12 nvidia-cudnn-cu12
    if ($LASTEXITCODE -ne 0) { Write-Host "Das hat nicht geklappt. Redefluss nimmt dann die CPU." -ForegroundColor Yellow }
} else {
    Write-Host "Keine passende NVIDIA-Grafikkarte gefunden. Redefluss nimmt die CPU und ein kleineres Modell."
}

Schritt "Modell laden und testen (beim ersten Mal 0,5 bis 1,6 GB)"
$env:PYTHONIOENCODING = "utf-8"
& $py redefluss.pyw --einrichten
if ($LASTEXITCODE -ne 0) { Abbruch "Das Modell ließ sich nicht laden. Details stehen in redefluss.log." }

Schritt "Verknüpfungen anlegen"
$shell = New-Object -ComObject WScript.Shell
foreach ($ziel in (Join-Path $ordner "Redefluss.lnk"), "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Redefluss.lnk") {
    $lnk = $shell.CreateShortcut($ziel)
    $lnk.TargetPath = Join-Path $ordner ".venv\Scripts\pythonw.exe"
    $lnk.Arguments = '"' + (Join-Path $ordner "redefluss.pyw") + '"'
    $lnk.WorkingDirectory = $ordner
    $logo = Join-Path $ordner "logo.ico"
    $lnk.IconLocation = if (Test-Path $logo) { $logo } else { "$env:SystemRoot\System32\SndVol.exe,0" }
    $lnk.Description = "Redefluss"
    $lnk.Save()
}

Write-Host "`nFertig. Start über Redefluss.lnk in diesem Ordner oder im Startmenü unter Redefluss." -ForegroundColor Green
Write-Host "Diktieren: in ein Textfeld klicken, Strg + Alt + D, sprechen, noch einmal Strg + Alt + D."
if (-not $OhneStart) { Start-Process (Join-Path $ordner "Redefluss.lnk") }
