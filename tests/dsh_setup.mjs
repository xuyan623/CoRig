import assert from "node:assert/strict"
import { pathToFileURL } from "node:url"
import path from "node:path"
import { access, readFile, copyFile, open, writeFile, mkdir, symlink } from "node:fs/promises"
import * as checkout from "../integrations/shared/setup.mjs"

const [root,data,source] = process.argv.slice(2)
assert.equal(await checkout.setupOffer(),null)
await assert.rejects(checkout.installCore({root,data,source}),/setup-unavailable/)
assert.ok(path.basename(process.cwd()).startsWith("test-dsh_setup-"))
const plugin=await import(pathToFileURL(path.resolve("plugin/setup.mjs")))
const offer=await plugin.setupOffer()
assert.equal(path.basename(source),offer.filename)
assert.ok(Object.isFrozen(offer))
const receipt=await readFile("setup.json")
assert.deepEqual(await plugin.localOffer(source),offer)
assert.throws(()=>plugin.verifiedOffer(receipt,"1.99.99"),/invalid-setup-receipt/)
const tampered=JSON.parse(receipt)
tampered.signature="0".repeat(128)
await writeFile("setup.json",JSON.stringify(tampered))
await assert.rejects(plugin.localOffer(source),/untrusted-manifest/)
await writeFile("setup.json",receipt)
assert.deepEqual(await plugin.setupOffer("stable"),offer.version.includes("-")?null:offer)
const installCore=input=>plugin.installCore(input,undefined,undefined,offer)
await assert.rejects(plugin.installCore({root,data,source},undefined,undefined,{...offer}),/setup-unavailable/)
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
assert.equal(fresh.version,offer.version)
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
