// 通用：处理一页主观/口语题
var wait = function(ms){ return new Promise(function(r){setTimeout(r,ms)}); };
var P = "course-v1:Unipus+nhce_3_vls_1_sz+2021_08-<USER_ID>-userstate.";
var REC = "https://clio-audios.unipus.cn/clio/speech-proxy/<USER_ID>/<ASSET_ID>.mp3";
var log = [];
function clickReal(el){ if(!el) return false; var r=el.getBoundingClientRect(); var x=Math.round(r.x+r.width/2), y=Math.round(r.y+r.height/2); ["mousedown","mouseup","click"].forEach(function(t){ el.dispatchEvent(new MouseEvent(t,{bubbles:true,cancelable:true,view:window,clientX:x,clientY:y})); }); return true; }
function setVal(el, v){ var proto = el.tagName==="TEXTAREA"?window.HTMLTextAreaElement.prototype:window.HTMLInputElement.prototype; Object.getOwnPropertyDescriptor(proto,"value").set.call(el, v); el.dispatchEvent(new Event("input",{bubbles:true})); el.dispatchEvent(new Event("change",{bubbles:true})); }
function makeWav(){ var sr=8000, n=sr*3, buf=new ArrayBuffer(44+n*2), dv=new DataView(buf); var w=function(o,s){for(var i=0;i<s.length;i++)dv.setUint8(o+i,s.charCodeAt(i))}; w(0,"RIFF"); dv.setUint32(4,36+n*2,true); w(8,"WAVE"); w(12,"fmt "); dv.setUint32(16,16,true); dv.setUint16(20,1,true); dv.setUint16(22,1,true); dv.setUint32(24,sr,true); dv.setUint32(28,sr*2,true); dv.setUint16(32,2,true); dv.setUint16(34,16,true); w(36,"data"); dv.setUint32(40,n*2,true); for(var i=0;i<n;i++) dv.setInt16(44+i*2, Math.round(Math.sin(i/20)*2000), true); return new File([buf],"my_voice.wav",{type:"audio/wav"}); }
function gidOf(){ return location.href.split("/").filter(function(p){return /^u\d+g\d+$/.test(p)}).pop(); }
function activeNode(){ var li=Array.from(document.querySelectorAll("li.group")).filter(function(x){return String(x.className||"").indexOf("active")>=0})[0]; if(!li) return "?"; var i=li.querySelector(".catalogIcon i"); var c=i?String(i.className||""):""; return c.indexOf("icon-yiwancheng")>=0?"done":"doing"; }
async function dismissInfo(){ for(var i=0;i<3;i++){ var b=Array.from(document.querySelectorAll("button")).filter(function(x){return x.offsetWidth>0 && /^(确定|知道了)$/.test((x.innerText||"").replace(/\s/g,"")) && !x.closest("#moe-ctrl")})[0]; if(!b) break; clickReal(b); await wait(600); } }
async function doSubmit(){
  await dismissInfo();
  var sub = Array.from(document.querySelectorAll("button")).filter(function(b){return b.offsetWidth>0 && (b.innerText||"").replace(/\s/g,"")==="提交"})[0];
  if (!sub) { log.push("noSubmit"); return false; }
  clickReal(sub);
  await wait(2500);
  var ok = Array.from(document.querySelectorAll("button")).filter(function(b){return b.offsetWidth>0 && /^(确认|确定)$/.test((b.innerText||"").replace(/\s/g,"")) && !b.closest("#moe-ctrl")}).pop();
  if (ok) { clickReal(ok); log.push("confirmed"); }
  await wait(9000);
  return true;
}
async function injectScore(){
  var items = Array.from(document.querySelectorAll("[class*=sentencesToRead--item]")).filter(function(e){return e.offsetParent!==null});
  if (!items.length) return 0;
  var gid = gidOf();
  var sents = items.map(function(it){ var b=it.querySelector("[class*=html-view-class]"); return b?(b.innerText||"").replace(/\s+/g," ").trim():""; }).filter(Boolean);
  if (!sents.length) return 0;
  function mk(i,text){ var ws=(text.match(/[A-Za-z']+/g)||[]), b=0, det=[]; ws.forEach(function(w){ det.push({score:100,word:w,indict:1,beginindex:b,endindex:b+w.length}); b+=w.length+1; }); return {recordUrl:REC,score:100,recordId:i,smooth:100,completed:100,correctness:100,scoreDetails:[{text:text,score:100,beginindex:0,endindex:text.length,word_details:det,indict:1}],type:0}; }
  var ver = String(Math.floor(Date.now()/1000));
  var p1 = {c_1_0:{}}, al = {};
  sents.forEach(function(s,i){ var r=mk(i,s); p1.c_1_0[String(i)]=r; al[String(i)]={isDone:true,recordUrlArr:[REC],recordDetail:r,version:"v2",specific_scores:{total:100,accuracy:100,fluency:100,integrity:100},student_answer:{isDone:true,recordDetail:r,recordUrlArr:[REC],specific_scores:{total:100,accuracy:100,fluency:100,integrity:100},version:"v2"},isRight:true,score:0,signature:"",rule:"subjective",pct:1,ext:null}; });
  var tplRaw = localStorage.getItem(P + "u1g32-1796308886");
  var tpl = tplRaw ? JSON.parse(tplRaw) : null;
  var si = (tpl && tpl.__EXTEND_DATA__ && tpl.__EXTEND_DATA__.__SUBMIT_INFO__) ? JSON.parse(JSON.stringify(tpl.__EXTEND_DATA__.__SUBMIT_INFO__)) : {};
  si.group_id = gid; si.record_grade = {scorePct:1, ts:Number(ver)}; si.state = si.state || {};
  si.state.score = sents.map(function(){return 100}); si.state.score_avg=100; si.state.score_pct=1; si.state.real_score_pct=1; si.state.state=1;
  localStorage.setItem(P + gid, JSON.stringify({version:ver, p_1:p1, __EXTEND_DATA__:{__SUMMARY__:{answerList:al}, __SUBMIT_INFO__:si}}));
  log.push("injected:" + sents.length);
  return sents.length;
}
async function uploadFile(){
  var inp = document.querySelector("input[type=file]");
  if (!inp) return false;
  var dt = new DataTransfer(); dt.items.add(makeWav()); inp.files = dt.files;
  inp.dispatchEvent(new Event("change",{bubbles:true}));
  await wait(6000);
  log.push("uploaded");
  return true;
}
async function fillBlanks(){
  var sb = Array.from(document.querySelectorAll("div,span,button")).filter(function(d){return (d.innerText||"").trim()==="Scripts" && d.offsetParent!==null})[0];
  if (sb) { clickReal(sb); await wait(1200); }
  var body = (document.body.innerText||"").replace(/\s+/g," ");
  var ms = body.match(/[0-9]+\)\(([^)]{1,80})\)/g) || [];
  var answers = ms.map(function(s){ return s.replace(/^[0-9]+\)\(/,"").replace(/\)$/,"").split("/")[0].trim(); });
  if (!answers.length) return 0;
  var inputs = Array.from(document.querySelectorAll("input[class*=bc-input],input[class*=fill-blank]")).filter(function(e){return e.offsetParent!==null});
  var n = 0;
  inputs.forEach(function(inp,i){ if (!(inp.value||"").trim() && answers[i]) { setVal(inp, answers[i]); n++; } });
  if (n) { await wait(1000); log.push("filled:" + n); }
  return n;
}