// Marketplace builds resolve signed installers at run time. Development builds cannot bootstrap.
import {build} from "esbuild"
import {execFileSync} from "node:child_process"
import {copyFile,readFile,writeFile,mkdir} from "node:fs/promises"

const mode=process.argv[2]
if (mode && mode!=="--marketplace") throw Error("Use --marketplace, not a pinned release directory")
const {viewBox,strokeWidth,paths}=JSON.parse(execFileSync("python",["-B","-c",[
  "import sys, json",
  "sys.path.insert(0,'../../tools')",
  "from web.view import line_icons",
  "print(json.dumps(line_icons()['corig']))"
].join(";")],{encoding:"utf8"}))
await mkdir("out/page",{recursive:true})
await copyFile("../../LICENSE","LICENSE.txt")
await copyFile("node_modules/ws/LICENSE","out/ws-LICENSE.txt")
await writeFile("out/mark.svg",`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${viewBox}" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="${strokeWidth}">${paths.map(d=>`<path d="${d}"/>`).join("")}</svg>`)
await build({entryPoints:["src/page.ts"],outfile:"out/page/adapter.js",platform:"browser",target:"es2022",format:"esm",bundle:true})
await build({entryPoints:["src/extension.ts"],outfile:"out/extension.cjs",platform:"node",target:"node20",bundle:true,
  external:["vscode"],plugins:[{name:"enable-bootstrap",setup(builder){
    builder.onLoad({filter:/[\\/]shared[\\/]setup[.]mjs$/},async ({path})=>{
      const source=await readFile(path,"utf8"), marker="const bootstrap = false"
      if(source.split(marker).length!==2)throw Error("Expected unbound Setup source")
      return {contents:source.replace(marker,"const bootstrap = "+Boolean(mode)),loader:"js"}
    })
  }}]})
