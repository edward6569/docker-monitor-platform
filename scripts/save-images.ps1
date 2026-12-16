# 生成测试镜像离线包到仓库 images/ 目录（模拟主机挂载为 /images，主机 1 从 /mnt/d/... 读取）
#   用法：在仓库根目录 .\scripts\save-images.ps1 [-Force]
#   前提：docker compose up -d 已运行（借用 host-2 内层 Docker 导出，它本来就有这些镜像）
#   -Force：已有离线包也重新导出（例如想更新到新版镜像时，先在 host-2 里 docker pull）
param([switch]$Force)

$Images = @("nginx:alpine", "redis:alpine")   # 与 sim-host/entrypoint.sh、install-agent-wsl.sh 中的测试容器一致
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force images | Out-Null

foreach ($img in $Images) {
    $file = ($img -replace '[/:]', '_') + ".tar.gz"
    $path = Join-Path images $file
    if ((Test-Path $path) -and -not $Force) {
        "跳过 $img（$path 已存在，加 -Force 重新导出）"
        continue
    }
    # 内层没有就先拉（走模拟主机配置的加速站，ensure-image 带超时重试）
    docker compose exec -T host-2 sh -c "IMAGE_BUNDLE_DIR=/nonexistent ensure-image $img"
    if ($LASTEXITCODE -ne 0) { throw "host-2 里获取 $img 失败" }
    # 在容器里直接写到挂载的 /images，避免 PowerShell 管道处理二进制数据
    docker compose exec -T host-2 sh -c "docker save $img | gzip -1 > /images/$file.tmp && mv /images/$file.tmp /images/$file"
    if ($LASTEXITCODE -ne 0) { throw "导出 $img 失败" }
    "已导出 $img → $path（{0:N1} MB）" -f ((Get-Item $path).Length / 1MB)
}
