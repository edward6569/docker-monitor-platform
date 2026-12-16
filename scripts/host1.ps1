# 主机 1（WSL2 Ubuntu）按需启停
#   .\scripts\host1.ps1 start   后台启动 Ubuntu 并保持运行，Agent 随 systemd 自动接入
#   .\scripts\host1.ps1 stop    关闭 Ubuntu（Agent 离线，释放内存），不影响 Docker Desktop 里的其他服务
#   .\scripts\host1.ps1 status  查看 Ubuntu 和 Agent 状态
# 背景：WSL 在没有 wsl.exe 进程连着时会自动停止发行版，所以 start 用一个隐藏的
#       "sleep infinity" 进程把 Ubuntu 撑住；stop 时 wsl --terminate 会连同它一起结束。
param([ValidateSet("start", "stop", "status")][string]$Action = "status")

$Distro = "Ubuntu"
$env:WSL_UTF8 = "1"   # 让 wsl.exe 输出 UTF-8，避免中文乱码

function Test-Running {
    # wsl -l --running 只列出正在运行的发行版
    return [bool](wsl.exe -l --running -q 2>$null | Where-Object { $_.Trim() -eq $Distro })
}

switch ($Action) {
    "start" {
        if (-not (Test-Running)) {
            Start-Process wsl.exe -ArgumentList "-d", $Distro, "--exec", "sleep", "infinity" -WindowStyle Hidden
            Start-Sleep -Seconds 5
        }
        wsl.exe -d $Distro -- systemctl is-active dmon-agent 2>$null | ForEach-Object { "Agent 状态：$_" }
        "主机 1 已启动；用完执行 .\scripts\host1.ps1 stop"
    }
    "stop" {
        wsl.exe --terminate $Distro 2>$null | Out-Null
        "主机 1 已关闭（后端约 30 秒内判定离线）"
    }
    "status" {
        if (Test-Running) {
            wsl.exe -d $Distro -- systemctl is-active dmon-agent 2>$null | ForEach-Object { "Ubuntu 运行中，Agent 状态：$_" }
        } else {
            "Ubuntu 未运行（主机 1 离线）"
        }
    }
}
