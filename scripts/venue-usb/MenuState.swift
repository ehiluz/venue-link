import Foundation

let base = FileManager.default.homeDirectoryForCurrentUser
    .appendingPathComponent("Library/Application Support/VenueUSB")

struct Preferences: Codable, Equatable {
    var profile = "clear"
    var side = "right"
    var offset = 0
    var refine = false

    func arguments(current: Bool = false) -> [String] {
        ["settings", profile, current ? "current" : side, String(offset), refine ? "1" : "0"]
    }

    static func load() -> Self {
        guard let data = try? Data(contentsOf: base.appendingPathComponent("display.json")),
              let saved = try? JSONDecoder().decode(Self.self, from: data),
              modes.contains(where: { $0.id == saved.profile }),
              directions.contains(where: { $0.id == saved.side }),
              (-8192...8192).contains(saved.offset) else { return Self() }
        return saved
    }
}

struct Mode: Identifiable {
    let id: String
    let title: String
    let dimensions: String
    let hint: String
    let size: CGFloat
}

let modes = [
    Mode(id:"clear", title:"高清", dimensions:"928 × 580", hint:"阅读与小字", size:25),
    Mode(id:"balanced", title:"均衡", dimensions:"1120 × 700", hint:"网页与文档", size:21),
    Mode(id:"dense", title:"高密度", dimensions:"1280 × 800", hint:"代码与多窗口", size:18)
]

let directions: [(id:String, title:String, symbol:String)] = [
    ("left","左侧","arrow.left"), ("right","右侧","arrow.right"),
    ("above","上方","arrow.up"), ("below","下方","arrow.down")
]

// The physical screen and touch session determine the mode. The last text
// message can be an error for an unrelated command, even while streaming.
struct MenuState: Equatable {
    var status: String
    var screen: Bool
    var pad: Bool
    var lidOpen: Bool
    var internalScreen: Bool
    var screenCount: Int
    var pending: Bool
    var problem = ""

    var resuming: Bool { screen && status == "副屏画面恢复中" }
    var standby: Bool { screen && ["副屏息屏待机","副屏等待解锁","正在唤醒副屏","副屏画面恢复中"].contains(status) }
    var guarded: Bool { !lidOpen || !internalScreen }
    var canConfigure: Bool { !pending && !standby && (!screen || (!guarded && screenCount == 2)) }
    var canSwitch: Bool { !pending && !guarded && !standby }
    var canEnd: Bool { !pending && (pad || (screen && !guarded)) }
    var recovering: Bool { !resuming && status.contains("恢复") && !status.contains("阅读") && !status.contains("内置屏") }
    var symbol: String {
        if pending { return "ellipsis.circle" }
        if !problem.isEmpty || recovering { return "exclamationmark.triangle" }
        if resuming { return "display.2" }
        if standby { return "moon.fill" }
        if pad { return "rectangle.and.hand.point.up.left" }
        return screen ? "display.2" : "display"
    }
    var headline: String {
        if pending { return "正在处理…" }
        if standby { return status }
        if screen && guarded { return "副屏保护中" }
        if pad { return "触控板已连接" }
        if recovering { return "检查副屏连接" }
        if screen { return "副屏已连接" }
        if status.contains("阅读") { return "阅读模式" }
        return "副屏未连接"
    }
    var detail: String {
        if !problem.isEmpty { return problem }
        if pending { return "请稍候，正在更新连接或显示设置" }
        if resuming { return "正在等待平板接收画面" }
        if standby {
            return status == "副屏等待解锁" ? "请在平板上解锁后继续" : "移动鼠标或按键盘唤醒平板"
        }
        if guarded && screen { return "请先开盖并确认内屏可用" }
        if screen && screenCount != 2 { return "多屏环境下暂停调整布局" }
        if !status.isEmpty { return status }
        return "请检查 USB 连接"
    }
}
