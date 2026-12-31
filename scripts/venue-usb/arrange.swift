import AppKit
import IOKit

func id(_ s: NSScreen) -> CGDirectDisplayID {
    s.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as! CGDirectDisplayID
}

func lidState() -> String {
    let root = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOPMrootDomain"))
    guard root != 0 else { return "unknown" }
    defer { IOObjectRelease(root) }
    guard let closed = IORegistryEntryCreateCFProperty(root, "AppleClamshellState" as CFString,
            kCFAllocatorDefault, 0)?.takeRetainedValue() as? Bool else { return "unknown" }
    return closed ? "closed" : "open"
}

let screens = NSScreen.screens
let laptop = screens.first { CGDisplayIsBuiltin(id($0)) == 1 }
var args = CommandLine.arguments
if args.count == 1 {
    guard let panel = laptop else { exit(1) }
    print(Int(panel.frame.width), Int(panel.frame.height))
    exit(0)
}

// In native clamshell mode the internal panel disappears from NSScreen.
let lid = lidState()
let tablet = screens.first { $0.localizedName.contains("OpenDisplay") && $0.localizedName.contains("127.0.0.1:9100") }
let valid = tablet.map { CGDisplayIsInMirrorSet(id($0)) == 0 && $0.frame.width > 10 } ?? false
if args[1] == "probe" {
    let topology = !valid ? "missing" : screens.count == 1 ? "solo" :
        (screens.count == 2 && laptop != nil ? "pair" : "multi")
    let primary = screens.first(where: { CGDisplayIsMain(id($0)) != 0 })
    print(lid, topology, primary == tablet && tablet != nil ? "tablet" :
        (primary == laptop && laptop != nil ? "internal" : "other"))
    exit(0)
}
guard let tablet = tablet, valid else { exit(1) }
if args[1] == "geometry" {
    guard let panel = laptop, screens.count==2, lid=="open" else { exit(1) }
    let a = CGDisplayBounds(id(panel)), b = CGDisplayBounds(id(tablet))
    print(Int(a.width), Int(a.height), Int(b.width), Int(b.height),
          Int(b.minX-a.minX), Int(b.minY-a.minY), Int(tablet.backingScaleFactor))
    exit(0)
}
// Leave a sole external screen and unrelated multi-monitor setups to macOS.
if args[1] == "check" || screens.count != 2 || laptop == nil { exit(0) }
guard let panel = laptop else { exit(1) }
let main = id(panel), ext = id(tablet)
let closed = lid == "closed"
var side = "right"
var offset = 0
if args.count >= 4 {
    guard let shift = Int(args.removeLast()), (-8192...8192).contains(shift) else { exit(2) }
    offset = shift
    side = args.removeLast()
    guard ["left","right","above","below"].contains(side) else { exit(2) }
}
guard lid != "unknown" else { exit(1) }
let targetW = args.count == 3 ? Int(args[1]) : nil
let targetH = args.count == 3 ? Int(args[2]) : nil
guard (args.count == 2 && args[1] == "auto") || (targetW != nil && targetH != nil) else { exit(2) }

var mode: CGDisplayMode?
if !closed, let w = targetW, let h = targetH, Int(panel.frame.width) != w || Int(panel.frame.height) != h {
    let modes = CGDisplayCopyAllDisplayModes(main, [kCGDisplayShowDuplicateLowResolutionModes:true] as CFDictionary) as? [CGDisplayMode]
    mode = modes?.first { $0.width == w && $0.height == h && $0.pixelWidth == 2*w }
}
let w = mode?.width ?? Int(panel.frame.width)
let h = mode?.height ?? Int(panel.frame.height)
let tw = Int(tablet.frame.width), th = Int(tablet.frame.height)
// Leave at least 64 points of shared edge for crossing with the pointer.
let x = min(w-64, max(64-tw, (w-tw)/2 + offset))
let y = min(h-64, max(64-th, (h-th)/2 + offset))
// Some systems keep both framebuffers active. Make the visible screen primary.
let first = closed ? ext : main
let second = closed ? main : ext
let (x2,y2): (Int,Int)
if closed { (x2,y2) = (tw,(th-h)/2) }
else {
    switch side {
    case "above": (x2,y2) = (x,-th)
    case "below": (x2,y2) = (x,h)
    case "left": (x2,y2) = (-tw,y)
    default: (x2,y2) = (w,y)
    }
}
if CGMainDisplayID() == first && CGDisplayBounds(second).minX == CGFloat(x2) && CGDisplayBounds(second).minY == CGFloat(y2) && mode == nil { exit(0) }
var config: CGDisplayConfigRef?
guard CGBeginDisplayConfiguration(&config) == .success else { exit(2) }
if let m = mode, CGConfigureDisplayWithDisplayMode(config, main, m, nil) != .success {
    CGCancelDisplayConfiguration(config)
    exit(2)
}
guard CGConfigureDisplayOrigin(config, first, 0, 0) == .success,
      CGConfigureDisplayOrigin(config, second, Int32(x2), Int32(y2)) == .success else {
    CGCancelDisplayConfiguration(config)
    exit(2)
}
exit(CGCompleteDisplayConfiguration(config, .forSession) == .success ? 0 : 2)
