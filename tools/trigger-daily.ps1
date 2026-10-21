# 外部定时器：在北京时间 08:30 通过 GitHub API 立即触发日报工作流。
# 背景：GitHub Actions 自带的 schedule 在免费/私有仓库可能延迟数小时，这个脚本用于「准时触发」。
# daily.yml 内部用 --only-if-missed 防重复：如果当天已经成功跑过（GitHub 定时先触发），
# 这里再触发也只会打印"已运行过，跳过"，不会重复推送。
#
# 手工运行：pwsh -NoProfile -File tools/trigger-daily.ps1
# 定时运行：见 README「外部定时器」一节（Windows 任务计划 / cron-job.org）

$ErrorActionPreference = "Stop"
$repo = "wianger/arxiv-digest"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$outputDir = Join-Path (Split-Path -Parent $scriptDir) "output"
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
$logFile = Join-Path $outputDir "trigger.log"

function Write-Log([string]$message) {
    "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $message" |
        Out-File -Append -Encoding utf8 -Path $logFile
}

try {
    $gh = "C:\Scoop\shims\gh.exe"
    if (-not (Test-Path $gh)) {
        $gh = (Get-Command gh -ErrorAction Stop).Source
    }
    $result = & $gh workflow run daily.yml --repo $repo 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "gh 退出码 $LASTEXITCODE：$result"
    }
    Write-Log "OK dispatched daily.yml ($repo)"
} catch {
    Write-Log "ERROR: $($_.Exception.Message)"
    exit 1
}
