<#
  孤狼工坊 · 一键安装脚本  v1.2
  配套说明：AI-INSTALL.md
  设计原则：能自动做的全做；需要 GUI / 管理员 / 登录的步骤留给用户，并给出原话。
  重复执行安全：已装的跳过，不覆盖用户已有技能以外的文件。
#>
[CmdletBinding()]
param(
    [string]$InstallDir = "$env:USERPROFILE\孤狼工坊",
    [string]$PackageZip = "",
    [string]$SkillTarget = "",
    [string]$ProjectRoot = "",
    [switch]$WithMcai,
    [string]$McaiZip = "",
    [string]$McaiInstallDir = "",
    [switch]$SkipConceptBox,
    [switch]$SkipBlockbench,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$script:okCount = 0
$script:failCount = 0
$script:warnCount = 0

function Say {
    param([string]$Msg, [string]$Level = '..')
    switch ($Level) {
        'ok'   { Write-Host "[OK] $Msg" -ForegroundColor Green;  $script:okCount++ }
        'warn' { Write-Host "[!]  $Msg" -ForegroundColor Yellow; $script:warnCount++ }
        'err'  { Write-Host "[X]  $Msg" -ForegroundColor Red;    $script:failCount++ }
        'step' { Write-Host "`n=== $Msg ===" -ForegroundColor Cyan }
        default{ Write-Host "[..] $Msg" }
    }
}

function Invoke-Step {
    param([string]$Desc, [scriptblock]$Action)
    Say $Desc
    if ($DryRun) { Say "  (DryRun 跳过执行)" ; return }
    try { & $Action }
    catch { Say "$Desc -> 失败：$($_.Exception.Message)" 'err' }
}

function Test-DiskSpace {
    param([string]$Path, [int]$NeedGB)
    try {
        $root = [System.IO.Path]::GetPathRoot($Path)
        if (-not $root) { return }
        $drive = $root.TrimEnd('\').TrimEnd(':')
        if (-not $drive) { return }
        $d = Get-PSDrive -Name $drive -ErrorAction Stop
        if ($null -ne $d.Free -and $d.Free -lt ($NeedGB * 1GB)) {
            Say ("{0} 盘剩余 {1:N1} GB，低于建议的 {2} GB" -f $drive, ($d.Free / 1GB), $NeedGB) 'warn'
        }
    } catch { return }
}

function Get-PackageRoot {
    # 1) 脚本就在仓库/解包目录里
    if ($PSScriptRoot -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'skills'))) {
        return $PSScriptRoot
    }
    # 2) 指定了 zip
    $zip = $PackageZip
    # 3) 从 Release 下载主包
    if (-not $zip) {
        if (-not (Test-Path -LiteralPath $InstallDir)) { if (-not $DryRun) { New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null } }
        $zip = Join-Path $InstallDir 'gulang-workshop_v1.2.zip'
        if (-not (Test-Path -LiteralPath $zip)) {
            $url = 'https://github.com/xie2582029488/gulang-workshop/releases/download/v1.2/gulang-workshop_v1.2.zip'
            Say "下载主包（369 MB）：$url"
            if ($DryRun) { Say "  (DryRun 跳过下载)" ; return (Join-Path $InstallDir 'pkg') }
            $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
            if ($curl) {
                & curl.exe -L --ssl-no-revoke --retry 3 --retry-delay 3 -o $zip $url
                if ($LASTEXITCODE -ne 0) { throw "curl 下载失败，退出码 $LASTEXITCODE" }
            } else {
                Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
            }
            Say "下载完成：$zip" 'ok'
        }
    }
    if (-not (Test-Path -LiteralPath $zip)) { throw "找不到主包：$zip" }
    $expandTo = Join-Path $InstallDir 'pkg'
    if ($DryRun) { return $expandTo }
    if (-not (Test-Path -LiteralPath $expandTo)) { New-Item -ItemType Directory -Path $expandTo -Force | Out-Null }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    Say "解压主包（约 1 分钟）"
    [System.IO.Compression.ZipFile]::ExtractToDirectory($zip, $expandTo)
    $inner = Join-Path $expandTo '孤狼工坊'
    if (Test-Path -LiteralPath (Join-Path $inner 'AGENTS.md')) { return $inner }
    return $expandTo
}

function Install-ConceptBox {
    param([string]$Src)
    $installed = Join-Path $env:LOCALAPPDATA 'Programs\ConceptBox\ConceptBox.exe'
    if (Test-Path -LiteralPath $installed) { Say "概念魔盒已安装：$installed" 'ok'; return }
    $exe = Get-ChildItem -LiteralPath (Join-Path $Src 'software\概念魔盒') -Filter '*.exe' -File -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $exe) { Say "包内没有概念魔盒安装包，跳过（可后补）" 'warn'; return }
    Say "静默安装概念魔盒：$($exe.Name)"
    if ($DryRun) { return }
    Start-Process -FilePath $exe.FullName -ArgumentList '/S' -Wait
    if (Test-Path -LiteralPath $installed) { Say "概念魔盒安装成功" 'ok' }
    else { Say "静默安装后没找到主程序；请让用户双击安装包手动装一次" 'warn' }
}

function Install-Blockbench {
    param([string]$Src)
    $srcBb = Join-Path $Src 'software\Blockbench'
    if (-not (Test-Path -LiteralPath (Join-Path $srcBb 'Blockbench.exe'))) { Say "包内没有 Blockbench，跳过" 'warn'; return }
    $target = if (Test-Path -LiteralPath 'D:\') { 'D:\Blockbench' } else { Join-Path $InstallDir 'Blockbench' }
    Say "复制 Blockbench 到 $target（约 330 MB）"
    if ($DryRun) { return }
    if (-not (Test-Path -LiteralPath $target)) { New-Item -ItemType Directory -Path $target -Force | Out-Null }
    robocopy $srcBb $target /E /NFL /NDL /NJH /NJS /R:1 /W:1 | Out-Null
    if ($LASTEXITCODE -ge 8) { Say "robocopy 返回码 $LASTEXITCODE，复制可能不完整" 'warn' } else { Say "Blockbench 已就位" 'ok' }
    $pluginDst = Join-Path $env:APPDATA 'Blockbench\plugins'
    if (-not (Test-Path -LiteralPath $pluginDst)) { New-Item -ItemType Directory -Path $pluginDst -Force | Out-Null }
    Copy-Item -Path (Join-Path $target 'plugins\*') -Destination $pluginDst -Force
    Say "Blockbench 插件已复制到 $pluginDst（MCP / GeckoLib / GLTF 等）" 'ok'
}

function Install-Mcai {
    param([string]$Src)
    if (-not $WithMcai) { Say "未指定 -WithMcai，跳过模组助手 MCP（需要时补跑）"; return }
    $script = Join-Path $Src 'software\MC-AI模组助手MCP\install-mcai-mcp.ps1'
    if (-not (Test-Path -LiteralPath $script)) { $script = Join-Path $Src 'mcp\mcai-mcp\install-mcai-mcp.ps1' }
    if (-not (Test-Path -LiteralPath $script)) { Say "找不到 install-mcai-mcp.ps1，跳过" 'warn'; return }
    $zip = $McaiZip
    if (-not $zip) {
        foreach ($c in @((Join-Path $Src 'mcai-mcp_v2.3.1.zip'), (Join-Path (Split-Path -Parent $Src) 'mcai-mcp_v2.3.1.zip'), (Join-Path $InstallDir 'mcai-mcp_v2.3.1.zip'))) {
            if (Test-Path -LiteralPath $c) { $zip = $c; break }
        }
    }
    if (-not $zip) {
        $dest = Join-Path $InstallDir 'mcai-mcp_v2.3.1.zip'
        Say "下载模组助手数据包（1.68 GB，按 1 MB/s 约 30 分钟）"
        if (-not $DryRun) {
            $url = 'https://github.com/xie2582029488/gulang-workshop/releases/download/v1.2/mcai-mcp_v2.3.1.zip'
            $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
            if ($curl) { & curl.exe -L --ssl-no-revoke --retry 3 -o $dest $url; if ($LASTEXITCODE -ne 0) { throw "curl 下载失败：$LASTEXITCODE" } }
            else { Invoke-WebRequest -Uri $url -OutFile $dest -UseBasicParsing }
        }
        $zip = $dest
    }
    $node = Get-Command node -ErrorAction SilentlyContinue
    if (-not $node) { Say "未装 Node.js（要求 >= 22.5）；先让用户装 https://nodejs.org 再补跑" 'warn'; return }
    $v = (& node -v) -replace '^v',''
    Say "Node 版本：$v"
    if ([version]$v -lt [version]'22.5.0') { Say "Node 低于 22.5，跳过模组助手；请用户升级后补跑" 'warn'; return }
    if (-not $McaiInstallDir) { $McaiInstallDir = if (Test-Path -LiteralPath 'D:\') { 'D:\mcai-mcp' } else { Join-Path $InstallDir 'mcai-mcp' } }
    Say "安装模组助手到 $McaiInstallDir（解压后约 3.1 GB）"
    if ($DryRun) { return }
    & powershell -ExecutionPolicy Bypass -File $script -InstallDir $McaiInstallDir -PackageZip $zip
    if (Test-Path -LiteralPath (Join-Path $McaiInstallDir 'node_modules\mc-ai-coding-assistant-tool\dist\index.js')) { Say "模组助手 MCP 已就位" 'ok' } else { Say "模组助手解压后未找到入口文件，请看脚本输出" 'warn' }
}

function Install-Skills {
    param([string]$Src)
    $srcSkills = Join-Path $Src 'skills'
    if (-not (Test-Path -LiteralPath $srcSkills)) { Say "包内没有 skills 目录" 'err'; return }
    $targets = @()
    if ($SkillTarget) { $targets += $SkillTarget }
    else {
        $doubao = Join-Path $env:LOCALAPPDATA 'Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills'
        if (Test-Path -LiteralPath (Split-Path -Parent $doubao)) { $targets += $doubao }
        $claude = Join-Path $env:USERPROFILE '.claude\skills'
        if (Test-Path -LiteralPath (Split-Path -Parent $claude)) { $targets += $claude }
        if ($targets.Count -eq 0) { $targets += (Join-Path $InstallDir 'skills') }
    }
    foreach ($dst in $targets) {
        Say "安装技能到 $dst"
        if ($DryRun) { continue }
        if (-not (Test-Path -LiteralPath $dst)) { New-Item -ItemType Directory -Path $dst -Force | Out-Null }
        Get-ChildItem -LiteralPath $srcSkills -Directory | ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $dst -Recurse -Force
        }
        $n = (Get-ChildItem -LiteralPath $dst -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md') }).Count
        Say "技能目录现有 $n 个带 SKILL.md 的技能" 'ok'
    }
}

function Place-Agents {
    param([string]$Src)
    $agents = Join-Path $Src 'AGENTS.md'
    if (-not (Test-Path -LiteralPath $agents)) { $agents = Join-Path $Src 'docs\AGENTS.md' }
    if (-not (Test-Path -LiteralPath $agents)) { Say "包内没有 AGENTS.md" 'err'; return }
    if ($ProjectRoot) {
        Say "把 AGENTS.md 落到工程根：$ProjectRoot"
        if ($DryRun) { return }
        if (-not (Test-Path -LiteralPath $ProjectRoot)) { New-Item -ItemType Directory -Path $ProjectRoot -Force | Out-Null }
        Copy-Item -LiteralPath $agents -Destination (Join-Path $ProjectRoot 'AGENTS.md') -Force
        Say "AGENTS.md 已就位（记得填第一节定档表）" 'ok'
    } else {
        Say "未指定 -ProjectRoot：AGENTS.md 留在 $InstallDir，请让 AI 复制到用户模组工程根" 'warn'
    }
}

function Write-McpConfig {
    param([string]$Src)
    $token = ''
    $tokenFile = Join-Path $env:APPDATA '概念魔盒\.cb-mcp-token'
    if (Test-Path -LiteralPath $tokenFile) { $token = (Get-Content -LiteralPath $tokenFile -Raw).Trim() }
    $mcaiDir = if ($McaiInstallDir) { $McaiInstallDir } elseif (Test-Path -LiteralPath 'D:\mcai-mcp') { 'D:\mcai-mcp' } else { Join-Path $InstallDir 'mcai-mcp' }
    $servers = [ordered]@{}
    $servers['conceptbox'] = [ordered]@{
        type = 'http'
        url  = if ($token) { "http://127.0.0.1:38743/mcp?token=$token" } else { 'http://127.0.0.1:38743/mcp?token=<启动概念魔盒后读 %APPDATA%\概念魔盒\.cb-mcp-token>' }
    }
    $servers['blockbench'] = [ordered]@{ type = 'http'; url = 'http://localhost:3000/bb-mcp' }
    $servers['mcai-mcp'] = [ordered]@{ command = 'cmd'; args = @('/c', (Join-Path $mcaiDir 'run-mcp.cmd')) }
    $obj = [ordered]@{ mcpServers = $servers }
    $json = $obj | ConvertTo-Json -Depth 6
    $out = Join-Path $InstallDir 'mcp-config.generated.json'
    Say "生成 MCP 配置：$out"
    if ($DryRun) { return }
    [System.IO.File]::WriteAllText($out, $json, (New-Object System.Text.UTF8Encoding($false)))
    Say "令牌读取：" + ($(if ($token) { "已读到 $($token.Length) 位" } else { '未读到（先启动一次概念魔盒）' })) 'ok'
    Write-Host $json -ForegroundColor DarkGray
}

function Invoke-Checks {
    param([string]$Src)
    Say "自检" 'step'
    $installed = Join-Path $env:LOCALAPPDATA 'Programs\ConceptBox\ConceptBox.exe'
    if (Test-Path -LiteralPath $installed) { Say "概念魔盒主程序在位" 'ok' } else { Say "概念魔盒未装（或装到非默认路径），需用户确认安装根" 'warn' }
    $tokenFile = Join-Path $env:APPDATA '概念魔盒\.cb-mcp-token'
    if (Test-Path -LiteralPath $tokenFile) {
        $len = ((Get-Content -LiteralPath $tokenFile -Raw).Trim()).Length
        if ($len -ge 32) { Say "MCP 令牌可读（$len 位）" 'ok' } else { Say "令牌长度异常（$len 位）" 'warn' }
    } else { Say "还没有令牌：概念魔盒需首次启动一次" 'warn' }
    try {
        $h = Invoke-RestMethod 'http://127.0.0.1:38742/health' -TimeoutSec 5
        if ($h) { Say "控制桥 38742 正常" 'ok' }
    } catch { Say "控制桥 38742 未响应（概念魔盒没启动时属正常）" 'warn' }
    $node = Get-Command node -ErrorAction SilentlyContinue
    if ($node) { Say ("Node " + (& node -v)) 'ok' } else { Say "未装 Node（仅模组助手需要）" 'warn' }
    Say ("自检结束：通过 {0}，警告 {1}，失败 {2}" -f $script:okCount, $script:warnCount, $script:failCount)
}

# ---------- 主流程 ----------
Write-Host "孤狼工坊 · 一键安装 v1.2" -ForegroundColor White
Write-Host "目标目录：$InstallDir" -ForegroundColor DarkGray
if ($DryRun) { Write-Host "DryRun：只打印计划，不写盘" -ForegroundColor Yellow }

Say "第 0 步 · 环境检查" 'step'
Say ("系统：{0} / {1}" -f [Environment]::OSVersion.VersionString, $env:PROCESSOR_ARCHITECTURE)
if (-not (Test-Path -LiteralPath $InstallDir)) { if (-not $DryRun) { New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null } }
Test-DiskSpace -Path (Join-Path $InstallDir 'x') -NeedGB 6

Say "第 1 步 · 准备主包" 'step'
$src = Get-PackageRoot
Say "包根：$src" 'ok'

if (-not $SkipConceptBox) { Say "第 2 步 · 概念魔盒" 'step'; Install-ConceptBox -Src $src }
if (-not $SkipBlockbench) { Say "第 3 步 · Blockbench" 'step'; Install-Blockbench -Src $src }
Say "第 4 步 · MC AI 模组助手 MCP" 'step'; Install-Mcai -Src $src
Say "第 5 步 · 技能" 'step'; Install-Skills -Src $src
Say "第 6 步 · AGENTS.md" 'step'; Place-Agents -Src $src
Say "第 7 步 · MCP 配置" 'step'; Write-McpConfig -Src $src

if (-not $DryRun) { Invoke-Checks -Src $src }

Write-Host "`n--- 接下来交给用户的三件事 ---" -ForegroundColor Cyan
Write-Host "1. 启动一次概念魔盒（开始菜单 → ConceptBox），等 10-20 秒，令牌才会生成。"
Write-Host "2. 打开 Blockbench → 文件/插件 里启用 MCP Server → 菜单 MCP → Start Server。"
Write-Host "3. 把 mcp-config.generated.json 的内容合并进宿主客户端配置，然后完全退出重开客户端。"
Write-Host "`n宿主配置位置：Claude Desktop=%APPDATA%\Claude\claude_desktop_config.json；Cursor=设置→MCP；"
Write-Host "Qoder/豆包/Cherry Studio＝各自的 MCP/连接器面板粘贴同一段 JSON。"
Write-Host "`n装完核对：conceptbox_status / get_capabilities / detect_mod_project 三个工具能返回数据。"
if ($script:failCount -gt 0) { Write-Host "有 $script:failCount 项失败，按上面的提示修完再跑一次（已装的会自动跳过）。" -ForegroundColor Yellow }
