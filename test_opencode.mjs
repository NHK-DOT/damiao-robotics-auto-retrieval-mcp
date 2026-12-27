import assert from "node:assert/strict"
import { fileURLToPath } from "node:url"
import { join } from "node:path"

process.env.ROBOTICS_KB_HOME = fileURLToPath(new URL(".", import.meta.url))
process.env.ROBOTICS_KB_PYTHON ||= join(process.env.ROBOTICS_KB_HOME,".venv",process.platform==="win32"?"Scripts/python.exe":"bin/python")
const { RoboticsKB }=await import("./robotics-kb.js")
const plugin=await RoboticsKB()
const transform=plugin["experimental.chat.messages.transform"]
const user=text=>({info:{role:"user"},parts:[{type:"text",text}]})
async function check(text,expected,prior) {
  const m=user(text)
  const msgs=prior ? [user(prior),{info:{role:"assistant"},parts:[]},m] : [m]
  await transform({},{messages:msgs})
  const answer=m.parts[0].text
  if (expected) {
    assert.ok(answer.includes(expected),answer)
    assert.match(answer,/PDF (\d+) \[原文\]\([^\n]*\/book\.pdf#page=\1\)/)
    await transform({},{messages:msgs})
    assert.equal(answer,m.parts[0].text)
  } else assert.equal(text,answer)
  console.log("PASS",text,answer.length)
}
await check("机器人机械臂伸直为什么动不了","109.1")
await check("Delta 机器人逆运动学","110.")
await check("那怎么判断呢？","109.1","机械臂伸直后动不了")
await check("周末吃什么")
await check("[no-kb] 机器人运动学")
await check("那怎么判断呢？",null,"[no-kb] 机械臂伸直后动不了")
