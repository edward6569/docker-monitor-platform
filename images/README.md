# 测试镜像离线包

模拟主机（host-2、host-3）和主机 1 起测试容器时，优先从这里加载镜像，找不到才联网拉取。
公共加速站不稳定，曾出现一个镜像拉了 9 分钟还没完的情况；有了离线包，首次启动只要几秒，断网也能演示。

- 生成或更新：在仓库根目录运行 `.\scripts\save-images.ps1`，需先 `docker compose up -d`
- 文件名：镜像名把 `/` 和 `:` 换成 `_`，再加 `.tar.gz`，例如 `redis:alpine` → `redis_alpine.tar.gz`
- 体积较大，不提交到 git（见 `.gitignore`）
