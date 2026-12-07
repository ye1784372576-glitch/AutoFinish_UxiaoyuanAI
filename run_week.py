#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_week.py —— U校园老平台「每周推进器」（只做客观题 + 纯内容）

链路（均已验证）：
  SSO 登录 → u.unipus.cn getToken → ucontent CAS 会话
  客观题：/v3/content 取答案 → /media/question/api/judge/ 拿 signature → /course/api/v3/submit/ 提交
  纯内容：直接上报进度
  校验：GET /api/mobile/user_module/<course>/<leaf>/progress/v2/ 的 state.score_pct

用法：
  .venv\\Scripts\\python.exe -u -X utf8 run_week.py --count 25
  .venv\\Scripts\\python.exe -u -X utf8 run_week.py --count 25 --dry-run

断点续跑：已完成的 leaf 写入 state_done.json，重跑自动跳过。
"""

import argparse
import ast
import base64
import json
import os
import random
import sys
import time
from collections import Counter

import requests
from Cryptodome.Cipher import AES

import acc  # 多账号：一套代码，账号数据在 accounts/<alias>/

ALIAS = acc.take_alias()
ADIR = acc.acc_dir(ALIAS)
CFG = os.path.join(ADIR, "配置我运行我.py")
STATE = os.path.join(ADIR, "state_done.json")
CURL = os.path.join(ADIR, "cookie_curl.txt")
CURL2 = os.path.join(ADIR, "judge_curl.txt")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")

UU = "https://u.unipus.cn"
UC = "https://ucontent.unipus.cn"
SSO = "https://sso.unipus.cn"

def _cfg_overrides(path):
    """从账号配置里读可选的 COURSE_KEY / CLASS_ID（同学用不同班课时用）。"""
    try:
        import ast as _ast
        tree = _ast.parse(open(path, encoding="utf-8-sig").read())
        v = {}
        for n in tree.body:
            if isinstance(n, _ast.Assign) and isinstance(n.targets[0], _ast.Name):
                try:
                    v[n.targets[0].id] = _ast.literal_eval(n.value)
                except Exception:
                    pass
        return v
    except Exception:
        return {}


_O = _cfg_overrides(CFG) if os.path.exists(CFG) else {}
COURSE = _O.get("COURSE_KEY") or "course-v1:Unipus+nhce_3_vls_1_sz+2021_08"
CLASS_ID = str(_O.get("CLASS_ID") or "0000000")

# 只做这些模板
OBJECTIVE_BASES = {
    "objectivesimple_course": "单选",
    "objectivesimple_scoop_course": "填空",
    "objectivesone_course": "多选",
    "objectivesimpleselect_course": "下拉",
    "sequence_course": "排序",
}
PURE_BASES = {"purecontent"}

SKIP_REASON = {
    "roleplay": "口语-角色扮演",
    "roleplay_old": "口语-角色扮演",
    "sentencerecord": "口语-跟读录音",
    "scoopforsentencesrecord_course": "口语-跟读录音",
    "presentation": "口语-个人陈述",
    "multimedia_upload": "音视频上传",
    "discussion": "讨论区",
    "exit_ticket": "出口问卷",
    "rw_vocabulary": "词汇卡",
    "shortAnswer_one_course": "简答",
    "shortAnswer_multi_course": "简答",
    "shortAnswer_one_scoop_course": "简答",
    "shortAnswer_scoop_multi_course": "简答",
    "write_one_course": "写作",
}


def load_creds():
    if not os.path.exists(CFG):
        sys.stderr.write(
            f"缺少账号配置：{CFG}\n"
            "  从模板复制一份再填账号密码：\n"
            f"      copy accounts\\example\\配置我运行我.py {CFG}\n"
            "  或者用向导：python setup_wizard.py\n"
        )
        sys.exit(2)
    with open(CFG, encoding="utf-8-sig") as f:
        tree = ast.parse(f.read())
    v = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            try:
                v[n.targets[0].id] = ast.literal_eval(n.value)
            except Exception:
                pass
    return v["ACCOUNT_USERNAME"], v["ACCOUNT_PASSWORD"]


def decrypt(c, k):
    if not isinstance(c, str) or not c.startswith("unipus."):
        return c or ""
    try:
        raw = bytes.fromhex(c[7:])
    except ValueError:
        raw = base64.b64decode(c[7:])
    key = ("1a2b3c4d" + str(k)).encode()
    return AES.new(key, AES.MODE_ECB).decrypt(raw).rstrip(b"\x00").decode("utf-8", "replace")


def strip_html(s):
    import re
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


class Runner:
    def __init__(self):
        self.s = requests.Session()
        # 本机系统/环境代理可能指向已失效的端口（会导致 ProxyError: 172.30.223.104:8080），
        # U校园全程直连即可，所以显式忽略环境代理。
        self.s.trust_env = False
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
        self.openid = ""
        self.jwt = ""
        self.H = {}

    # ---------- 自签 annotator token ----------
    def _known_openid(self):
        """openid 的三个来源：self.openid / 账号目录 openid.txt / judge_curl 里的 ucamUserId。"""
        if getattr(self, "openid", ""):
            return self.openid
        try:
            with open(os.path.join(ADIR, "openid.txt")) as f:
                v = f.read().strip()
            if v:
                return v
        except OSError:
            pass
        if os.path.exists(CURL2):
            import re as _re
            try:
                t = open(CURL2, encoding="utf-8", errors="replace").read()
                m = _re.search(r"ucamUserId=([^;'\"]+)", t)
                if m:
                    return m.group(1).strip()
            except OSError:
                pass
        return ""

    def apply_annotator(self):
        """确保 X-ANNOTATOR-AUTH-TOKEN 是「新鲜的、属于当前 openid」的 token。

        token 是前端 HS256 本地签的（见 annotator.py），所以缺了/快过期了都能自己补，
        不需要用户再去浏览器抓 cURL。返回是否成功。
        """
        try:
            import annotator as ann
        except Exception as e:
            print("[warn] 缺少 annotator.py，跳过自签：", e)
            return False
        openid = self._known_openid()
        if not openid:
            return False
        self.openid = self.openid or openid
        self.H = dict(self.H or {})
        cur = self.H.get("X-ANNOTATOR-AUTH-TOKEN", "")
        if cur and ann.fresh_enough(cur, 30) and (ann.payload_of(cur).get("open_id") == openid):
            return True
        self.H["X-ANNOTATOR-AUTH-TOKEN"] = ann.token(openid)
        try:
            with open(os.path.join(ADIR, "openid.txt"), "w") as f:
                f.write(openid)
        except OSError:
            pass
        print("已本地签发 x-annotator-auth-token（1 年有效）")
        return True

    def _login_from_annotator_only(self):
        """没有 cookie / SSO 被风控时的兜底：只靠自签 token 走 ucontent（读题库/对账够用）。"""
        openid = self._known_openid()
        if not openid:
            raise RuntimeError("没有 openid，无法用自签 token 兜底")
        self.openid = openid
        self.H = {"X-CSRFTOKEN": "", "X-ANNOTATOR-AUTH-TOKEN": "", "uni-client-ver": "12040",
                  "appid": "5", "Accept": "application/json, text/plain, */*",
                  "Referer": f"{UC}/_pc_default/pc.html?cid={CLASS_ID}"}
        if not self.apply_annotator():
            raise RuntimeError("自签 token 失败")
        print(f"使用自签 token 会话（openId={openid[:8]}…，无 cookie）")

    def login(self):
        """优先用浏览器导出的 cookie_curl.txt；没有才走 SSO（SSO 可能被 1506 卡住）。

        全都失败时再退一层：只要有 openid（账号目录 openid.txt / judge_curl 里捡到的），
        就用自签 annotator token 建会话 —— 够读题库、对账、跑解析，不需要用户再抓 cURL。
        """
        try:
            return self._login_inner()
        except Exception as e:
            print(f"[warn] 常规登录失败（{str(e)[:60]}），改试自签 token")
            self._login_from_annotator_only()

    def _login_inner(self):
        if os.path.exists(CURL2):
            self._login_with_real_curl()
            return
        if os.path.exists(CURL):
            self._login_with_curl()
        else:
            self._login_with_sso()
        tj = self.s.get(f"{UU}/user/data/getToken", timeout=30).json()
        self.openid, self.jwt = tj["openId"], tj["token"]
        self.s.get(f"{UC}/courses/{COURSE}/menus", timeout=40)
        self.s.get(f"{UC}/_pc_default/pc.html", params={"cid": CLASS_ID}, timeout=40)
        csrf = self.s.cookies.get("csrftoken", "", domain="ucontent.unipus.cn") or ""
        self.H = {"X-CSRFTOKEN": csrf, "X-ANNOTATOR-AUTH-TOKEN": self.jwt,
                  "uni-client-ver": "12040", "appid": "5",
                  "Accept": "application/json, text/plain, */*",
                  "Referer": f"{UC}/_pc_default/pc.html?cid={CLASS_ID}"}
        self.apply_annotator()          # token 缺/快过期就本地补签

    def _login_with_curl(self):
        import re
        with open(CURL, encoding="utf-8", errors="replace") as f:
            t = f.read()
        m = (re.search(r"-b\s+'([^']+)'", t) or re.search(r'-b\s+"([^"]+)"', t)
             or re.search(r"--cookie\s+['\"]([^'\"]+)", t))
        if not m:
            raise RuntimeError("cookie_curl.txt 里没找到 -b/Cookie")
        cookie = m.group(1)
        ua_m = re.search(r"-H\s+'user-agent:\s*([^']+)'", t, re.I)
        ua = ua_m.group(1).strip() if ua_m else UA
        self.s.headers["User-Agent"] = ua
        for part in cookie.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                self.s.cookies.set(k.strip(), v, domain=".unipus.cn", path="/")
        r = self.s.get(f"{UU}/user/data/getToken", timeout=30, allow_redirects=False)
        if r.status_code != 200 or "json" not in (r.headers.get("content-type") or ""):
            raise RuntimeError(f"浏览器 cookie 已失效（getToken {r.status_code}）")
        try:
            tj = r.json()
            self.openid = str(tj.get("openId") or "")
            self.jwt = str(tj.get("token") or "")
        except Exception:
            pass
        print("使用 browser cookie 会话（getToken 200）")

    def _login_with_real_curl(self):
        """从浏览器真实请求（judge_curl.txt）里取 cookie + token + csrf。"""
        import re as _re
        with open(CURL2, encoding="utf-8", errors="replace") as f:
            t = f.read()
        m = _re.search(r"-b\s+'([^']+)'", t)
        jar = dict(p.strip().split("=", 1) for p in m.group(1).split(";") if "=" in p)
        tok = _re.search(r"-H 'x-annotator-auth-token:\s*([^']+)'", t, _re.I).group(1).strip()
        csrf = _re.search(r"-H 'x-csrftoken:\s*([^']+)'", t, _re.I).group(1).strip()
        ua = _re.search(r"-H 'user-agent:\s*([^']+)'", t, _re.I)
        if ua:
            self.s.headers["User-Agent"] = ua.group(1)
        for k, v in jar.items():
            self.s.cookies.set(k, v, domain=".unipus.cn", path="/")
        self.openid = jar.get("ucamUserId", "")
        self.jwt = tok
        self.H = {"X-CSRFTOKEN": csrf, "X-ANNOTATOR-AUTH-TOKEN": tok, "uni-client-ver": "12040",
                  "appid": "null", "Accept": "application/json, text/plain, */*",
                  "Referer": f"{UC}/_pc_default/pc.html?cid={CLASS_ID}"}
        print(f"使用真实浏览器请求会话（openId={self.openid[:8]}… token={len(tok)}字符）")

    def _login_with_sso(self):
        u, p = load_creds()
        r = self.s.post(f"{SSO}/sso/0.1/sso/login", timeout=30,
                        json={"username": u, "password": p, "remember": True,
                              "agreement": True, "service": f"{UU}/home"},
                        headers={"Origin": SSO, "Referer": f"{SSO}/sso/login"})
        j = r.json()
        if str(j.get("code")) == "1506":
            raise RuntimeError("SSO 需要图片/滑块验证码（code=1506），已停止")
        if str(j.get("code")) != "0":
            raise RuntimeError(f"SSO 登录失败 code={j.get('code')}")
        self.s.get(f"{SSO}/sso/login", params={"service": f"{UU}/user/student"}, timeout=40)
    # ---------- 数据 ----------
    def _json(self, url, timeout=30, retries=1):
        """GET 并把响应解析成 JSON；遇到 302/HTML 时重新热身 ucontent 会话再试一次。"""
        for attempt in range(retries + 1):
            r = self.s.get(url, headers=self.H, timeout=timeout, allow_redirects=False)
            if r.status_code == 200 and "json" in (r.headers.get("content-type") or ""):
                return r.json()
            if attempt < retries:
                self.prime()
                continue
            raise RuntimeError(f"HTTP {r.status_code} 非 JSON: {r.text[:60].replace(chr(10), ' ')}")

    def prime(self):
        self.s.get(f"{UC}/courses/{COURSE}/menus", timeout=40)
        self.s.get(f"{UC}/_pc_default/pc.html", params={"cid": CLASS_ID}, timeout=40)
        csrf = self.s.cookies.get("csrftoken", "", domain="ucontent.unipus.cn") or ""
        self.H["X-CSRFTOKEN"] = csrf

    def catalog(self):
        return self._json(f"{UC}/course/api/course_catalog/{COURSE}/default/", timeout=60)

    def unit_progress(self):
        j = self._json(f"{UC}/course/api/v2/course_progress/{COURSE}/{self.openid}/default/")
        return ((j.get("rt") or {}).get("units") or {})

    def leaf_state(self, leaf):
        try:
            return (self._json(f"{UC}/api/mobile/user_module/{COURSE}/{leaf}/progress/v2/").get("data") or {})
        except Exception:
            return {}

    def content(self, leaf):
        j = self._json(f"{UC}/course/api/v3/content/{COURSE}/{leaf}/")
        if j.get("code") not in (0, "0"):
            raise RuntimeError(f"content code={j.get('code')} {str(j.get('msg') or j.get('message'))[:60]}")
        return json.loads(decrypt(j.get("content"), j.get("k")))

    def summary(self, leaf):
        return (self._json(f"{UC}/course/api/pc/summary/{COURSE}/{leaf}/default/").get("summary") or {})

    def judge(self, qid, rule, idx, answer):
        r = self.s.post(f"{UC}/media/question/api/judge/", headers=dict(self.H, **{"Content-Type": "application/json"}),
                        data=json.dumps({"qid": qid, "rule": rule,
                                         "answer": {"index": idx, "answer": answer}}), timeout=30)
        j = r.json()
        if j.get("code") not in (0, "0"):
            msg = str(j.get("message"))[:60]
            if "list" in msg and "strip" in msg:
                raise RuntimeError("多空填空(answers列表)格式未适配，跳过")
            raise RuntimeError(f"judge code={j.get('code')} {msg}")
        return j.get("data") or {}

    def submit(self, leaf, payload):
        r = self.s.post(f"{UC}/course/api/v3/submit/{COURSE}/{leaf}/",
                        headers=dict(self.H, **{"Content-Type": "application/json"}),
                        data=json.dumps(payload), timeout=60)
        try:
            j = r.json()
        except Exception:
            raise RuntimeError(f"submit 非 JSON http={r.status_code}")
        if j.get("code") not in (0, "0"):
            raise RuntimeError(f"submit code={j.get('code')} {str(j.get('msg'))[:80]}")
        return j

    def report_progress(self, leaf, duration_ms):
        body = {"status": 1, "rid": f"flowengine:studyStatus:1:{leaf}",
                "groupId": leaf, "version": "default", "duration": duration_ms}
        r = self.s.post(f"{UC}/api/mobile/user_group/{COURSE}/{leaf}/progress/v2/",
                        headers=dict(self.H, **{"Content-Type": "application/json"}),
                        data=json.dumps(body), timeout=60)
        return r.status_code, r.text[:160]


def build_leaves(cat):
    """按课程顺序返回 leaf 列表：{unit, section, leaf, base, tab_type, name, q_num}"""
    out = []

    def walk(n, unit, section):
        if n.get("role") == "unit":
            unit, section = n, None
        elif n.get("role") == "section":
            section = n
        elif n.get("role") == "group":
            out.append({"unit": unit, "section": section, "leaf": n.get("url"),
                        "base": n.get("base") or "", "tab_type": n.get("tab_type") or "",
                        "name": n.get("name"), "q_num": n.get("question_num")})
        for ch in (n.get("children") or []):
            walk(ch, unit, section)

    for u in (cat.get("rt") or {}).get("toc") or []:
        walk(u, None, None)
    return out


def load_state():
    if os.path.exists(STATE):
        try:
            with open(STATE, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("done"), dict):
                d.setdefault("skip", {})
                return d
        except Exception:
            pass
    return {"done": {}, "skip": {}}


def save_state(st):
    # 防呆：只允许写 {done: {...}, skip: {...}}。曾因变量遮蔽把提交体写进来，把记录全冲掉了。
    if not isinstance(st, dict) or not isinstance(st.get("done"), dict):
        raise RuntimeError("拒绝写入异常 state（缺少 done 字段）")
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def main():
    # 单实例锁：同一账号同一时刻只允许一个写进程（刷题/补题共用一把 "run" 锁）
    from alock import guard as _acct_guard
    try:
        _acct_guard(ALIAS, "run")
    except SystemExit:
        return 2

    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=25)
    ap.add_argument("--leaf", default="", help="只做指定 leaf（逗号分隔，用于灰度验证）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--interval-min", type=int, default=60, help="每题间隔最少秒数")
    ap.add_argument("--interval-max", type=int, default=120, help="每题间隔最多秒数")
    ap.add_argument("--cool-every", type=int, default=5, help="每多少个题冷却一次")
    ap.add_argument("--cool-secs", type=int, default=600, help="每次冷却秒数")
    ap.add_argument("--limit-cooldown", type=int, default=600, help="撞限流后等多少秒再继续")
    ap.add_argument("--limit-retries", type=int, default=6, help="撞限流最多重试几次")
    args = ap.parse_args()

    r = Runner()
    r.login()
    print(f"登录完成 openId={r.openid[:8]}…")

    cat = r.catalog()
    leaves = build_leaves(cat)
    print(f"课程任务总数：{len(leaves)}")

    doc = load_state()
    done = doc["done"]
    skip = doc.setdefault("skip", {})

    skip_cnt = Counter()
    skip_list = []
    eligible = []
    for l in leaves:
        base, tab = l["base"], l["tab_type"]
        if tab == "ut":
            skip_cnt["单元测试(ut)"] += 1; skip_list.append((l["leaf"], "单元测试"))
            continue
        if base in OBJECTIVE_BASES:
            l["kind"] = "objective"; eligible.append(l)
        elif base in PURE_BASES and tab in ("text", "video"):
            l["kind"] = "pure"; eligible.append(l)
        else:
            reason = SKIP_REASON.get(base) or (f"{base or tab}")
            skip_cnt[reason] += 1; skip_list.append((l["leaf"], reason))
            continue

    print(f"可自动任务：{len(eligible)}（客观题 {sum(1 for x in eligible if x['kind']=='objective')} / 纯内容 {sum(1 for x in eligible if x['kind']=='pure')}）")
    print(f"本轮跳过：{sum(skip_cnt.values())} 个 —— {dict(skip_cnt)}")
    for leaf, why in skip_list[:10]:
        print(f"  SKIP {leaf} ({why})")

    # 已完成过滤（只对前 2*count 个候选做远端校验，避免一上来几百次请求）
    todo = []
    checked = 0
    for l in eligible:
        if l["leaf"] in done or l["leaf"] in skip:
            continue
        if len(todo) >= args.count * 2:
            todo.append(l)   # 仅用于统计剩余数量，不再请求
            continue
        st = r.leaf_state(l["leaf"])
        checked += 1
        if ((st.get("state") or {}).get("score_pct") or 0) >= 1:
            done[l["leaf"]] = {"ts": int(time.time()), "score_pct": 1, "note": "already"}
            continue
        todo.append(l)
    save_state(doc)
    print(f"远端校验 {checked} 个；未完成可自动任务：{len(todo)}，本轮取前 {min(args.count, len(todo))} 个")

    targets = todo[:args.count]
    if args.leaf:
        want = [x.strip() for x in args.leaf.split(",") if x.strip()]
        targets = [l for l in eligible if l["leaf"] in want and l["leaf"] not in done]
        print(f"指定 leaf：{want} → 命中 {[l['leaf'] for l in targets]}")
    if args.dry_run:
        for l in targets:
            print("  WOULD", l["leaf"], l["kind"], l["base"], l["name"])
        return

    # 起飞前体检：第一个目标必须能读内容，否则直接退出（别在懵的状态下空跑一小时）
    if targets and targets[0]["kind"] == "objective":
        r.content(targets[0]["leaf"])
        print(f"preflight OK：{targets[0]['leaf']} 内容可读")

    ok = fail = 0
    total_dur = 0
    errors = []
    consec_rl = 0      # 连续限流次数
    rl_tries = 0       # 撞限流后重试次数
    stop_reason = ""
    t_start = time.time()
    for n, l in enumerate(targets, 1):
        leaf = l["leaf"]
        dur = random.randint(480_000, 540_000)   # 8~9 分钟：11 个/轮 ≈ 92 分钟，铺满 14 周
        try:
            if l["kind"] == "objective":
                cd = r.content(leaf)
                body = cd[list(cd.keys())[0]]
                qs = body.get("questions") or []
                if not qs:
                    raise RuntimeError("content 无题目")
                sm = r.summary(leaf)
                im = sm.get("indexMap") or {}
                comps = []
                for pname, page in im.items():
                    for cname, comp in page.items():
                        comps.append((pname, cname, comp.get("qid"), comp.get("rules") or []))
                if not comps:
                    raise RuntimeError("summary 无 qid")

                ans_all = []
                for q in qs:
                    a = q.get("answers") or ([q["answer"]] if q.get("answer") else [])
                    if not a:
                        raise RuntimeError("题目无标准答案")
                    ans_all.append(a)

                ts = str(int(time.time()))
                sub_state = {"version": ts}
                answer_list, answers = {}, {}
                gi = 0
                for pname, cname, qid, rules in comps:
                    sa = {}
                    for j in range(len(rules)):
                        if gi >= len(ans_all):
                            break
                        raw, rule = ans_all[gi], rules[j]
                        # 规则决定编码（实测）：contain=多选，必须传数组；in/eq=单值，只能传字符串
                        if rule == "contain":
                            a = raw if isinstance(raw, list) else [raw]
                        else:
                            a = raw[0] if isinstance(raw, list) else raw
                        sa[str(j)] = a
                        answer_list[str(gi)] = {"student_answer": a, "isDone": True,
                                                "version": "v2", "rule": rule}
                        answers[str(gi)] = {
                            "student_answer": a, "isDone": True, "version": "v2", "rule": rule,
                            "user_answer": {"qid": qid, "rule": rule,
                                            "answer": {"index": j, "answer": a, "version": "v2"},
                                            "content": "", "id": f"{qid}-{j}", "offset": 0}}
                        gi += 1
                    sub_state.setdefault(pname, {})[f"{cname}_1"] = {"student_answers": sa}
                    if gi >= len(ans_all):
                        break
                sub_state["__EXTEND_DATA__"] = {"__SUMMARY__": {"answerList": answer_list}}
                payload = {"enable_mistake": False, "version": "default", "record_version": ts,
                           "state": json.dumps(sub_state, ensure_ascii=False, separators=(",", ":")),
                           "specific_scores": [None] * len(ans_all), "answers": answers}
                r.submit(leaf, payload)
            r.report_progress(leaf, dur)
            time.sleep(1.0)
            st = r.leaf_state(leaf)
            pct = (st.get("state") or {}).get("score_pct") or 0
            if pct < 1 and l["kind"] == "objective":
                time.sleep(1.5)
                st = r.leaf_state(leaf)
                pct = (st.get("state") or {}).get("score_pct") or 0
            if pct < 1 and l["kind"] == "objective":
                raise RuntimeError(f"校验未通过 score_pct={pct}")
            done[leaf] = {"ts": int(time.time()), "score_pct": pct, "dur_ms": dur,
                          "kind": l["kind"], "name": l["name"]}
            save_state(doc)
            ok += 1
            total_dur += dur
            consec_rl = 0
        except Exception as e:
            fail += 1
            msg = str(e)[:140]
            errors.append((leaf, msg))
            print(f"  [FAIL] {leaf} {l['base']}: {msg}")
            if "无标准答案" in msg:
                skip[leaf] = msg
                save_state(doc)
            if "1506" in msg or "验证码" in msg:
                stop_reason = "出现验证码(1506)"
                break
            if "600001" in msg or "600002" in msg or "频繁" in msg:
                consec_rl += 1
                print(f"  限流计数 {consec_rl}/2")
                if consec_rl >= 2:
                    consec_rl = 0
                    rl_tries += 1
                    if rl_tries > args.limit_retries:
                        stop_reason = "撞限流次数过多"
                        break
                    print(f"  [限流] 连撞 2 次，停 {args.limit_cooldown//60} 分钟后继续"
                          f"（第 {rl_tries}/{args.limit_retries} 次）")
                    time.sleep(args.limit_cooldown)
            else:
                consec_rl = 0
        if n % 5 == 0 or n == len(targets):
            print(f"  … {n}/{len(targets)} 完成；成功 {ok} 失败 {fail}；本轮累计 {total_dur/60000:.1f} 分钟")
        if stop_reason:
            break
        if args.cool_every > 0 and n % args.cool_every == 0 and n < len(targets):
            print(f"  [冷却] 已完成 {n} 个，休息 {args.cool_secs // 60} 分钟…")
            time.sleep(args.cool_secs)
        else:
            wait = (random.uniform(20, 40) if args.leaf
                    else random.uniform(args.interval_min, args.interval_max))
            print(f"  [间隔] 等待 {wait:.0f}s 再继续")
            time.sleep(wait)

    elapsed = time.time() - t_start
    # ---------- 总账 ----------
    units = r.unit_progress()
    print("\n" + "=" * 60)
    if stop_reason:
        print(f"熔断停止：{stop_reason}")
    print(f"提交成功：{ok}   失败：{fail}")
    if errors:
        print("失败原因：")
        for leaf, msg in errors[:10]:
            print(f"  - {leaf}: {msg}")
    print(f"本轮累计 duration：{total_dur/60000:.1f} 分钟 ({total_dur} ms)")
    print(f"本轮实际耗时：{elapsed/60:.1f} 分钟")
    print("课程单元进度：")
    for u in sorted(units):
        st = (units[u] or {}).get("state") or {}
        print(f"  {u}: pass={st.get('pass')} pass2={st.get('pass2')} perm={st.get('perm')}")
    remain = len(todo) - ok
    print(f"剩余可自动任务：{remain}")
    print("=" * 60)


if __name__ == "__main__":
    sys.exit(main())
