param([ValidateSet('build','test','run','serial','test-serial','scope','test-scope','test-resources','release','test-release','instruments','test-instruments','test-appearance','check','clean','clean-all','size','docs','gallery','benchmark')][string]$Task='build',
      [string]$Output='',
      [string]$Qt='D:/Software/DevTools/Qt/6.12.0/msvc2022_64',
      [string]$Crt='D:/Software/DevTools/Microsoft Visual Studio/2022/BuildTools/VC/Redist/MSVC/14.44.35112/x64/Microsoft.VC143.CRT')
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
    $python = (Get-Command python.exe).Source
    $exe = "$PSScriptRoot\build\host\Release\corig.exe"
    if ($Task -eq 'build') {
        $zip = 'build/deps/webview.zip'
        New-Item -ItemType Directory -Force build/deps | Out-Null
        if (!(Test-Path $zip)) {
            Invoke-WebRequest 'https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4370.26/microsoft.web.webview2.1.0.4370.26.nupkg' -OutFile $zip
        }
        if ((Get-FileHash $zip).Hash -ne '1C0DACAC84B70109B3FD42F90C53A0BA942ABC3A87590D7A4E0CCD86E4A06CF4') { throw 'Unexpected WebView2 SDK checksum' }
        if (!(Test-Path build/deps/webview/build/native/include/WebView2.h)) {
            Expand-Archive $zip build/deps/webview -Force
        }
        & $python -I -c 'import cbor2'
        if ($LASTEXITCODE) { throw 'Install cbor2 in the build Python environment first' }
        & $python -B tools/prepare.py
        if ($LASTEXITCODE) { throw 'Dependency preparation failed' }
        cmake -S host -B build/host -G 'Visual Studio 17 2022' -A x64 "-DPYTHON_EXE=$python"
        if ($LASTEXITCODE) { throw 'Configure failed' }
        cmake --build build/host --config Release
        if ($LASTEXITCODE) { throw 'Host build failed' }
    } elseif ($Task -eq 'instruments') {
        cmake -S host/instruments -B build/instruments -G 'Visual Studio 17 2022' -A x64 "-DCMAKE_PREFIX_PATH=$Qt"
        if ($LASTEXITCODE) { throw 'Instrument configuration failed' }
        cmake --build build/instruments --config Release --target instruments --parallel 6
        if ($LASTEXITCODE) { throw 'Instrument build failed' }
        & $python -B tools/instruments.py --qt $Qt --crt $Crt
    } elseif ($Task -eq 'test-appearance') {
        & $python -B tests/appearance.py $exe
    } elseif ($Task -eq 'test-instruments') {
        & $python -B tests/instruments.py $exe
    } elseif ($Task -eq 'release' -and $Output) {
        & $python -B tools/workspace.py release $Output
    } elseif ($Task -in @('release','clean','clean-all','size','check')) {
        & $python -B tools/workspace.py $Task
    } elseif ($Task -in @('docs','gallery','benchmark')) {
        & $python -B tools/public_docs.py $Task
    } elseif ($Task -eq 'test-release') {
        & $python -B tests/portable.py
    } elseif ($Task -eq 'test') {
        & $python -B tests/runtime.py $exe
    } elseif ($Task -eq 'scope') {
        & $exe run examples/signal_desk | Out-Host
    } elseif ($Task -eq 'test-resources') {
        & $python -B tests/resource_install.py $exe "$PSScriptRoot\extensions\csv_replay"
    } elseif ($Task -eq 'test-scope') {
        & $python -B tests/scope.py $exe
    } elseif ($Task -eq 'test-serial') {
        & $python -B tests/serial_terminal.py $exe
    } elseif ($Task -eq 'serial') {
        & $exe run resources/terminal/examples/single_serial.py | Out-Host
    } else {
        & $exe launcher | Out-Host
    }
    if ($LASTEXITCODE) { throw "$Task failed" }
} finally { Pop-Location }
