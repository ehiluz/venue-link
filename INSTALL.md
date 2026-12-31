# Venue Link 安装与恢复

目标为 Intel Mac（已验证环境为 macOS 26）和 Dell Venue 8 7840（Android 5.1、API 22、x86）。请使用支持数据传输的 USB 线。Venue Reader 可独立安装。

## 首次安装

1. 下载并解压 Venue-Link-2.8.1.zip。公开包会在首次准备时下载固定版本的第三方依赖并校验，文件和来源见 dependencies.lock。使用前请阅读 [Android SDK 条款](https://developer.android.com/studio/terms)。
2. 开盖并确认内屏为主屏，结束副屏和触控板。通过菜单退出 Venue Link。平板开启 USB 调试，解锁并确认 Mac 授权。只连接一台 Venue。首次配对会在本地保存设备标识。
3. 双击 Install.command，选 1 安装两端。选 2 仅安装平板，选 3 仅安装 Mac 并配对。分端包只执行对应安装。Mac 需要能写入 /Applications。安装器不会清除现有配对或强制降级。已有其他版本 OpenDisplay 时请先核对。
4. Mac 在隐私与安全性中允许 OpenDisplay 录制屏幕，允许 Venue Touch 使用辅助功能。重新签名后可能需要重新授权。Mac 应用为本地临时签名，未经 Apple 公证。请先核对发行校验值与来源，再按 macOS 提示确认。不要关闭系统安全检查。
5. 重新接线，确认副屏显示画面。用菜单切换为触控板，测试移动和滚动。拔线后确认平板回到原应用。Touch 在 Android 没有启动器图标，由 Mac 启动。

## 离线恢复与排查

完整包选 4 或执行下列命令，首次准备后请保存含 cache 的整个目录。选 5 检查连接。运行时使用本地安装的 ADB 和 Python，无需保留解压目录。

~~~sh
./Install.command --prepare
OFFLINE=1 ./Install.command --prepare
~~~

- USB 插入后默认启动副屏。合盖且平板为唯一显示器时持续拔线可能触发休眠。可在菜单关闭此功能。维护前请先开盖。
- Mac 控制器和偏好位于 ~/Library/Application Support/VenueUSB，升级前的组件保存在其中的 previous.* 目录。保留 display.json、rate 和 disconnect-sleep 可迁移布局、帧率及断连休眠偏好。重新安装后按需恢复这三个文件。避免复制会话票据和设备标识。
- 出现异常请先使用「连接诊断」和「一键修复」。日志位于 ~/Library/Logs/VenueUSB.log。更换 Mac 或重置平板后通常要重新授权。
- 停用时先结束活动模式，退出菜单并关闭菜单登录项。执行下列命令停止当前用户的服务，并把启动项移到运行目录。确认停用后可在应用程序中移除 Venue Link、Venue Touch，并按需在平板设置中卸载 Venue Touch。OpenDisplay 为独立应用。卸载平板应用会丢失私有偏好。

~~~sh
launchctl bootout "gui/$UID/local.venueusb.autodisplay"
mv "$HOME/Library/LaunchAgents/local.venueusb.autodisplay.plist" "$HOME/Library/Application Support/VenueUSB/"
~~~

安装器从 [OpenDisplay 1.37.1](https://github.com/peetzweg/opendisplay/releases/tag/v1.37.1) 获取两端程序，从 [Python Build Standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215) 获取 Intel Mac Python 3.12.16。使用前请查看各自的许可。
