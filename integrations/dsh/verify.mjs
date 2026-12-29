// Read-only validation. Registry and user-selected paths are hints, never executable authority.
import { createHash, createPublicKey, verify } from "node:crypto"
import { lstat, readFile, readdir, realpath } from "node:fs/promises"
import path from "node:path"

const versionPattern = /^[0-9]+[.][0-9]+[.][0-9]+(?:-beta[.][0-9]+)?$/
const digest = bytes => createHash("sha256").update(bytes).digest("hex")

function requireValid(condition, reason) {
  if (!condition) throw new Error(reason)
}

export async function installationRoot(location) {
  requireValid(typeof location === "string" && /^[A-Za-z]:/.test(location) && path.isAbsolute(location), "invalid-location")
  const root = path.resolve(location)
  requireValid(root !== path.parse(root).root && !root.slice(2).includes(":"), "invalid-location")
  requireValid((await realpath(root)).toLowerCase() === root.toLowerCase(), "redirected-location")
  return root
}

async function regular(file, limit) {
  const info = await lstat(file)
  requireValid(info.isFile() && info.size <= limit, "invalid-installation-file")
  return readFile(file)
}

// Same raw P-256 key and fixed-width signature as sdk/updates.py.
function manifest(raw, publisher) {
  const { payload, signature } = JSON.parse(raw)
  const bytes = Buffer.from(payload, "base64")
  requireValid(bytes.toString("base64") === payload && /^[a-f0-9]{128}$/.test(signature), "invalid-envelope")
  const key = Buffer.from(publisher, "hex")
  const publicKey = createPublicKey({ format: "jwk", key: { kty: "EC", crv: "P-256",
    x: key.subarray(0, 32).toString("base64url"), y: key.subarray(32).toString("base64url") } })
  requireValid(verify("sha256", bytes, { key: publicKey, dsaEncoding: "ieee-p1363" },
    Buffer.from(signature, "hex")), "untrusted-manifest")
  const data = JSON.parse(bytes)
  requireValid(Object.keys(data.parts).sort().join() === "core,instruments,python,resources", "invalid-components")
  const files = new Map()
  for (const part of Object.values(data.parts)) {
    for (const [name, hash] of Object.entries(part.files)) {
      requireValid(!files.has(name) && /^[a-f0-9]{64}$/.test(hash), "invalid-inventory")
      files.set(name, hash)
    }
  }
  return { version: data.version, files }
}

// Walk from the physical kit, not filenames from the manifest. Reject unlisted imports too.
async function verifyFiles(kit, files) {
  const names = []
  async function walk(folder, prefix) {
    for (const item of await readdir(folder, { withFileTypes: true })) {
      const name = prefix + item.name
      if (item.isDirectory()) await walk(path.join(folder, item.name), name + "/")
      else {
        requireValid(item.isFile(), "linked-content")
        if (name !== "update.json") {
          requireValid(files.has(name), "unexpected-content")
          names.push(name)
        }
      }
    }
  }
  await walk(kit, "")
  requireValid(names.length === files.size, "missing-content")
  for (let offset = 0; offset < names.length; offset += 8) {
    await Promise.all(names.slice(offset, offset+8).map(async name => {
      const bytes = await readFile(path.join(kit, name))
      requireValid(digest(bytes) === files.get(name), "changed-content")
    }))
  }
}

export async function verifyInstallation(location, publisher, pinned) {
  const root = await installationRoot(location)
  const read = async name => regular(path.join(root, name), 4 * 1024 * 1024)
  const record = await read("installation.json")
  const state = JSON.parse(record)
  requireValid(!state.removal, "removal-interrupted")
  const pointer = await read("current.json")
  const active = JSON.parse(pointer)
  requireValid(state.format === 3 && Array.isArray(state.versions) && state.versions.includes(active)
    && ["beta", "stable"].includes(state.channel) && versionPattern.test(active)
    && pointer.toString().trim() === JSON.stringify(active), "invalid-current")
  requireValid(state.public === publisher, "publisher-mismatch")
  const version = pinned ?? active
  requireValid(typeof version === "string" && versionPattern.test(version) && state.versions.includes(version),
    "missing-version")
  const kit = await installationRoot(path.join(root, "versions", version))
  const signed = manifest(await regular(path.join(kit, "update.json"), 8 * 1024 * 1024), publisher)
  const { files } = signed
  requireValid(signed.version === version && ["VERSION", "corig.exe", "update.pub", "sdk/cli.py",
    "runtime/python.exe"].every(name => files.has(name)), "invalid-version")
  await verifyFiles(kit, files)
  requireValid((await read(`versions/${version}/VERSION`)).toString().trim() === version &&
    (await read(`versions/${version}/update.pub`)).toString() === publisher, "inconsistent-version")
  if (active === version) {
    requireValid(digest(await read("corig.exe")) === files.get("corig.exe"), "changed-launcher")
    const entries = await readdir(root)
    requireValid(!entries.some(n => /^(app|sdk)$/i.test(n)), "redirected-launcher")
  }
  const api = "api/capabilities.json"
  const caps = files.has(api) ? JSON.parse(await read(`versions/${version}/${api}`)) : null
  requireValid(!caps || caps.version === version, "inconsistent-capabilities")
  requireValid(pointer.equals(await read("current.json")) && record.equals(await read("installation.json")), "installation-changed")
  const identity = digest(Buffer.concat([record, Buffer.from([0]), pointer]))
  const info = { root, identity, version, active, channel: state.channel, cli: path.join(kit, "corig.exe") }
  const host = caps?.host
  if (!host || host.protocol < 1) return { ...info, status: "upgrade-core" }
  if (host.protocol !== 1 || host.platform !== "win-x64" || host.module !== "web/corig.mjs"
      || !Array.isArray(host.features) || !["managed", "view-grant", "desktop", "binary-snapshots", "identity", "reuse", "independent-sidebar", "web-launcher", "project-menu", "view-owner"]
        .every(feature => host.features.includes(feature))) return { ...info, status: "incompatible" }
  requireValid(files.has(host.module), "missing-view")
  return { ...info, status: "ready", protocol: host.protocol, module: path.join(kit, host.module),
    moduleHash: files.get(host.module) }
}
