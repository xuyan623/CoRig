import assert from "node:assert/strict"
import { readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import { pathToFileURL } from "node:url"
import { discover } from "../integrations/shared/discovery.mjs"
import { verifyInstallation } from "../integrations/shared/verify.mjs"

const [root, publisher] = process.argv.slice(2)
assert.match(publisher, /^[0-9a-f]{128}$/)
assert.equal(path.resolve(root), path.resolve(process.env.TEMP, "中文 空格"))
const installed = await verifyInstallation(root, publisher)
assert.equal(installed.status, "ready")
assert.equal(installed.protocol, 1)
assert.equal(typeof (await import(pathToFileURL(installed.module))).connect, "function")
assert.equal((await discover({location: root})).reason, "publisher-mismatch")
const legacy = await verifyInstallation(root, publisher, "1.0.0-beta.1")
assert.equal(legacy.status, "upgrade-core")
assert.equal(legacy.active, installed.version)
assert.equal(legacy.version, "1.0.0-beta.1")
await assert.rejects(verifyInstallation(root, publisher, "../invalid"), /missing-version/)
await assert.rejects(verifyInstallation(root, publisher, "9.9.9"), /missing-version/)
async function altered(file, replacement, reason) {
  const original = await readFile(file)
  try {
    await writeFile(file, replacement)
    await assert.rejects(verifyInstallation(root, publisher), reason)
  } finally {
    await writeFile(file, original)
  }
}
await altered(path.join(root, "current.json"), JSON.stringify("../invalid"), /invalid-current/)
await altered(path.join(root, "corig.exe"), "corrupt", /changed-launcher/)
await altered(installed.module, "throw Error()", /changed-content/)
const signed = path.join(path.dirname(installed.cli), "update.json")
const envelope = JSON.parse(await readFile(signed, "utf8"))
envelope.signature = "0".repeat(128)
await altered(signed, JSON.stringify(envelope), /untrusted-manifest/)
await writeFile(path.join(path.dirname(installed.cli), "sdk/shadow.py"), "", {flag: "wx"})
await assert.rejects(verifyInstallation(root, publisher), /unexpected-content/)
console.log("PASS: signed host API and bundle, publisher, version pin, pointer, launcher, view, signature, inventory")
