// Renders transparent PNG overlays (text, rounded windows) with SF Pro.
// usage: swift render.swift specs.json
// specs.json: [{"out": "a.png", "width": 1920, "height": 1080, "background": "#0B0B0C",
//               "holes": [{"x":..,"y":..,"w":..,"h":..,"radius":28}],
//               "items": [{"type":"text","text":"Hi","x":100,"y":100,"w":800,"size":40,
//                          "weight":"semibold","color":"#FFFFFF","alpha":1,"align":"left",
//                          "tracking":0,"lineHeight":1.2,"flow":false,"anchor":"top"},
//                         {"type":"rect","x":..,"y":..,"w":..,"h":..,"radius":4,"color":"#F5C518"}]}]
import AppKit
import Foundation

struct Item: Decodable {
    var type: String
    var text: String?
    var x: Double
    var y: Double
    var w: Double?
    var h: Double?
    var size: Double?
    var weight: String?
    var color: String?
    var alpha: Double?
    var align: String?
    var tracking: Double?
    var lineHeight: Double?
    var radius: Double?
    var flow: Bool?
    var anchor: String?
    var mono: Bool?
}

struct Spec: Decodable {
    var out: String
    var width: Int
    var height: Int
    var background: String?
    var holes: [Item]?
    var items: [Item]
}

func color(_ hex: String?, _ alpha: Double?) -> NSColor {
    var s = (hex ?? "#FFFFFF").trimmingCharacters(in: .whitespaces)
    if s.hasPrefix("#") { s.removeFirst() }
    let v = UInt32(s, radix: 16) ?? 0xFFFFFF
    return NSColor(srgbRed: CGFloat((v >> 16) & 0xFF) / 255, green: CGFloat((v >> 8) & 0xFF) / 255,
                   blue: CGFloat(v & 0xFF) / 255, alpha: CGFloat(alpha ?? 1))
}

func weight(_ w: String?) -> NSFont.Weight {
    switch w ?? "regular" {
    case "ultralight": return .ultraLight
    case "thin": return .thin
    case "light": return .light
    case "medium": return .medium
    case "semibold": return .semibold
    case "bold": return .bold
    case "heavy": return .heavy
    default: return .regular
    }
}

func attributed(_ it: Item) -> NSAttributedString {
    let size = CGFloat(it.size ?? 32)
    let font = (it.mono ?? false)
        ? NSFont.monospacedSystemFont(ofSize: size, weight: weight(it.weight))
        : NSFont.systemFont(ofSize: size, weight: weight(it.weight))
    let p = NSMutableParagraphStyle()
    p.alignment = it.align == "center" ? .center : (it.align == "right" ? .right : .left)
    let lh = size * CGFloat(it.lineHeight ?? 1.25)
    p.minimumLineHeight = lh
    p.maximumLineHeight = lh
    p.lineBreakMode = .byWordWrapping
    return NSAttributedString(string: it.text ?? "", attributes: [
        .font: font, .foregroundColor: color(it.color, it.alpha), .paragraphStyle: p,
        .kern: CGFloat(it.tracking ?? 0) * size / 1000,
    ])
}

func render(_ spec: Spec) throws {
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: spec.width, pixelsHigh: spec.height,
                               bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                               colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    let base = NSGraphicsContext(bitmapImageRep: rep)!
    let cg = base.cgContext
    cg.clear(CGRect(x: 0, y: 0, width: spec.width, height: spec.height))
    cg.translateBy(x: 0, y: CGFloat(spec.height))
    cg.scaleBy(x: 1, y: -1)
    NSGraphicsContext.current = NSGraphicsContext(cgContext: cg, flipped: true)

    if let bg = spec.background {
        color(bg, 1).setFill()
        CGRect(x: 0, y: 0, width: spec.width, height: spec.height).fill()
    }
    for h in spec.holes ?? [] {
        cg.saveGState()
        cg.setBlendMode(.clear)
        let r = CGRect(x: h.x, y: h.y, width: h.w ?? 0, height: h.h ?? 0)
        let path = CGPath(roundedRect: r, cornerWidth: h.radius ?? 0, cornerHeight: h.radius ?? 0, transform: nil)
        cg.addPath(path)
        cg.fillPath()
        cg.restoreGState()
    }
    var lastBottom = 0.0
    for it in spec.items {
        if it.type == "rect" {
            color(it.color, it.alpha).setFill()
            let r = CGRect(x: it.x, y: (it.flow ?? false) ? lastBottom + it.y : it.y, width: it.w ?? 0, height: it.h ?? 0)
            NSBezierPath(roundedRect: r, xRadius: it.radius ?? 0, yRadius: it.radius ?? 0).fill()
            lastBottom = Double(r.maxY)
            continue
        }
        let s = attributed(it)
        let width = it.w ?? (Double(spec.width) - it.x)
        let bounds = s.boundingRect(with: NSSize(width: width, height: 10000), options: [.usesLineFragmentOrigin])
        var y = (it.flow ?? false) ? lastBottom + it.y : it.y
        if it.anchor == "bottom" { y -= Double(ceil(bounds.height)) }
        if it.anchor == "middle" { y -= Double(ceil(bounds.height)) / 2 }
        s.draw(with: NSRect(x: it.x, y: y, width: width, height: Double(ceil(bounds.height)) + 4),
               options: [.usesLineFragmentOrigin])
        lastBottom = y + Double(ceil(bounds.height))
    }
    NSGraphicsContext.current = nil
    let data = rep.representation(using: .png, properties: [:])!
    try data.write(to: URL(fileURLWithPath: spec.out))
}

let path = CommandLine.arguments[1]
let specs = try JSONDecoder().decode([Spec].self, from: Data(contentsOf: URL(fileURLWithPath: path)))
for s in specs {
    try render(s)
    print("wrote \(s.out)")
}
