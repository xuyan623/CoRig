// Exercise release ordering, channel filtering, and signed installer identity without a network.
import assert from "node:assert/strict"
import {candidates,verifiedOffer} from "../integrations/shared/setup.mjs"
import {compareVersions,hostStatus,versionStatus} from "../integrations/shared/verify.mjs"

const beta="1.0.0-beta.12"
assert.equal(versionStatus("1.0.0-beta.11"),"upgrade-core")
for (const v of [beta,"1.0.0-beta.13","1.0.0","1.8.0-beta.2","1.22.13"]) assert.equal(versionStatus(v),"ready")
for (const v of ["2.0.0-beta.1","2.0.0","1.02.0","1.0.0-rc.1","1.0.0/other","1.0.0-beta.9007199254740993",null])
  assert.equal(versionStatus(v),"incompatible")
assert.ok(compareVersions("1.0.0",beta)>0 && compareVersions("1.0.0-beta.100",beta)>0)
assert.equal(hostStatus(beta,{protocol:2}),"incompatible")
assert.equal(hostStatus(beta,{protocol:1,platform:"win-x64",module:"web/corig.mjs",features:[]}),"incompatible")
const row=v=>({tag_name:"v"+v,draft:false,prerelease:v.includes("-"),
  assets:[{name:"setup.json"},{name:`CoRig-${v}-win-x64-Setup.exe`}]})
const rows=[... ["1.0.0-beta.11",beta,"1.0.0","1.0.0-beta.100","2.0.0","1.1.0-beta.1"].map(row),
  {...row("1.3.0"),draft:true},{...row("1.4.0"),assets:[]},{...row("1.2.0"),prerelease:true}]
assert.deepEqual(candidates(rows,"stable"),["1.0.0"])
assert.deepEqual(candidates(rows,"beta"),["1.2.0","1.1.0-beta.1","1.0.0","1.0.0-beta.100",beta])
assert.throws(()=>verifiedOffer(JSON.stringify({payload:"e30=",signature:"0".repeat(128)}),beta),/untrusted-manifest/)
console.log("PASS: range bounds, beta order, channels, drafts, missing assets, host API, invalid signer")
