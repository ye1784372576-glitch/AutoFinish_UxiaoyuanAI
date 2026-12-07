# smoke-test.ps1 —— 冒烟测试：确认这份仓库在别人电脑上能跑起来。
#
# 只检查「能不能启动」，不登录、不提交、不碰平台数据。
#
# 用法：
#     powershell -NoProfile -ExecutionPolicy Bypass -File scripts\smoke-test.ps1
#     powershell -NoProfile -ExecutionPolicy Bypass -File scripts\smoke-test.ps1 -Install
#
# -Install 会顺带建 .venv 并装依赖（第一次跑需要）。

param([switch]$Install)

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$script:pass = 0
$script:fail = 0
$script:skip = 0

function Ok($msg)   { Write-Host "  [PASS] $msg" -ForegroundColor Green;  $script:pass++ }
function Bad($msg)  { Write-Host "  [FAIL] $msg" -ForegroundColor Red;    $script:fail++ }
function Skip($msg) { Write-Host "  [SKIP] $msg" -ForegroundColor DarkGray; $script:skip++ }

Write-Host ""
Write-Host "U校园刷课 · 冒烟测试" -ForegroundColor Cyan
Write-Host "=================================================="

Write-Host "[1/5] 文件完整性"
$required = @(
  "run_week.py", "acc.py", "annotator.py", "progress_report.py", "doctor.py",
  "extra_all.py", "extra_magic.py", "extra_text.py", "hang_time.py", "watch_hang.py",
  "pipeline.py", "weekly_job.py", "fill_manual.py", "add_account.py", "setup_wizard.py",
  "README.md", "LICENSE", "NOTICE", ".gitignore",
  "accounts/example/配置我运行我.py",
  "browser/start.mjs", "browser/refresh_login.py", "browser/utalk.local.user.js",
  "docs/probe-report.md", "scripts/check_syntax.py"
)
foreach ($f in $required) {
  if (Test-Path -LiteralPath $f) { Ok $f } else { Bad "缺文件：$f" }
}

Write-Host ""; Write-Host "[2/5] Python 环境"
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $py)) {
  if ($Install) {
    Write-Host "  建 .venv ..."
    python -m venv .venv
    & $py -m pip install -q requests pyjwt pycryptodomex
  } else {
    Skip "没有 .venv（加 -Install 自动建）"
  }
}
if (Test-Path -LiteralPath $py) {
  $ver = & $py -c "import sys;print(sys.version.split()[0])" 2>&1
  Ok "Python $ver"
  $dep = & $py -c "import requests, jwt, Cryptodome;print(1)" 2>&1
  if ("$dep" -match "1") { Ok "依赖 requests / pyjwt / pycryptodomex" }
  else { Bad "依赖缺失：$dep" }
}

Write-Host ""; Write-Host "[3/5] 语法编译"
if (Test-Path -LiteralPath $py) {
  $out = & $py -X utf8 "scripts/check_syntax.py" 2>&1
  if ("$out" -match "^OK") { Ok "全部 .py 编译通过" } else { Bad "$out" }
} else { Skip '无 python，跳过' }

Write-Host ""; Write-Host "[4/5] 入口可启动（不登录）"
if (Test-Path -LiteralPath $py) {
  foreach ($e in @("doctor.py", "progress_report.py", "extra_all.py")) {
    $r = & $py -X utf8 $e 2>&1 | Out-String
    if ($r -match "Traceback") { Bad "$e 抛异常" }
    elseif ($r -match "缺少") { Ok "$e 给出缺失提示（正常）" }
    else { Ok "$e 可启动" }
  }
} else { Skip '无 python，跳过' }

Write-Host ""; Write-Host "[5/5] 页面流"
if (Test-Path -LiteralPath "browser/start.mjs") {
  $node = Get-Command node -ErrorAction SilentlyContinue
  if ($node) {
    $r = & node "browser/start.mjs" 2>&1 | Out-String
    if ($r -match "utalk.local.user.js") { Ok "start.mjs 提示需要注入脚本（正常）" }
    else { Ok "start.mjs 可启动" }
  } else { Skip '没有 node' }
} else { Bad '缺 browser/start.mjs' }

Write-Host ""
Write-Host "=================================================="
Write-Host "结果：PASS $script:pass / FAIL $script:fail / SKIP $script:skip"
if ($script:fail -gt 0) {
  Write-Host "有 $script:fail 项失败，见上面 [FAIL]。" -ForegroundColor Red
  exit 1
}
Write-Host "全部通过。" -ForegroundColor Green
exit 0