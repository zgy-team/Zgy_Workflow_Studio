# One-time CI research: no debugging port, no policy/token mutation, no latency.
param([Parameter(Mandatory)][string]$Project,[Parameter(Mandatory)][string]$Output)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$expectedPE = 'dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366'
$report = [ordered]@{
  integrity = 'UNKNOWN'; runtimeMajor = 'UNKNOWN'; ownedWebViews = 0
  exactProjectWindow = $false; normalClose = $false
  fixedPEUnchanged = $false; resourcesUnchanged = $false
  status = 'UNKNOWN'; interpretation = 'No debugger or latency measurement.'
}
$proc = $null
$canWrite = $false
$before = $null
$exe = $null
$dist = $null
$changedUdf = $false

function Is-Under([string]$Path,[string]$Parent) {
  return [IO.Path]::GetFullPath($Path).StartsWith(
    [IO.Path]::GetFullPath($Parent).TrimEnd([IO.Path]::DirectorySeparatorChar)+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)
}
function Tree-Hash([string]$Directory) {
  $entries = @(Get-ChildItem -LiteralPath $Directory -Recurse -Force)
  if (@($entries | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count -ne 0) { throw 'reparse' }
  $files = @($entries | Where-Object { -not $_.PSIsContainer } | Sort-Object FullName)
  if (-not $files.Count) { throw 'empty resources' }
  $rows = foreach ($file in $files) {
    $relative = [IO.Path]::GetRelativePath($Directory,$file.FullName)
    $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
    $relative + '|' + $hash
  }
  return [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData(
    [Text.Encoding]::UTF8.GetBytes(($rows -join "`n")))).ToLowerInvariant()
}
function Get-OwnedWebViews([Diagnostics.Process]$RootProcess) {
  # First enumerate only identity/ancestry metadata; query executable paths
  # later only for proven descendants of this exact live synthetic host.
  $RootProcess.Refresh()
  if ($RootProcess.HasExited) { throw 'host exited' }
  $rootStart = $RootProcess.StartTime.ToUniversalTime()
  $rows = @(Get-CimInstance Win32_Process -Property ProcessId,ParentProcessId,Name,CreationDate)
  $rootRows = @($rows | Where-Object { $_.ProcessId -eq $RootProcess.Id -and $_.Name -eq 'ZgyWorkflowStudio.exe' })
  if ($rootRows.Count -ne 1 -or -not $rootRows[0].CreationDate) { throw 'root identity' }
  if ([Math]::Abs(($rootRows[0].CreationDate.ToUniversalTime()-$rootStart).TotalSeconds) -gt 1) { throw 'root generation' }
  $own = @{}
  $own[[int]$RootProcess.Id] = $rootRows[0]
  do {
    $grew = $false
    foreach ($r in $rows) {
      if ($own.ContainsKey([int]$r.ProcessId) -or -not $own.ContainsKey([int]$r.ParentProcessId)) { continue }
      if (-not $r.CreationDate -or $r.CreationDate -lt $own[[int]$r.ParentProcessId].CreationDate) { continue }
      $own[[int]$r.ProcessId] = $r
      $grew = $true
    }
  } while ($grew)
  $web = @($own.Values | Where-Object { $_.Name -eq 'msedgewebview2.exe' })
  if (-not $web.Count) { return @{count=0;major='UNKNOWN'} }
  $majors = foreach ($r in $web) {
    $child = Get-Process -Id $r.ProcessId
    try {
      if ($child.HasExited -or [Math]::Abs(($child.StartTime.ToUniversalTime()-$r.CreationDate.ToUniversalTime()).TotalSeconds) -gt 1) { throw 'child generation' }
      $location = $child.Path
      if (-not $location -or [IO.Path]::GetFileName($location) -ine 'msedgewebview2.exe') { throw 'child image' }
      $major = [Diagnostics.FileVersionInfo]::GetVersionInfo($location).FileMajorPart
      if ($major -le 0 -or $child.HasExited) { throw 'child version' }
      [int]$major
    } finally { $child.Dispose() }
  }
  $RootProcess.Refresh()
  if ($RootProcess.HasExited -or $RootProcess.StartTime.ToUniversalTime() -ne $rootStart) { throw 'root generation changed' }
  $distinct = @($majors | Sort-Object -Unique)
  if ($distinct.Count -ne 1) { return @{count=$web.Count;major='MIXED'} }
  return @{count=$web.Count;major=$distinct[0]}
}
try {
  if (-not $IsWindows -or $env:GITHUB_ACTIONS -ne 'true' -or -not $env:RUNNER_TEMP) { throw 'CI only' }
  $Project = [IO.Path]::GetFullPath($Project)
  $Output = [IO.Path]::GetFullPath($Output)
  if (-not (Is-Under $Project $env:RUNNER_TEMP) -or -not (Is-Under $Output $env:RUNNER_TEMP)) { throw 'isolation' }
  if ((Get-Item -LiteralPath $Project).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'project link' }
  if ([IO.File]::ReadAllText((Join-Path $Project '.native-integrity-probe-ci')) -cne 'isolated-native-integrity-ci') { throw 'marker' }
  if (Test-Path -LiteralPath $Output) { throw 'output must be new' }
  $null = New-Item -ItemType Directory -Path $Output
  $canWrite = $true

  $exe = Join-Path $Project 'launchers/windows/native/ZgyWorkflowStudio.exe'
  $dist = Join-Path $Project 'desktop/web/dist'
  if ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant() -cne $expectedPE) { throw 'PE provenance' }
  $info = Get-Content -LiteralPath (Join-Path $Project 'launchers/windows/native/BUILD_INFO.json') -Raw | ConvertFrom-Json
  if ($info.shell_version -cne '0.1.51-dev' -or $info.sha256 -cne $expectedPE) { throw 'PE manifest' }
  $before = Tree-Hash $dist
  # Reject inherited browser/debug overrides instead of changing them.
  foreach ($key in @('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER','WEBVIEW2_BROWSER_EXECUTABLE_FOLDER','WEBVIEW2_RELEASE_CHANNEL_PREFERENCE','WEBVIEW2_CHANNEL_SEARCH_KIND','WEBVIEW2_RELEASE_CHANNELS','WEBVIEW2_USER_DATA_FOLDER')) {
    if ([Environment]::GetEnvironmentVariable($key,'Process')) { throw 'unexpected browser override' }
  }

  Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class ReadOnlyHostIntegrity {
  [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr OpenProcess(uint access, bool inherit, int id);
  [DllImport("advapi32.dll", SetLastError=true)] static extern bool OpenProcessToken(IntPtr process, uint desired, out IntPtr token);
  [DllImport("advapi32.dll", SetLastError=true)] static extern bool GetTokenInformation(IntPtr token, int kind, IntPtr buffer, uint size, out uint returned);
  [DllImport("advapi32.dll")] static extern IntPtr GetSidSubAuthorityCount(IntPtr sid);
  [DllImport("advapi32.dll")] static extern IntPtr GetSidSubAuthority(IntPtr sid, uint index);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
  public static string Read(int id) {
    IntPtr process=IntPtr.Zero, token=IntPtr.Zero, buffer=IntPtr.Zero;
    try {
      process=OpenProcess(0x1000, false, id); // PROCESS_QUERY_LIMITED_INFORMATION
      if (process==IntPtr.Zero || !OpenProcessToken(process,0x0008,out token)) return "UNKNOWN"; // TOKEN_QUERY
      uint size;
      GetTokenInformation(token,25,IntPtr.Zero,0,out size); // TokenIntegrityLevel
      if (size<(uint)IntPtr.Size || size>65536) return "UNKNOWN";
      buffer=Marshal.AllocHGlobal((int)size);
      if (!GetTokenInformation(token,25,buffer,size,out size)) return "UNKNOWN";
      IntPtr sid=Marshal.ReadIntPtr(buffer); // TOKEN_MANDATORY_LABEL.Label.Sid
      if (sid==IntPtr.Zero) return "UNKNOWN";
      IntPtr countPtr=GetSidSubAuthorityCount(sid);
      if (countPtr==IntPtr.Zero) return "UNKNOWN";
      int count=Marshal.ReadByte(countPtr);
      if (count<=0 || count>15) return "UNKNOWN";
      IntPtr ridPtr=GetSidSubAuthority(sid,(uint)(count-1));
      if (ridPtr==IntPtr.Zero) return "UNKNOWN";
      int rid=Marshal.ReadInt32(ridPtr);
      if (rid>=0x3000 && rid<0x4000) return "HIGH";
      if (rid>=0x2000 && rid<0x3000) return "MEDIUM";
      return "OTHER";
    } catch { return "UNKNOWN"; }
    finally {
      if (buffer!=IntPtr.Zero) Marshal.FreeHGlobal(buffer);
      if (token!=IntPtr.Zero) CloseHandle(token);
      if (process!=IntPtr.Zero) CloseHandle(process);
    }
  }
}
'@
  # A fresh CI-only profile. No debugging argument is requested.
  $env:WEBVIEW2_USER_DATA_FOLDER = Join-Path $Project 'isolated-probe-webview'
  $changedUdf = $true
  $proc = Start-Process -FilePath $exe -ArgumentList '--project-authoring' -WorkingDirectory $env:RUNNER_TEMP -PassThru
  if ($proc.HasExited -or -not $proc.Path -or [IO.Path]::GetFullPath($proc.Path) -ine [IO.Path]::GetFullPath($exe)) { throw 'process identity' }
  $report.integrity = [ReadOnlyHostIntegrity]::Read($proc.Id)
  $versionText = [IO.File]::ReadAllText((Join-Path $Project 'workflow_studio/version.py'))
  if ($versionText -notmatch '(?m)^__version__ = "([0-9]+\.[0-9]+\.[0-9]+-dev)"\s*$') { throw 'core version' }
  $title = 'Zgy Workflow Studio · 项目 ' + $Matches[1]
  $clock = [Diagnostics.Stopwatch]::StartNew()
  # Observe the normal project window; no CDP or renderer inspection.
  while ($clock.Elapsed.TotalSeconds -lt 20) {
    $proc.Refresh()
    if ($proc.HasExited) { break }
    if ($proc.MainWindowTitle -ceq $title) {
      $report.exactProjectWindow = $true
      try {
        $view = Get-OwnedWebViews $proc
        if ($view.count -gt 0) {
          $report.ownedWebViews = $view.count
          $report.runtimeMajor = $view.major
          break
        }
      } catch {} # startup churn or access failure is not runtime evidence
    }
    Start-Sleep -Milliseconds 400
  }
} catch {
  # No exception text, paths, token details, process IDs or argv in logs.
  $report.status = 'UNKNOWN'
} finally {
  if ($null -ne $proc) {
    try {
      $proc.Refresh()
      if (-not $proc.HasExited -and $proc.CloseMainWindow() -and $proc.WaitForExit(12000) -and $proc.ExitCode -eq 0) {
        $report.normalClose = $true
      }
    } catch {}
    try {
      if (-not $proc.HasExited) { $proc.Kill($true); $null=$proc.WaitForExit(6000) }
    } catch {}
    $proc.Dispose()
  }
  if ($changedUdf) { Remove-Item Env:WEBVIEW2_USER_DATA_FOLDER -ErrorAction SilentlyContinue }
  try {
    if ($before -and $exe -and $dist) {
      $report.fixedPEUnchanged = ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $expectedPE)
      $report.resourcesUnchanged = ((Tree-Hash $dist) -ceq $before)
    }
  } catch {}
  if (-not ($report.normalClose -and $report.exactProjectWindow -and $report.fixedPEUnchanged -and $report.resourcesUnchanged)) {
    $report.integrity='UNKNOWN'; $report.runtimeMajor='UNKNOWN'; $report.ownedWebViews=0
  }
  if ($report.integrity -in @('HIGH','MEDIUM','OTHER') -and $report.runtimeMajor -is [int]) {
    $report.status='OBSERVED'
    if ($report.integrity -eq 'HIGH' -and $report.runtimeMajor -ge 150) { $report.interpretation='High-integrity and Runtime >=150 conditions observed on this runner; historical blocked run is not proven.' }
    else { $report.interpretation='Conditions differ or are incomplete; historical blocked run is not proven.' }
  }
  $json = ConvertTo-Json -InputObject $report -Compress
  if ($canWrite) {
    try { [IO.File]::WriteAllText((Join-Path $Output 'integrity.json'),$json) } catch {}
  }
  Write-Output ('Fixed-shell read-only environment probe: '+$json)
}
