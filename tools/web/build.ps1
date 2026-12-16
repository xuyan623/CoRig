# Rebuild the self-contained WebView components without a development server.
$ErrorActionPreference='Stop'
$root=Resolve-Path "$PSScriptRoot/../.."
$deps="$root/build/deps/web8"
New-Item -ItemType Directory -Force -Path $deps | Out-Null
Copy-Item "$PSScriptRoot/package*.json" $deps
if (!(Test-Path "$deps/node_modules/.bin/esbuild.cmd")) {
    npm ci --prefix $deps --no-audit --no-fund --ignore-scripts
    if ($LASTEXITCODE) { throw 'Dependency installation failed' }
}
$env:NODE_PATH="$deps/node_modules"
& "$deps/node_modules/.bin/esbuild.cmd" "$PSScriptRoot/entry.js" --bundle --platform=browser --minify "--outfile=$root/web/instruments.js"
if ($LASTEXITCODE) { throw 'Bundling failed' }
foreach ($module in @("three","cbor-x")) {
    Copy-Item "$deps/node_modules/$module/LICENSE" "$root/web/$module-LICENSE.txt"
}
