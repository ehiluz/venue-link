import AppKit
import ApplicationServices

/// The foreground view owns navigation, including hit testing nested scrollers,
/// the history boundaries, progress, velocity and the snap-back animation.
final class PageGestures {
    static var supported: Bool { ProcessInfo.processInfo.operatingSystemVersion.majorVersion == 26 }
    private var active=false
    private enum Stage: Int64 { case begin=1, move=2, end=4, cancel=8 }
    private func gesture(_ subtype:Int64) -> CGEvent? {
        guard let e=CGEvent(source:nil),let kind=CGEventType(rawValue:29) else {return nil}
        e.type=kind
        e.setIntegerValueField(CGEventField(rawValue:110)!,value:subtype)
        return e
    }
    // Trackpad scroll records contain Float values with several aliased CG
    // field IDs. Use the same bits in the integer and floating point views.
    private func send(_ subtype:Int64,_ stage:Stage?=nil,_ dx:Int32=0,_ dy:Int32=0) {
        guard let e=gesture(subtype) else {return}
        func write(_ v:Float, _ scalars:[UInt32], _ bits:[UInt32]) {
            for i in scalars {e.setDoubleValueField(CGEventField(rawValue:i)!,value:Double(v))}
            for i in bits {e.setIntegerValueField(CGEventField(rawValue:i)!,value:Int64(v.bitPattern))}
        }
        write(stage==nil ? Float(bitPattern:6) : Float(dx),[113,114,116,118],[115,117,164])
        if let stage=stage {
            write(Float(dy),[119,139],[123,165])
            write(Float(bitPattern:1),[124],[135])
            e.setIntegerValueField(CGEventField(rawValue:132)!,value:stage.rawValue)
        }
        e.post(tap:.cghidEventTap)
    }
    func update(_ x:Int32,_ y:Int32) {
        guard Self.supported else {return}
        let initial = !active
        if initial { active=true; send(61) }
        send(6,initial ? .begin:.move,x,y)
    }
    func finish(cancel:Bool) {
        guard active else {return}
        active=false
        send(6,cancel ? .cancel:.end)
        send(62)
    }
    func smartMagnify() {
        guard Self.supported else {return}
        gesture(22)?.post(tap:.cghidEventTap)
    }
}

/// Context actions are restricted to the foreground application. Never send
/// unqualified Space to an editor. Never request text or clipboard contents.
enum ContextTap {
    private static func foreground() -> pid_t? {
        // The session receives frames on a blocking socket. Don't rely on
        // delayed NSWorkspace notifications when the front app changes.
        if let v=value(AXUIElementCreateSystemWide(),"AXFocusedApplication"),
           CFGetTypeID(v)==AXUIElementGetTypeID() {
            var pid:pid_t=0
            if AXUIElementGetPid(v as! AXUIElement,&pid) == .success { return pid }
        }
        return NSWorkspace.shared.frontmostApplication?.processIdentifier
    }
    private static func value(_ el:AXUIElement,_ name:String) -> CFTypeRef? {
        var result:CFTypeRef?
        guard AXUIElementCopyAttributeValue(el,name as CFString,&result) == .success else {return nil}
        return result
    }
    private static func parent(_ el:AXUIElement) -> AXUIElement? {
        guard let v=value(el,"AXParent"), CFGetTypeID(v)==AXUIElementGetTypeID() else {return nil}
        return (v as! AXUIElement)
    }
    private static func role(_ el:AXUIElement) -> String {value(el,"AXRole") as? String ?? ""}
    private static func selected(_ el:AXUIElement) -> Bool {value(el,"AXSelected") as? Bool == true}
    private static func focusedEditor(_ app:AXUIElement) -> Bool {
        guard let v=value(app,"AXFocusedUIElement"), CFGetTypeID(v)==AXUIElementGetTypeID() else {return false}
        return ["AXTextField","AXTextArea","AXComboBox"].contains(role(v as! AXUIElement))
    }
    private static func preview(_ target:AXUIElement, _ pid:pid_t,_ point:CGPoint) {
        let finder=AXUIElementCreateApplication(pid)
        guard !focusedEditor(finder) else {return}
        var node:AXUIElement?=target
        for _ in 0..<7 {
            guard let item=node else {return}
            let kind=role(item)
            // The name cell of a Finder row is itself an AXTextField even
            // outside rename mode. Only the focused editor needs protection.
            if ["AXTextArea","AXButton","AXToolbar","AXMenu","AXWindow"].contains(kind) {return}
            if kind=="AXTextField" && value(item,"AXFocused") as? Bool==true {return}
            if kind=="AXRow" || kind=="AXIcon" || (["AXGroup","AXImage","AXStaticText"].contains(kind) && value(item,"AXSelected") != nil) {
                if let container=parent(item), value(container,"AXSubrole") as? String=="AXSourceList" ||
                    value(container,"AXIdentifier") as? String=="Sidebar" {return}
                if !selected(item) {
                    let ok=AXUIElementSetAttributeValue(item,"AXSelected" as CFString,kCFBooleanTrue)
                    if ok != .success, let container=parent(item) {
                        let attr=kind=="AXRow" ? "AXSelectedRows":"AXSelectedChildren"
                        _=AXUIElementSetAttributeValue(container,attr as CFString,[item] as CFArray)
                    }
                }
                guard selected(item), !focusedEditor(finder),foreground()==pid,
                      let here=CGEvent(source:nil)?.location,!pointerMoved(point,here) else {return}
                // Use Finder's Command-Y only for a confirmed selection in the foreground.
                for down in [true,false] {
                    let event=CGEvent(keyboardEventSource:nil,virtualKey:16,keyDown:down)
                    event?.flags=[.maskCommand]
                    event?.post(tap:.cghidEventTap)
                }
                return
            }
            node=parent(item)
        }
    }
    static func perform() {
        guard let pid=foreground(),let app=NSRunningApplication(processIdentifier:pid),
              let p=CGEvent(source:nil)?.location else {return}
        let system=AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(system,0.15)
        var element:AXUIElement?
        if AXUIElementCopyElementAtPosition(system,Float(p.x),Float(p.y),&element) == .success,let target=element {
            var owner:pid_t=0
            guard AXUIElementGetPid(target,&owner) == .success,owner==pid else {return}
            if app.bundleIdentifier=="com.apple.finder" { preview(target,pid,p); return }
            if ["AXButton","AXSlider","AXMenuItem","AXMenuBarItem","AXToolbar","AXScrollBar"].contains(role(target)) ||
                value(target,"AXSubrole") as? String=="AXSecureTextField" {return}
        }
        guard app.bundleIdentifier != "com.apple.finder",
              foreground()==pid,
              let here=CGEvent(source:nil)?.location, !pointerMoved(p,here) else {return}
        // Invoke the macOS Look Up shortcut at the pointer. No copy, paste,
        // selection or text inspection, even if the app doesn't support it.
        for down in [true,false] {
            let event=CGEvent(keyboardEventSource:nil,virtualKey:2,keyDown:down)
            event?.flags=[.maskCommand,.maskControl]
            event?.post(tap:.cghidEventTap)
        }
    }
}
