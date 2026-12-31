import AppKit

func pointerMoved(_ start:CGPoint, _ current:CGPoint) -> Bool {
    hypot(current.x-start.x,current.y-start.y) >= 5
}

// Keep small corrections inside a click sequence. Leaving the target once is
// enough to break the sequence even if the pointer subsequently returns.
struct ClickSequence {
    private var lastTime = -10.0, count: Int64 = 0
    private var anchor = CGPoint.zero
    private var lastFlags: CGEventFlags = []

    mutating func reset() { count=0 }
    mutating func moved(to p:CGPoint) {
        if count>0 && pointerMoved(anchor,p) { reset() }
    }
    mutating func click(at p:CGPoint, flags:CGEventFlags, now:Double,
                        interval:Double = NSEvent.doubleClickInterval) -> Int64 {
        moved(to:p)
        if flags != lastFlags || now-lastTime > interval { reset() }
        if count==0 { anchor=p }
        lastTime=now
        lastFlags=flags
        count+=1
        return count
    }
}

func clickIntervalReply(_ seconds:Double) -> [UInt8] {
    let ms=(seconds*1000).rounded()
    guard ms>=1, ms<=65535 else { return [1] }
    return [6,UInt8(Int(ms)>>8),UInt8(Int(ms)&255)]
}
