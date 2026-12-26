# Nightly pull of encrypted Home Office backups from the VPS to this PC.
# Uses the dedicated read-only SSH key; catches up on all missed archives.
# Warns when the newest local archive is older than 26 hours.
param(
  [string]$HostName = '141.147.116.245',
  [string]$User = 'root',
  [string]$Key = "$env:USERPROFILE\.config\home-office\backup-readonly.key",
  [string]$Mirror = "$env:USERPROFILE\.config\home-office\mirror",
  [string]$Log = "$env:USERPROFILE\.config\home-office\backup-pull.log",
  [string]$WarnLog = "$env:USERPROFILE\.config\home-office\backup-warning.log",
  [int]$MaxAgeHours = 26
)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $Mirror | Out-Null
function Write-Log([string]$msg) {
  $line = "$(Get-Date -Format o) $msg"
  Add-Content -Path $Log -Value $line
  Write-Output $line
}
$sshArgs = @('-i', $Key, '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'ConnectTimeout=20', "$User@$HostName")

try {
  $listing = & ssh.exe @sshArgs list 2>&1
  if ($LASTEXITCODE -ne 0) { throw "read-only list failed: $listing" }
  foreach ($line in $listing) {
    if ($line -notmatch '^\S+\s+(\d+)$') { continue }
    $remoteSize = [int64]$Matches[1]
    $name = Split-Path -Leaf ($line -split '\s+')[0]
    $dest = Join-Path $Mirror $name
    if ((Test-Path $dest) -and ((Get-Item $dest).Length -eq $remoteSize)) { continue }
    $tmp = "$dest.part"
    # Redirect stdout at the process level: PowerShell's '>' would re-encode binary as UTF-16.
    $dlArgs = @('-i', $Key, '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'ConnectTimeout=20', "$User@$HostName", "get $name")
    $p = Start-Process -FilePath ssh.exe -ArgumentList $dlArgs -RedirectStandardOutput $tmp -NoNewWindow -Wait -PassThru
    if ($p.ExitCode -ne 0) { Remove-Item $tmp -Force -ErrorAction SilentlyContinue; throw "download failed for $name (exit $($p.ExitCode))" }
    $header = [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($tmp)[0..20])
    if ($header -ne 'age-encryption.org/v1') { Remove-Item $tmp -Force; throw "bad age header for $name" }
    if ((Get-Item $tmp).Length -ne $remoteSize) { Remove-Item $tmp -Force; throw "size mismatch for $name" }
    Move-Item -Force $tmp $dest
    Write-Log "pulled $name ($remoteSize bytes)"
  }
  $newest = Get-ChildItem $Mirror -Filter 'home-office-*.age' | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
  if (-not $newest) { throw 'no encrypted archives in mirror' }
  $ageHours = ((Get-Date).ToUniversalTime() - $newest.LastWriteTimeUtc).TotalHours
  Write-Log ("newest={0} age_hours={1:N1}" -f $newest.Name, $ageHours)
  if ($ageHours -gt $MaxAgeHours) {
    $warn = "WARNING: newest Home Office backup is $($ageHours.ToString('N1')) hours old (> $MaxAgeHours h): $($newest.Name)"
    Write-Log $warn
    Add-Content -Path $WarnLog -Value "$(Get-Date -Format o) $warn"
    try {
      Add-Type -AssemblyName System.Windows.Forms
      $ni = New-Object System.Windows.Forms.NotifyIcon
      $ni.Icon = [System.Drawing.SystemIcons]::Warning
      $ni.Visible = $true
      $ni.ShowBalloonTip(10000, 'Home Office backup stale', $warn, [System.Windows.Forms.ToolTipIcon]::Warning)
      Start-Sleep -Milliseconds 500
      $ni.Dispose()
    } catch {}
    exit 2
  }
  exit 0
} catch {
  $msg = "ERROR: $($_.Exception.Message)"
  Write-Log $msg
  Add-Content -Path $WarnLog -Value "$(Get-Date -Format o) $msg"
  exit 1
}
