import SwiftUI
import AppKit

struct Diagram: View {
    let side: String
    let shift: Int
    var body: some View {
        let horizontal = side == "left" || side == "right"
        let delta = CGFloat(max(-300,min(300,shift))) / 20
        let dx: CGFloat = horizontal ? (side == "left" ? -80 : 80) : delta
        let dy: CGFloat = horizontal ? delta : (side == "above" ? -50 : 50)
        ZStack {
            RoundedRectangle(cornerRadius: 6).fill(.secondary.opacity(0.18))
                .frame(width:86,height:54).overlay(Text("Mac").font(.caption.bold()))
                .offset(x:-dx/2,y:-dy/2)
            RoundedRectangle(cornerRadius: 5).fill(Color.accentColor.gradient)
                .frame(width:64,height:40).overlay(Text("Venue").font(.caption.bold()).foregroundStyle(.white))
                .offset(x:dx/2,y:dy/2)
        }.frame(width:190,height:114)
        .accessibilityHidden(true)
    }
}

struct Panel: View {
    @State private var prefs = Preferences.load()
    @State private var message = "设置会在下次连接时保留。"
    @ObservedObject var controller: VenueController
    let showMenu: () -> Void
    private var busy: Bool { controller.busy }
    @State private var error = false
    @State private var current = false
    @State private var saved = Preferences.load()

    private func apply() {
        error = false
        message = "正在检查显示器…"
        controller.run(prefs.arguments(current: current)) { result, failed in
            message = result
            error = failed
            if !failed {
                saved = Preferences.load()
                prefs = saved
                current = false
            }
        }
    }

    var body: some View {
        VStack(alignment:.leading,spacing:12) {
            HStack(spacing:12) {
                Image(systemName:"display.2").font(.system(size:27,weight:.medium)).foregroundStyle(Color.accentColor)
                VStack(alignment:.leading,spacing:3) {
                    Text("Venue 8").font(.title2.bold())
                    Text("有线副屏  ·  1856 × 1160 视频  ·  2× 缩放").font(.callout).foregroundStyle(.secondary)
                }
                Spacer()
                Button("快捷控制",systemImage:"menubar.rectangle",action:showMenu)
                    .help("显示菜单栏中的副屏控制")
            }
            TabletPanel(monitor:controller.monitor)
            Toggle(isOn:Binding(get:{ controller.disconnectSleep },set:controller.setDisconnectSleep)) {
                VStack(alignment:.leading,spacing:3) {
                    Text("合盖断连自动休眠").font(.headline)
                    Text("仅用 Venue 时，拔线 10 秒后 Mac 睡眠。开盖或接回可取消。")
                        .font(.callout).foregroundStyle(.secondary)
                }
            }.toggleStyle(.switch)
            Group {
                VStack(alignment:.leading,spacing:10) {
                    Text("工作区大小").font(.headline)
                    HStack(spacing:10) {
                        ForEach(modes) { mode in
                            let selected = prefs.profile == mode.id
                            Button {
                                prefs.profile = mode.id
                            } label: {
                                VStack(spacing:6) {
                                    Text("文 Aa").font(.system(size:mode.size,weight:.medium)).frame(height:34)
                                    Text(mode.title).font(.headline)
                                    Text(mode.dimensions).monospacedDigit()
                                    Text(mode.hint).font(.caption).foregroundStyle(.secondary)
                                }
                                .frame(maxWidth:.infinity).padding(.vertical,12)
                                .background(selected ? Color.accentColor.opacity(0.08) : Color.secondary.opacity(0.055))
                                .clipShape(RoundedRectangle(cornerRadius:12))
                                .overlay(RoundedRectangle(cornerRadius:12).stroke(selected ? Color.accentColor : Color.secondary.opacity(0.2),lineWidth:selected ? 2 : 1))
                                .overlay(alignment:.topTrailing) {
                                    if selected { Image(systemName:"checkmark.circle.fill").foregroundStyle(Color.accentColor).padding(8) }
                                }
                            }.buttonStyle(.plain).accessibilityLabel(mode.title+"，"+mode.dimensions)
                            .accessibilityAddTraits(selected ? .isSelected : [])
                        }
                    }
                }
                Divider()
                HStack {
                    VStack(alignment:.leading,spacing:11) {
                        Text("副屏位置").font(.headline)
                        Picker("位置",selection:$prefs.side) {
                            Text("左侧").tag("left")
                            Text("右侧").tag("right")
                            Text("上方").tag("above")
                            Text("下方").tag("below")
                        }.labelsHidden().pickerStyle(.segmented)
                        .onChange(of:prefs.side) { _,_ in if !current && prefs.side != saved.side { prefs.offset = 0 } }
                        .disabled(current)
                        HStack {
                            Button("居中") { current=false; prefs.offset=0 }
                            Toggle("记住 Mac 当前排列",isOn:$current).toggleStyle(.checkbox)
                        }
                        Text(current ? "应用时读取系统设置中的实际位置。" :
                             (prefs.offset == 0 ? "与内屏居中对齐" : "相对中心偏移 " + String(prefs.offset) + " 点"))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    Spacer()
                    Diagram(side:prefs.side,shift:prefs.offset)
                }
                Divider()
                Toggle(isOn:$prefs.refine) {
                    VStack(alignment:.leading,spacing:4) {
                        Text("静止后刷新文字").font(.headline)
                        Text("连续滚动停止后，额外请求一次完整画面。").font(.callout).foregroundStyle(.secondary)
                    }
                }.toggleStyle(.switch)
                Divider()
                HStack {
                    Button("恢复默认") { current=false; prefs=Preferences() }
                    if busy { ProgressView().controlSize(.small) }
                    Text(controller.standby ? "唤醒副屏后可调整设置。" :
                            (!busy && !error && (current || prefs != saved) ? "更改尚未应用" : message))
                        .font(.caption).foregroundStyle(error ? Color.red : Color.secondary)
                        .lineLimit(2).frame(maxWidth:.infinity,alignment:.leading)
                    Button("应用",action:apply).keyboardShortcut(.defaultAction)
                        .buttonStyle(.borderedProminent).controlSize(.large)
                }.frame(height:37)
            }.disabled(controller.standby)
        }
        .padding(24).frame(width:548).disabled(busy)
        .onChange(of: controller.preferences) { _, updated in
            if prefs == saved && !current {
                prefs = updated
                message = "已同步副屏设置。"
                error = false
            } else if updated != saved {
                message = "设置已在其他位置更改，应用将覆盖它。"
            }
            saved = updated
        }
    }
}
