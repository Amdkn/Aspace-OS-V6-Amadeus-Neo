param([string]$Out = '.\lot')
# Lit les textes en UTF-8 explicite : sans cela, PowerShell 5 lit le script en ANSI et la voix prononce les accents mal décodés.
Add-Type -AssemblyName System.Speech
New-Item -ItemType Directory -Force $Out | Out-Null
$texts = Get-Content (Join-Path $PSScriptRoot 'tts_texts.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
foreach ($k in @('tts01','tts02')) {
  $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
  $s.SelectVoice('Microsoft Hortense Desktop')
  $s.SetOutputToWaveFile((Join-Path $Out "$k.wav"), $fmt)
  $s.Speak($texts.$k)
  $s.Dispose()
  [System.IO.File]::WriteAllText((Join-Path $Out "$k.ref.txt"), $texts.$k, (New-Object System.Text.UTF8Encoding($false)))
}
