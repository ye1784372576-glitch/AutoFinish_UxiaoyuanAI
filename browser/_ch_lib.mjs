import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { execSync, spawn } from "node:child_process";

export const PORT = 9653;
export const HERE = dirname(fileURLToPath(import.meta.url)) + "\\";
export const PY = "D:\\dsh\\u校园刷课\\AutoFinish_UxiaoyuanAI\\.venv\\Scripts\\python.exe";
export const COURSE = "course-v1:Unipus+nhce_3_vls_1_sz+2021_08";
export const CID = "0000000";
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const log = (...a) => console.log("[" + new Date().toLocaleTimeString("zh-CN",{hour12:false}) + "]", ...a);

export const PATHS = {
  "1-14":"u1/u1g66/u1g67/u1g68/p_1",
  "2-14":"u2/u2g135/u2g136/u2g137/p_1",
  "3-14":"u3/u3g201/u3g202/u3g203/p_1",
  "4-14":"u4/u4g273/u4g274/u4g275/p_1",
  "5-14":"u5/u5g341/u5g342/u5g343/p_1",
  "6-14":"u6/u6g411/u6g412/u6g413/p_1",
  "7-14":"u7/u7g480/u7g481/u7g482/p_1",
  "8-14":"u8/u8g547/u8g548/u8g549/p_1",
};
export const urlFor = (k) => `https://ucontent.unipus.cn/_pc_default/pc.html?cid=${CID}&appid=5#/course-v1:Unipus+nhce_3_vls_1_sz+2021_08/courseware/${PATHS[k]}`;

export async function connect() {
  const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
  const t = list.find(x => x.type === "page");
  if (!t) throw new Error("no page tab on " + PORT);
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.addEventListener("error", rej); });
  let seq = 0; const pend = new Map(); let events = [];
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pend.has(m.id)) { const p = pend.get(m.id); pend.delete(m.id); m.error ? p.rej(new Error(m.error.message)) : p.res(m.result); }
    else events.push(m);
  };
  const send = (mm, pp) => new Promise((res, rej) => { const id = ++seq; pend.set(id,{res,rej}); ws.send(JSON.stringify({id,method:mm,params:pp||{}})); });
  const clear = () => { events = []; };
  const find = (pred) => events.filter(pred);
  return { ws, send, clear, events: () => events, find };
}

export async function ev(send, expression, ctx) {
  const p = { expression, returnByValue: true, awaitPromise: true };
  if (ctx) p.contextId = ctx;
  let r;
  try { r = await send("Runtime.evaluate", p); }
  catch (e) { return { err: "EVAL:" + String(e.message).slice(0,300) }; }
  if (r.exceptionDetails) return { err: JSON.stringify(r.exceptionDetails).slice(0,2000) };
  return { val: r.result && r.result.value };
}

export async function frames(send) {
  const tree = await send("Page.getFrameTree", {});
  const out = [];
  (function walk(n){ if(!n) return; if(n.frame) out.push({id:n.frame.id,url:n.frame.url||""}); (n.childFrames||[]).forEach(walk); })(tree.frameTree);
  return out;
}

// find main-world contextId of uexercise iframe
export async function refreshCtx(C) {
  C.clear();
  try { await C.send("Runtime.disable"); } catch(e) {}
  await sleep(400);
  await C.send("Runtime.enable");
  await sleep(1800);
  return getCtx(C);
}

export async function getCtx(C) {
  await sleep(1500);
  // Preferred: match by origin from executionContextCreated (frame url may be truncated)
  const ctxs = C.events()
    .filter(m => m.method === "Runtime.executionContextCreated")
    .map(m => ({ id: m.params.context.id, aux: m.params.context.auxData || {}, origin: m.params.context.origin || "" }))
    .filter(c => c.aux.isDefault === true);
  const ux = ctxs.filter(c => (c.origin || "").includes("uexercise"));
  if (ux.length) return { ctx: ux[ux.length-1].id, how: "origin", origin: ux[ux.length-1].origin, all: ctxs };
  // Fallback: frame tree url match
  const fs_ = await frames(C.send);
  const uf = fs_.find(x => (x.url || "").includes("uexercise"));
  if (uf) {
    const byFrame = ctxs.filter(c => c.aux.frameId === uf.id);
    if (byFrame.length) return { ctx: byFrame[byFrame.length-1].id, how: "frame", origin: uf.url, all: ctxs };
  }
  // Force re-emit of executionContextCreated
  try {
    await C.send("Runtime.disable");
    await sleep(300);
    await C.send("Runtime.enable");
    await sleep(1800);
    const again = C.events().filter(m => m.method === "Runtime.executionContextCreated")
      .map(m => ({ id: m.params.context.id, aux: m.params.context.auxData || {}, origin: m.params.context.origin || "" }))
      .filter(c => c.aux.isDefault === true);
    const ux2 = again.filter(c => (c.origin || "").includes("uexercise"));
    if (ux2.length) return { ctx: ux2[ux2.length-1].id, how: "origin-reemit", origin: ux2[ux2.length-1].origin };
  } catch(e) {}
  return { err: "no uexercise ctx; origins=" + JSON.stringify(ctxs.map(c=>c.origin)) + " frames=" + JSON.stringify(fs_.map(f=>f.url)) };
}
