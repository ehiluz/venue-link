import Foundation
import CoreGraphics

/// Undocumented Dock gesture format on Tahoe. Protocol notes and sources in README.
/// Keep the entire platform-specific translation here, independent of tablet units.
final class SpaceSwipe {
    static let supported = ProcessInfo.processInfo.operatingSystemVersion.majorVersion == 26
    enum Axis: UInt32 { case horizontal=1, vertical=2 }
    private var axis=Axis.horizontal
    enum Phase: Int { case began=1, changed=2, ended=4, cancelled=8 }
    private let serial = DispatchQueue(label: "org.venuereader.pad.Spaces", qos: .userInteractive)
    private var active = false
    private var position = 0.0
    private var generation: UInt64 = 0

    typealias Output = (Phase,Axis,Double,Double) -> Void
    private let output: Output
    init(output:Output? = nil) { self.output=output ?? Self.post }

    private static func post(_ phase:Phase, axis:Axis, at position:Double, speed:Double = 0) {
        guard let event = CGEvent(source:nil), let companion = CGEvent(source:nil) else { return }
        func put(_ id:UInt32, _ value:Double, on target:CGEvent? = nil) {
            if let field = CGEventField(rawValue:id) {
                (target ?? event).setDoubleValueField(field, value:value)
            }
        }
        // A DockControl record and the corresponding gesture marker.
        put(55,30); put(55,29,on:companion)
        put(41,33231); put(41,33231,on:companion)
        put(110,23)
        for id:UInt32 in [132,134] { put(id,Double(phase.rawValue)) }
        for id:UInt32 in [123,165] { put(id,Double(axis.rawValue)) }
        for id:UInt32 in [119,139] { put(id,Double(Float(bitPattern:axis.rawValue))) }
        put(124,position)
        if let bits = CGEventField(rawValue:135) {
            event.setIntegerValueField(bits,value:Int64(Float(position).bitPattern))
        }
        put(136,0)
        if phase == .ended || phase == .cancelled {
            put(129,speed); put(130,speed)
        }
        event.post(tap:.cgSessionEventTap)
        companion.post(tap:.cgSessionEventTap)
    }

    private func finish(_ phase:Phase, _ speed:Double) {
        guard active else { return }
        active=false
        let endpoint=position, id=generation, finishedAxis=axis
        output(phase,finishedAxis,endpoint,speed)
        // Under load the Dock sometimes misses the terminal event. Never replay
        // across the next swipe, a Touch Bar action, or a new connection.
        for delay in [200,500] {
            serial.asyncAfter(deadline:.now() + .milliseconds(delay)) { [weak self] in
                guard let self, self.generation == id, !self.active else { return }
                self.output(phase,finishedAxis,endpoint,speed)
            }
        }
    }

    func cancel() { serial.sync { finish(.cancelled,0) } }

    func interrupt() {
        serial.sync {
            finish(.cancelled,0)
            generation &+= 1
        }
    }

    func accept(_ op:Int32, _ displacement:Int32, _ velocity:Int32) {
        guard Self.supported else { return }
        serial.sync {
            let p = max(-1.5,min(1.5,Double(displacement)/1_000_000))
            switch op {
            case 23,27:
                finish(.cancelled,0)
                generation &+= 1
                axis = op == 27 ? .vertical : .horizontal
                active=true
                position=p
                output(.began,axis,p,0)
            case 24 where active:
                if p != position {
                    position=p
                    output(.changed,axis,p,0)
                }
            case 25 where active:
                position=p
                finish(.ended,max(-18,min(18,Double(velocity)/1000)))
            case 26: finish(.cancelled,0)
            default: break
            }
        }
    }
}
