#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
probe_unipus_old.py —— U校园「老平台」(u.unipus.cn / ucontent.unipus.cn) 只读探测脚本
=====================================================================================

用途
----
在**不提交任何作业/答案**的前提下，验证：
  1. 能否用账号密码换到 u.unipus.cn + ucontent.unipus.cn 的可用会话；
  2. 老平台的课程目录、单元进度、任务(leaf)内容分别走哪个接口、要哪些 header/query；
  3. 课程规模（单元/任务数、题型分布、完成情况）；
  4. 题目与标准答案是否随内容接口一起下发（决定自动提交可行性）。

安全约束（本脚本内建）
--------------------
* 只允许 GET；唯一例外是 SSO 登录 POST（不含作业数据）。
* 任何 URL 命中 SUBMIT_BLOCKLIST（/submit/、/answerRecord、/progress/ 等）直接抛异常，
  保证脚本在只读模式下不可能误提交。
* 不在任何输出/文件中打印账号、密码、cookie、JWT；只打印长度与状态码。

用法
----
    .venv\\Scripts\\python.exe -u -X utf8 probe_unipus_old.py
    .venv\\Scripts\\python.exe -u -X utf8 probe_unipus_old.py --samples 20 --json probe_data.json

依赖：requests、pycryptodomex（本目录 .venv 已具备）。
账号密码从 配置我运行我.py 的 ACCOUNT_USERNAME / ACCOUNT_PASSWORD 读取（不落盘、不打印）。
"""

from __future__ import annotations

import argparse
import ast
import base64
import json
import os
import re
import sys
from collections import Counter, defaultdict

import requests
from Cryptodome.Cipher import AES

# ---------------------------------------------------------------- 平台常量

UU = "https://u.unipus.cn"
UC = "https://ucontent.unipus.cn"
SSO = "https://sso.unipus.cn"

# 目标课程（来自浏览器地址栏 / 课程页）
COURSE_ID = "course-v1:Unipus+nhce_3_vls_1_sz+2021_08"   # ucontent 内部 course key
DB_COURSE_ID = ""                                    # u.unipus.cn 侧 courseId
ECC_ID = ""
CLASS_ID = ""          # 班级 id：从课程页 URL 的 cid= 抄，或用环境变量 UCLASS
SCHOOL_ID = ""         # 学校 id：从课程页 URL 的 school_id= 抄

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")

CLIENT_HEADERS = {
    "uni-client-ver": "12040",
    "appid": "5",
    "Accept": "application/json, text/plain, */*",
}

# 只读红线：这些路径一律拒绝
SUBMIT_BLOCKLIST = (
    "/course/api/v3/submit/",      # 提交答案
    "/course/api/content/",        # 兼容旧版提交（POST）
    "/ucampus/course/api/answerRecord",   # 写答题记录
    "/api/mobile/user_group/",     # 提交学习进度/时长
    "/course/api/pc/gen_pc_group/",  # 生成分组（写操作）
    "/course/api/utscore/",        # 单元测试回传
)


# ---------------------------------------------------------------- 工具函数

def load_credentials(config_path: str) -> tuple[str, str]:
    """从「配置我运行我.py」读取账号密码（AST 解析，不执行该文件）。"""
    with open(config_path, encoding="utf-8-sig") as f:
        tree = ast.parse(f.read())
    vals: dict[str, object] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            try:
                vals[node.targets[0].id] = ast.literal_eval(node.value)
            except Exception:
                pass
    return str(vals["ACCOUNT_USERNAME"]), str(vals["ACCOUNT_PASSWORD"])


def decrypt_content(content, k) -> str:
    """unipus 内容解密：AES-ECB，key = '1a2b3c4d' + k（16 字节），ZeroPadding。"""
    if not isinstance(content, str) or not content.startswith("unipus."):
        return content or ""
    body = content[len("unipus."):]
    try:
        raw = bytes.fromhex(body)
    except ValueError:
        raw = base64.b64decode(body)
    key = ("1a2b3c4d" + str(k)).encode("utf-8")
    if len(key) not in (16, 24, 32):
        key = (key + b"\x00" * 16)[:16]
    return AES.new(key, AES.MODE_ECB).decrypt(raw).rstrip(b"\x00").decode("utf-8", "replace")


def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


# ---------------------------------------------------------------- 探测主体

class UnipusOldProbe:
    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": UA,
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": f"{UU}/user/student",
        })
        self.open_id = ""
        self.jwt = ""
        self.log: list[str] = []

    # -- 请求封装：GET 白名单 + 提交黑名单 -------------------------------
    def _check_readonly(self, url: str, method: str):
        if method != "GET":
            raise RuntimeError(f"只读模式拒绝非 GET 请求: {method} {url}")
        for bad in SUBMIT_BLOCKLIST:
            if bad in url:
                # answerRecord 的 GET /status 是只读查询，允许
                if bad == "/ucampus/course/api/answerRecord" and url.endswith("/answerRecord/status"):
                    continue
                raise RuntimeError(f"只读模式拒绝命中提交黑名单的 URL: {url}")

    def get(self, url, **kw):
        self._check_readonly(url, "GET")
        kw.setdefault("timeout", 40)
        r = self.s.get(url, **kw)
        self.note(f"GET  {r.status_code}  {url}")
        return r

    def note(self, msg: str):
        self.log.append(msg)
        print(msg, flush=True)

    # -- 1. SSO 登录 ----------------------------------------------------
    def login_sso(self) -> bool:
        r = self.s.post(f"{SSO}/sso/0.1/sso/login", timeout=30, json={
            "username": self.username,
            "password": self.password,
            "remember": True,
            "agreement": True,
            "service": f"{UU}/home",
        }, headers={"Origin": SSO, "Referer": f"{SSO}/sso/login",
                    "Content-Type": "application/json;charset=UTF-8"})
        try:
            body = r.json()
        except Exception:
            self.note(f"[SSO] 非 JSON 响应 {r.status_code}: {r.text[:120]}")
            return False
        self.note(f"[SSO] POST /sso/0.1/sso/login -> {r.status_code} code={body.get('code')} msg={body.get('msg')}")
        if str(body.get("code")) != "0":
            return False
        # 浏览器里 u.unipus.cn 与 ucontent.unipus.cn 都走同一套 SSO：TGC 换 service ticket
        r2 = self.get(f"{SSO}/sso/login", params={"service": f"{UU}/user/student"}, allow_redirects=True)
        self.note(f"[SSO] 换取 u.unipus.cn 会话 -> {r2.status_code} {r2.url[:90]}")
        return r2.status_code == 200

    # -- 2. 拿 openId + jwt（ucontent 侧鉴权用） -------------------------
    def bootstrap_ucontent(self):
        r = self.get(f"{UU}/user/data/getToken")
        j = r.json()
        self.open_id, self.jwt = j["openId"], j["token"]
        self.note(f"[TOKEN] openId={self.open_id[:8]}… jwt_len={len(self.jwt)}")
        # 进一次「教程目录」iframe，让 ucontent 建立 CAS session（否则大量接口 302/401）
        r = self.get(f"{UC}/courses/{COURSE_ID}/menus")
        self.note(f"[UCONTENT] menus 页面 -> {r.status_code} len={len(r.text)}")
        r = self.get(f"{UC}/_pc_default/pc.html", params={"cid": CLASS_ID})
        self.note(f"[UCONTENT] 学习页壳 pc.html -> {r.status_code} len={len(r.text)}")
        # 这两步之后 ucontent 会下发 csrftoken / sessionid / ucontent cookie
        csrf = self.s.cookies.get("csrftoken", "", domain="ucontent.unipus.cn") or ""
        self.headers = dict(CLIENT_HEADERS, **{
            "X-CSRFTOKEN": csrf,
            "X-ANNOTATOR-AUTH-TOKEN": self.jwt,
            "Referer": f"{UC}/_pc_default/pc.html?cid={CLASS_ID}",
        })
        self.note(f"[UCONTENT] 会话 cookie: {sorted({c.name for c in self.s.cookies if 'unipus' in c.domain})}")
        self.note(f"[AUTH] csrf_len={len(csrf)} jwt_len={len(self.jwt)}")

    # -- 3. 课程目录 ----------------------------------------------------
    def fetch_catalog(self) -> dict:
        r = self.get(f"{UC}/course/api/course_catalog/{COURSE_ID}/default/", headers=self.headers)
        self.note(f"[CATALOG] /course/api/course_catalog -> {r.status_code} len={len(r.text)}")
        data = r.json()
        # 备用接口（与本平台同源的旧版结构 API，仅作交叉验证）
        try:
            r2 = self.get(f"{UC}/course/api/course/{COURSE_ID}/default/", headers=self.headers)
            self.note(f"[CATALOG-alt] /course/api/course/<course>/default/ -> {r2.status_code} len={len(r2.text)}")
        except Exception as e:  # pragma: no cover
            self.note(f"[CATALOG-alt] 失败: {e!r}")
        return data

    # -- 4. 单元进度 ----------------------------------------------------
    def fetch_progress(self) -> dict:
        url = f"{UC}/course/api/v2/course_progress/{COURSE_ID}/{self.open_id}/default/"
        r = self.get(url, headers=self.headers)
        self.note(f"[PROGRESS] course_progress -> {r.status_code} len={len(r.text)}")
        return r.json()

    # -- 5. 任务内容（含标准答案） --------------------------------------
    def fetch_leaf_content(self, leaf: str) -> dict:
        r = self.get(f"{UC}/course/api/v3/content/{COURSE_ID}/{leaf}/", headers=self.headers)
        try:
            j = r.json()
        except Exception:
            return {"code": -1, "raw": r.text[:120]}
        plain = decrypt_content(j.get("content"), j.get("k"))
        j["_plain"] = plain
        return j

    def fetch_leaf_summary(self, leaf: str) -> dict:
        r = self.get(f"{UC}/course/api/pc/summary/{COURSE_ID}/{leaf}/default/", headers=self.headers)
        try:
            return r.json()
        except Exception:
            return {"code": -1}

    def fetch_answer_status(self, leaf: str) -> dict:
        r = self.get(f"{UC}/ucampus/course/api/answerRecord/status", headers=self.headers,
                     params={"courseId": COURSE_ID, "groupId": leaf,
                             "classId": CLASS_ID, "studentSsoId": self.open_id})
        try:
            return r.json()
        except Exception:
            return {"code": -1}


# ---------------------------------------------------------------- 目录分析

def flatten_leaves(catalog: dict) -> tuple[list[dict], list[dict]]:
    """返回 (units, leaves)。叶子 = role=='group' 的可学习任务单元。"""
    rt = catalog.get("rt") or {}
    toc = rt.get("toc") or []
    units, leaves = [], []

    def walk(node, unit, section):
        role = node.get("role")
        if role == "unit":
            unit, section = node, None
            units.append(node)
        elif role == "section":
            section = node
        elif role == "group":
            leaves.append({"unit": unit, "section": section, "node": node})
        for ch in (node.get("children") or []):
            walk(ch, unit, section)

    for u in toc:
        walk(u, None, None)
    return units, leaves


# 模板(base) -> 题型族
BASE_FAMILY = {
    "objectivesimple_course": "单选(听力/阅读选择)",
    "objectivesimple_scoop_course": "填空(听写/补全)",
    "objectivesone_course": "多选(排序多选)",
    "objectivesimpleselect_course": "下拉选择",
    "sequence_course": "排序/匹配",
    "shortAnswer_one_course": "简答",
    "shortAnswer_multi_course": "简答(多小问)",
    "shortAnswer_one_scoop_course": "简答(情境)",
    "shortAnswer_scoop_multi_course": "简答(情境,多问)",
    "write_one_course": "写作",
    "roleplay": "角色扮演(口语)",
    "roleplay_old": "角色扮演(口语,旧)",
    "sentencerecord": "跟读录音(口语)",
    "scoopforsentencesrecord_course": "情景跟读录音(口语)",
    "presentation": "个人陈述(口语)",
    "discussion": "讨论区",
    "exit_ticket": "出口问卷",
    "rw_vocabulary": "词汇(Read&Write)",
    "multimedia_upload": "音视频上传",
    "purecontent": "纯内容(视频/图文)",
}

CATEGORY_FAMILY = {
    "singlechoice": "单选",
    "multichoice": "多选",
    "fillblankScoop": "填空",
    "dropdownchoic": "下拉选择",
    "sequence": "排序/匹配",
    "shortanswerScoop": "简答(可人工/AI)",
}


def family_of(node: dict) -> str:
    base = (node.get("base") or "").strip()
    if base.startswith("magic_"):
        return "复合题(自定义模板)"
    return BASE_FAMILY.get(base, base or f"未知({node.get('tab_type')})")


# ---------------------------------------------------------------- main

def main(argv=None) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="U校园老平台只读探测")
    ap.add_argument("--config", default=os.path.join(here, "配置我运行我.py"))
    ap.add_argument("--samples", type=int, default=8, help="抽样解密的任务数")
    ap.add_argument("--json", default="", help="把结构摘要写到该 JSON 文件（不含任何凭证）")
    args = ap.parse_args(argv)

    username, password = load_credentials(args.config)
    p = UnipusOldProbe(username, password)

    print("=" * 78)
    print("U校园 老平台 (u.unipus.cn) 只读探测")
    print("=" * 78)
    if not p.login_sso():
        print("!! SSO 登录失败（可能需要验证码/滑块，或密码变更）")
        return 2
    p.bootstrap_ucontent()

    catalog = p.fetch_catalog()
    if (catalog.get("code") not in (0, "0")) and not catalog.get("rt"):
        print("!! 课程目录接口异常:", str(catalog)[:200])
        return 3

    progress = p.fetch_progress()
    rt = progress.get("rt") or {}
    units = rt.get("units") or {}

    units_meta, leaves = flatten_leaves(catalog)
    print("\n" + "-" * 78)
    print(f"课程：{(catalog.get('rt') or {}).get('tutorialName')}")
    print(f"单元数：{len(units_meta)}   章节(section)数："
          f"{sum(len(u.get('children') or []) for u in units_meta)}   任务数(leaf)：{len(leaves)}")

    # 完成情况
    done_units = [u for u, st in units.items() if (st.get("state") or {}).get("pass") in (1, "1")]
    print(f"进度接口 units={len(units)}，pass=1 的单元数={len(done_units)}，publish_version={rt.get('publish_version')}")

    # 题型分布（按模板 + tab_type）
    fam = Counter(family_of(l["node"]) for l in leaves)
    tabs = Counter(l["node"].get("tab_type") or "-" for l in leaves)
    print("\n题型分布（按模板）：")
    for k, v in fam.most_common():
        print(f"  {v:4d}  {k}")
    print("tab_type 分布：", dict(tabs))

    # 每单元任务数
    per_unit = defaultdict(int)
    for l in leaves:
        per_unit[(l["unit"] or {}).get("caption") or (l["unit"] or {}).get("url")] += 1
    print("\n每单元任务数：")
    for k in sorted(per_unit, key=lambda x: str(x)):
        st = units.get((l["unit"] or {}).get("url"), {})
        print(f"  {k:12s} tasks={per_unit[k]:3d}")

    # 抽样：内容解密 + 标准答案 + 答题记录
    print("\n" + "-" * 78)
    print("抽样解密任务内容（验证题目/标准答案是否随内容下发）")
    seen_family = set()
    samples = []
    for l in leaves:
        f = family_of(l["node"])
        if f in seen_family:
            continue
        seen_family.add(f)
        samples.append(l)
        if len(samples) >= args.samples:
            break

    sample_out = []
    for l in samples:
        leaf = l["node"].get("url")
        j = p.fetch_leaf_content(leaf)
        plain = j.get("_plain") or ""
        info = {"leaf": leaf, "name": l["node"].get("name"),
                "unit": (l["unit"] or {}).get("caption"),
                "family": family_of(l["node"]), "code": j.get("code"), "plain_len": len(plain)}
        try:
            d = json.loads(plain)
            key = list(d.keys())[0]
            body = d[key]
            qs = body.get("questions") or []
            info.update({
                "container": key,
                "category": body.get("category"),
                "category_cn": CATEGORY_FAMILY.get(body.get("category"), body.get("category")),
                "n_questions": len(qs),
                "with_answers": sum(1 for q in qs if q.get("answers")),
                "with_answer": sum(1 for q in qs if q.get("answer")),
                "has_analysis": sum(1 for q in qs if strip_html((q.get("analysis") or {}).get("html", ""))),
            })
            # 抽第一个题面/答案做证据（截断）
            if qs:
                q0 = qs[0]
                info["sample_q"] = strip_html((q0.get("content") or {}).get("html", ""))[:90]
                ans = q0.get("answers") or ([q0["answer"]] if q0.get("answer") else [])
                info["sample_answer"] = str(ans)[:90]
                if q0.get("options"):
                    info["n_options"] = len(q0["options"])
        except Exception as e:
            info["parse_error"] = repr(e)[:80]

        st = p.fetch_answer_status(leaf)
        info["answer_record"] = None if st.get("data") is None else "有记录"
        sample_out.append(info)
        print(f"  {leaf:9s} {info['family']:<18} code={info['code']} "
              f"q={info.get('n_questions')} answers={info.get('with_answers')} "
              f"record={info['answer_record']}")
        if info.get("sample_q"):
            print(f"      题面: {info['sample_q']}")
        if info.get("sample_answer") and info["sample_answer"] != "[]":
            print(f"      答案: {info['sample_answer']}")

    # 五类代表任务的 summary（题型规则）
    print("\n" + "-" * 78)
    print("summary 接口（indexMap / 判分规则）抽样：")
    for l in samples[:4]:
        leaf = l["node"].get("url")
        sm = p.fetch_leaf_summary(leaf)
        s = sm.get("summary") or {}
        im = s.get("indexMap") or {}
        rules = []
        for page in im.values():
            for comp in (page or {}).values():
                rules.extend(comp.get("rules") or [])
        print(f"  {leaf:9s} code={sm.get('code')} 规则={sorted(set(rules))[:6]} 题数={len(s.get('questionsList') or [])}")

    if args.json:
        out = {
            "course": (catalog.get("rt") or {}).get("tutorialName"),
            "course_key": COURSE_ID,
            "units": len(units_meta),
            "sections": sum(len(u.get("children") or []) for u in units_meta),
            "leaves": len(leaves),
            "tab_type": dict(tabs),
            "families": dict(fam),
            "per_unit": {str(k): v for k, v in per_unit.items()},
            "unit_progress": {u: (s.get("state") or {}) for u, s in units.items()},
            "samples": sample_out,
        }
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print(f"\n结构摘要已写入 {args.json}（不含任何凭证）")

    print("\n探测结束：全程只读，未提交任何答案。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
