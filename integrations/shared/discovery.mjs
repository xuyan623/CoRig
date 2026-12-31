// Installed bundles pin the publisher independently of all files on the target machine.
import { execFile } from "node:child_process"
import path from "node:path"
import { promisify } from "node:util"
import { verifyInstallation } from "./verify.mjs"

const publisher = "a3bd23f64c7225494bbadb8fe0cf3a2a9e3c1f2f2bd616fef471b563a05c0f6830f126d572297db3a0779b36a113ce3c5eef75ffb3824fd1cc6c1c1c055e5a5c"

export { publisher }

// No shell interpolation or PATH lookup. Reading HKCU must not create an uninstall key.
async function registeredRoots() {
  const system = path.join(process.env.SystemRoot, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
  const script = [
    "$ErrorActionPreference='Stop'",
    "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)",
    "$key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Software/Microsoft/Windows/CurrentVersion/Uninstall'.Replace('/', [char]92))",
    "$roots = @(if ($key) {",
    "  foreach ($name in $key.GetSubKeyNames()) {",
    "    if ($name -notmatch '^CoRig-[0-9a-f]{16}$') { continue }",
    "    $child = $key.OpenSubKey($name)",
    "    if (!$child) { continue }",
    "    try {",
    "      if ($child.GetValue('DisplayName') -eq 'CoRig') { $child.GetValue('InstallLocation') }",
    "    } finally { $child.Dispose() }",
    "  }",
    "})",
    "ConvertTo-Json -Compress -InputObject $roots",
  ].join("\n")
  const { stdout } = await promisify(execFile)(system,
    ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
    { windowsHide: true, timeout: 8000, maxBuffer: 1024 * 1024 })
  return JSON.parse(stdout.replace(/^\uFEFF/, ""))
}

export async function discover({ location, pinned } = {}) {
  if (process.platform !== "win32" || process.arch !== "x64") return { status: "unsupported-platform" }
  let paths
  try {
    paths = location === undefined ? await registeredRoots() : [location]
  } catch {
    return { status: "discovery-failed" }
  }
  if (!paths.length) return { status: "missing" }
  const results = []
  for (const root of new Map(paths.map(p => [String(p).toLowerCase(), p])).values()) {
    try {
      results.push(await verifyInstallation(root, publisher, pinned))
    } catch (error) {
      results.push({ root, status: error.message === "removal-interrupted" ? error.message : "invalid", reason: error.code || error.message })
    }
  }
  return results.length === 1 ? results[0] : { status: "choose", candidates: results }
}
