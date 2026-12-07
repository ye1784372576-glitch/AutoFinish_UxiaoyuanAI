// _hb_hang.mjs —— 无头 Edge 挂课程页，累计「教程学习时长」。
// 用法: node _hb_hang.mjs <总分钟数> [每几分钟刷新一次，默认20]
// 前提: 同目录有 _cookies.json（由 hang_time.py 生成，含 SSO cookie + 续学 URL）
import { readFileSync, mkdtempSync, appendFileSync, writeFileSync, rmSync, readdirSync, statSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const TOTAL_MIN = Number(process.argv[2] || 90);
const RELOAD_MIN = Number(process.argv[3] || 20);const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PORT = Number(process.env.UHANG_PORT || 9334);   // 多账号并行时各用不同端口
const cfg = JSON.parse(readFileSync('_cookies.json', 'utf8'));
const ORIGIN = 'https://ucontent.unipus.cn';
const LAND_OVERRIDE = process.argv[4] || '';   // 可选：手工指定挂机页（调试用）
const URL_PAGE = LAND_OVERRIDE
  ? (LAND_OVERRIDE.startsWith('http') ? LAND_OVERRIDE : ORIGIN + LAND_OVERRIDE)
  : (cfg.land ? (cfg.land.startsWith('http') ? cfg.land : ORIGIN + cfg.land) : cfg.pc);
// —— 每轮挂机都会建一个 ~300MB 的 Edge profile，不删就会把 C 盘啃光 ——
// 先扫掉上一轮遗留的孤儿目录（没有 .owner.pid 的旧目录保守起见要求超过 12 小时，避免误删并行账号正在用的）
// 判定某个 profile 的属主进程是否还活着：true=活 / false=死 / null=无法判定
const pidAlive = (dir) => {
  let raw;
  try { raw = readFileSync(join(dir, '.owner.pid'), 'utf8').trim(); } catch { return null; }
  const pid = Number(raw);
  if (!Number.isInteger(pid) || pid <= 0) return null;
  try { process.kill(pid, 0); return true; }
  catch (e) { return (e && e.code === 'EPERM') ? true : false; }   // EPERM=进程在但无权限，算活着
};

// 目录内（含自身）最新的修改时间：活着的 profile 里 lockfile / 日志一直在被写，
// 比只看根目录 mtime 可靠得多（根目录建好之后就不再变）
const newestMtime = (dir) => {
  let max = 0;
  try { max = statSync(dir).mtimeMs; } catch { }
  const walk = (d) => {
    let ents = [];
    try { ents = readdirSync(d, { withFileTypes: true }); } catch { return; }
    for (const e of ents) {
      const p = join(d, e.name);
      try {
        max = Math.max(max, statSync(p).mtimeMs);
        if (e.isDirectory()) walk(p);
      } catch { }
    }
  };
  walk(dir);
  return max;
};

const sweepOrphans = () => {
  let n = 0;
  let names = [];
  try { names = readdirSync(tmpdir()); } catch { return; }
  for (const name of names) {
    if (!name.startsWith('uhang-')) continue;
    const dir = join(tmpdir(), name);
    let alive;
    const st = pidAlive(dir);
    if (st === null) {
      // 老版本目录没有 .owner.pid：12 小时内（按目录内最新文件算）一律不动，避免误删并行账号正在用的
      alive = (Date.now() - newestMtime(dir)) < 12 * 3600 * 1000;
    } else {
      alive = st;
    }
    if (alive) continue;
    try { rmSync(dir, { recursive: true, force: true, maxRetries: 3 }); n++; } catch { }
  }
  if (n) console.log(`[temp] 清理了 ${n} 个遗留 Temp profile`);
};

const profile = mkdtempSync(join(tmpdir(), 'uhang-'));
try { writeFileSync(join(profile, '.owner.pid'), String(process.pid)); } catch { }
const t0 = Date.now();
const LOG = 'hang_log.jsonl';
const log = (...a) => console.log(`[+${((Date.now() - t0) / 1000).toFixed(0)}s]`, ...a);
const write = (obj) => { try { appendFileSync(LOG, JSON.stringify(obj) + '\n'); } catch { } };

sweepOrphans();

// 退出前把这一轮的 profile 删掉：Edge 被杀后句柄会短暂占用，所以带重试；另有 exit 兜底
let cleaning = false;
const cleanupProfile = async () => {
  if (cleaning) return;
  cleaning = true;
  for (let i = 0; i < 12; i++) {
    try { rmSync(profile, { recursive: true, force: true, maxRetries: 2 }); return; } catch { }
    await sleep(500);
  }
};
process.on('exit', () => { try { rmSync(profile, { recursive: true, force: true, maxRetries: 1 }); } catch { } });

const child = spawn(EDGE, [
  '--headless=new', `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
  '--no-first-run', '--no-default-browser-check', '--disable-gpu', '--mute-audio',
  '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
  '--disable-backgrounding-occluded-windows', 'about:blank',
], { stdio: 'ignore' });

const sleep = (ms) => new Promise(r => setTimeout(r, ms));

let v = null;
for (let i = 0; i < 60; i++) {
  try { v = await (await fetch(`http://127.0.0.1:${PORT}/json/version`)).json(); break; }
  catch { await sleep(250); }
}
if (!v) { console.error('CDP 端口没起来'); try { child.kill(); } catch { } await cleanupProfile(); process.exit(3); }

const ws = new WebSocket(v.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
let id = 0;
const pending = new Map();
let wsCount = 0, frames = 0, lastFrameAt = Date.now();
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) {
    const { res, rej } = pending.get(m.id); pending.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  } else if (m.method === 'Network.webSocketCreated') wsCount++;
  else if (m.method === 'Network.webSocketFrameSent' || m.method === 'Network.webSocketFrameReceived') { frames++; lastFrameAt = Date.now(); }
};
const send = (method, params = {}, sessionId) => new Promise((res, rej) => {
  const mid = ++id; pending.set(mid, { res, rej });
  ws.send(JSON.stringify({ id: mid, method, params, ...(sessionId ? { sessionId } : {}) }));
});

const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
await send('Network.enable', {}, sessionId);
await send('Page.enable', {}, sessionId);
await send('Network.setCookies', {
  cookies: cfg.cookies.map(c => ({ name: c.name, value: c.value, domain: c.domain, path: c.path || '/' }))
}, sessionId);

const open = async () => {
  await send('Page.navigate', { url: URL_PAGE }, sessionId);
  await sleep(6000);
};
await open();
log('已打开课程页', URL_PAGE);
write({ ev: 'start', ts: Date.now(), totalMin: TOTAL_MIN, reloadMin: RELOAD_MIN, url: URL_PAGE });

const endAt = Date.now() + TOTAL_MIN * 60000;
let nextReload = Date.now() + RELOAD_MIN * 60000;
let deadTries = 0;
while (Date.now() < endAt) {
  await sleep(10000);
  const left = Math.round((endAt - Date.now()) / 1000);
  log(`剩余 ${Math.floor(left / 60)}分${left % 60}秒 | ws ${wsCount} 个 / 帧 ${frames}`);
  // 心跳看门狗：120 秒没有任何帧 → 认为连接死了，刷新一次；连续 3 次救不活就退出报错
  const silent = (Date.now() - lastFrameAt) / 1000;
  if (silent > 120) {
    deadTries++;
    if (deadTries >= 3) {
      log(`心跳已静默 ${silent.toFixed(0)} 秒，刷新 3 次无效，退出交回上层重新登录`);
      write({ ev: 'dead', ts: Date.now(), silent, wsCount, frames });
      ws.send(JSON.stringify({ id: ++id, method: 'Browser.close' }));
      await sleep(800);
      try { child.kill(); } catch { }
      await cleanupProfile();
      process.exit(2);
    }
    log(`心跳静默 ${silent.toFixed(0)} 秒，第 ${deadTries} 次刷新抢救`);
    await open();
    lastFrameAt = Date.now();
    nextReload = Date.now() + RELOAD_MIN * 60000;
    continue;
  }
  if (Date.now() >= nextReload && Date.now() + 30000 < endAt) {
    log('到点刷新页面（保持心跳不超时）');
    await open();
    nextReload = Date.now() + RELOAD_MIN * 60000;
  }
}
write({ ev: 'end', ts: Date.now(), secs: Math.round((Date.now() - t0) / 1000), wsCount, frames });
log('挂机结束');
ws.send(JSON.stringify({ id: ++id, method: 'Browser.close' }));
await sleep(800);
try { child.kill(); } catch { }
await cleanupProfile();
process.exit(0);
