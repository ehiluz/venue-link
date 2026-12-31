# Venue Link

把 Dell Venue 8 7840 通过一根 USB 线接到 Intel Mac，作为扩展显示器或多指触控板。菜单栏切换模式，断线后回到平板原有应用。

[下载 2.8.1](https://github.com/ehiluz/venue-link/releases/download/v2.8.1/Venue-Link-2.8.1.zip) · [安装与恢复](INSTALL.md) · [副屏设置](scripts/venue-usb/) · [Touch 手势表](scripts/venue-usb/pad/) · [更新记录](CHANGELOG.md)

## 快速恢复

在本仓库的 **Releases → v2.8.1** 下载 **Venue-Link-2.8.1.zip**。开盖，结束当前会话，退出菜单。通过 USB 连接并授权平板后，双击 Install.command 选择两端安装。首次准备依赖需要联网，选 4 可把依赖缓存为离线副本。已有一端时可用 Android 或 macOS 分包。

这是个人设备配置，目标是 Android 5.1 x86 与 macOS 26。使用中保持 USB 调试授权。安装时需要本人确认屏幕录制和辅助功能权限。无需安装阅读桌面。

## 副屏

- OpenDisplay 1.37.1 两端通过本机转发连接，视频目标为 1856 × 1160，最高 60 fps。支持自适应帧率、三档工作区和独立鼠标通道。
- 菜单栏可调亮度、记住屏幕排列、切换息屏待机并诊断连接。退出后尽量恢复平板原有亮度和方向。
- 合盖且副屏为唯一显示器时，持续断线 10 秒可触发 Mac 休眠。开关默认开启。升级与维护时先开盖。

## Venue Touch

| 横屏触控板和 Touch Bar | 手势与拖移设置 |
| --- | --- |
| ![触控板](docs/normal.png) | ![指针设置](docs/settings.png) |

Android 1.8 为已部署的候选版，配合 Mac 接收端 1.7。支持滚动、缩放、拖移和多指切换桌面。部分动画依赖非公开系统接口，系统升级可能影响效果。真人辨识和完整交互回归仍待完成。

## 开发

Android 端使用 JDK 17、Gradle 8.9、SDK 35 和 Build Tools 35.0.0。Mac 构建需要 Swift 编译器、AppKit 和命令行开发工具。设置 JAVA_HOME 和 ANDROID_HOME 后执行以下命令。构建脚本仅在 dist/mac 中生成文件。

~~~sh
./gradlew :touchpad:testDebugUnitTest :touchpad:assembleDebug
(cd scripts/venue-usb && python3 -B -m unittest discover)
bash installer/build-mac.sh
~~~

安装包使用 org.venuereader.pad 和原设备签名。自建版本的签名不同，请勿覆盖日常设备上的原应用。组包说明见 [installer](installer/)。
