<#
 LastBook Map Downloader - dependency installer for Windows (GH IT Services)

 What it does: looks for Python 3.9 or later with tkinter (the window) and the SQLite features the program needs (R-tree, FTS5);
 if Python is missing it installs it with winget (Windows Package Manager, built in to current Windows 10 and 11), or opens the
 python.org download page; creates a Desktop shortcut and a Start Menu shortcut; and offers to run the self-test.
 It does not change system settings, and installs for the current user only.

 Start it by double-clicking install_windows.bat. From PowerShell:
   powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 [-Yes] [-DryRun] [-NoShortcut] [-SelfTest]
     -Yes         do not ask questions
     -DryRun      show what would be done, change nothing
     -NoShortcut  do not create shortcuts
     -SelfTest    run the self-test at the end without asking
#>
param([switch]$Yes, [switch]$DryRun, [switch]$NoShortcut, [switch]$SelfTest)

$ErrorActionPreference = 'Stop'
$AppName = 'LastBook Map Downloader'
$Here    = Split-Path -Parent $MyInvocation.MyCommand.Path
$Script  = Join-Path $Here 'lastbook_map_downloader.py'

function Say($t)  { Write-Host $t }
function Ok($t)   { Write-Host "  [ OK ] $t" -ForegroundColor Green }
function Bad($t)  { Write-Host "  [FAIL] $t" -ForegroundColor Red }
function Note($t) { Write-Host "  [ .. ] $t" }
function Ask($q)  {
    if ($Yes) { return $true }
    $r = Read-Host "$q [y/N]"
    return ($r -match '^(y|yes)$')
}
function Finish([int]$code) {
    if (-not $Yes) { Read-Host 'Press Enter to close' | Out-Null }
    exit $code
}

# Python code for the checks lives in temporary .py files, never on the command line: Windows PowerShell 5.1 strips the double quotes
# out of arguments passed to programs, which used to make the SQLite check fail for a perfectly good Python.
$CodeVersion = @'
import sys
sys.exit(0 if sys.version_info >= (3, 9) else 1)
'@
$CodeTk = @'
import tkinter
'@
$CodeSqlite = @'
import sqlite3
c = sqlite3.connect(':memory:')
c.execute('CREATE VIRTUAL TABLE t USING rtree(id, a, b)')
c.execute('CREATE VIRTUAL TABLE f USING fts5(x)')
'@
$CodeInfo = @'
import sys
print(sys.executable)
print(sys.version.split()[0])
'@

# Runs Python code (a string) with the given Python (an array: the program and any leading arguments).
# Returns @{ Ok = $true/$false; Output = what it printed, including error text }.
function Invoke-PyCode([string[]]$Py, [string]$Code) {
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('lbmd_check_' + [guid]::NewGuid().ToString('N') + '.py')
    $old = $ErrorActionPreference
    try {
        Set-Content -Path $tmp -Value $Code -Encoding ASCII
        $exe = $Py[0]; $lead = @(); if ($Py.Length -gt 1) { $lead = $Py[1..($Py.Length - 1)] }
        $ErrorActionPreference = 'Continue'          # native stderr text must not become a terminating error
        $out = (& $exe @lead $tmp 2>&1 | Out-String)
        $ok = ($LASTEXITCODE -eq 0)
        return @{ Ok = $ok; Output = $out.Trim() }
    } catch {
        return @{ Ok = $false; Output = $_.Exception.Message }
    } finally {
        $ErrorActionPreference = $old
        Remove-Item -Path $tmp -ErrorAction SilentlyContinue
    }
}

function Find-Python {
    # Candidates, best first. The Microsoft Store "python.exe" stub fails the version test below, so it is skipped automatically.
    $cands = @()
    if (Get-Command py -ErrorAction SilentlyContinue)      { $cands += ,@('py', '-3') }
    if (Get-Command python -ErrorAction SilentlyContinue)  { $cands += ,@('python') }
    if (Get-Command python3 -ErrorAction SilentlyContinue) { $cands += ,@('python3') }
    foreach ($root in @("$env:LOCALAPPDATA\Programs\Python", $env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($root -and (Test-Path $root)) {
            Get-ChildItem -Path $root -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending | ForEach-Object {
                    $p = Join-Path $_.FullName 'python.exe'
                    if (Test-Path $p) { $cands += ,@($p) }
                }
        }
    }
    foreach ($c in $cands) {
        if ((Invoke-PyCode $c $CodeVersion).Ok) { return ,$c }
    }
    return $null
}

function Get-Info([string[]]$Py) {
    $r = Invoke-PyCode $Py $CodeInfo
    $lines = @($r.Output -split "`r?`n")
    return @{ Exe = $lines[0]; Version = $lines[1] }
}

Say ''
Say "== $AppName : dependency installer (Windows) =="
if (-not (Test-Path $Script)) { Bad "lastbook_map_downloader.py is not next to this installer ($Here)."; Finish 1 }

Say ''
Say '1. Checking what is installed'
$py = Find-Python
$need = $false
if ($py) {
    $info = Get-Info $py
    Ok "Python $($info.Version) ($($info.Exe))"
    $tk = Invoke-PyCode $py $CodeTk
    if ($tk.Ok) { Ok 'tkinter (the window) is available' }
    else { Bad 'tkinter is missing'; Note $tk.Output; $need = $true }
    $sq = Invoke-PyCode $py $CodeSqlite
    if ($sq.Ok) { Ok "SQLite has R-tree and FTS5 (the map index and Lastbook's search)" }
    else { Bad "This Python's SQLite lacks R-tree or FTS5"; Note $sq.Output; $need = $true }
} else {
    Bad 'Python 3.9 or later was not found'
    $need = $true
}

if ($need) {
    Say ''
    Say '2. Installing what is missing'
    $haveWinget = [bool](Get-Command winget -ErrorAction SilentlyContinue)
    if ($py) {
        # Python is there but lacks tkinter: the official installer includes it; repairing needs the person to tick "tcl/tk and IDLE".
        Bad 'This Python was installed without tkinter or with a limited SQLite.'
        Note 'Open Settings > Apps > Installed apps > Python > Modify > Modify, and make sure "tcl/tk and IDLE" is ticked.'
        Note 'Or install the official Python from https://www.python.org/downloads/windows/ (keep "tcl/tk and IDLE" ticked).'
        if ($haveWinget -and ($DryRun -or (Ask 'Install Python 3.12 from winget as well (current user only)?'))) {
            Note 'winget install -e --id Python.Python.3.12 --scope user'
            if (-not $DryRun) { winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements }
        } else { Finish 1 }
    } elseif ($haveWinget) {
        Note 'winget found. It can install Python 3.12 for the current user (no administrator rights needed).'
        if ($DryRun -or (Ask 'Run: winget install -e --id Python.Python.3.12 --scope user ?')) {
            Note 'winget install -e --id Python.Python.3.12 --scope user'
            if (-not $DryRun) { winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements }
        } else { Say 'Nothing installed.'; Finish 1 }
    } else {
        Note 'winget was not found. Install Python by hand:'
        Note '  1. Open https://www.python.org/downloads/windows/ and download the latest Python 3 installer.'
        Note '  2. Run it, tick "Add python.exe to PATH", and keep "tcl/tk and IDLE" ticked.'
        Note '  3. Run this installer again.'
        if ($DryRun) { Note 'would open that page in your browser' }
        elseif (Ask 'Open that page in your browser now?') { Start-Process 'https://www.python.org/downloads/windows/' }
        Finish 1
    }
    if (-not $DryRun) {
        $py = Find-Python
        if ($py -and (Invoke-PyCode $py $CodeTk).Ok -and (Invoke-PyCode $py $CodeSqlite).Ok) {
            $info = Get-Info $py
            Ok "Python $($info.Version) with tkinter is installed now ($($info.Exe))"
        } else {
            Bad 'Python was installed but cannot be used from this window yet.'
            Note 'Close this window, open a new one, and run the installer again (Windows needs a new session to see the new PATH).'
            Finish 1
        }
    }
} else {
    Say ''
    Say '2. Nothing to install'
}

Say ''
Say '3. Shortcuts'
if ((-not $NoShortcut) -and $py) {
    $exe = (Get-Info $py).Exe
    $wexe = Join-Path (Split-Path $exe) 'pythonw.exe'      # pythonw runs the window without a black console behind it
    if (-not (Test-Path $wexe)) { $wexe = $exe }
    # Desktop and Start Menu folders; a folder that Windows cannot name (some managed PCs) is skipped, not an error.
    $targets = @()
    foreach ($folder in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
        if ($folder) { $targets += (Join-Path $folder "$AppName.lnk") }
    }
    if ($DryRun) { foreach ($t in $targets) { Note "would create $t" } }
    else {
        try {
            $shell = New-Object -ComObject WScript.Shell
            foreach ($t in $targets) {
                $lnk = $shell.CreateShortcut($t)
                $lnk.TargetPath = $wexe
                $lnk.Arguments = '"' + $Script + '"'
                $lnk.WorkingDirectory = $Here
                $lnk.Description = "$AppName (GH IT Services)"
                $lnk.IconLocation = "$wexe,0"
                $lnk.Save()
                Ok "Shortcut: $t"
            }
        } catch { Bad "Could not create shortcuts: $($_.Exception.Message). You can still start the program with: `"$exe`" `"$Script`"" }
        # A plain launcher too, in the program's own folder
        $bat = Join-Path $Here "$AppName.bat"
        Set-Content -Path $bat -Encoding ASCII -Value "@echo off`r`nstart `"`" `"$wexe`" `"$Script`""
        Ok "Launcher: $bat"
    }
} else { Note 'Skipped' }

Say ''
Say '4. Self-test'
if ($DryRun) { Note 'would offer to run the self-test' }
elseif ($py -and ($SelfTest -or (Ask 'Run the self-test now? It builds a tiny test map and tries to reach Geofabrik (needs the internet).'))) {
    $exe = $py[0]; $lead = @(); if ($py.Length -gt 1) { $lead = $py[1..($py.Length - 1)] }
    & $exe @lead $Script selftest
} else { Note 'Skipped. Run it any time:  python lastbook_map_downloader.py selftest' }

Say ''
Say "Done. Start the program from the Desktop or Start Menu shortcut ($AppName)."
Finish 0
