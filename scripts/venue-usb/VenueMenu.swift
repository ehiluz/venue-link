import SwiftUI
import AppKit
import IOKit

@MainActor
final class VenueController: ObservableObject {
    let monitor = TabletMonitor()
    @Published private(set) var busy = false
    @Published private(set) var standby = false
    @Published private(set) var preferences = Preferences.load()
    private static let sleepFile = base.appendingPathComponent("disconnect-sleep")
    @Published private(set) var disconnectSleep = readSleep()

    private static func readSleep() -> Bool {
        do {
            let text = try String(contentsOf:sleepFile,encoding:.utf8)
            return text.trimmingCharacters(in:.whitespacesAndNewlines) == "1"
        } catch CocoaError.fileReadNoSuchFile { return true }
        catch { return false }
    }

    func setDisconnectSleep(_ enabled:Bool) {
        do {
            try (enabled ? "1" : "0").write(to:Self.sleepFile,atomically:true,encoding:.utf8)
            disconnectSleep = enabled
        } catch {
            let alert = NSAlert(error:error)
            alert.messageText = "无法保存合盖断连休眠设置"
            alert.runModal()
        }
    }

    var changed: (() -> Void)?
    var problem = ""
    private var lastStatus = ""
    private var watcher: DispatchSourceFileSystemObject?

    init() {
        // The controller replaces state and preferences atomically. Watch the
        // directory instead of polling USB or holding the old file descriptors.
        let fd = open(base.path, O_EVTONLY | O_CLOEXEC)
        guard fd >= 0 else { return }
        let source = DispatchSource.makeFileSystemObjectSource(fileDescriptor:fd,
            eventMask:[.write, .rename], queue:.main)
        source.setEventHandler { [weak self] in self?.refresh() }
        source.setCancelHandler { close(fd) }
        watcher = source
        source.resume()
    }

    func refresh() {
        let sleep = Self.readSleep()
        if sleep != disconnectSleep { disconnectSleep = sleep }
        let saved = Preferences.load()
        if saved != preferences { preferences = saved }
        changed?()
    }

    func snapshot() -> MenuState {
        let screens = NSScreen.screens
        let display = screens.contains { $0.localizedName.contains("OpenDisplay") &&
            $0.localizedName.contains("127.0.0.1:9100") }
        let laptop = screens.contains { screen in
            guard let id = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? CGDirectDisplayID
                else { return false }
            return CGDisplayIsBuiltin(id) == 1
        }
        let root = IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("IOPMrootDomain"))
        var lid: Bool?
        if root != 0 {
            lid = IORegistryEntryCreateCFProperty(root,"AppleClamshellState" as CFString,
                    kCFAllocatorDefault,0)?.takeRetainedValue() as? Bool
            IOObjectRelease(root)
        }
        let status = (try? String(contentsOf:base.appendingPathComponent("state"),encoding:.utf8)) ?? ""
        if status != lastStatus {
            problem = ""
            lastStatus = status
        }
        let pad = !display && FileManager.default.fileExists(atPath:base.appendingPathComponent("pad-session").path)
        let pending = busy || FileManager.default.fileExists(atPath:base.appendingPathComponent("request").path)
        let state = MenuState(status:status,screen:display,pad:pad,lidOpen:lid == false,
                         internalScreen:laptop,screenCount:screens.count,pending:pending,problem:problem)
        if state.standby != standby { standby = state.standby }
        return state
    }

    func run(_ args: [String], completion: ((String,Bool) -> Void)? = nil) {
        guard !snapshot().pending else {
            completion?("正在处理另一项操作，请稍后重试。",true)
            return
        }
        busy = true
        problem = ""
        changed?()
        DispatchQueue.global(qos:.userInitiated).async {
            let process = Process()
            let python = base.appendingPathComponent("python/bin/python3")
            process.executableURL = FileManager.default.isExecutableFile(atPath:python.path) ? python : URL(fileURLWithPath:"/usr/bin/python3")
            process.arguments = ["-B",base.appendingPathComponent("controller.py").path] + args
            let pipe = Pipe()
            process.standardOutput = pipe
            process.standardError = pipe
            let message: String
            let failed: Bool
            do {
                try process.run()
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                process.waitUntilExit()
                message = String(decoding:data,as:UTF8.self).trimmingCharacters(in:.whitespacesAndNewlines)
                failed = process.terminationStatus != 0
            } catch {
                message = "无法打开副屏控制器。"
                failed = true
            }
            DispatchQueue.main.async {
                self.busy = false
                if failed { self.problem = String(message.split(separator:"\n").last ?? "操作失败") }
                self.refresh()
                completion?(message,failed)
            }
        }
    }
}

private struct Header: View {
    let state: MenuState
    let prefs: Preferences
    @ObservedObject var monitor: TabletMonitor
    var detail: String {
        if state.detail == "已连接 USB 扩展副屏", state.screen,
           let mode = modes.first(where: { $0.id == prefs.profile }),
           let side = directions.first(where: { $0.id == prefs.side }) {
            return "\(mode.title)  ·  \(mode.dimensions)  ·  \(side.title)"
        }
        return state.detail
    }
    var body: some View {
        VStack(spacing:0) {
            connection
            if monitor.session != nil {
                TabletStrip(monitor:monitor,compact:true)
                    .frame(width:260,height:40,alignment:.leading)
                    .padding(.bottom,6)
            }
            if state.screen && !state.standby && !state.recovering, let link = try? String(contentsOf:base.appendingPathComponent("link"),encoding:.utf8) {
                Text(link).font(.caption).foregroundStyle(.secondary)
                    .frame(width:260,alignment:.leading).padding(.bottom,8)
            }
        }.frame(width:292)
    }
    private var connection: some View {
        HStack(spacing:9) {
            Image(nsImage:NSApp.applicationIconImage).resizable().frame(width:42,height:42)
            VStack(alignment:.leading,spacing:4) {
                HStack(spacing:6) {
                    Text("Venue 8").font(.headline)
                    Circle().fill(state.pending || !state.problem.isEmpty || state.recovering ?
                        Color.orange : (state.screen || state.pad ? Color.green : Color.secondary))
                        .frame(width:7,height:7)
                    Text(state.headline).font(.callout)
                }
                Text(detail).font(.caption).foregroundStyle(.secondary).lineLimit(2)
            }
            Spacer(minLength:0)
        }.padding(.horizontal,12).frame(width:282,height:64)
    }
}

// Draw the track and knob together. On macOS 26 the separate glass knob
// can stay at the old position when a menu updates during event tracking.
@MainActor
final class BacklightSlider: NSSlider {
    override func draw(_ dirtyRect: NSRect) {
        let track = NSRect(x:2,y:bounds.midY-3,width:bounds.width-4,height:6)
        let fraction = (doubleValue-minValue)/(maxValue-minValue)
        let x = track.minX + 9 + (track.width-18)*fraction
        let rail = NSBezierPath(roundedRect:track,xRadius:3,yRadius:3)
        NSColor.quaternaryLabelColor.setFill()
        rail.fill()
        guard isEnabled else { return }
        NSColor.controlAccentColor.setFill()
        NSBezierPath(roundedRect:NSRect(x:track.minX,y:track.minY,width:x-track.minX,height:6),
                     xRadius:3,yRadius:3).fill()
        let knob = NSBezierPath(roundedRect:NSRect(x:x-10,y:bounds.midY-8,width:20,height:16),
                                xRadius:8,yRadius:8)
        NSGraphicsContext.saveGraphicsState()
        let shadow = NSShadow()
        shadow.shadowOffset = NSSize(width:0,height:-1)
        shadow.shadowBlurRadius = 2
        shadow.shadowColor = NSColor.black.withAlphaComponent(0.22)
        shadow.set()
        NSColor.white.setFill()
        knob.fill()
        NSGraphicsContext.restoreGraphicsState()
        NSColor.black.withAlphaComponent(0.12).setStroke()
        knob.lineWidth = 0.5
        knob.stroke()
    }
}

// Keep one native control alive across menu openings. A drag can generate
// many events while ADB is busy. Only the newest unsent value matters.
@MainActor
final class BrightnessRow: NSView {
    let slider = BacklightSlider(value:4,minValue:4,maxValue:100,target:nil,action:nil)
    let label = NSTextField(labelWithString:"")
    private var session: DisplayBrightness?
    private var queued: Int?
    private var writing = false
    private var generation = 0

    init() {
        super.init(frame:NSRect(x:0,y:0,width:292,height:53))
        let sun = NSImageView(frame:NSRect(x:16,y:28,width:16,height:16))
        sun.image = NSImage(systemSymbolName:"sun.max",accessibilityDescription:nil)
        let title = NSTextField(labelWithString:"副屏亮度")
        title.frame = NSRect(x:38,y:27,width:100,height:18)
        title.font = .menuFont(ofSize:13)
        label.frame = NSRect(x:140,y:27,width:136,height:18)
        label.alignment = .right
        label.font = .monospacedDigitSystemFont(ofSize:12,weight:.regular)
        label.textColor = .secondaryLabelColor
        slider.frame = NSRect(x:14,y:4,width:264,height:22)
        slider.target = self
        slider.action = #selector(adjust)
        slider.isContinuous = true
        slider.isEnabled = false
        slider.setAccessibilityLabel("副屏亮度")
        slider.toolTip = "调节 Venue 8 背光，结束副屏后恢复原亮度"
        for view in [sun,title,label,slider] { addSubview(view) }
    }
    required init?(coder:NSCoder) { fatalError() }

    func load() {
        guard !writing else { return }
        generation += 1
        let current = generation
        slider.isEnabled = false
        label.stringValue = "读取中…"
        DispatchQueue.global(qos:.userInitiated).async {
            let value = TabletReading.brightness()
            DispatchQueue.main.async { [weak self] in
                guard let self, current == self.generation else { return }
                self.session = value
                self.slider.isEnabled = value != nil
                guard let value else { self.label.stringValue = "暂时不可用"; return }
                self.show(value.percent)
            }
        }
    }

    private func show(_ percent: Int) {
        label.stringValue = "\(percent)%"
        slider.doubleValue = Double(percent)
        slider.needsDisplay = true
        slider.setAccessibilityValueDescription(label.stringValue)
    }

    @objc private func adjust() {
        guard slider.isEnabled, let session else { return }
        let percent = Int(slider.doubleValue.rounded())
        show(percent)
        queued = percent
        if !writing { flush(session) }
    }

    private func flush(_ session: DisplayBrightness) {
        guard let percent = queued else { return }
        queued = nil
        writing = true
        DispatchQueue.global(qos:.userInitiated).async {
            let ok = TabletReading.setBrightness(percent,session:session)
            DispatchQueue.main.async { [self] in
                writing = false
                if !ok {
                    queued = nil
                    slider.isEnabled = false
                    label.stringValue = "调节失败，请重开菜单"
                } else if let next = queued, next != percent {
                    flush(session)
                } else {
                    queued = nil
                }
            }
        }
    }
}

// Login is opt-in. LaunchServices opens the same bundle without showing the settings window.
struct MenuLogin {
    let label = "local.venueusb.menu"
    let directory: URL
    var file: URL { directory.appendingPathComponent(label + ".plist") }
    var enabled: Bool { FileManager.default.fileExists(atPath:file.path) }
    func set(_ on: Bool, bundle: URL) throws {
        if on {
            let plist: [String:Any] = [
                "Label":label, "RunAtLoad":true, "LimitLoadToSessionType":"Aqua",
                "ProgramArguments":["/usr/bin/open","-g",bundle.path,"--args","--menu-only"]
            ]
            let data = try PropertyListSerialization.data(fromPropertyList:plist,format:.xml,options:0)
            try FileManager.default.createDirectory(at:directory,withIntermediateDirectories:true)
            try data.write(to:file,options:.withoutOverwriting)
        } else if enabled {
            let data = try Data(contentsOf:file)
            guard let entry = try PropertyListSerialization.propertyList(from:data,format:nil) as? [String:Any],
                  entry["Label"] as? String == label else { throw CocoaError(.fileWriteNoPermission) }
            try FileManager.default.removeItem(at:file)
        }
    }
}

#if !MENU_TEST
@main
#endif
@MainActor
final class MenuApp: NSObject, NSApplicationDelegate, NSMenuDelegate, NSWindowDelegate {
    private let appName = "Venue Link"
    let controller = VenueController()
    let login = MenuLogin(directory:FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/LaunchAgents"))
    private var item: NSStatusItem!
    private var window: NSWindow?
    private let brightnessRow = BrightnessRow()
    private var lastState: MenuState?
    private var lastReading: TabletReading?

    static func main() {
        let app = NSApplication.shared
        let delegate = MenuApp()
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        item = NSStatusBar.system.statusItem(withLength:NSStatusItem.squareLength)
        item.autosaveName = "VenueUSB"
        let menu = NSMenu(title:appName)
        menu.autoenablesItems = false
        menu.delegate = self
        populate(menu,state:controller.snapshot(),prefs:controller.preferences)
        item.menu = menu
        controller.changed = { [weak self] in self?.updateIcon() }
        controller.monitor.onChange = { [weak self] in self?.updateIcon() }
        NotificationCenter.default.addObserver(self,selector:#selector(refresh),
            name:NSApplication.didChangeScreenParametersNotification,object:nil)
        NSWorkspace.shared.notificationCenter.addObserver(self,selector:#selector(wake),
            name:NSWorkspace.didWakeNotification,object:nil)
        updateIcon()
        if !CommandLine.arguments.contains("--menu-only") { showSettings() }
    }

    @objc private func refresh() { controller.refresh() }
    @objc private func wake() {
        controller.monitor.update(controller.snapshot(),reset:true)
        controller.refresh()
    }

    private func updateIcon() {
        let state = controller.snapshot()
        controller.monitor.update(state)
        let battery = controller.monitor.reading
        guard state != lastState || battery != lastReading else { return }
        lastState = state
        lastReading = battery
        let symbol = battery?.warning == nil || state.pending ? state.symbol : "exclamationmark.triangle"
        let image = NSImage(systemSymbolName:symbol,accessibilityDescription:appName) ??
            NSImage(systemSymbolName:"display",accessibilityDescription:appName)
        image?.isTemplate = true
        item.button?.image = image
        item.button?.setAccessibilityLabel(appName)
        item.button?.toolTip = [appName + " · Venue 8 · " + state.headline, state.detail, battery?.summary,
                                battery?.warning].compactMap { $0 }.joined(separator:"\n")
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        guard item != nil, item.menu?.highlightedItem == nil else { return false }
        showSettings()
        return true
    }

    @objc private func showSettings() {
        if window == nil {
            let panel = NSHostingController(rootView:Panel(controller:controller) { [weak self] in
                guard let self, let menu = self.item.menu, let view = self.window?.contentView else { return }
                menu.popUp(positioning:nil,at:NSPoint(x:view.bounds.width-220,
                    y:view.isFlipped ? 68 : view.bounds.height-68),in:view)
            })
            let sheet = NSWindow(contentViewController:panel)
            sheet.delegate = self
            sheet.title = appName
            sheet.styleMask = [.titled,.closable,.miniaturizable]
            sheet.isReleasedWhenClosed = false
            sheet.center()
            window = sheet
        }
        controller.refresh()
        NSApp.activate(ignoringOtherApps:true)
        if window?.isMiniaturized == true { window?.deminiaturize(nil) }
        window?.makeKeyAndOrderFront(nil)
        controller.monitor.visible(panel:true)
    }

    func windowWillClose(_ notification: Notification) { controller.monitor.visible(panel:false) }
    func windowDidMiniaturize(_ notification: Notification) { controller.monitor.visible(panel:false) }
    func windowDidDeminiaturize(_ notification: Notification) { controller.monitor.visible(panel:true) }
    func menuWillOpen(_ menu: NSMenu) {
        controller.monitor.visible(menu:true)
        if menu.items.contains(where:{ $0.view === brightnessRow }) { brightnessRow.load() }
    }
    func menuDidClose(_ menu: NSMenu) { controller.monitor.visible(menu:false) }

    @objc private func performItem(_ sender: NSMenuItem) {
        (sender.representedObject as? () -> Void)?()
    }

    @discardableResult
    private func add(_ menu:NSMenu, _ title:String, _ icon:String? = nil, enabled:Bool = true,
                     checked:Bool = false, action:(() -> Void)? = nil) -> NSMenuItem {
        let row = NSMenuItem(title:title,action:action == nil ? nil : #selector(performItem(_:)),keyEquivalent:"")
        row.target = self
        row.representedObject = action
        row.isEnabled = enabled
        row.state = checked ? .on : .off
        if let icon { row.image = NSImage(systemSymbolName:icon,accessibilityDescription:nil) }
        menu.addItem(row)
        return row
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        controller.refresh()
        populate(menu,state:controller.snapshot(),prefs:controller.preferences)
    }

    private func maintenance(_ command: String) {
        controller.run([command]) { result, failed in
            let alert = NSAlert()
            alert.messageText = command == "diagnose" ? "连接诊断" : "修复结果"
            alert.informativeText = String(result.prefix(450))
            alert.alertStyle = failed ? .warning : .informational
            alert.addButton(withTitle:"好")
            NSApp.activate(ignoringOtherApps:true)
            alert.runModal()
        }
    }

    func populate(_ menu: NSMenu, state: MenuState, prefs: Preferences) {
        menu.removeAllItems()
        let header = NSMenuItem()
        let view = NSHostingView(rootView:Header(state:state,prefs:prefs,monitor:controller.monitor))
        view.frame = NSRect(origin:.zero,size:view.fittingSize)
        header.view = view
        menu.addItem(header)
        if state.screen && !state.pending && !state.recovering && !state.standby {
            menu.addItem(.separator())
            let light = NSMenuItem()
            light.view = brightnessRow
            menu.addItem(light)
        }
        menu.addItem(.separator())
        if state.screen && !state.recovering && !state.resuming {
            let sleep = !state.standby
            add(menu,sleep ? "息屏待机" : "唤醒副屏",sleep ? "moon" : "sunrise",
                enabled:!state.pending && (sleep || state.status == "副屏息屏待机")) { [weak self] in
                self?.controller.run([sleep ? "sleep" : "wake"])
            }
        }
        if state.screen || state.pad {
            add(menu,state.pad ? "结束触控板" : "结束副屏","stop.circle",enabled:state.canEnd) { [weak self] in
                self?.controller.run([state.pad ? "pad-stop" : "stop"])
            }
        }
        if !state.screen || state.recovering {
            let title = state.pad ? "切换为副屏" : (state.screen ? "重新连接副屏" : "连接副屏")
            add(menu,title,"display.2",enabled:state.canSwitch) { [weak self] in self?.controller.run(["start"]) }
        }
        if !state.pad {
            add(menu,state.screen ? "切换为触控板" : "连接触控板","hand.tap",enabled:state.canSwitch) { [weak self] in
                self?.controller.run(["pad"])
            }
        }
        menu.addItem(.separator())
        let sizes = NSMenu()
        sizes.autoenablesItems = false
        for mode in modes {
            add(sizes,mode.title+"   "+mode.dimensions,checked:mode.id == prefs.profile) { [weak self] in
                var saved = Preferences.load()
                saved.profile = mode.id
                self?.controller.run(saved.arguments())
            }
        }
        add(menu,"工作区大小","arrow.up.left.and.arrow.down.right",enabled:state.canConfigure).submenu = sizes
        let position = NSMenu()
        position.autoenablesItems = false
        for side in directions {
            add(position,side.title,side.symbol,checked:side.id == prefs.side) { [weak self] in
                var saved = Preferences.load()
                saved.side = side.id
                saved.offset = 0
                self?.controller.run(saved.arguments())
            }
        }
        position.addItem(.separator())
        add(position,"记住 Mac 当前排列","pin",enabled:state.screen) { [weak self] in
            self?.controller.run(Preferences.load().arguments(current:true))
        }
        add(menu,"副屏位置","rectangle.2.swap",enabled:state.canConfigure).submenu = position
        let rates = NSMenu()
        rates.autoenablesItems = false
        let stored = try? String(contentsOf:base.appendingPathComponent("rate"),encoding:.utf8)
        let current = stored.flatMap { ["30","45","60"].contains($0) ? $0 : nil } ?? "auto"
        for (mode,title) in [("auto","智能调节（优先 60 fps）"),("60","最高 60 fps"),("45","最高 45 fps"),("30","最高 30 fps")] {
            add(rates,title,checked:mode == current) { [weak self] in
                self?.controller.run(["rate",mode])
            }
        }
        add(menu,"视频帧率","speedometer",enabled:state.canConfigure).submenu = rates
        menu.addItem(.separator())
        add(menu,"连接诊断…","stethoscope",enabled:!state.pending) { [weak self] in self?.maintenance("diagnose") }
        add(menu,"一键修复","wrench.and.screwdriver",enabled:state.canSwitch) { [weak self] in self?.maintenance("repair") }
        menu.addItem(.separator())
        add(menu,appName + " 设置…","slider.horizontal.3") { [weak self] in self?.showSettings() }.keyEquivalent = ","
        add(menu,"合盖断连自动休眠",checked:controller.disconnectSleep) { [weak self] in
            guard let controller = self?.controller else { return }
            controller.setDisconnectSleep(!controller.disconnectSleep)
        }.toolTip = "合盖且仅使用 Venue 时，拔线 10 秒后让 Mac 睡眠。重新接入或开盖可取消。"
        add(menu,"登录时显示菜单栏图标",checked:login.enabled) { [weak self] in
            guard let self else { return }
            do { try self.login.set(!self.login.enabled,bundle:Bundle.main.bundleURL) }
            catch { self.controller.problem = "无法更改登录设置" }
            self.updateIcon()
        }
        menu.addItem(.separator())
        add(menu,"退出 " + appName,"power",enabled:!controller.busy) { NSApp.terminate(nil) }.keyEquivalent = "q"
    }
}
