# tts_line.ps1 -- 单句 TTS（不受字数限制；tts_oral.ps1 有 <40 words 跳过的门槛，短句用它不行）
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File tts_line.ps1 <inText.txt> <out.wav> [rate]
param([string]$TextFile, [string]$OutFile, [int]$Rate = -1)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $synth.SelectVoice("Microsoft Zira Desktop") } catch { }
$synth.Rate = $Rate
$synth.Volume = 100
$text = (Get-Content -LiteralPath $TextFile -Raw -Encoding UTF8).Trim()
if (-not $text) { Write-Error "empty text"; exit 1 }
$synth.SetOutputToWaveFile($OutFile)
$synth.Speak($text)
$synth.SetOutputToNull()
$synth.Dispose()
if (-not (Test-Path $OutFile)) { Write-Error "no output"; exit 2 }
Write-Output ("ok " + (Get-Item $OutFile).Length)