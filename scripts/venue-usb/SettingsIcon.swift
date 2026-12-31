// Render directly at each macOS icon size, with a simpler glyph at 16 and 32 px.
import AppKit

let space = CGColorSpace(name: CGColorSpace.sRGB)!
func color(_ rgb: Int, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(colorSpace: space, components: [CGFloat((rgb >> 16) & 255) / 255,
        CGFloat((rgb >> 8) & 255) / 255, CGFloat(rgb & 255) / 255, alpha])!
}
func rect(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat) -> CGPath {
    CGPath(roundedRect: CGRect(x:x, y:y, width:w, height:h),
           cornerWidth:r, cornerHeight:r, transform:nil)
}
func tile() -> CGPath {
    let path = CGMutablePath()
    path.move(to: CGPoint(x:386, y:100))
    var turn = CGAffineTransform.identity
    for _ in 0..<4 {
        path.addLine(to:CGPoint(x:638, y:100), transform:turn)
        path.addCurve(to:CGPoint(x:924, y:386), control1:CGPoint(x:856, y:100),
                      control2:CGPoint(x:924, y:168), transform:turn)
        turn = turn.concatenating(CGAffineTransform(a:0, b:1, c:-1, d:0, tx:1024, ty:0))
    }
    path.closeSubpath()
    return path
}

func render(_ pixels: Int) -> Data {
    let ctx = CGContext(data:nil, width:pixels, height:pixels, bitsPerComponent:8, bytesPerRow:0,
                        space:space, bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
    let unit = CGFloat(pixels)/1024
    ctx.translateBy(x:0, y:CGFloat(pixels))
    ctx.scaleBy(x:unit, y:-unit)
    let small = pixels <= 32
    func shade(_ path: CGPath, _ colors: [CGColor], dx: CGFloat = 0) {
        let b = path.boundingBoxOfPath
        ctx.saveGState()
        ctx.addPath(path)
        ctx.clip()
        let gradient = CGGradient(colorsSpace:space, colors:colors as CFArray, locations:nil)!
        ctx.drawLinearGradient(gradient, start:CGPoint(x:b.midX-dx, y:b.minY),
            end:CGPoint(x:b.midX+dx, y:b.maxY), options:[.drawsBeforeStartLocation,.drawsAfterEndLocation])
        ctx.restoreGState()
    }
    func fill(_ path: CGPath, _ ink: CGColor) {
        ctx.addPath(path)
        ctx.setFillColor(ink)
        ctx.fillPath()
    }
    func shadow(_ path: CGPath, _ offset: CGFloat, _ blur: CGFloat, _ opacity: CGFloat) {
        ctx.saveGState()
        ctx.setShadow(offset:CGSize(width:0,height:-offset*unit), blur:blur*unit, color:color(0x05154E,opacity))
        fill(path,color(0x0B318D))
        ctx.restoreGState()
    }
    let white = color(0xFFFFFF)
    let base = tile()
    shadow(base,12,22,0.24)
    shade(base,[color(0x4CCAFF),color(0x137AFF),color(0x2936CB)],dx:160)
    ctx.saveGState()
    ctx.addPath(base)
    ctx.clip()
    if !small {
        ctx.addPath(base)
        ctx.setStrokeColor(color(0xFFFFFF,0.35))
        ctx.setLineWidth(6)
        ctx.strokePath()
    }
    // The pedestal sits behind both screens.
    shade(rect(303,593,76,122,12),[color(0x85ADE7),white])
    let foot = rect(257,687,168,small ? 54 : 42,21)
    shadow(foot,8,14,0.22)
    shade(foot,[white,color(0xDCEDFF)])
    let display = rect(183,260,555,370,62)
    shadow(display,16,30,0.3)
    shade(display,[white,color(0xDEEEFF)])
    let inset: CGFloat = small ? 55 : 37
    let glass = rect(183+inset,260+inset,555-inset*2,370-inset*2,small ? 15 : 29)
    shade(glass,[color(0x1350EE),color(0x12CBFA),color(0x7EFFF6)],dx:90)
    ctx.saveGState()
    ctx.addPath(glass)
    ctx.clip()
    let wave = CGMutablePath()
    wave.move(to:CGPoint(x:190,y:554))
    wave.addCurve(to:CGPoint(x:730,y:305),control1:CGPoint(x:480,y:548),control2:CGPoint(x:502,y:303))
    wave.addLine(to:CGPoint(x:730,y:626))
    wave.addLine(to:CGPoint(x:190,y:626))
    wave.closeSubpath()
    shade(wave,[color(0x77FFFD),color(0x1086F5),color(0x2530BE)],dx:70)
    ctx.restoreGState()

    // The tablet and its two adjustment controls.
    let tablet = rect(455,464,394,287,61)
    shadow(tablet,15,32,0.38)
    shade(tablet,[white,color(0xE1F1FF)],dx:40)
    let track: CGFloat = small ? 37 : 24
    for (y,x) in [(CGFloat(558),CGFloat(704)),(656,600)] {
        let line = rect(520,y-track/2,264,track,track/2)
        fill(line,color(0x488DF5))
        let r: CGFloat = small ? 44 : 35
        let knob = rect(x-r,y-r,r*2,r*2,r)
        if !small { shadow(knob,4,8,0.2) }
        shade(knob,[color(0x35B4FF),color(0x1352ED)])
    }
    ctx.restoreGState()
    return NSBitmapImageRep(cgImage:ctx.makeImage()!).representation(using:.png,properties:[:])!
}

let folder = URL(fileURLWithPath:CommandLine.arguments[1])
try FileManager.default.createDirectory(at:folder, withIntermediateDirectories:true)
for size in [16,32,128,256,512] {
    for scale in [1,2] {
        let suffix = scale == 1 ? "" : "@2x"
        try render(size*scale).write(to:folder.appendingPathComponent("icon_\(size)x\(size)\(suffix).png"))
    }
}
