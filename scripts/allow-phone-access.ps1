#requires -Version 5.1
<#
为智游中国手机端放行电脑后端的局域网 5000 端口。
需管理员权限；脚本会请求一次 UAC 提权，只在“本地子网”范围放行，
不会将端口暴露给互联网。
#>
$ErrorActionPreference = 'Stop'
$ruleName = '智游中国后端 5000 (局域网)'

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $isAdmin) {
    Write-Host '需要管理员权限放行手机访问，请在接下来弹出的系统窗口点击“是”。'
    try {
        $scriptPath = $PSCommandPath
        $arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $scriptPath + '"'))
        Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $arguments
        exit 0
    } catch {
        Write-Host '未获得管理员授权，手机将无法通过 WiFi 访问电脑后端。'
        Write-Host $_.Exception.Message
        exit 1
    }
}

try {
    $existing = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
    if ($existing) {
        Enable-NetFirewallRule -DisplayName $ruleName | Out-Null
        Write-Host '已在本地子网放行 TCP 5000（规则已存在，已确保启用）。'
    } else {
        New-NetFirewallRule `
            -DisplayName $ruleName `
            -Direction Inbound `
            -Action Allow `
            -Protocol TCP `
            -LocalPort 5000 `
            -RemoteAddress LocalSubnet `
            -Profile Any | Out-Null
        Write-Host '已放行电脑本地子网的 TCP 5000，手机现在可以连接后端。'
    }
    Write-Host '下一步：保持电脑上的“启动智游中国”运行，手机和电脑连接同一 WiFi 后打开智游中国 APP。'
} catch {
    Write-Host '添加防火墙规则失败，请确认系统防火墙服务正常。'
    Write-Host $_.Exception.Message
    exit 1
}

Read-Host '按回车键关闭'
