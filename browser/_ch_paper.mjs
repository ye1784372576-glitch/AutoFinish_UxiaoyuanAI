import { connect, ev, sleep, log, getCtx, refreshCtx, frames, urlFor, PATHS } from "./_ch_lib.mjs";
import { writeFileSync } from "node:fs";
import { HERE } from "./_ch_lib.mjs";
const KEY = process.argv[2];
const C = await connect();
await C.send("Runtime.enable");
await C.send("Page.enable");
await C.send("Network.enable");
const STARTBTN = "button.utButtonStyle--toDoButton-1S89L";
async function waitBtn(tag) {
  for (let i=0;i<30;i++){
    const r = await ev(C.send, "document.querySelector('" + STARTBTN + "')?1:0");
    if (r.val === 1) { log("btn ready (" + tag + ") after " + i*2 + "s"); return true; }
    await sleep(2000);
  }
  log("btn TIMEOUT (" + tag + ")");
  const d = await ev(C.send, "document.body.innerText.slice(0,300)");
  log("body: " + JSON.stringify(d.val));
  return false;
}
log("navigate " + KEY);
await C.send("Page.navigate", { url: urlFor(KEY) });
await sleep(18000);
await waitBtn("post-nav");
log("reload");
await C.send("Page.reload", { ignoreCache: true });
await sleep(18000);
if (!await waitBtn("post-reload")) process.exit(2);
const dismiss = "(function(){ for(var i=0;i<3;i++){ var bs=Array.from(document.querySelectorAll('button')).filter(function(b){ if(!b.offsetWidth) return false; var t=(b.innerText||'').replace(/\\s/g,''); if(t!=='确定') return false; if(b.children.length>2) return false; return true;}); if(!bs.length) return 'NONE'; bs[0].click(); return 'CLICKED'; } return 'NONE'; })()";
log("dismiss " + JSON.stringify(await ev(C.send, dismiss)));
await sleep(1500);
const st = await ev(C.send, "(function(){var b=document.querySelector('" + STARTBTN + "'); if(!b) return 'NOBTN'; b.click(); return 'OK';})()");
log("start " + JSON.stringify(st));
await sleep(18000);
const ctxr = await refreshCtx(C);
if (ctxr.err) { log("CTX ERR " + ctxr.err); process.exit(1); }
const CTX = ctxr.ctx;
log("ctx=" + CTX + " how=" + ctxr.how);
const probe = await ev(C.send, "JSON.stringify({radios:document.querySelectorAll('input[type=radio]').length, texts:document.querySelectorAll('input[type=text]').length, mp3:(window.mp3BlobMap?Object.keys(window.mp3BlobMap).length:0), sure:document.querySelectorAll('span.success-sure').length})", CTX);
log("probe " + JSON.stringify(probe));
if (probe.err) { log("PROBE ERR"); process.exit(3); }
for (let i=0;i<3;i++) { await ev(C.send, "(function(){var s=document.querySelectorAll('span.success-sure'); for(var i=0;i<s.length;i++){try{s[i].click();}catch(e){}} return s.length;})()", CTX); await sleep(2500); }
const EX = "(function(){ var out = { sections: [], mp3all: Object.keys(window.mp3BlobMap||{}) }; var secs = Array.from(document.querySelectorAll('div.itest-section')); secs.forEach(function(sec, si){ var so = { i: si, title: ((sec.querySelector('.title')||{}).innerText||'').trim(), direction: ((sec.querySelector('.itest-direction')||{}).innerText||'').replace(/\\s+/g,' ').trim(), sets: [] }; Array.from(sec.querySelectorAll('div.itest-ques-set')).forEach(function(qs, qi){ var qo = { i: qi, qid: qs.getAttribute('questionid'), mp3: [], opts: [], blanks: [] }; Array.from(qs.querySelectorAll('.itest-hear-reslist span')).forEach(function(sp){ var t=(sp.innerText||'').trim(); try{ var a=JSON.parse(t); if(Array.isArray(a)) a.forEach(function(x){ if(typeof x==='string'&&x.indexOf('.mp3')>=0) qo.mp3.push(x); }); }catch(e){} }); var qwrap = qs.querySelector('div.itest-ques'); if (qwrap) { qo.opts = Array.from(qwrap.querySelectorAll('input[type=radio]')).map(function(r){ var lab = r.closest('label')||r.parentElement; return { name:r.name, value:r.value, qoo:r.getAttribute('qoo'), qIndex:r.getAttribute('qIndex'), qsubindex:r.getAttribute('qsubindex'), text:(lab.innerText||'').replace(/\\s+/g,' ').trim() }; }); var ins = Array.from(qwrap.querySelectorAll('input[type=text]')); if (ins.length) { qo.blankCount = ins.length; var htmlc = qwrap.innerHTML.replace(/<input[^>]*type=[\"\']?text[\"\']?[^>]*>/gi, ' {{B}} '); var tmp = document.createElement('div'); tmp.innerHTML = htmlc; qo.blankText = (tmp.textContent||'').replace(/\\s+/g,' ').trim(); qo.blanks = ins.map(function(el,i){ return { i:i, qid:el.getAttribute('qid'), qIndex:el.getAttribute('qIndex'), qsubindex:el.getAttribute('qsubindex'), qsubsubindex:el.getAttribute('qsubsubindex') }; }); } } so.sets.push(qo); }); out.sections.push(so); }); out.nRadio = document.querySelectorAll('input[type=radio]').length; out.nBlank = document.querySelectorAll('input[type=text]').length; out.totalLi = document.querySelectorAll('li[qid]').length; return JSON.stringify(out); })()";
const ex = await ev(C.send, EX, CTX);
if (ex.err) { log("EX ERR " + ex.err); process.exit(1); }
const paper = JSON.parse(ex.val);
paper.key = KEY;
writeFileSync(HERE + "_ch_paper_" + KEY.replace("-","_") + ".json", JSON.stringify(paper,null,1), "utf8");
log("saved " + KEY + " radio=" + paper.nRadio + " blank=" + paper.nBlank + " li=" + paper.totalLi + " mp3=" + paper.mp3all.length);
paper.sections.forEach(s=>log("  SEC " + s.i + " " + s.title + " sets=" + s.sets.length + " mp3per=" + s.sets.map(q=>q.mp3.length).join(",")));
C.ws.close();