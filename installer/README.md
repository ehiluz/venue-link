# 组包与校验

manifest.json 记录测试过的 APK 摘要及证书指纹。dependencies.lock 每行记录用途、文件名、SHA-256、上游 HTTPS 地址。生成新版本前用 Android Build Tools 的 apksigner 核对证书和 API 22 签名，再更新清单、版本号及安装脚本。Link 先运行 build-mac.sh。组包前移走旧的 dist/public 目录。

~~~sh
python3 installer/package.py /path/to/signed.apk
(cd dist/public && shasum -a 256 -c SHA256SUMS)
~~~

如需同时生成本机离线包，在组包时追加 --offline-cache /path/to/cache，使用完整安装器选项 4 生成的缓存。只有 dist/public 内容用于公开发布。dist/private 仅供个人备份。目录均由 Git 忽略。

在解压后的完整安装包中运行 OFFLINE=1 ./Install.command --prepare 可验证离线依赖。检查文件和识别设备不会安装 APK。实际部署前备份数据。校验和用于检测损坏，下载时也应确认来源。
