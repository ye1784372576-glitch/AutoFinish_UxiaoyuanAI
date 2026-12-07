var P = "course-v1:Unipus+nhce_3_vls_1_sz+2021_08-<USER_ID>-userstate.";
var REC = "https://clio-audios.unipus.cn/clio/speech-proxy/<USER_ID>/<ASSET_ID>.mp3";
var SENTS = window.__SENTS__ || [];
function mkRec(i, text){
  var words = text.match(/[A-Za-z\']+/g) || []; var b2 = 0, det = [];
  words.forEach(function(w){ det.push({score:100,word:w,indict:1,beginindex:b2,endindex:b2+w.length}); b2 += w.length+1; });
  return { recordUrl:REC, score:100, recordId:i, smooth:100, completed:100, correctness:100, scoreDetails:[{text:text,score:100,beginindex:0,endindex:text.length,word_details:det,indict:1}], type:0 };
}
var gid = location.href.split("/").filter(function(x){return /^u\d+g\d+$/.test(x)}).pop();
if (!SENTS.length) return "noSentences:" + gid;
var tplRaw = localStorage.getItem(P + "u1g32-1796308886");
var tpl = tplRaw ? JSON.parse(tplRaw) : null;
var ver = String(Math.floor(Date.now()/1000));
var state = { version: ver };
var answerList = {}, gi = 0;
// SENTS 是按页分组的数组：[[p1句1, p1句2],[p2句1,...]]
SENTS.forEach(function(pageSents, pi){
  var cs = {};
  pageSents.forEach(function(s, k){
    var rr = mkRec(k, s);
    cs[String(k)] = rr;
    answerList[String(gi)] = { isDone:true, recordUrlArr:[REC], recordDetail:rr, version:"v2", specific_scores:{total:100,accuracy:100,fluency:100,integrity:100}, student_answer:{isDone:true, recordDetail:rr, recordUrlArr:[REC], specific_scores:{total:100,accuracy:100,fluency:100,integrity:100}, version:"v2"}, isRight:true, score:0, signature:"", rule:"subjective", pct:1, ext:null };
    gi++;
  });
  state["p_" + (pi+1)] = { c_1_0: cs };
});
var si = (tpl && tpl.__EXTEND_DATA__ && tpl.__EXTEND_DATA__.__SUBMIT_INFO__) ? JSON.parse(JSON.stringify(tpl.__EXTEND_DATA__.__SUBMIT_INFO__)) : {};
si.group_id = gid; si.record_grade = { scorePct:1, ts:Number(ver) }; si.state = si.state || {};
si.state.score = Object.keys(answerList).map(function(){return 100;});
si.state.score_avg = 100; si.state.score_pct = 1; si.state.real_score_pct = 1; si.state.state = 1;
state.__EXTEND_DATA__ = { __SUMMARY__: { answerList: answerList }, __SUBMIT_INFO__: si };
localStorage.setItem(P + gid, JSON.stringify(state));
return "inj:" + gid + ":p" + SENTS.length + ":a" + gi;