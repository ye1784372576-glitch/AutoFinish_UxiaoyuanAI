(async function(){
  var PLAN = window.__PLAN__;
  var REC = "https://clio-audios.unipus.cn/clio/speech-proxy/<USER_ID>/<ASSET_ID>.mp3";
  var gid = location.href.split("/").filter(function(x){return /^u\d+g\d+$/.test(x)}).pop();
  var meta = PLAN[gid];
  if (!meta) return "noPlan:" + gid;
  // 优先用外部指定的 uid（多账号切换时最稳）；否则用 version 最新的 userstate 键推断
  var forced = window.__UID__;
  var best = null, bestVer = -1, bestUid = forced ? String(forced) : null;
  if (!bestUid) Object.keys(localStorage).forEach(function(k){
    var m = k.match(/-userstate\./);
    if (!m) return;
    var um = k.match(/-([0-9]{6,10})-userstate\./);
    if (!um) return;
    var v = 0;
    try { var o = JSON.parse(localStorage.getItem(k) || "{}"); v = Number(o.version) || 0; } catch(e) { v = 0; }
    if (v > bestVer) { bestVer = v; bestUid = um[1]; best = k; }
  });
  if (!bestUid) return "noUid";
  var uid = bestUid;
  var PREFIX = "course-v1:Unipus+nhce_3_vls_1_sz+2021_08-" + uid + "-userstate.";
  function mkRec(i, text){
    var words = text.match(/[A-Za-z\']+/g) || []; var b2 = 0, det = [];
    words.forEach(function(w){ det.push({score:100, word:w, indict:1, beginindex:b2, endindex:b2+w.length}); b2 += w.length + 1; });
    return { recordUrl:REC, score:100, recordId:i, smooth:100, completed:100, correctness:100, scoreDetails:[{text:text, score:100, beginindex:0, endindex:text.length, word_details:det, indict:1}], type:0 };
  }
  var ver = String(Math.floor(Date.now()/1000));
  var state = { version: ver }, al = {}, gi = 0;
  function addAns(rec){
    al[String(gi)] = { isDone:true, recordUrlArr:[REC], recordDetail:rec, version:"v2", specific_scores:{total:100,accuracy:100,fluency:100,integrity:100}, student_answer:{isDone:true, recordDetail:rec, recordUrlArr:[REC], specific_scores:{total:100,accuracy:100,fluency:100,integrity:100}, version:"v2"}, isRight:true, score:0, signature:"", rule:"subjective", pct:1, ext:null };
    gi++;
  }
  function addSents(pi, arr){
    var cs = {};
    arr.forEach(function(s, k){ var r2 = mkRec(k, s); cs[String(k)] = r2; addAns(r2); });
    state["p_" + pi] = { c_1_0: cs };
  }
  var kinds = meta.kind || [];
  if (kinds.indexOf("sentencesforrecord") >= 0) {
    (meta.pageSents || []).forEach(function(arr, i){ addSents(i + 1, arr); });
  } else if (kinds.indexOf("scoopquestions") >= 0) {
    var sa = {};
    (meta.scoopAns || []).forEach(function(a, i){ sa[String(i)] = a; al[String(gi)] = { student_answer:a, isDone:true, version:"v2", rule:"in" }; gi++; });
    state.p_1 = { c_1_1: { student_answers: sa } };
    var rc = mkRec(0, "This is my talk for this task.");
    state.p_2 = { c_1_0: { "0": rc } };
    addAns(rc);
  } else if (kinds.indexOf("individualpresentation-course") >= 0) {
    var n = meta.pages || 1;
    for (var i = 1; i <= n; i++) addSents(i, ["This is my presentation about the topic on page " + i + "."]);
  } else {
    return "skipKind:" + kinds.join(",");
  }
  var si = {};
  var oldRaw = localStorage.getItem(PREFIX + gid);
  if (oldRaw) { try { var o2 = JSON.parse(oldRaw); if (o2.__EXTEND_DATA__ && o2.__EXTEND_DATA__.__SUBMIT_INFO__) si = JSON.parse(JSON.stringify(o2.__EXTEND_DATA__.__SUBMIT_INFO__)); } catch(e) {} }
  si.course_id = "course-v1:Unipus+nhce_3_vls_1_sz+2021_08";
  si.group_id = gid; si.user_id = Number(uid);
  si.record_grade = { scorePct:1, ts:Number(ver) };
  si.state = si.state || {};
  si.state.score = Object.keys(al).map(function(){ return 100; });
  si.state.score_avg = 100; si.state.score_pct = 1; si.state.real_score_pct = 1; si.state.state = 1;
  if (!si.strategy) si.strategy = { endTime:null, record_every_submit:false, record_max_submit:false, required:true, startTime:null, task_mini_score_pct:0 };
  if (!si.strategyId) si.strategyId = 4981722;
  state.__EXTEND_DATA__ = { __SUMMARY__: { answerList: al }, __SUBMIT_INFO__: si };
  localStorage.setItem(PREFIX + gid, JSON.stringify(state));
  return "ok:" + gid + ":uid" + uid + ":p" + Object.keys(state).filter(function(k){return k.indexOf("p_")===0}).length + ":a" + gi;
})()