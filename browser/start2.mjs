// start.mjs —— 启动独立 Edge，并把 utalk 脚本注入 U 校园内容页（不装扩展）。
import { spawn } from "node:child_process";
import { readFileSync, existsSync, mkdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const EDGE = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const PORT = 9632;
const PROFILE = join(HERE, "edge-profile2");
const SCRIPT = join(HERE, "utalk.local.user.js");
const CK = join(HERE, "_edge_cookies2.json");
const TARGET_HOST = "ucontent.unipus.cn";
const log = (...a) => console.log("[" + new Date().toLocaleTimeString("zh-CN", { hour12: false }) + "]", ...a);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

if (!existsSync(SCRIPT)) {
  console.error("缺少注入脚本：" + SCRIPT);
  console.error("");
  console.error("  本仓库不附带这个脚本。原因：它依赖 U 校园平台的 DOM 类名，");
  console.error("  而这些类名带 webpack 构建 hash，平台每次发版都会变——");
  console.error("  作者上一版脚本已因平台改版失效（k5WJk / 2br6U 两个类名已消失）。");
  console.error("");
  console.error("  要用页面流，需要自己写一份，放到上面这个路径。它应当：");
  console.error("    · 从接口响应里抓标准答案，回填到页面上的题目控件");
  console.error("    · 点击提交、翻页");
  console.error("    · 不修改平台返回的 score / accuracy / total 字段");
  console.error("");
  console.error("  提示：接口流（run_week.py）不依赖这个脚本，可以独立工作。");
  process.exit(1);
}
const SRC = readFileSync(SCRIPT, "utf8");

const PRE = "(function(){ if (window.__UTALK_INJECTED__) return; window.__UTALK_INJECTED__ = true; var RUN = function(){ try {" + "\n";
const POST = "\n} catch (e) { console.warn(\"[utalk] \" + (e && e.message)); } }; if (document.readyState === \"loading\") document.addEventListener(\"DOMContentLoaded\", RUN, { once: true }); else RUN(); })();";
const WRAPPED = PRE + SRC + POST;

let ck = null;
if (existsSync(CK)) { try { ck = JSON.parse(readFileSync(CK, "utf8")); } catch (e) { log("cookie 文件损坏: " + e.message); } }
const LAND = (ck && ck.land) || "https://u.unipus.cn/user/student";
const cookies = (ck && ck.cookies) || [];

async function cdpUp() { try { const r = await fetch("http://127.0.0.1:" + PORT + "/json/version"); return r.ok; } catch { return false; } }

if (await cdpUp()) {
  log("[OK] browser already running on port " + PORT);
} else {
  if (!existsSync(PROFILE)) mkdirSync(PROFILE, { recursive: true });
  log("[..] launching Edge with a separate profile");
  spawn(EDGE, [
    "--user-data-dir=" + PROFILE, "--no-first-run", "--no-default-browser-check", "--disable-sync",
    "--remote-debugging-port=" + PORT, "--remote-allow-origins=*",
    "--disable-features=Translate,msEdgeTranslate", "--window-size=1440,900",
    // 无头跑：不弹窗口、不抢前台，DSH 会话里可以一直挂着
    "--headless=new", "--disable-gpu", "--mute-audio", "--no-sandbox",
    "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
    "--autoplay-policy=no-user-gesture-required",
    "about:blank",
  ], { detached: true, stdio: "ignore" }).unref();
  let up = false;
  for (let i = 0; i < 60 && !up; i++) { await sleep(500); up = await cdpUp(); }
  if (!up) { console.error("[X] CDP not reachable: Edge did not start, or port " + PORT + " is busy"); process.exit(1); }
}

const sessions = new Map();
async function attach(t) {
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.addEventListener("error", () => rej(new Error("ws fail"))); });
  let seq = 0; const pend = new Map();
  ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { const p = pend.get(m.id); pend.delete(m.id); m.error ? p.rej(new Error(m.error.message)) : p.res(m.result); } };
  ws.onclose = () => sessions.delete(t.id);
  const send = (method, params) => new Promise((res, rej) => { const id = ++seq; pend.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params })); });
  const s = { id: t.id, send, hooked: false };
  sessions.set(t.id, s);
  await send("Runtime.enable").catch(() => {});
  await send("Page.enable").catch(() => {});
  await send("Network.enable").catch(() => {});
  return s;
}

const evalOn = async (s, expr) => { const r = await s.send("Runtime.evaluate", { expression: expr, returnByValue: true }).catch(() => null); return r && r.result ? r.result.value : undefined; };

async function seedCookies(s) {
  let ok = 0;
  for (const c of cookies) {
    const r = await s.send("Network.setCookie", { name: c.name, value: c.value, domain: c.domain || ".unipus.cn", path: c.path || "/", secure: true, httpOnly: false, sameSite: "None" }).catch(() => null);
    if (r && r.success !== false) ok++;
  }
  return ok;
}

async function hook(s) {
  if (s.hooked) return;
  await s.send("Page.addScriptToEvaluateOnNewDocument", { source: WRAPPED }).catch(() => {});
  s.hooked = true;
}

let booted = false;
for (let i = 0; i < 40 && !booted; i++) {
  await sleep(600);
  let list = [];
  try { list = await (await fetch("http://127.0.0.1:" + PORT + "/json/list")).json(); } catch { continue; }
  const t = list.find((x) => x.type === "page" && x.url.startsWith("about:blank")) || list.find((x) => x.type === "page");
  if (!t) continue;
  let s;
  try { s = await attach(t); } catch { continue; }
  const n = await seedCookies(s);
  if (n) log("[OK] installed " + n + " cookies");
  await hook(s);
  await s.send("Page.navigate", { url: LAND }).catch(() => {});
  log("[..] opening course page");
  booted = true;
}
if (!booted) { console.error("[X] no browser tab found"); process.exit(1); }

let lastNote = "";
for (;;) {
  let list = [];
  try { list = await (await fetch("http://127.0.0.1:" + PORT + "/json/list")).json(); } catch { await sleep(1500); continue; }
  for (const t of list) {
    if (t.type !== "page" || !t.url.includes(TARGET_HOST)) continue;
    let s = sessions.get(t.id);
    if (!s) { try { s = await attach(t); } catch { continue; } }
    await hook(s);
    if (await evalOn(s, "!!document.getElementById(\"moe-ctrl\")")) continue;
    if ((await evalOn(s, "document.readyState")) !== "complete") continue;
    const r = await s.send("Runtime.evaluate", { expression: WRAPPED, returnByValue: false }).catch(() => null);
    if (r && r.exceptionDetails) {
      const msg = String((r.exceptionDetails.exception && r.exceptionDetails.exception.description) || r.exceptionDetails.text || "").split("\n")[0];
      if (msg !== lastNote) { log("[!] inject error: " + msg); lastNote = msg; }
      continue;
    }
    if (await evalOn(s, "!!document.getElementById(\"moe-ctrl\")")) log("[OK] userscript attached - panel at top-right");
  }
  await sleep(2000);
}