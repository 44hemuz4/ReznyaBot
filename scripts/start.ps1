[CmdletBinding()]
param(
    [switch]$Diagnostics
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot

$LogDirectory = Join-Path $ProjectRoot 'logs'
New-Item -ItemType Directory -Force -Path $LogDirectory | Out-Null
$LauncherLog = Join-Path $LogDirectory 'launcher.log'

function Write-LauncherLog {
    param([Parameter(Mandatory = $true)][string]$Message)
    $Line = '{0} {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message
    Add-Content -LiteralPath $LauncherLog -Value $Line -Encoding UTF8
    Write-Host $Message
}

function Invoke-WinGetInstall {
    param(
        [Parameter(Mandatory = $true)][string]$WingetPath,
        [Parameter(Mandatory = $true)][string]$PackageId,
        [string[]]$ExtraArguments = @()
    )

    # Keep WinGet's native localized output out of the PowerShell pipeline.
    # On some Windows code pages it appears as mojibake and can pollute function return values.
    $SafeName = $PackageId -replace '[^A-Za-z0-9._-]', '_'
    $StdOutPath = Join-Path $LogDirectory ($SafeName + '.winget.stdout.log')
    $StdErrPath = Join-Path $LogDirectory ($SafeName + '.winget.stderr.log')
    $Arguments = @('install', '--id', $PackageId, '--exact', '--accept-package-agreements', '--accept-source-agreements') + $ExtraArguments
    Remove-Item -LiteralPath $StdOutPath, $StdErrPath -Force -ErrorAction SilentlyContinue

    $Process = Start-Process -FilePath $WingetPath -ArgumentList $Arguments -Wait -PassThru -WindowStyle Hidden -RedirectStandardOutput $StdOutPath -RedirectStandardError $StdErrPath
    Write-LauncherLog ($PackageId + ' installer exit code: ' + $Process.ExitCode + '.')
    return $Process.ExitCode
}

$PythonCheck = "import struct,sys; print(sys.version.split()[0]); raise SystemExit(0 if sys.version_info[:2] in ((3,12),(3,13),(3,14)) and struct.calcsize('P') == 8 else 1)"


function Find-ExecutableInWinGetPackages {
    param([Parameter(Mandatory = $true)][string]$ExecutableName)

    $PackageRoots = @(
        (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'),
        (Join-Path ${env:ProgramFiles} 'WinGet\Packages')
    )
    foreach ($PackageRoot in $PackageRoots) {
        if (-not (Test-Path -LiteralPath $PackageRoot -PathType Container)) { continue }
        $PackageDirectories = Get-ChildItem -LiteralPath $PackageRoot -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '^(Gyan\.FFmpeg|DenoLand\.Deno)' }
        foreach ($PackageDirectory in $PackageDirectories) {
            $Found = Get-ChildItem -LiteralPath $PackageDirectory.FullName -Filter $ExecutableName -File -Recurse -ErrorAction SilentlyContinue |
                Select-Object -First 1
            if ($null -ne $Found) { return $Found.FullName }
        }
    }
    return $null
}

function Ensure-DenoRuntime {
    $LinkDirectories = @(
        (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'),
        (Join-Path ${env:ProgramFiles} 'WinGet\Links'),
        (Join-Path $env:USERPROFILE '.deno\bin')
    )
    foreach ($Directory in $LinkDirectories) {
        if (Test-Path -LiteralPath $Directory -PathType Container) {
            $env:Path = $Directory + ';' + $env:Path
        }
    }

    $DenoCommand = Get-Command 'deno.exe' -ErrorAction SilentlyContinue
    if ($null -ne $DenoCommand) { return $DenoCommand.Source }
    $DenoPackagePath = Find-ExecutableInWinGetPackages -ExecutableName 'deno.exe'
    if ($DenoPackagePath) {
        $env:Path = (Split-Path -Parent $DenoPackagePath) + ';' + $env:Path
        $env:CLIPBOT_DENO_PATH = $DenoPackagePath
        return $DenoPackagePath
    }

    $Winget = Get-Command 'winget.exe' -ErrorAction SilentlyContinue
    if ($null -ne $Winget) {
        Write-LauncherLog 'Deno was not found. Trying optional installation for full YouTube extractor support.'
        try {
            [void](Invoke-WinGetInstall -WingetPath $Winget.Source -PackageId 'DenoLand.Deno')
            foreach ($Directory in $LinkDirectories) {
                if (Test-Path -LiteralPath $Directory -PathType Container) {
                    $env:Path = $Directory + ';' + $env:Path
                }
            }
            $DenoCommand = Get-Command 'deno.exe' -ErrorAction SilentlyContinue
            if ($null -ne $DenoCommand) { return $DenoCommand.Source }
            $DenoPackagePath = Find-ExecutableInWinGetPackages -ExecutableName 'deno.exe'
            if ($DenoPackagePath) {
                $env:Path = (Split-Path -Parent $DenoPackagePath) + ';' + $env:Path
                $env:CLIPBOT_DENO_PATH = $DenoPackagePath
                return $DenoPackagePath
            }
        }
        catch {
            Write-LauncherLog ('WARNING: Deno installation was skipped: ' + $_.Exception.Message)
        }
    }

    Write-LauncherLog 'WARNING: Deno not found. YouTube downloads may have limited format support.'
    return $null
}

function Find-FFmpegPair {
    $CandidateDirectories = New-Object System.Collections.Generic.List[string]
    foreach ($Directory in ($env:Path -split ';')) {
        if ($Directory -and (Test-Path -LiteralPath $Directory -PathType Container)) {
            $CandidateDirectories.Add($Directory.Trim('"'))
        }
    }
    $CandidateDirectories.Add((Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'))
    $CandidateDirectories.Add((Join-Path ${env:ProgramFiles} 'WinGet\Links'))
    $CandidateDirectories.Add('C:\ffmpeg\bin')
    $CandidateDirectories.Add('C:\Program Files\ffmpeg\bin')
    $CandidateDirectories.Add('C:\ProgramData\chocolatey\bin')

    foreach ($Directory in ($CandidateDirectories | Select-Object -Unique)) {
        $FfmpegPath = Join-Path $Directory 'ffmpeg.exe'
        $FfprobePath = Join-Path $Directory 'ffprobe.exe'
        if ((Test-Path -LiteralPath $FfmpegPath -PathType Leaf) -and (Test-Path -LiteralPath $FfprobePath -PathType Leaf)) {
            return [pscustomobject]@{ Ffmpeg = $FfmpegPath; Ffprobe = $FfprobePath; Directory = $Directory }
        }
    }

    $PackageRoots = @(
        (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'),
        (Join-Path ${env:ProgramFiles} 'WinGet\Packages')
    )
    foreach ($PackageRoot in $PackageRoots) {
        if (-not (Test-Path -LiteralPath $PackageRoot -PathType Container)) { continue }
        $PackageDirectories = Get-ChildItem -LiteralPath $PackageRoot -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '^Gyan\.FFmpeg(\.Shared)?_' }
        foreach ($PackageDirectory in $PackageDirectories) {
            $FfmpegFiles = Get-ChildItem -LiteralPath $PackageDirectory.FullName -Filter 'ffmpeg.exe' -File -Recurse -ErrorAction SilentlyContinue
            foreach ($FfmpegFile in $FfmpegFiles) {
                $FfprobePath = Join-Path $FfmpegFile.DirectoryName 'ffprobe.exe'
                if (Test-Path -LiteralPath $FfprobePath -PathType Leaf) {
                    return [pscustomobject]@{
                        Ffmpeg = $FfmpegFile.FullName
                        Ffprobe = $FfprobePath
                        Directory = $FfmpegFile.DirectoryName
                    }
                }
            }
        }
    }
    return $null
}

function Test-FFmpegPair {
    param([Parameter(Mandatory = $true)]$Pair)
    try {
        & $Pair.Ffmpeg -version *> $null
        if ($LASTEXITCODE -ne 0) { return $false }
        & $Pair.Ffprobe -version *> $null
        return ($LASTEXITCODE -eq 0)
    }
    catch { return $false }
}

function Ensure-FFmpegRuntime {
    $Pair = Find-FFmpegPair
    if ($null -ne $Pair -and -not (Test-FFmpegPair -Pair $Pair)) {
        Write-LauncherLog 'A discovered FFmpeg/FFprobe pair failed its executable check; attempting a clean static build.'
        $Pair = $null
    }

    if ($null -eq $Pair) {
        $Winget = Get-Command 'winget.exe' -ErrorAction SilentlyContinue
        if ($null -ne $Winget) {
            Write-LauncherLog 'FFmpeg/FFprobe pair was not found. Trying the static Gyan.FFmpeg WinGet package.'
            try {
                [void](Invoke-WinGetInstall -WingetPath $Winget.Source -PackageId 'Gyan.FFmpeg')
                $Pair = Find-FFmpegPair
                if ($null -ne $Pair -and -not (Test-FFmpegPair -Pair $Pair)) { $Pair = $null }
                if ($null -eq $Pair) {
                    Write-LauncherLog 'Static build was not discovered or did not pass validation. Trying Gyan.FFmpeg.Shared as a fallback.'
                    [void](Invoke-WinGetInstall -WingetPath $Winget.Source -PackageId 'Gyan.FFmpeg.Shared')
                    $Pair = Find-FFmpegPair
                    if ($null -ne $Pair -and -not (Test-FFmpegPair -Pair $Pair)) { $Pair = $null }
                }
            }
            catch {
                Write-LauncherLog ('WARNING: FFmpeg installation was skipped: ' + $_.Exception.Message)
            }
        }
    }

    if ($null -eq $Pair) {
        Write-LauncherLog 'WARNING: FFmpeg/FFprobe were not found or failed validation. РезняБот can use bundled FFmpeg for local rendering, but yt-dlp merging may be limited.'
        return $null
    }

    $env:Path = $Pair.Directory + ';' + $env:Path
    $env:CLIPBOT_FFMPEG_PATH = $Pair.Ffmpeg
    $env:CLIPBOT_FFPROBE_PATH = $Pair.Ffprobe
    Write-LauncherLog ('FFmpeg verified: ' + $Pair.Ffmpeg)
    Write-LauncherLog ('FFprobe verified: ' + $Pair.Ffprobe)
    return $Pair
}

function Test-PythonExecutable {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [string[]]$PrefixArgs = @()
    )

    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        return $false
    }

    try {
        $Output = & $Executable @PrefixArgs -c $PythonCheck 2>$null
        $ExitCode = $LASTEXITCODE
        if ($ExitCode -eq 0) {
            $script:SelectedPythonVersion = ($Output | Select-Object -Last 1).ToString().Trim()
            return $true
        }
    }
    catch {
        # Candidate could be a Windows Store execution alias or an incomplete install.
    }
    return $false
}

function Find-PythonRuntime {
    $script:SelectedPythonVersion = $null

    # Prefer the official Python launcher when it is available.
    $PyLauncher = Get-Command 'py.exe' -ErrorAction SilentlyContinue
    if ($null -ne $PyLauncher) {
        foreach ($Version in @('3.14', '3.13', '3.12')) {
            $Prefix = @('-' + $Version)
            try {
                $Output = & $PyLauncher.Source @Prefix -c $PythonCheck 2>$null
                if ($LASTEXITCODE -eq 0) {
                    $script:SelectedPythonVersion = ($Output | Select-Object -Last 1).ToString().Trim()
                    return [pscustomobject]@{
                        Executable = $PyLauncher.Source
                        PrefixArgs = $Prefix
                        Version = $script:SelectedPythonVersion
                        Source = 'Python launcher'
                    }
                }
            }
            catch {
                # Try the next version.
            }
        }
    }

    # Check commands on PATH, ignoring Windows Store aliases that do not execute Python.
    foreach ($CommandName in @('python.exe', 'python3.exe')) {
        $PythonCommand = Get-Command $CommandName -ErrorAction SilentlyContinue
        if ($null -ne $PythonCommand -and (Test-PythonExecutable -Executable $PythonCommand.Source)) {
            return [pscustomobject]@{
                Executable = $PythonCommand.Source
                PrefixArgs = @()
                Version = $script:SelectedPythonVersion
                Source = 'PATH'
            }
        }
    }

    # Search common per-user and machine-wide installation locations.
    $Candidates = New-Object System.Collections.Generic.List[string]
    $LocalPrograms = Join-Path $env:LOCALAPPDATA 'Programs\Python'
    foreach ($Folder in @('Python314', 'Python313', 'Python312')) {
        $Candidates.Add((Join-Path $LocalPrograms ($Folder + '\python.exe')))
    }
    $ProgramFilesRoot = ${env:ProgramFiles}
    if ($ProgramFilesRoot) {
        foreach ($Folder in @('Python314', 'Python313', 'Python312')) {
            $Candidates.Add((Join-Path $ProgramFilesRoot ($Folder + '\python.exe')))
        }
    }

    # PEP 514 registry locations cover custom installation folders too.
    $RegistryRoots = @(
        'HKCU:\Software\Python\PythonCore',
        'HKLM:\Software\Python\PythonCore',
        'HKLM:\Software\WOW6432Node\Python\PythonCore'
    )
    foreach ($RegistryRoot in $RegistryRoots) {
        $VersionKeys = Get-ChildItem -LiteralPath $RegistryRoot -ErrorAction SilentlyContinue
        foreach ($VersionKey in $VersionKeys) {
            $InstallKeyPath = Join-Path $VersionKey.PSPath 'InstallPath'
            try {
                $InstallKey = Get-Item -LiteralPath $InstallKeyPath -ErrorAction Stop
                $InstallDirectory = $InstallKey.GetValue('')
                $ExecutablePath = $InstallKey.GetValue('ExecutablePath')
                if ($ExecutablePath) {
                    $Candidates.Add([string]$ExecutablePath)
                }
                elseif ($InstallDirectory) {
                    $Candidates.Add((Join-Path ([string]$InstallDirectory) 'python.exe'))
                }
            }
            catch {
                # Some Python registry entries omit InstallPath.
            }
        }
    }

    foreach ($Candidate in ($Candidates | Select-Object -Unique)) {
        if (Test-PythonExecutable -Executable $Candidate) {
            return [pscustomobject]@{
                Executable = $Candidate
                PrefixArgs = @()
                Version = $script:SelectedPythonVersion
                Source = 'installation path / registry'
            }
        }
    }

    return $null
}

try {
    Write-LauncherLog 'Starting РезняБот launcher.'
    Write-LauncherLog 'Searching for a supported 64-bit CPython 3.12-3.14 runtime.'

    $PythonRuntime = Find-PythonRuntime

    if ($null -eq $PythonRuntime) {
        $Winget = Get-Command 'winget.exe' -ErrorAction SilentlyContinue
        if ($null -ne $Winget) {
            Write-LauncherLog 'Supported Python 3.12-3.14 was not found. Trying to install CPython 3.12 with WinGet.'
            $WingetExitCode = Invoke-WinGetInstall -WingetPath $Winget.Source -PackageId 'Python.Python.3.12' -ExtraArguments @('--scope', 'user')
            $PythonRuntime = Find-PythonRuntime
        }
    }

    if ($null -eq $PythonRuntime) {
        throw '64-bit CPython 3.12, 3.13 or 3.14 is required. Install Python 3.12 with WinGet or from https://www.python.org/downloads/windows/.'
    }

    Write-LauncherLog ('Using Python ' + $PythonRuntime.Version + ' from ' + $PythonRuntime.Source + ': ' + $PythonRuntime.Executable)
    $DenoRuntime = Ensure-DenoRuntime
    if ($DenoRuntime) { Write-LauncherLog ('Deno runtime available: ' + $DenoRuntime) }
    $FFmpegRuntime = Ensure-FFmpegRuntime
    if ($FFmpegRuntime) {
        Write-LauncherLog ('FFmpeg runtime available: ' + $FFmpegRuntime.Ffmpeg)
        Write-LauncherLog ('FFprobe runtime available: ' + $FFmpegRuntime.Ffprobe)
    }

    $VenvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
    $VenvDirectory = Join-Path $ProjectRoot '.venv'
    if (Test-Path -LiteralPath $VenvPython -PathType Leaf) {
        & $VenvPython -c $PythonCheck 2>$null
        if ($LASTEXITCODE -ne 0) {
            Write-LauncherLog 'Existing .venv uses an unsupported Python version. Rebuilding only the disposable environment with a supported CPython 3.12-3.14 runtime; user data will be preserved.'
            Remove-Item -LiteralPath $VenvDirectory -Recurse -Force
        }
    }
    if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
        Write-LauncherLog ('Creating the project virtual environment with Python ' + $PythonRuntime.Version + '.')
        $PythonPrefixArgs = @($PythonRuntime.PrefixArgs)
        & $PythonRuntime.Executable @PythonPrefixArgs -m venv $VenvDirectory
        if ($LASTEXITCODE -ne 0) {
            throw 'Python could not create the virtual environment. Check the Python installation and permissions.'
        }
    }

    if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
        throw 'The virtual environment Python executable was not created.'
    }
    & $VenvPython -c $PythonCheck 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw 'The project virtual environment is not running a supported 64-bit CPython 3.12-3.14.'
    }

    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'

    $PendingUpdate = Join-Path $ProjectRoot 'logs\pending-update.zip'
    if (Test-Path -LiteralPath $PendingUpdate) {
        & $VenvPython -c "from clipbot.updater import apply; from pathlib import Path; p=Path('logs/pending-update.zip'); apply(Path.cwd(),p); p.unlink()"
        if ($LASTEXITCODE -ne 0) { throw 'Update failed. See launcher output. Remove logs/pending-update.zip to retry the old version.' }
    }

    Write-LauncherLog 'Checking and installing pinned Python dependencies.'
    & $VenvPython -m pip install --disable-pip-version-check --retries 2 --timeout 20 -r (Join-Path $ProjectRoot 'requirements\base.txt')
    if ($LASTEXITCODE -ne 0) {
        throw 'Dependency installation failed. Check the internet connection and logs\launcher.log.'
    }

    $ApplicationArgs = @()
    if ($Diagnostics) {
        $ApplicationArgs += '--diagnostics'
    }

    Write-LauncherLog 'Launching РезняБот.'
    & $VenvPython -m clipbot @ApplicationArgs
    $ApplicationExitCode = $LASTEXITCODE
    Write-LauncherLog ('РезняБот exited with code ' + $ApplicationExitCode + '.')
    exit $ApplicationExitCode
}
catch {
    $ErrorMessage = $_.Exception.Message
    Write-LauncherLog ('ERROR: ' + $ErrorMessage)
    Write-Host ''
    Write-Host 'The launcher could not start РезняБот.' -ForegroundColor Red
    Write-Host ('Details: ' + $ErrorMessage) -ForegroundColor Red
    Write-Host 'See logs\launcher.log for details.'
    exit 1
}
