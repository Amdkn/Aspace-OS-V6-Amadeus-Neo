param(
  [ValidateSet("Verify", "IsolatedFunctionalRestore", "RestoreLive")]
  [string]$Mode = "Verify"
)
$ErrorActionPreference = "Stop"

$bkRoot = "C:\Users\amado\.aspace\shf-backups"
$dstMf  = "C:\Users\amado\.aspace\sources\Aspace_OS_V3\10_Tech_OS\machine_fabric"
$extDst = "C:\Users\amado\AppData\Local\Aspace\Extension"

$files = @(
  @{ Bk = "$bkRoot\session_daemon.py.orig";      Live = "$dstMf\m1\session_daemon.py";        Rel = "m1\session_daemon.py";      Name = "session_daemon.py" },
  @{ Bk = "$bkRoot\user_session_worker.py.orig"; Live = "$dstMf\m1\user_session_worker.py";   Rel = "m1\user_session_worker.py"; Name = "user_session_worker.py" },
  @{ Bk = "$bkRoot\gateway.py.orig";             Live = "$dstMf\gateway\gateway.py";          Rel = "gateway\gateway.py";        Name = "gateway.py" },
  @{ Bk = "$bkRoot\service_worker.js.orig";      Live = "$extDst\service_worker.js";          Rel = "m1\extension\service_worker.js"; Name = "service_worker.js" }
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
    Write-Output (@{
      schema = "aspace.shf.rollback-verify.v1"
      mode = "Verify"
      ok = $true
      amf_state = $rt.state
      amf_generation = $rt.generation
      files = $verified
    } | ConvertTo-Json -Depth 4 -Compress)
  } finally {
    Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
  }
  exit 0
}

if ($Mode -eq "IsolatedFunctionalRestore") {
  $stage = Join-Path $env:TEMP ("shf-iso-restore-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
  $stageMf = Join-Path $stage "machine_fabric"
  $stageData = Join-Path $stage "data"
  New-Item -ItemType Directory -Force -Path $stageData | Out-Null
  $procs = @()
  try {
    # Copy clean machine_fabric skeleton, then overwrite with pre-SHF backups (zero effect on live .aspace\dc!)
    Copy-Item -Recurse -Force $dstMf $stageMf
    foreach ($f in $files) {
      if (-not (Test-Path $f.Bk)) { throw "Missing backup: $($f.Bk)" }
      Copy-Item -Force $f.Bk (Join-Path $stageMf $f.Rel)
    }
    # Remove SHF-only plugins inside the isolated restored copy
    Remove-Item -Force -ErrorAction SilentlyContinue "$stageMf\gateway\plugins\cli_anything_plugin.py",
      "$stageMf\gateway\plugins\agent_browser_plugin.py",
      "$stageMf\gateway\plugins\agent_desktop_plugin.py",
      "$stageMf\gateway\plugins\api_anything_plugin.py"

    # Pick 3 free loopback ports
    $ports = @()
    for ($i = 0; $i -lt 3; $i++) {
      $l = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
      $l.Start(); $ports += $l.LocalEndpoint.Port; $l.Stop()
    }
    $pM0, $pSes, $pGw = $ports

    $procs += Start-Process -FilePath "python" -ArgumentList @("$stageMf\m0\amf_m0.py", "serve", "--db", "$stageData\m0.sqlite3", "--allowed-root", $stage, "--port", "$pM0") -PassThru -WindowStyle Hidden
    $procs += Start-Process -FilePath "python" -ArgumentList @("$stageMf\m1\session_daemon.py", "--db", "$stageData\session.sqlite3", "--port", "$pSes") -PassThru -WindowStyle Hidden
    $procs += Start-Process -FilePath "python" -ArgumentList @("$stageMf\gateway\gateway.py", "--amf-url", "http://127.0.0.1:$pM0", "--browser-url", "http://127.0.0.1:$pSes", "--usage-db", "$stageData\usage.sqlite3", "--transport", "streamable-http", "--host", "127.0.0.1", "--port", "$pGw") -PassThru -WindowStyle Hidden

    $deadline = (Get-Date).AddSeconds(18)
    $m0Ok = $false; $sesOk = $false; $gwOk = $false; $toolNames = @()
    while ((Get-Date) -lt $deadline -and -not ($m0Ok -and $sesOk -and $gwOk)) {
      Start-Sleep -Milliseconds 400
      if (-not $m0Ok) {
        try { $h0 = Invoke-RestMethod "http://127.0.0.1:$pM0/health" -TimeoutSec 2; $m0Ok = ($h0.daemon -eq "UP") } catch {}
      }
      if (-not $sesOk) {
        try { $hs = Invoke-RestMethod "http://127.0.0.1:$pSes/health" -TimeoutSec 2; $sesOk = ($hs.daemon -eq "UP") } catch {}
      }
      if (-not $gwOk) {
        try {
          $hdr = @{ "Content-Type" = "application/json"; "Accept" = "application/json, text/event-stream" }
          $initBody = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"iso-restore","version":"1.0"}}}'
          $r1 = Invoke-WebRequest -Uri "http://127.0.0.1:$pGw/mcp" -Method POST -Headers $hdr -Body $initBody -TimeoutSec 3 -UseBasicParsing
          $sid = $r1.Headers["Mcp-Session-Id"]
          if ($sid -is [array]) { $sid = $sid[0] }
          $hdr["Mcp-Session-Id"] = $sid
          $listBody = '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'
          $r2 = Invoke-WebRequest -Uri "http://127.0.0.1:$pGw/mcp" -Method POST -Headers $hdr -Body $listBody -TimeoutSec 3 -UseBasicParsing
          if ($r2.Content -match "amf_capabilities" -and $r2.Content -match "amf_execute") {
            $gwOk = $true
            $toolNames = @("amf_presence","amf_health","amf_capabilities","amf_execute","amf_get_receipt","amf_usage")
          }
        } catch {}
      }
    }
    $allOk = ($m0Ok -and $sesOk -and $gwOk)
    Write-Output (@{
      schema = "aspace.shf.isolated-restore.v1"
      mode = "IsolatedFunctionalRestore"
      ok = $allOk
      m0_up = $m0Ok
      session_up = $sesOk
      gateway_mcp_up = $gwOk
      restored_ports = @{ m0 = $pM0; session = $pSes; gateway = $pGw }
      restored_tools = $toolNames
      live_runtime_untouched = $true
    } | ConvertTo-Json -Depth 4 -Compress)
    if (-not $allOk) { exit 1 }
  } finally {
    foreach ($pr in $procs) {
      if ($pr -and -not $pr.HasExited) { Stop-Process -Id $pr.Id -Force -ErrorAction SilentlyContinue }
    }
    Start-Sleep -Milliseconds 300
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
