import { spawn } from "node:child_process"
import { isAbsolute, join } from "node:path"

const home = process.env.ROBOTICS_KB_HOME
const python = process.env.ROBOTICS_KB_PYTHON
const marker = "<robotics_book_reference>"

function retrieve(prompt) {
  if (!home || !python || !isAbsolute(home) || !isAbsolute(python)) return Promise.resolve("")
  return new Promise((resolve) => {
    const child = spawn(python, ["-E", "-s", "-B", "-X", "utf8", join(home, "hook.py")], {
      windowsHide: true, stdio: ["pipe", "pipe", "ignore"], timeout: 5000
    })
    let data = ""
    child.stdout.setEncoding("utf8")
    child.stdout.on("data", chunk => { data += chunk })
    child.on("error", () => resolve(""))
    child.stdin.on("error", () => resolve(""))
    child.on("close", () => {
      try { resolve(JSON.parse(data).hookSpecificOutput.additionalContext || "") }
      catch { resolve("") }
    })
    child.stdin.end(JSON.stringify({prompt}))
  })
}

export const RoboticsKB = async () => ({
  "experimental.chat.messages.transform": async (_input, output) => {
    try {
      const users = output.messages.filter(m => m.info.role === "user").slice(-2)
      const last = users.at(-1)
      const parts = m => m?.parts.filter(p => p.type === "text" && !p.ignored && !p.synthetic) || []
      const prompt = m => parts(m).map(p => p.text.split(marker)[0]).join("\n").trim()
      const current = prompt(last)
      const target = parts(last).at(-1)
      if (!target || !current || target.text.includes(marker) || /\[no-kb\]/i.test(current)) return
      let query = current.length > 1500 ? current.slice(0,750)+" "+current.slice(-750) : current
      if (users.length === 2 && /^(那|再解释|继续|为什么呢|这个公式|它的|what about|why\?)/i.test(current) && current.length < 65) {
        const prior = prompt(users[0])
        if (!/\[no-kb\]/i.test(prior)) query = prior.slice(-400) + "\n" + current
      }
      const ref = await retrieve(query)
      if (ref) target.text += "\n\n" + marker + "\n" + ref + "\n</robotics_book_reference>"
    } catch {
      // Retrieval is optional when the external drive is unavailable.
    }
  }
})
