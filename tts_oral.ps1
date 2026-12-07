# tts_oral.ps1 -- offline TTS for oral scripts (Windows SAPI, en-US Zira)
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File tts_oral.ps1 <oralDir>
param([string]$Dir)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.SelectVoice("Microsoft Zira Desktop")
$synth.Rate = -1     # slightly slower for shadowing
$synth.Volume = 100

Get-ChildItem -Path $Dir -Filter *.txt | ForEach-Object {
    $text = (Get-Content $_.FullName -Raw -Encoding UTF8).Trim()
    $words = ($text -split '\s+').Count
    if ($words -lt 40) { Write-Host ("skip  " + $_.BaseName + " (" + $words + " words)"); return }
    $out = Join-Path $Dir ($_.BaseName + ".wav")
    $synth.SetOutputToWaveFile($out)
    $synth.Speak($text)
    $synth.SetOutputToNull()
    $kb = [math]::Round((Get-Item $out).Length / 1KB)
    Write-Host ("ok    " + $_.BaseName + "  " + $words + " words, " + $kb + " KB")
}
