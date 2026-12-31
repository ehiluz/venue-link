import AppKit
import ApplicationServices

let base = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/VenueUSB")
let ticket = base.appendingPathComponent("pad-session")
func readTicket() -> String { (try? String(contentsOf: ticket, encoding: .utf8)) ?? "" }
func allowed() -> Bool { CGPreflightPostEventAccess() && AXIsProcessTrusted() }

/// NSScreen coordinates are not involved. Keep the initial Quartz cursor position
/// as the anchor through one two-finger gesture. See README for event format.
final class Magnify {
    static let supported = ProcessInfo.processInfo.operatingSystemVersion.majorVersion == 26
    private var anchor: CGPoint?
    private enum Phase: Int64 { case began=1, changed=2, ended=4, cancelled=8 }

    private func emit(_ phase:Phase, delta:Double=0) {
        guard let point=anchor, let e=CGEvent(source:nil),
              let gesture=CGEventType(rawValue:29), let subtype=CGEventField(rawValue:110),
              let stage=CGEventField(rawValue:132), let amount=CGEventField(rawValue:113) else { return }
        // Posting an old location to the HID tap warps a physical mouse back.
        // If another device took over, end instead of zooming a new target.
        let moved = pointerMoved(point,e.location)
        if moved { anchor=nil } else { e.location=point }
        e.type=gesture
        e.setIntegerValueField(subtype,value:8)
        e.setIntegerValueField(stage,value:(moved ? Phase.cancelled : phase).rawValue)
        e.setDoubleValueField(amount,value:moved ? 0 : delta)
        e.post(tap:.cghidEventTap)
    }
    func cancel() {
        if anchor != nil { emit(.cancelled); anchor=nil }
    }
    func accept(_ op:Int32,_ value:Int32) {
        guard Self.supported else { return }
        switch op {
        case 32:
            cancel()
            anchor=CGEvent(source:nil)?.location
            emit(.began)
        case 33 where anchor != nil:
            // Incremental scale factor minus one, in millionths. No easing after lift.
            if value != 0 { emit(.changed,delta:max(-0.35,min(0.5,Double(value)/1_000_000))) }
        case 34:
            emit(.ended)
            anchor=nil
        case 35: cancel()
        default: break
        }
    }
}

final class Input {
    private let src = CGEventSource(stateID: .combinedSessionState)
    private let spaces = SpaceSwipe()
    private let magnify = Magnify()
    private let pages = PageGestures()
    private var drag = false
    private var rx = 0.0, ry = 0.0
    private var clicks = ClickSequence()
    private var scrolling = false, momentum = false
    private var scrollOrigin: CGPoint?
    private var externalMove = false
    private var modifiers: CGEventFlags {
        CGEventSource.flagsState(.combinedSessionState)
            .intersection([.maskShift,.maskCommand,.maskAlternate,.maskControl])
    }
    private var location: CGPoint { CGEvent(source: nil)?.location ?? .zero }

    init() {
        src?.localEventsSuppressionInterval = 0
    }
    func mouse(_ type: CGEventType, _ p: CGPoint, right: Bool = false, clicks: Int64 = 1) {
        let event = CGEvent(mouseEventSource: src, mouseType: type, mouseCursorPosition: p,
                            mouseButton: right ? .right : .left)
        event?.flags = modifiers
        event?.setIntegerValueField(.mouseEventClickState, value: clicks)
        event?.post(tap: .cghidEventTap)
    }
    func move(_ x: Double, _ y: Double) {
        rx += x; ry += y
        let dx = rx.rounded(), dy = ry.rounded()
        rx -= dx; ry -= dy
        if dx == 0 && dy == 0 { return }
        let p = location
        var next = CGPoint(x:p.x+dx, y:p.y+dy)
        var count: UInt32 = 0
        CGGetDisplaysWithPoint(next, 0, nil, &count)
        if count == 0 {
            // Clamp at the desktop perimeter without warping to a different monitor.
            var d: CGDirectDisplayID = 0
            CGGetDisplaysWithPoint(p, 1, &d, &count)
            if count > 0 {
                let b = CGDisplayBounds(d)
                next.x = max(b.minX, min(b.maxX-1, next.x))
                next.y = max(b.minY, min(b.maxY-1, next.y))
            }
        }
        clicks.moved(to:p)
        clicks.moved(to:next)
        let e = CGEvent(mouseEventSource: src, mouseType: drag ? .leftMouseDragged : .mouseMoved,
                        mouseCursorPosition: next, mouseButton: .left)
        e?.flags = modifiers
        e?.setIntegerValueField(.mouseEventDeltaX, value: Int64(next.x-p.x))
        e?.setIntegerValueField(.mouseEventDeltaY, value: Int64(next.y-p.y))
        e?.post(tap: .cghidEventTap)
    }
    func wheel(_ x: Int32, _ y: Int32, _ phase: Int64, _ inertia: Int64) {
        let e = CGEvent(scrollWheelEvent2Source:src, units:.pixel, wheelCount:2,
                        wheel1:y, wheel2:x, wheel3:0)
        e?.setIntegerValueField(.scrollWheelEventIsContinuous, value:1)
        e?.setIntegerValueField(.scrollWheelEventScrollPhase, value:phase)
        e?.setIntegerValueField(.scrollWheelEventMomentumPhase, value:inertia)
        e?.post(tap:.cghidEventTap)
    }
    private func endWheel(cancel:Bool=false) {
        if scrolling { wheel(0,0,cancel ? 8:4,0); scrolling = false }
        pages.finish(cancel:cancel)
        if momentum { wheel(0,0,0,3); momentum = false }
        scrollOrigin=nil
    }
    func shutdown() {
        spaces.interrupt()
        release()
    }
    func release(cancel:Bool=true) {
        magnify.cancel()
        spaces.cancel()
        if drag { mouse(.leftMouseUp, location); drag = false }
        endWheel(cancel:cancel)
        externalMove=false
        rx = 0; ry = 0
    }
    func key(_ code: CGKeyCode, _ flags: CGEventFlags = []) {
        for down in [true,false] {
            let e = CGEvent(keyboardEventSource:src, virtualKey:code, keyDown:down)
            e?.flags = flags
            e?.post(tap:.cghidEventTap)
        }
    }
    func navigation(_ code: CGKeyCode) {
        // WindowServer matches Control + function-arrow before AppKit normalizes
        // arrow flags. Sending Control alone leaks the arrow to the front app.
        key(code, [.maskControl, .maskSecondaryFn, .maskNumericPad])
    }
    func media(_ code: Int) {
        for state in [0xa00,0xb00] {
            NSEvent.otherEvent(with:.systemDefined, location:.zero,
                modifierFlags:NSEvent.ModifierFlags(rawValue:UInt(state)), timestamp:0,
                windowNumber:0, context:nil, subtype:8, data1:(code << 16) | state,
                data2:-1)?.cgEvent?.post(tap:.cghidEventTap)
        }
    }
    // Only fixed actions cross the bridge. No text, paths or arbitrary key codes.
    func apply(_ op: Int32, _ a: Int32, _ b: Int32) {
        if op != 1 && op != 2 { clicks.reset() }
        if (32...35).contains(op) {
            magnify.accept(op,a)
            return
        }
        magnify.cancel()
        if (10...22).contains(op) { spaces.interrupt() }
        if op==6 || op==7 || op==36 {
            // Stop the stream on physical pointer motion. Don't deliver its
            // remaining deltas to the window now under the cursor. Op 5 resets it.
            if externalMove { return }
            let here=location
            if let start=scrollOrigin, pointerMoved(start,here) {
                endWheel(cancel:true)
                externalMove=true
                return
            }
            if scrollOrigin==nil { scrollOrigin=here }
        }
        switch op {
        case 23...27: spaces.accept(op,a,b)
        case 1: move(Double(a)/1000,Double(b)/1000)
        case 2:
            let p = location, now = ProcessInfo.processInfo.systemUptime, flags=modifiers
            let taps=clicks.click(at:p,flags:flags,now:now)
            mouse(.leftMouseDown,p,clicks:taps); mouse(.leftMouseUp,p,clicks:taps)
        case 3:
            let p = location
            mouse(.rightMouseDown,p,right:true); mouse(.rightMouseUp,p,right:true)
        case 4:
            if !drag { mouse(.leftMouseDown,location); drag = true }
        case 5: release(cancel:false)
        case 6,36:
            wheel(a,b,scrolling ? 2 : 1,0)
            if op==36 { pages.update(a,b) }
            scrolling = true
        case 37 where !scrolling && !drag: pages.smartMagnify()
        case 38 where !scrolling && !drag: ContextTap.perform()
        case 39: release()
        case 7:
            if scrolling { wheel(0,0,4,0); scrolling = false; pages.finish(cancel:false) }
            wheel(a,b,0,momentum ? 2 : 1); momentum = true
        case 8: key(24,.maskCommand)
        case 9: key(27,.maskCommand)
        case 10: key(53)
        case 11: navigation(123)
        case 12: navigation(124)
        case 13: navigation(126)
        case 14: navigation(125)
        case 15: key(21,[.maskCommand,.maskShift])
        case 16: media(7)
        case 17: media(1)
        case 18: media(0)
        case 19: media(16)
        case 20: media(3)
        case 21: media(2)
        case 22: key(49,.maskCommand)
        default: break
        }
    }
}

func serve(_ config:String, _ port:UInt16, _ mark:(String)->Void) {
    let fd = socket(AF_INET,SOCK_STREAM,0)
    guard fd >= 0 else { return }
    defer { close(fd) }
    var one: Int32 = 1
    setsockopt(fd,SOL_SOCKET,SO_NOSIGPIPE,&one,4)
    setsockopt(fd,IPPROTO_TCP,TCP_NODELAY,&one,4)
    var timeout = timeval(tv_sec:4,tv_usec:0)
    setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,socklen_t(MemoryLayout<timeval>.size))
    var addr = sockaddr_in()
    addr.sin_family = sa_family_t(AF_INET)
    addr.sin_port = port.bigEndian
    addr.sin_addr.s_addr = inet_addr("127.0.0.1")
    let result = withUnsafePointer(to:&addr) { p in
        p.withMemoryRebound(to:sockaddr.self,capacity:1) { Darwin.connect(fd,$0,socklen_t(MemoryLayout<sockaddr_in>.size)) }
    }
    guard result == 0 else { return }
    let input = Input()
    defer { input.shutdown() }
    var frame = [Int32](repeating:0,count:3)
    var lastCheck = 0.0, ack:UInt8 = 1
    var ready = false
    while true {
        let n = frame.withUnsafeMutableBytes { recv(fd,$0.baseAddress,12,MSG_WAITALL) }
        guard n == 12 else { return }
        let op = Int32(bigEndian:frame[0]), x = Int32(bigEndian:frame[1]), y = Int32(bigEndian:frame[2])
        let now = ProcessInfo.processInfo.systemUptime
        if now-lastCheck > 0.4 {
            guard readTicket() == config, allowed() else { return }
            lastCheck = now
        }
        if !ready {
            guard op == 0, x == 1 else { return }
            ready = true
            mark("ready")
        }
        if op == 0 {
            // Only the exact 1.7 probe expects the extra two bytes.
            if y == 17 {
                let reply=clickIntervalReply(NSEvent.doubleClickInterval)
                let sent=reply.withUnsafeBytes { Darwin.write(fd,$0.baseAddress,$0.count) }
                guard sent==reply.count else { return }
                continue
            }
            if y == 16 { ack = PageGestures.supported ? 5 : 1 }
            else if y == 14 { ack = Magnify.supported ? 4 : 1 }
            else { ack = SpaceSwipe.supported ? (y == 13 ? 3 : y == 12 ? 2 : 1) : 1 }
            guard Darwin.write(fd,&ack,1) == 1 else { return }
        } else if op == 30 || op == 31 {
            mark(op == 30 ? "stop" : "display")
            return
        } else if (-5000000...5000000).contains(x) && (-5000000...5000000).contains(y) {
            input.apply(op,x,y)
        }
    }
}

let args = CommandLine.arguments
_ = NSApplication.shared
if args.contains("--authorize") {
    if !allowed() {
        let prompt = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
        _ = AXIsProcessTrustedWithOptions([prompt:true] as CFDictionary)
    }
    try? (allowed() ? "ok" : "denied").write(to:base.appendingPathComponent("pad-access"),atomically:true,encoding:.utf8)
} else if args.count == 3 && args[1] == "--session" {
    let config = readTicket()
    let fields = config.split(separator:" ")
    guard fields.count == 2, fields[0] == args[2], fields[0].count == 32,
          fields[0].allSatisfy({$0.isHexDigit}), let port = UInt16(fields[1]) else { exit(1) }
    let path = base.appendingPathComponent("pad-"+args[2])
    func mark(_ s:String) { try? s.write(to:path,atomically:true,encoding:.utf8) }
    if allowed() { serve(config,port,mark) }
    if (try? String(contentsOf:path,encoding:.utf8)) == "ready" { mark("lost") }
}
