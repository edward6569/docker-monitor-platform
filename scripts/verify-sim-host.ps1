# 验证模拟主机：
#   ① host-2、host-3 各自能看到自己的 nginx 和 redis
#   ② 只在 host-2 跑 stress-ng 时，cgroup 算出的 CPU 使用率只有 host-2 上涨
# 用法：在仓库根目录执行 ./scripts/verify-sim-host.ps1（需先 docker compose up -d host-2 host-3）
$ErrorActionPreference = "Stop"
$hosts = "host-2", "host-3"
$sample = 10   # 每次 CPU 采样秒数

Write-Host "===== ① 各主机内层容器 =====" -ForegroundColor Cyan
$ok1 = $true
foreach ($h in $hosts) {
    Write-Host "--- $h ---"
    docker compose exec -T $h docker ps --format "{{.Names}}`t{{.Image}}`t{{.Status}}"
    # 每台主机必须同时有运行中的 nginx 和 redis
    $running = docker compose exec -T $h docker ps --filter status=running --format "{{.Names}}"
    foreach ($n in "nginx", "redis") {
        if ($running -notcontains $n) { Write-Host "  缺少运行中的 $n" -ForegroundColor Red; $ok1 = $false }
    }
}
if ($ok1) { Write-Host "结论①：通过 —— 每台主机都有自己的 nginx 和 redis" -ForegroundColor Green }
else      { Write-Host "结论①：未通过" -ForegroundColor Red }

# 用 Agent 自己的 CgroupCollector 计算 $sample 秒内的 CPU 使用率，两台主机并行采样
function Measure-Cpu {
    $py = "from agent.collectors.cgroup import CgroupCollector as C;import time;c=C();c.cpu_percent();time.sleep($sample);print(c.cpu_percent())"
    $jobs = foreach ($h in $hosts) {
        Start-Job -ArgumentList $h, $py, $PWD -ScriptBlock {
            param($h, $py, $dir)
            Set-Location $dir
            (docker compose exec -T $h /opt/agent-venv/bin/python -c $py).Trim()
        }
    }
    $result = [ordered]@{}
    for ($i = 0; $i -lt $hosts.Count; $i++) { $result[$hosts[$i]] = Receive-Job $jobs[$i] -Wait -AutoRemoveJob }
    return $result
}

Write-Host "`n===== ② CPU 隔离 =====" -ForegroundColor Cyan
Write-Host "空闲基线采样 ${sample}s..."
$idle = Measure-Cpu

Write-Host "在 host-2 启动 stress-ng --cpu 1，持续 $($sample + 5)s ..."
docker compose exec -T -d host-2 stress-ng --cpu 1 --timeout "$($sample + 5)s"
Start-Sleep 2
$busy = Measure-Cpu

Write-Host ""
"{0,-8} {1,12} {2,14}" -f "主机", "空闲 CPU%", "压测时 CPU%"
foreach ($h in $hosts) { "{0,-8} {1,12} {2,14}" -f $h, $idle[$h], $busy[$h] }

$ok = ([double]$busy["host-2"] - [double]$idle["host-2"] -gt 50) -and ([double]$busy["host-3"] - [double]$idle["host-3"] -lt 10)
if ($ok) { Write-Host "`n结论②：通过 —— 仅 host-2 CPU 上涨" -ForegroundColor Green }
else     { Write-Host "`n结论②：未通过，请检查上面的数据" -ForegroundColor Red }
