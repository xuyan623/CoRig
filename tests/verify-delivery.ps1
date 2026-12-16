# Standalone Windows PowerShell 5.1 acceptance. Run with trusted, unmodified CoRig ZIPs.
[CmdletBinding()]
param(
    [string]$Packages,
    [string]$Results = $env:TEMP
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Add-Type -AssemblyName System.IO.Compression.FileSystem
Add-Type -AssemblyName System.Drawing
if (!$Packages) { $Packages = $PSScriptRoot }
$source = (Resolve-Path -LiteralPath $Packages).ProviderPath
$base = (Resolve-Path -LiteralPath $Results).ProviderPath
$work = Join-Path $base ("CoRig check " + [guid]::NewGuid().ToString('N').Substring(0, 10))
$evidence = Join-Path $base 'CoRig-delivery'
if ((Test-Path -LiteralPath $evidence) -and (!(Test-Path -LiteralPath (Join-Path $evidence '.corig-check')) -or
    ((Get-Item -LiteralPath $evidence -Force).Attributes -band [IO.FileAttributes]::ReparsePoint))) {
    throw "Choose an unused evidence directory: $evidence"
}
New-Item -Path $evidence -ItemType Directory -Force | Out-Null
Set-Content -LiteralPath (Join-Path $evidence '.corig-check') -Value 'CoRig verification' -Encoding ASCII
New-Item -ItemType Directory -Path $work | Out-Null
Write-Output "Evidence: $evidence"
$report = [ordered]@{
    passed = $false
    windows = [Environment]::OSVersion.VersionString
    x64 = [Environment]::Is64BitOperatingSystem
    pythonOnOriginalPath = [bool](Get-Command python.exe -ErrorAction SilentlyContinue)
    archives = [ordered]@{}
    checks = [System.Collections.Generic.List[object]]::new()
}

function Invoke-DeliveryCommand {
    # Launch from an unrelated working directory with no user Python or CLI in PATH.
    param([string]$Directory, [string[]]$Arguments)
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = Join-Path $Directory $(if ((Split-Path $Directory -Leaf) -eq 'SignalDesk') {'SignalDesk.exe'} else {'corig.exe'})
    $start.WorkingDirectory = $work
    $start.UseShellExecute = $false
    $start.RedirectStandardOutput = $true
    $start.StandardOutputEncoding = [Text.Encoding]::UTF8
    $start.RedirectStandardError = $true
    $start.CreateNoWindow = $true
    $start.EnvironmentVariables['PATH'] = Join-Path $env:SystemRoot 'System32'
    $start.EnvironmentVariables['PYTHONPATH'] = Join-Path $work 'absent'
    $start.EnvironmentVariables['PYTHONHOME'] = Join-Path $work 'absent'
    $start.EnvironmentVariables['LOCALAPPDATA'] = Join-Path $work 'Profile'
    $start.EnvironmentVariables['PIP_NO_INDEX'] = '1'
    # Test arguments are either constants or file paths without quotes or trailing slashes.
    $start.Arguments = ($Arguments | ForEach-Object { '"' + $_ + '"' }) -join ' '
    $process = [Diagnostics.Process]::Start($start)
    try {
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (!$process.WaitForExit(45000)) {
            $process.Kill()
            throw "CLI timeout: $($start.Arguments)"
        }
        if ($process.ExitCode -ne 0) { throw "CLI failed: $($stderr.Result)" }
        return ($stdout.Result | ConvertFrom-Json)
    } finally {
        $process.Dispose()
    }
}

function Test-DeliveryView {
    param([string]$Name, [string]$Title)
    $folder = Join-Path $work $Name
    $state = Invoke-DeliveryCommand $folder @('--hidden')
    $id = $state.app
    try {
        $python = (Get-Process -Id $state.pid).Path
        if ($python -ne (Join-Path $folder 'runtime\python.exe') -or ($Title -and $state.title -ne $Title) -or (!$Title -and $state.title -notlike 'SignalDesk*')) {
            throw "Unexpected Python process or entry for $Name"
        }
        $shots = [System.Collections.Generic.List[object]]::new()
        foreach ($step in @(0, 128)) {
            if ($step -gt 0) {
                if ($Name -ne 'TraceReplay') { break }
                $null = Invoke-DeliveryCommand $folder @('call','replay.step',"count=$step",'--app',$id)
            }
            $png = Join-Path $work "$Name-$step.png"
            $frame = Invoke-DeliveryCommand $folder @('capture','--full','--app',$id,'--output',$png)
            if ($frame.visible -or $frame.activations -or $frame.shows -or $frame.app -ne $id) {
                throw "Unexpected window state for $Name"
            }
            if ($Name -eq 'TraceReplay' -and ($frame.resources.replay.cursor -ne (512 + $step) -or
                $frame.resources.wave.last -ne (512 + $step))) {
                throw 'Replay cursor differs from its waveform'
            }
            $image = [Drawing.Bitmap]::new($png)
            try {
                if ($image.Width -ne $frame.width -or $image.Height -ne $frame.height) {
                    throw 'PNG dimensions differ from CLI results'
                }
                # Hash just the central plot, excluding the title, timestamp and status bar.
                $area = [Drawing.Rectangle]::new([int]($image.Width/4), [int]($image.Height/5),
                    [int]($image.Width/2), [int]($image.Height/2))
                $plot = $image.Clone($area, $image.PixelFormat)
                $bytes = [IO.MemoryStream]::new()
                try {
                    $plot.Save($bytes, [Drawing.Imaging.ImageFormat]::Png)
                    $bytes.Position = 0
                    $hash = (Get-FileHash -InputStream $bytes -Algorithm SHA256).Hash
                } finally {
                    $plot.Dispose()
                    $bytes.Dispose()
                }
                $shots.Add(@{file=$png; plotSHA256=$hash; shows=$frame.shows; activations=$frame.activations})
            } finally {
                $image.Dispose()
            }
        }
        if ($shots.Count -eq 2 -and $shots[0].plotSHA256 -eq $shots[1].plotSHA256) {
            throw 'Replay plot was unchanged after advancing 128 frames'
        }
        $report.checks.Add(@{name=$Name; title=$Title; worker=$python; captures=$shots})
    } finally {
        $null = Invoke-DeliveryCommand $folder @('stop','--app',$id)
    }
}

try {
    foreach ($pattern in @('CoRig-*-win-x64.zip','CoRig-resources-*.zip')) {
        $files = @(Get-ChildItem -LiteralPath $source -Filter $pattern -File)
        if ($files.Count -ne 1) { throw "Expected one archive matching $pattern" }
        $archive = $files[0].FullName
        $name = $files[0].Name
        $report.archives[$name] = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
        [IO.Compression.ZipFile]::ExtractToDirectory($archive, $work)
    }
    $kit = Join-Path $work 'CoRig'
    $null = Invoke-DeliveryCommand $kit @('language','set','en-US')
    $null = Invoke-DeliveryCommand $kit @('install',(Join-Path $work 'CoRig-resources\csv_replay'))
    $replay = Join-Path $work 'CoRig-resources\csv_replay\examples\main.py'
    $null = Invoke-DeliveryCommand $kit @('build',$replay,'--output',(Join-Path $work 'TraceReplay'))
    $examples = @(Invoke-DeliveryCommand $kit @('examples','terminal'))
    $entry = @($examples | Where-Object { $_.entry -like '*\dual_serial.py' })
    if ($entry.Count -ne 1) { throw 'Missing dual serial example' }
    $null = Invoke-DeliveryCommand $kit @('build',$entry[0].entry,'--output',(Join-Path $work 'Dual'))
    Test-DeliveryView 'Dual' 'Dual Serial Terminal'
    $null = Invoke-DeliveryCommand $kit @('build',(Join-Path $kit 'examples\signal_desk'),'--output',(Join-Path $work 'SignalDesk'))
    Test-DeliveryView 'SignalDesk' ''
    Test-DeliveryView 'TraceReplay' 'Trace replay'
    if (@(Invoke-DeliveryCommand $kit @('list')).Count -ne 0) { throw 'Unexpected active instance' }
    $report.passed = $true
    Write-Output 'Delivery checks passed. No serial port was opened.'
} catch {
    $report['failure'] = $_.Exception.Message
    throw
} finally {
    $status = if ($report.passed) {'latest'} else {'failed'}
    $destination = Join-Path $evidence $status
    if ((Test-Path -LiteralPath $destination) -and ((Get-Item -LiteralPath $destination -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Unsafe evidence target"
    }
    New-Item -Path $destination -ItemType Directory -Force | Out-Null
    foreach ($check in $report.checks) {
        foreach ($capture in $check.captures) {
            $target = Join-Path $destination (Split-Path $capture.file -Leaf)
            Copy-Item -LiteralPath $capture.file -Destination $target -Force
            $capture.file = $target
        }
    }
    $report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $destination 'report.json') -Encoding UTF8
    $actual=(Resolve-Path -LiteralPath $work).ProviderPath
    if ($actual -ne $work -or (Split-Path $actual -Parent) -ne $base -or
        (Split-Path $actual -Leaf) -notmatch '^CoRig check [a-f0-9]{10}$' -or
        ((Get-Item -LiteralPath $actual).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected scratch path' }
    for ($i=0; $i -lt 6; $i++) {
        try {Remove-Item -LiteralPath $actual -Recurse -Force -ErrorAction Stop; break}
        catch {if ($i -eq 5) {throw}; Start-Sleep -Milliseconds 500}
    }
}
