param(
  [ValidateSet("Verify", "RestoreLive")]
  [string]$Mode = "Verify"
)
$ErrorActionPreference = "Stop"

$bkRoot = "C:\Users\amado\.aspace\shf-backups"
$dstMf  = "C:\Users\amado\.aspace\sources\Aspace_OS_V3\10_Tech_OS\machine_fabric"
$extDst = "C:\Users\amado\AppData\Local\Aspace\Extension"

$files = @(
  @{ Bk = "$bkRoot\session_daemon.py.orig";      Live = "$dstMf\m1\session_daemon.py";        Name = "session_daemon.py" },
  @{ Bk = "$bkRoot\user_session_worker.py.orig"; Live = "$dstMf\m1\user_session_worker.py";   Name = "user_session_worker.py" },
  @{ Bk = "$bkRoot\gateway.py.orig";             Live = "$dstMf\gateway\gateway.py";          Name = "gateway.py" },
  @{ Bk = "$bkRoot\service_worker.js.orig";      Live = "$extDst\service_worker.js";          Name = "service_worker.js" }
)

if ($Mode -eq "Verify") {
  $stage = Join-Path $env:TEMP ("shf-rollback-verify-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
  New-Item -ItemType Directory -Force -Path $stage | Out-Null
  try {
    $verified = @()
    foreach ($f in $files) {
      if (-not (Test-Path $f.Bk)) { throw "Missing backup: $($f.Bk)" }
      $dest = Join-Path $stage $f.Name
      Copy-Item -Force $f.Bk $dest
      $hBk = (Get-FileHash $f.Bk -Algorithm SHA256).Hash
      $hSt = (Get-FileHash $dest -Algorithm SHA256).Hash
      if ($hBk -ne $hSt) { throw "SHA-256 mismatch for $($f.Name)" }
      $verified += [PSCustomObject]@{ file = $f.Name; sha256 = $hBk.ToLower(); restored_match = $true }
    }
    $rt = Get-Content "C:\Users\amado\.aspace\dc\run\runtime.json" -Raw | ConvertFrom-Json
    $result = @{
      schema = "aspace.shf.rollback-verify.v1"
      mode = "Verify"
      ok = $true
      amf_state = $rt.state
      amf_generation = $rt.generation
      files = $verified
    }
    Write-Output ($result | ConvertTo-Json -Depth 4 -Compress)
  } finally {
    Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
  }
  exit 0
}

# RestoreLive: restores original files in place and restarts AMF children
foreach ($f in $files) {
  if (-not (Test-Path $f.Bk)) { throw "Missing backup: $($f.Bk)" }
  Copy-Item -Force $f.Bk $f.Live
}
$rt = Get-Content "C:\Users\amado\.aspace\dc\run\runtime.json" -Raw | ConvertFrom-Json
foreach ($p in @($rt.pids.session, $rt.pids.worker, $rt.pids.gateway)) {
  if ($p) { Stop-Process -Id $p -Force -ErrorAction SilentlyContinue }
}
Start-Sleep -Seconds 6
$rtAfter = Get-Content "C:\Users\amado\.aspace\dc\run\runtime.json" -Raw | ConvertFrom-Json
Write-Output (@{ ok = ($rtAfter.state -eq "ONLINE"); mode = "RestoreLive"; generation = $rtAfter.generation } | ConvertTo-Json -Compress)
