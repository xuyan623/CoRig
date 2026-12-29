import assert from "node:assert/strict"
import { pathToFileURL } from "node:url"
import path from "node:path"
import { access, readFile, copyFile, open, writeFile, mkdir, symlink } from "node:fs/promises"
import * as checkout from "../integrations/dsh/setup.mjs"

const [root,data,source] = process.argv.slice(2)
assert.equal(checkout.setupOffer(),null)
await assert.rejects(checkout.installCore({root,data,source}),/setup-unavailable/)
assert.ok(path.basename(process.cwd()).startsWith("test-dsh_setup-"))
const {installCore,setupOffer}=await import(pathToFileURL(path.resolve("plugin/setup.mjs")))
assert.equal(path.basename(source),setupOffer().filename)
const input={root,data,source}
const changed=path.resolve("changed.exe")
await copyFile(source,changed)
const stream=await open(changed,"r+")
try { await stream.write(Buffer.from("XX"),0,2,0) } finally { await stream.close() }
await assert.rejects(installCore({...input,source:changed}),/wrong-setup/)
await assert.rejects(installCore({...input,root:data}),/invalid-path/)
await assert.rejects(installCore({...input,data:path.join(root,"cache")}),/invalid-path/)
await assert.rejects(installCore({...input,root:"C:relative"}),/invalid-path/)
await assert.rejects(installCore({...input,root:path.resolve("src")}),/target-not-empty/)
await mkdir("real")
await symlink(path.resolve("real"),"junction","junction")
await assert.rejects(installCore({...input,root:path.resolve("junction/new")}),/invalid-path/)
await assert.rejects(access(root),{code:"ENOENT"})
console.log("PASS: unbound checkout, altered bytes, relative, nonempty, overlapping and linked destinations rejected")
const fresh=await installCore(input)
assert.equal(fresh.status,"ready")
assert.equal(fresh.root,root)
assert.equal(fresh.version,setupOffer().version)
process.env.TEST_ROOT=root
const record=path.join(root,"installation.json")
const before=await readFile(record)
try {
  await writeFile(record,JSON.stringify({...JSON.parse(before),removal:{phase:"versions"}}))
  const refused=await installCore({root:path.resolve("second"),data,source})
  assert.equal(refused.status,"removal-interrupted")
  await assert.rejects(access(path.resolve("second")),{code:"ENOENT"})
} finally { await writeFile(record,before) }
const reused=await installCore({root:path.resolve("second"),data,source:changed})
assert.equal(reused.status,"ready")
assert.equal(reused.root,root)
await assert.rejects(access(path.resolve("second")),{code:"ENOENT"})
await writeFile(path.join(data,"notes.txt"),"retained")
console.log("PASS: reused signed core before consulting second installer")
