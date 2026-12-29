  // Only inserted into the private retirement fixture. Do not expose process control over HTTP.
  const {appendFileSync} = await import("node:fs")
  const log = event => appendFileSync("retirement.log",event+"\n")
  const requestExit = () => {
    log("request")
    ctx.appExit(0)
  }
  ctx.effect(()=>{
    log("mounted")
    process.stdin.once("end",requestExit)
    process.stdin.resume()
    return ()=>{
      process.stdin.off("end",requestExit)
      log("disposed")
    }
  })
