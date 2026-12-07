
import { readFileSync } from "node:fs";
const PORT = 9631;
const list = await (await fetch("http://127.0.0.1:" + PORT + "/json/list")).json();
const t = list.find(x => x.type === "page" && x.url.includes("ucontent.unipus.cn"));
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.addEventListener("error", rej); });
let seq = 0; const pend = new Map(); const reqs = []; const resps = new Map();
ws.onmessage = (e) => { const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { const p = pend.get(m.id); pend.delete(m.id); if (m.error) { try { p.rej(new Error(m.error.message)); } catch {} } else { p.res(m.result); } return; }
  if (m.method === "Network.requestWillBeSent") { const r = m.params.request; if (r.method === "POST" && r.url.indexOf("/submit/")>=0) reqs.push({id:m.params.requestId, u:r.url}); }
  if (m.method === "Network.responseReceived") { resps.set(m.params.requestId, m.params.response.status); }
};
const send = (method, params) => new Promise((res, rej) => { const id = ++seq; pend.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params })); });
const ev = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) return { __err: String(r.exceptionDetails.exception?.description || "").slice(0,150) }; return r.result.value; };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
await send("Network.enable");
const lib = readFileSync("_lib.js", "utf8");
const wrap = (b) => "(async function(){ " + lib + "\n" + b + "\n})()";
const injectSent = readFileSync("_injectSent.js", "utf8");
const sents = JSON.parse(readFileSync("_sents.json", "utf8"));
const clickAt = async (sel) => {
  const pos = await ev("(function(){var b=" + sel + ";if(!b)return null;var r=b.getBoundingClientRect();return {x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)}})()");
  if (!pos) return null;
  await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: pos.x, y: pos.y, button: "none" });
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x: pos.x, y: pos.y, button: "left", clickCount: 1 });
  await sleep(120);
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: pos.x, y: pos.y, button: "left", clickCount: 1 });
  return pos;
};
const dismiss = async () => { for (let i=0;i<3;i++){ const ok = await clickAt("Array.from(document.querySelectorAll('button')).filter(function(b){return b.offsetWidth>0 && /^(确定|知道了)$/.test((b.innerText||'').replace(/\\s/g,'')) && !b.closest('#moe-ctrl')})[0]"); if(!ok) break; await sleep(800); } };
const hasSubmit = async () => await ev("(function(){return !!Array.from(document.querySelectorAll('button')).filter(function(x){return x.offsetWidth>0 && (x.innerText||'').replace(/\\s/g,'')==='提交'})[0]})()");

const job = JSON.parse(readFileSync("_jobOne.json", "utf8"));
console.log("=== " + job.parent + " idx" + job.idx + " -> " + job.gid + " ===");
await ev("(function(){var gs=Array.from(document.querySelectorAll('li.group'));var li=gs.find(function(x){var a=x.querySelector('span.name a');return a&&(a.getAttribute('title')||'').indexOf(" + JSON.stringify(job.parent) + ")>=0});if(li)li.querySelector('span.name a').click()})()");
await sleep(9000);
await dismiss();
const hit = await ev(wrap(
  "var links = Array.from(document.querySelectorAll('a')).filter(function(e){ return /^\\d+$/.test((e.innerText||'').trim()) && e.offsetParent!==null && /compelet/.test(String(e.className||'')); });"
  + "if (!links[" + job.idx + "]) return 'noIdx:' + links.length;"
  + "var lk = links[" + job.idx + "]; var r0 = lk.getBoundingClientRect();"
  + "['mousedown','mouseup','click'].forEach(function(t){ lk.dispatchEvent(new MouseEvent(t,{bubbles:true,cancelable:true,view:window,clientX:Math.round(r0.x+r0.width/2),clientY:Math.round(r0.y+r0.height/2)})); });"
  + "await wait(6000);"
  + "return location.href.split('/').filter(function(x){return /^u\\d+g\\d+$/.test(x)}).pop();"));
console.log("at gid: " + hit);
if (hit !== job.gid) { console.log("gid mismatch, abort"); ws.close(); process.exit(0); }
const src = "(function(){ window.__SENTS__ = " + JSON.stringify(sents[job.gid]) + "; })();\n" + injectSent;
console.log("inject: " + JSON.stringify(await ev(wrap(src))));
reqs.length = 0;
await ev("location.reload()");
await sleep(15000);
await dismiss();
// 翻到有提交按钮的那一页
for (let k = 0; k < 10; k++) {
  if (await hasSubmit()) break;
  const nx = await clickAt("Array.from(document.querySelectorAll('button')).filter(function(x){return x.offsetWidth>0 && /下一题/.test(x.innerText||'')})[0]");
  if (!nx) break;
  await sleep(5000);
}
const sc = await ev("(function(){var items=Array.from(document.querySelectorAll('[class*=sentencesToRead--item]'));return JSON.stringify({n:items.length, s:items.map(function(it){var w=it.querySelector('[class*=score-wrap]');return w?(w.innerText||'').trim():''}).slice(0,4)})})()");
console.log("scores: " + sc + " | hasSubmit: " + await hasSubmit());
const sub = await clickAt("Array.from(document.querySelectorAll('button')).filter(function(x){return x.offsetWidth>0 && (x.innerText||'').replace(/\\s/g,'')==='提交'})[0]");
console.log("submitBtn: " + JSON.stringify(sub));
await sleep(4500);
const dlg = await ev("(function(){var bs=Array.from(document.querySelectorAll('button')).filter(function(b){return b.offsetWidth>0 && /^(确认|确定)$/.test((b.innerText||'').replace(/\\s/g,'')) && !b.closest('#moe-ctrl')});return bs.map(function(b){var r=b.getBoundingClientRect();return {t:b.innerText.trim(),x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)}})})()");
if (dlg && dlg.length) { const it = dlg[dlg.length-1];
  await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: it.x, y: it.y, button: "none" });
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x: it.x, y: it.y, button: "left", clickCount: 1 });
  await sleep(120);
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: it.x, y: it.y, button: "left", clickCount: 1 });
}
await sleep(15000);
console.log("posts: " + JSON.stringify(reqs.map(r=>({u:r.u.slice(-16), st:resps.get(r.id)}))));
console.log("tail: " + (await ev("(document.body.innerText||'').replace(/\\s+/g,' ').slice(-140)")));
ws.close();
