param(
  [string]$InstallDir = 'D:\mcai-mcp',
  [string]$PackageZip = ''
)

$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
if (-not $PackageZip) { $PackageZip = Join-Path $here 'mcai-mcp_v2.3.1.zip' }

Write-Host '== 1/5 检查 Node.js ==' -ForegroundColor Cyan
$nodeExe = (Get-Command node -ErrorAction SilentlyContinue).Source
if (-not $nodeExe) { throw '未找到 node：请先安装 Node.js 22.13 或更高版本 https://nodejs.org' }
$nodeVer = (& $nodeExe -v).Trim().TrimStart('v')
$major = [int]($nodeVer.Split('.')[0])
$minor = [int]($nodeVer.Split('.')[1])
Write-Host ("Node {0}  ({1})" -f $nodeVer, $nodeExe)
if ($major -lt 22 -or ($major -eq 22 -and $minor -lt 5)) { throw ("Node 版本过低：需要 >= 22.5，当前 " + $nodeVer) }
$sqliteFlag = ''
if ($major -eq 22 -and $minor -lt 13) {
  $sqliteFlag = '--experimental-sqlite '
  Write-Host '提示：Node 22.5-22.12 需要 --experimental-sqlite，已自动加入启动行。' -ForegroundColor Yellow
}

Write-Host '== 2/5 检查数据包 ==' -ForegroundColor Cyan
if (-not (Test-Path -LiteralPath $PackageZip)) {
  throw ("找不到数据包：{0}`n请把 mcai-mcp_v2.3.1.zip 放到本脚本同目录，或用 -PackageZip 指定。" -f $PackageZip)
}
$zipMB = [math]::Round((Get-Item -LiteralPath $PackageZip).Length / 1MB, 1)
Write-Host ("数据包 {0}  ({1} MB)" -f $PackageZip, $zipMB)

Write-Host '== 3/5 解压 ==' -ForegroundColor Cyan
if (Test-Path -LiteralPath $InstallDir) {
  $existing = @(Get-ChildItem -LiteralPath $InstallDir -Force -ErrorAction SilentlyContinue)
  if ($existing.Count -gt 0) {
    $bakName = (Split-Path -Leaf $InstallDir) + '.bak_' + (Get-Date -Format 'yyyyMMdd_HHmmss')
    Write-Host ("目标目录已有内容，先改名为 {0}" -f $bakName) -ForegroundColor Yellow
    Rename-Item -LiteralPath $InstallDir -NewName $bakName
  }
}
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::ExtractToDirectory($PackageZip, $InstallDir)
$pkgDir = Join-Path $InstallDir 'node_modules\mc-ai-coding-assistant-tool'
for ($depth = 0; $depth -lt 3 -and -not (Test-Path -LiteralPath $pkgDir); $depth++) {
  $subDirs = @(Get-ChildItem -LiteralPath $InstallDir -Directory -Force -ErrorAction SilentlyContinue)
  if ($subDirs.Count -ne 1) { break }
  $only = $subDirs[0].FullName
  Get-ChildItem -LiteralPath $only -Force | Move-Item -Destination $InstallDir -Force
  Remove-Item -LiteralPath $only -Recurse -Force
}
if (-not (Test-Path -LiteralPath $pkgDir)) { throw ("解压后结构不对：缺 " + $pkgDir) }
Write-Host ("解压完成：{0}" -f $InstallDir)

Write-Host '== 4/5 改写启动脚本 ==' -ForegroundColor Cyan
$entryFile = Join-Path $pkgDir 'dist\index.js'
$dataDir = Join-Path $pkgDir 'data'
$communityDir = Join-Path $pkgDir 'community_knowledge'
if (-not (Test-Path -LiteralPath $entryFile)) { throw ("缺入口文件：" + $entryFile) }
$cmdLines = @(
  '@echo off',
  'chcp 65001 >nul',
  ('set "MC_SKILL_DATA=' + $dataDir + '"'),
  ('set "MC_SKILL_COMMUNITY=' + $communityDir + '"'),
  ('"' + $nodeExe + '" ' + $sqliteFlag + '"' + $entryFile + '" %*')
)
$cmdPath = Join-Path $InstallDir 'run-mcp.cmd'
Set-Content -LiteralPath $cmdPath -Value ($cmdLines -join "`r`n") -Encoding OEM
Write-Host ("已写入 " + $cmdPath)

Write-Host '== 5/5 自检 ==' -ForegroundColor Cyan
& $nodeExe --check $entryFile
if ($LASTEXITCODE -ne 0) { throw '入口脚本语法检查失败' }
$verCount = 0
if (Test-Path -LiteralPath $dataDir) { $verCount = @(Get-ChildItem -LiteralPath $dataDir -Directory).Count }
$communityState = '缺失'
if (Test-Path -LiteralPath $communityDir) { $communityState = '在位' }
Write-Host ("入口语法 OK；data 版本目录 {0} 个；community_knowledge {1}" -f $verCount, $communityState)

$cfg = @{
  mcpServers = @{
    'mcai-mcp' = @{ command = 'cmd'; args = @('/c', $cmdPath) }
  }
} | ConvertTo-Json -Depth 6

Write-Host ''
Write-Host '== 安装完成，把下面这段粘进宿主配置 ==' -ForegroundColor Green
Write-Host $cfg
Write-Host ''
Write-Host '下一步：让 AI 调 detect_mod_project -> diagnose_data_paths -> activate_platform_pack(--hosts=all)。' -ForegroundColor Green
Write-Host '详细说明见同目录 说明.md。'
