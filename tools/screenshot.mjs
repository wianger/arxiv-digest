// 用 Edge/Chrome DevTools Protocol 按真实移动端视口截图（headless --window-size 有最小宽度限制，不可靠）
// 用法: node tools/screenshot.mjs <url> <out.png> [width] [height]
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [, , url, out, widthArg = "390", heightArg = "1700"] = process.argv;
if (!url || !out) {
  console.error("usage: node tools/screenshot.mjs <url> <out.png> [width] [height]");
  process.exit(1);
}
const browser = process.env.EDGE ||
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9333;
const profile = mkdtempSync(join(tmpdir(), "dsh-edge-"));
const proc = spawn(browser, [
  "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
  `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "about:blank",
], { stdio: "ignore" });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function wsUrl() {
  for (let i = 0; i < 60; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find((t) => t.type === "page");
      if (page?.webSocketDebuggerUrl) return page.webSocketDebuggerUrl;
    } catch { /* not ready */ }
    await sleep(200);
  }
  throw new Error("DevTools 未就绪");
}

const ws = new WebSocket(await wsUrl());
await new Promise((resolve) => ws.addEventListener("open", resolve, { once: true }));
let seq = 0;
const pending = new Map();
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    if (msg.error) reject(new Error(JSON.stringify(msg.error)));
    else resolve(msg.result);
  }
});
const send = (method, params = {}) => {
  const id = ++seq;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }));
};

const width = Number(widthArg);
const height = Number(heightArg);
await send("Page.enable");
await send("Emulation.setDeviceMetricsOverride", {
  width, height, deviceScaleFactor: 2, mobile: true,
});
await send("Page.navigate", { url });
await sleep(4500); // 等远程图片加载（邮件里的图可能 1MB+）
const shot = await send("Page.captureScreenshot", {
  format: "png", captureBeyondViewport: true,
  clip: { x: 0, y: 0, width, height, scale: 1 },
});
writeFileSync(out, Buffer.from(shot.data, "base64"));
ws.close();
proc.kill();
console.log(`saved ${out} (${width}x${height} @2x)`);
