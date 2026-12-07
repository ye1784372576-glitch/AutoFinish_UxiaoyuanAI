
import { readFileSync } from "node:fs";
const PORT = Number(process.env.UTALK_PORT || 9631);
const PLAN_FILE = process.env.UTALK_PLAN || "_plan.json";
const UID = process.env.UTALK_UID || "";
const PARENT_ONLY = process.env.UTALK_ONLY || "";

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
const ev = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) return { __err: String(r.exceptionDetails.exception?.description || "").slice(0,200) }; return r.result.value; };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
await send("Network.enable");
const lib = readFileSync("_lib.js", "utf8");
const wrap = (b) => "(async function(){ " + lib + "\n" + b + "\n})()";
const injectBody = readFileSync("_injectPlan.js", "utf8");
const plan = JSON.parse(readFileSync(PLAN_FILE, "utf8"));

const clickAt = async (sel) => {
  const pos = await ev("(function(){var b=" + sel + ";if(!b)return null;var r=b.getBoundingClientRect();if(r.width===0)return null;return {x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)}})()");
  if (!pos) return null;
  await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: pos.x, y: pos.y, button: "none" });
  await send("Input.dispatchMouseEvent", { type: "mousePressed", x: pos.x, y: pos.y, button: "left", clickCount: 1 });
  await sleep(120);
  await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: pos.x, y: pos.y, button: "left", clickCount: 1 });
  return pos;
};
const EL_BY_TEXT = "(function(){var c=Array.from(document.querySelectorAll('span,div,button,a')).filter(function(e){return e.offsetWidth>0 && e.innerText && /^(我知道了|确定|知道了|确认)$/.test((e.innerText||'').trim()) && !e.closest('#moe-ctrl')}); c.sort(function(a,b){return a.innerText.length - b.innerText.length || a.children.length - b.children.length}); return c[0]})()";
const dismissAll = async () => { let n=0; for (let i=0;i<8;i++){ const ok = await clickAt(EL_BY_TEXT); if(!ok) break; n++; await sleep(900);} return n; };
const goPage = async (gid, parent) => {
  await send("Page.navigate", { url: "https://ucontent.unipus.cn/_pc_default/pc.html?cid=0000000#/course-v1:Unipus+nhce_3_vls_1_sz+2021_08/courseware/" + parent.join("/") + "/" + gid + "/p_1" });
  await sleep(12500);
  await dismissAll();
  return (await ev("location.hash")).indexOf(gid) >= 0;
};

const targets = Object.keys(plan).filter(g => {
  const m = plan[g];
  if (!m.parent) return false;
  if (PARENT_ONLY) return g === PARENT_ONLY;
  return true;
});
console.log("targets=" + targets.length + " port=" + PORT);

for (const gid of targets) {
  const m = plan[gid];
  const kinds = (m.kind || []).join("+");
  try {
    // purecontent 直接提交
    if (!(await goPage(gid, m.parent))) { console.log(gid + " NAV_FAIL"); continue; }
    reqs.length = 0;
    let act = "none";

    if (kinds === "purecontent" || kinds === "multimedia_upload" || kinds === "questions") {
      if (kinds === "multimedia_upload") {
        act = await ev(wrap("var inp=document.querySelector('input[type=file]');if(!inp)return 'noFile';var dt=new DataTransfer();dt.items.add(makeWav());inp.files=dt.files;inp.dispatchEvent(new Event('change',{bubbles:true}));await wait(6000);return 'uploaded';"));
      } else if (kinds === "questions") {
        act = await ev(wrap("var rbs=Array.from(document.querySelectorAll('input[type=radio]'));var seen={},n=0;rbs.forEach(function(rb){if(rb.value!=='A')return;if(seen[rb.name])return;seen[rb.name]=1;var lab=rb.closest('label')||rb;var r=lab.getBoundingClientRect();['mousedown','mouseup','click'].forEach(function(t){lab.dispatchEvent(new MouseEvent(t,{bubbles:true,cancelable:true,view:window,clientX:Math.round(r.x+r.width/2),clientY:Math.round(r.y+r.height/2)}));});n++;});await wait(2000);return 'picked='+n;"));
      } else { act = "purecontent"; }
    } else if (kinds.indexOf("shortanswer") >= 0 && kinds.indexOf("individualpresentation") < 0) {
      // 纯简答：填 textarea
      act = await ev(wrap(
        "var tas=Array.from(document.querySelectorAll('textarea')).filter(function(e){return e.offsetParent!==null});"
        + "if(!tas.length)return 'noTA';"
        + "var A='The speakers mainly talk about the topic of this unit and share their own ideas and experiences about it.';"
        + "tas.forEach(function(t){setVal(t,A);t.dispatchEvent(new Event('blur',{bubbles:true}));});"
        + "await wait(2500);return 'ta='+tas.length;"));
    } else {
      // 需要注入 state 的（录音类）
      const src = "(function(){ window.__PLAN__ = " + JSON.stringify(plan) + "; window.__UID__ = " + JSON.stringify(UID) + "; })();\n" + injectBody;
      act = await ev(src);
      if (String(act).indexOf("skipKind") < 0 && String(act).indexOf("__err") < 0) {
        reqs.length = 0;
        await ev("location.reload()");
        await sleep(13000);
        await dismissAll();
        let tries = 0;
        while (tries < 10) {
          const has = await ev("(function(){return !!Array.from(document.querySelectorAll('button')).filter(function(x){return x.offsetWidth>0 && (x.innerText||'').replace(/\\s/g,'')==='提交'})[0]})()");
          if (has) break;
          await clickAt("Array.from(document.querySelectorAll('button')).filter(function(x){return x.offsetWidth>0 && /下一题/.test(x.innerText||'')})[0]");
          await sleep(4000); tries++;
        }
      } else {
        // shortanswer 混合型：填 textarea
        act = String(act) + " | " + await ev(wrap(
          "var tas=Array.from(document.querySelectorAll('textarea')).filter(function(e){return e.offsetParent!==null});"
          + "if(!tas.length)return 'noTA';"
          + "var A='The speakers mainly talk about the topic of this unit.';"
          + "tas.forEach(function(t){setVal(t,A);t.dispatchEvent(new Event('blur',{bubbles:true}));});"
          + "await wait(2500);return 'ta='+tas.length;"));
      }
    }

    await dismissAll();
    await clickAt("Array.from(document.querySelectorAll('button')).filter(function(x){return x.offsetWidth>0 && (x.innerText||'').replace(/\\s/g,'')==='提交'})[0]");
    await sleep(4500);
    const dlg = await ev("(function(){var e=" + EL_BY_TEXT + ";if(!e)return null;var r=e.getBoundingClientRect();return {x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)}})()");
    if (dlg) {
      await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: dlg.x, y: dlg.y, button: "none" });
      await send("Input.dispatchMouseEvent", { type: "mousePressed", x: dlg.x, y: dlg.y, button: "left", clickCount: 1 });
      await sleep(120);
      await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: dlg.x, y: dlg.y, button: "left", clickCount: 1 });
    }
    await sleep(14000);
    console.log(gid + " [" + kinds + "] act=" + JSON.stringify(act).slice(0,120) + " posts=" + JSON.stringify(reqs.map(r=>({u:r.u.slice(-16), st:resps.get(r.id)}))));
  } catch (e) { console.log(gid + " ERR " + String(e).slice(0,100)); }
}
ws.close();