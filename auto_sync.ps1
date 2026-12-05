# Auto-sync this folder to GitHub (origin/main).
# Run by Windows Task Scheduler (task: ShoppingMallCrawler-GitHubSync) every 10 minutes and at logon.
# Does nothing when there are no local changes. Log: auto_sync.log (git-ignored).

$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
$git  = 'C:\Program Files\Git\cmd\git.exe'
$log  = Join-Path $repo 'auto_sync.log'
$maxBytes = 50MB          # GitHub rejects files over 100MB; stay well below

function Write-Log($msg) {
    $line = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
    Add-Content -Path $log -Value $line -Encoding UTF8
}

function Invoke-Git {
    # git writes progress to stderr; in PowerShell 5.1 that must not count as an error
    $ErrorActionPreference = 'Continue'
    $out = & $git -C $repo @args 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { throw "git $($args -join ' ') failed: $out" }
    return $out.Trim()
}

try {
    # keep the log small
    if ((Test-Path $log) -and (Get-Item $log).Length -gt 1MB) {
        Get-Content $log -Tail 500 | Set-Content $log -Encoding UTF8
    }

    $status = Invoke-Git status --porcelain
    if (-not $status) { exit 0 }                       # nothing changed

    # skip files that are too big for GitHub
    $big = Get-ChildItem -Path $repo -Recurse -File -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -notmatch '\\\.git\\' -and $_.Length -gt $maxBytes }
    foreach ($f in $big) {
        $rel = $f.FullName.Substring($repo.Length + 1)
        Write-Log "SKIP too large ($([math]::Round($f.Length/1MB,1))MB): $rel"
    }

    Invoke-Git add -A | Out-Null
    foreach ($f in $big) { & $git -C $repo reset -q -- $f.FullName 2>$null }

    $staged = Invoke-Git diff --cached --name-only
    if (-not $staged) { exit 0 }
    $files = @($staged -split "`r?`n" | Where-Object { $_ })
    $n = $files.Count
    $msg = "Auto-sync: {0} ({1} file(s))" -f (Get-Date -Format 'yyyy-MM-dd HH:mm'), $n
    Invoke-Git commit -q -m $msg | Out-Null

    # take in anything pushed from elsewhere, then push
    Invoke-Git pull -q --rebase --autostash origin main | Out-Null
    Invoke-Git push -q origin main | Out-Null
    Write-Log "PUSHED $n file(s): $($files -join ', ')"
}
catch {
    Write-Log "ERROR $($_.Exception.Message)"
    exit 1
}
