import SwiftUI

struct TabletReading: Equatable {
    var percent: Int?
    var temperature: Double?
    var usb: Bool?
    var charge: Int?
    var health: Int?
    var screen: String?
    var time: Date

    init?(_ raw: String, time: Date = Date()) {
        var fields = [String:String]()
        for line in raw.split(whereSeparator: \.isNewline) {
            let pair = line.split(separator:":",maxSplits:1)
            if pair.count == 2 {
                fields[pair[0].trimmingCharacters(in:.whitespaces)] = pair[1].trimmingCharacters(in:.whitespaces)
            }
        }
        self.time = time
        if fields["present"] != "false" {
            if let value = fields["level"].flatMap(Int.init),
               let scale = fields["scale"].flatMap(Int.init), scale > 0, value >= 0, value <= scale {
                percent = Int((100 * Double(value) / Double(scale)).rounded())
            }
            if let temp = fields["temperature"].flatMap(Int.init), (-500...1200).contains(temp) {
                temperature = Double(temp)/10
            }
            charge = fields["status"].flatMap(Int.init)
            health = fields["health"].flatMap(Int.init)
        }
        usb = fields["USB powered"].flatMap(Bool.init)
        screen = ["state=ON":"亮屏","state=OFF":"息屏","state=DOZE":"待机",
                  "state=DOZE_SUSPEND":"待机"][fields["Display Power"] ?? ""]
        if percent == nil && temperature == nil && screen == nil && charge == nil { return nil }
    }

    var level: String { percent.map { "\($0)%" } ?? "电量未知" }
    var degrees: String { temperature.map { String(format:"%.1f °C",$0) } ?? "温度未知" }
    var power: String {
        switch charge {
        case 2: return usb == true ? "USB 充电中" : "充电中"
        case 3: return usb == true ? "接电仍放电" : "放电中"
        case 4: return "未充电"
        case 5: return "已充满"
        default: return usb == true ? "USB 供电" : "供电未知"
        }
    }
    var warning: String? {
        switch health {
        case 3: return "系统报告电池过热"
        case 4,5,6: return "系统报告电池异常"
        case 7: return "系统报告电池温度过低"
        default: break
        }
        if let percent, percent <= 20, charge != 2 && charge != 5 { return "电量偏低" }
        return nil
    }
    var batteryIcon: String {
        if charge == 2 { return "battery.100percent.bolt" }
        guard let percent else { return "battery.0percent" }
        return "battery.\(((percent+12)/25)*25)percent"
    }
    var summary: String { [level,power,degrees,screen].compactMap { $0 }.joined(separator:" · ") }

    static func transport(_ devices:String, serial:String) -> String? {
        for line in devices.split(whereSeparator:\.isNewline) {
            let parts = line.split(whereSeparator:\.isWhitespace)
            guard parts.count > 2, parts[0] == serial, parts[1] == "device",
                  parts.contains("model:Venue_8_7840"), parts.contains(where: { $0.hasPrefix("usb:") }),
                  let field = parts.first(where: { $0.hasPrefix("transport_id:") }),
                  let id = UInt32(field.dropFirst("transport_id:".count)), id > 0 else { continue }
            return String(id)
        }
        return nil
    }

    private static func adb(_ args: [String]) -> String? {
        let process = Process()
        let pipe = Pipe()
        process.executableURL = base.appendingPathComponent("adb")
        process.arguments = args
        process.standardOutput = pipe
        process.standardError = FileHandle.nullDevice
        do { try process.run() } catch { return nil }
        let timeout = DispatchWorkItem { if process.isRunning { process.terminate() } }
        DispatchQueue.global().asyncAfter(deadline:.now()+3,execute:timeout)
        defer { timeout.cancel() }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        return process.terminationStatus == 0 ? String(data:data,encoding:.utf8) : nil
    }

    private static func pairedTransport() -> String? {
        guard let serial = try? String(contentsOf:base.appendingPathComponent("device-id"),
                    encoding:.utf8).trimmingCharacters(in:.whitespacesAndNewlines), !serial.isEmpty,
              let devices = adb(["devices","-l"]) else { return nil }
        return transport(devices,serial:serial)
    }

    static func read() -> Self? {
        guard let id = pairedTransport(),
              let result = adb(["-t",id,"shell","dumpsys battery; dumpsys power | grep '^Display Power:'"])
        else { return nil }
        return Self(result)
    }
}

struct DisplayBrightness: Equatable {
    let owner: String
    let percent: Int

    init?(_ sample: String) {
        let lines = sample.split(whereSeparator: \.isNewline)
        guard lines.count == 2 else { return nil }
        let prefix = "mScreenBrightnessSetting="
        let setting = lines[1].trimmingCharacters(in:.whitespaces)
        guard lines[0].count == 16,
              lines[0].allSatisfy({ "0123456789abcdef".contains($0) }),
              setting.hasPrefix(prefix), let raw = Int(setting.dropFirst(prefix.count)),
              (1...255).contains(raw) else { return nil }
        owner = String(lines[0])
        percent = max(4, (raw * 100 + 127) / 255)
    }

    static func raw(_ percent: Int) -> Int? {
        (4...100).contains(percent) ? (percent * 255 + 50) / 100 : nil
    }
}

extension TabletReading {
    // A USB transport id can be recycled. Recheck pairing on every operation
    // and bind each drag to the active display session sampled on menu open.
    private static func brightnessShell(_ command: String) -> String? {
        guard !FileManager.default.fileExists(atPath:base.appendingPathComponent("request").path),
              let id = pairedTransport() else { return nil }
        let check = """
        cd /data/local/tmp/venueusb || exit 1
        [ ! -f stop ] && read owner rest <active && read worker <brightness.ready && [ "$worker" = "$owner" ] || exit 1
        """
        return adb(["-t",id,"shell",check+"\n"+command])?.trimmingCharacters(in:.whitespacesAndNewlines)
    }

    static func brightness() -> DisplayBrightness? {
        let sample = brightnessShell("echo $owner; dumpsys power | grep 'mScreenBrightnessSetting='")
        return sample.flatMap(DisplayBrightness.init)
    }

    static func setBrightness(_ percent: Int, session: DisplayBrightness) -> Bool {
        guard let raw = DisplayBrightness.raw(percent) else { return false }
        let nonce = String(format:"%016llx",UInt64.random(in:0...UInt64.max))
        let result = brightnessShell("""
        [ "$owner" = "\(session.owner)" ] || exit 1
        umask 077
        echo "$owner \(nonce) \(raw)" >light.\(nonce) && mv light.\(nonce) brightness.request || exit 1
        i=0
        while [ "$i" -lt 40 ] && [ ! -f stop ]; do
            if [ -s brightness.reply ] && read tag level <brightness.reply && [ "$tag" = "\(nonce)" ]; then
                echo "$level"
                exit
            fi
            i=$((i+1))
            sleep 0.03
        done
        """)
        return result == String(raw)
    }
}

// OpenDisplay writes an Android stats line about every five seconds. Read only
// the tail while controls are visible. Ignore other transports and stale data.
struct VideoReading: Decodable, Equatable {
    let platform: String
    let transport: String
    let fps: Double
    let offsetKnown: Bool?
    let e2e50: Double?
    var summary: String {
        if fps == 0 { return "画面静止" }
        var text = String(format:"%.0f fps",fps)
        if offsetKnown == true, let latency = e2e50, latency >= 0 {
            text += String(format:" · 视频延迟 %.0f ms",latency)
        }
        return text
    }
    static func parse(_ text: String, now:Date) -> Self? {
        let day = Calendar.current.startOfDay(for:now)
        for line in text.split(whereSeparator:\.isNewline).reversed() {
            guard line.hasPrefix("["), let split = line.range(of:"] PHONE-STATS "),
                  let end = line.range(of:" | ",range:split.upperBound..<line.endIndex),
                  let reading = try? JSONDecoder().decode(Self.self,
                    from:Data(line[split.upperBound..<end.lowerBound].utf8)),
                  reading.transport == "USB", reading.platform == "android", reading.fps >= 0 else { continue }
            let parts = line[line.index(after:line.startIndex)..<split.lowerBound].split(separator:":")
            guard parts.count == 3, let h = Int(parts[0]), let m = Int(parts[1]),
                  let s = Double(parts[2]), (0..<24).contains(h), (0..<60).contains(m),
                  s >= 0, s < 60 else { return nil }
            let seconds = Double(h*3600 + m*60) + s
            var age = now.timeIntervalSince(day) - seconds
            if age < -86380 { age += 86400 }
            return (-1...15).contains(age) ? reading : nil
        }
        return nil
    }
    static func read(now:Date = Date()) -> Self? {
        let url = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/OpenDisplay/opendisplay.log")
        guard let modified = try? url.resourceValues(forKeys:[.contentModificationDateKey]).contentModificationDate,
              (-1...15).contains(now.timeIntervalSince(modified)),
              let file = try? FileHandle(forReadingFrom:url) else { return nil }
        defer { try? file.close() }
        guard let size = try? file.seekToEnd() else { return nil }
        do {
            try file.seek(toOffset:size > 16384 ? size-16384 : 0)
            return parse(String(decoding:try file.read(upToCount:16384) ?? Data(),as:UTF8.self),now:now)
        } catch { return nil }
    }
}

@MainActor
final class TabletMonitor: ObservableObject {
    enum Session { case display, pad, reading, standby, resuming }
    @Published private(set) var reading: TabletReading?
    @Published private(set) var video: VideoReading?
    @Published private(set) var loading = false
    @Published private(set) var session: Session?
    var onChange: (() -> Void)?
    private var generation = 0
    private var sampling: Timer?
    private var live: Timer?
    private var menuOpen = false
    private var panelOpen = false
    private var attempted: Date?
    private let fetch: @Sendable () -> TabletReading?

    init(fetch:@escaping @Sendable () -> TabletReading? = { TabletReading.read() }) {
        self.fetch = fetch
    }

    static func mode(_ state: MenuState) -> Session? {
        if state.recovering || state.status.contains("已断开") { return nil }
        if state.resuming { return .resuming }
        if state.standby { return .standby }
        if state.screen { return .display }
        if state.pad { return .pad }
        if state.status.contains("阅读") { return .reading }
        return nil
    }

    func update(_ state: MenuState, reset: Bool = false) {
        let next = Self.mode(state)
        guard next != session || reset else { return }
        generation += 1
        session = next
        reading = nil
        video = nil
        attempted = nil
        sampling?.invalidate()
        sampling = nil
        if session != nil {
            refresh()
            let timer = Timer(timeInterval:30,repeats:true) { [weak self] _ in
                MainActor.assumeIsolated { self?.refresh() }
            }
            timer.tolerance = 3
            RunLoop.main.add(timer,forMode:.common)
            sampling = timer
        }
        watchVideo()
    }

    func refresh() {
        guard session != nil, !loading else { return }
        loading = true
        let start = generation
        attempted = Date()
        let work = fetch
        DispatchQueue.global(qos:.utility).async {
            let value = work()
            DispatchQueue.main.async { [weak self] in
                guard let self else { return }
                self.loading = false
                if start != self.generation {
                    self.refresh()
                    return
                }
                self.reading = value
                self.onChange?()
            }
        }
    }

    func visible(menu: Bool? = nil, panel: Bool? = nil) {
        if let menu { menuOpen = menu }
        if let panel { panelOpen = panel }
        if menuOpen || panelOpen, let attempted, Date().timeIntervalSince(attempted) > 30 {
            reading = nil
            refresh()
        }
        watchVideo()
    }

    private func watchVideo() {
        live?.invalidate()
        live = nil
        guard session == .display, menuOpen || panelOpen else { video = nil; return }
        video = VideoReading.read()
        let timer = Timer(timeInterval:5,repeats:true) { [weak self] _ in
            MainActor.assumeIsolated { self?.video = VideoReading.read() }
        }
        RunLoop.main.add(timer,forMode:.common)
        live = timer
    }

    var placeholder: String {
        if session == nil { return "等待平板连接" }
        return loading ? "正在读取平板状态…" : "暂时无法读取平板状态"
    }
}

struct TabletStrip: View {
    @ObservedObject var monitor: TabletMonitor
    var compact = false

    var body: some View {
        VStack(alignment:.leading,spacing:compact ? 4 : 8) {
            if let data = monitor.reading {
                HStack(spacing:compact ? 8 : 16) {
                    Label(data.level,systemImage:data.batteryIcon)
                        .fontWeight(.semibold)
                        .foregroundStyle(data.warning != nil ? Color.orange :
                            (data.charge == 2 || data.charge == 5 ? Color.green : Color.primary))
                    Text(data.power)
                    Label(data.degrees,systemImage:"thermometer.medium")
                        .help("电池温度")
                    if let screen = data.screen {
                        Label(screen,systemImage:"ipad.landscape")
                    }
                    Spacer(minLength:0)
                }.monospacedDigit()
                HStack(spacing:5) {
                    if let warning = data.warning {
                        Label(warning,systemImage:"exclamationmark.triangle.fill").foregroundStyle(.orange)
                    } else if monitor.session == .resuming {
                        Text("正在恢复副屏画面…")
                    } else if monitor.session == .standby {
                        Text("视频传输已暂停")
                    } else if monitor.session == .display {
                        Text(monitor.video?.summary ?? "等待视频统计")
                    } else {
                        Text(monitor.session == .pad ? "触控板模式" : "阅读模式")
                    }
                    Spacer(minLength:0)
                    Text(data.time,format:.dateTime.hour().minute().second()).monospacedDigit()
                }.foregroundStyle(.secondary).font(.caption)
            } else {
                Text(monitor.placeholder).foregroundStyle(.secondary)
            }
        }.font(compact ? .caption : .callout)
    }
}

struct TabletPanel: View {
    @ObservedObject var monitor: TabletMonitor
    var body: some View {
        HStack(spacing:16) {
            TabletStrip(monitor:monitor)
            Spacer(minLength:0)
            Button(action:monitor.refresh) {
                Image(systemName:"arrow.clockwise").frame(width:20,height:20)
            }.buttonStyle(.borderless).help("刷新平板状态")
                .accessibilityLabel("刷新平板状态").disabled(monitor.loading || monitor.session == nil)
        }.padding(.horizontal,14).frame(height:62)
            .background(Color.secondary.opacity(0.065),in:RoundedRectangle(cornerRadius:12))
    }
}
