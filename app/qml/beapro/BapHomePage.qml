import QtQuick
import QtQuick.Shapes
import Nhl27
import ".."

// BE A PRO · HOME: the pro's banner, the best next trait point, his line and form, the week's
// energy, and the ratings about to rise. Everything is read from the save; each card opens the page behind it.
Item {
    id: hp
    readonly property var d: BeAPro.home || ({})
    readonly property bool ok: !!BeAPro.info.ready && !!d.colors
    readonly property var c: d.colors || ({ main: "#2B3140", dark: "#171B24", side: "#1C2029" })
    readonly property color acc: BeAPro.info.accent || "white"
    readonly property var wk: d.week || ({})
    readonly property var ln: d.line || ({})
    readonly property var fm: d.form || ({})
    readonly property string mut: "#8D95A6"
    readonly property real topY: 344
    readonly property real ht: height - topY - 10
    readonly property real nextH: 426 + Math.min(70, Math.max(0, ht - 726) * 0.35)
    component Lab: Txt { font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
    component Sep: Rectangle { x: 0; width: parent.width; height: 1; color: "#1B202B"; anchors.bottom: parent.bottom }

    Txt { visible: !hp.ok; x: 65; y: 110; text: BeAPro.info.loading ? "READING THE SAVE…" : (BeAPro.info.error || "NO BE A PRO SAVE"); font.pixelSize: 24; color: hp.mut }

    // ------------------------------------------------------------ banner
    Rectangle {
        visible: hp.ok; y: 64; width: 1920; height: 270; clip: true; color: hp.c.dark
        Shape {
            anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
            ShapePath { strokeWidth: -1
                fillGradient: LinearGradient { x1: 0; y1: 0; x2: 1500; y2: 270
                    GradientStop { position: 0; color: hp.c.dark } GradientStop { position: 0.55; color: hp.c.main } GradientStop { position: 1; color: hp.c.dark } }
                startX: 0; startY: 0
                PathLine { x: 1431; y: 0 } PathLine { x: 1384; y: 270 } PathLine { x: 0; y: 270 } PathLine { x: 0; y: 0 } }
            ShapePath { strokeWidth: -1
                fillGradient: LinearGradient { x1: 1410; y1: 0; x2: 1920; y2: 270
                    GradientStop { position: 0; color: hp.c.side } GradientStop { position: 1; color: Qt.darker(hp.c.side, 1.5) } }
                startX: 1431; startY: 0
                PathLine { x: 1920; y: 0 } PathLine { x: 1920; y: 270 } PathLine { x: 1384; y: 270 } PathLine { x: 1431; y: 0 } }
        }
        Rink { anchors.fill: parent }
        Logo { x: 800; y: -25; size: 320; opacity: 0.16; source: (hp.d.club || {}).logo || "" }
        Item {                                     // a created pro has no photo: his sweater
            x: 50; y: 14; width: 300; height: 270
            Shape {
                anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
                ShapePath { strokeWidth: -1; fillColor: "#F4F6FA"; PathSvg { path: "M92 18L36 44 6 150 58 166 66 128V270H234V128L242 166 294 150 264 44 208 18C196 40 104 40 92 18Z" } }
                ShapePath { strokeWidth: -1; fillColor: hp.c.main; PathSvg { path: "M92 18C104 40 196 40 208 18L196 12C180 28 120 28 104 12Z" } }
                ShapePath { strokeWidth: -1; fillColor: hp.c.main; PathSvg { path: "M12 128L62 143 58 166 6 150ZM288 128L238 143 242 166 294 150Z" } }
                ShapePath { strokeWidth: -1; fillColor: hp.c.dark; PathSvg { path: "M66 238H234V256H66Z" } }
            }
            Txt { x: 72; y: 62; width: 156; height: 40; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; text: hp.d.last || ""; color: hp.c.dark
                  font.pixelSize: 34; font.weight: Font.ExtraBold; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14 }
            Num { x: 66; y: 104; width: 168; height: 126; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; text: hp.d.jersey !== undefined ? hp.d.jersey : ""; color: hp.c.dark
                  font.pixelSize: 112; font.letterSpacing: -4; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 40 }
        }
        Txt { x: 420; y: 18; text: hp.d.first || ""; font.pixelSize: 42; font.weight: Font.Medium }
        Txt { id: last; x: 420; y: 60; width: 760; height: 84; text: hp.d.last || ""; font.pixelSize: 80; font.weight: Font.ExtraBold; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 40; verticalAlignment: Text.AlignVCenter }
        Rectangle { x: 420; y: 146; width: Math.min(760, last.contentWidth); height: 5; color: "white" }
        Row { x: 420; y: 169; spacing: 14
            Logo { anchors.verticalCenter: parent.verticalCenter; size: 40; source: (hp.d.club || {}).logo || "" }
            Txt { anchors.verticalCenter: parent.verticalCenter; text: (hp.d.club || {}).name || ""; font.pixelSize: 23; font.weight: Font.DemiBold }
            Rectangle { visible: !!hp.d.injured; anchors.verticalCenter: parent.verticalCenter; width: inj.implicitWidth + 16; height: 24; radius: 2; color: "#FF5A5A"
                        Txt { id: inj; anchors.centerIn: parent; text: "INJURED"; font.pixelSize: 15; color: "#111" } }
            Tag { visible: text !== ""; anchors.verticalCenter: parent.verticalCenter; text: BeAPro.info.untried || ""; tint: "#FFB547"; tip: BeAPro.info.untriedTip || "" } }
        Row { x: 420; y: 222; spacing: 17
            Repeater { model: hp.d.bits || []
                Row { required property string modelData; required property int index; spacing: 17
                      Rectangle { visible: parent.index > 0; width: 1; height: 14; anchors.verticalCenter: parent.verticalCenter; color: "#80FFFFFF" }
                      Txt { text: parent.modelData; font.pixelSize: 20; font.weight: Font.DemiBold } } } }
        Item {                                     // the overall
            x: 1200; y: 28; width: 260; height: 220
            Txt { anchors.horizontalCenter: parent.horizontalCenter; text: "OVERALL"; font.pixelSize: 21; font.weight: Font.DemiBold; color: "#B4FFFFFF" }
            Num { width: parent.width; height: 146; y: 24; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; text: hp.d.ovr || ""; font.pixelSize: 142; font.letterSpacing: -6 }
            Num { anchors.horizontalCenter: parent.horizontalCenter; y: 180; font.pixelSize: 18; readonly property int v: hp.d.since || 0
                  text: v === 0 ? "START " + (hp.d.start || "") : (v > 0 ? "▲ " : "▼ ") + Math.abs(v) + " · START " + hp.d.start
                  color: v > 0 ? "#7CF0A8" : v < 0 ? "#FF9A9A" : "#B4FFFFFF" }
        }
        Grid {
            x: 1548; y: 32; columns: 2
            Repeater { model: hp.d.facts || []
                Item { id: fc; required property var modelData; width: 178; height: 71
                    Txt { text: fc.modelData[0]; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#B4FFFFFF" }
                    Txt { y: 17; width: 168; height: 38; verticalAlignment: Text.AlignVCenter; text: fc.modelData[1]; font.pixelSize: 30; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15 } } }
        }
        Item { x: 1548; y: 174; width: 172; height: 80      // X-Factors owned
            Txt { text: "X-FACTORS"; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#B4FFFFFF" }
            Column { y: 20; Repeater { model: hp.d.xfactors || []
                Txt { required property var modelData; width: 168; elide: Text.ElideRight; font.pixelSize: (hp.d.xfactors || []).length > 1 ? 19 : 24; text: modelData.name + (modelData.tier > 1 ? " " + modelData.tier : "")
                      Hint { anchors.fill: parent; tip: modelData.name + " · " + modelData.tierName + "\n" + modelData.tip } } } } }
        Item { visible: (hp.d.rights || []).length > 0; x: 1726; y: 174; width: 180; height: 80
            Txt { text: "CLUB"; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#B4FFFFFF" }
            Row { y: 20; spacing: 10; Repeater { model: hp.d.rights || []
                Logo { required property var modelData; size: 52; source: modelData.logo; Hint { anchors.fill: parent; tip: modelData.name } } } } }
    }

    // ------------------------------------------------------------ the next trait point
    Card {
        visible: hp.ok; x: 10; y: hp.topY; width: 1330; height: hp.nextH
        id: nc
        title: "NEXT TRAIT POINT"; note: "SKILL POINTS"; link: true; onLinked: win.go("bskill")
        Tag { parent: nc; x: 196; y: 14; text: "ESTIMATE"; tip: "What a point adds is proven in a played career: the first shooting node gave exactly its +300 EXP. The number per point, which sets the order, is worked out from the game's code." }
        Row {
            x: 11; y: 8; spacing: 10; height: parent.height - 19
            Repeater { model: hp.d.next || []
                Rectangle {
                    id: nx
                    required property var modelData
                    width: modelData.best ? 490 : 398; height: parent.height; radius: 3
                    border.width: 1; border.color: modelData.best ? hp.acc : nma.containsMouse ? "#4A5468" : "#232936"
                    gradient: Gradient { GradientStop { position: 0; color: nx.modelData.best ? Qt.tint("#141821", Qt.alpha(hp.acc, 0.28)) : "#171C26" } GradientStop { position: 1; color: "#121722" } }
                    MouseArea { id: nma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: win.go("bskill") }
                    Lab { x: 14; y: 14; text: nx.modelData.group + " · " + nx.modelData.tp + " TP"; font.pixelSize: 15 }
                    Row { anchors.right: parent.right; anchors.rightMargin: 14; y: 9; spacing: 4
                        Num { text: nx.modelData.perTp; font.pixelSize: 22; color: hp.acc }
                        Lab { y: 8; text: "/ TP" } }
                    Txt { x: 14; y: 44; width: parent.width - 28; height: 36; text: nx.modelData.label; font.pixelSize: nx.modelData.best ? 31 : 26; font.weight: Font.ExtraBold; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16; verticalAlignment: Text.AlignVCenter
                          Hint { anchors.fill: parent; tip: nx.modelData.tip } }
                    Column {
                        id: bars
                        x: 14; y: 98; width: parent.width - 28
                        readonly property int n: nx.modelData.bars.length
                        readonly property real gap: Math.min(62, (nx.height - 108) / Math.max(1, n))
                        Repeater { model: nx.modelData.bars
                            Item {
                                id: br
                                required property var modelData
                                width: bars.width; height: bars.gap
                                Txt { text: br.modelData.name; font.pixelSize: 18; font.weight: Font.DemiBold }
                                Num { anchors.right: parent.right; font.pixelSize: 17; color: br.modelData.up ? "#3DDC7A" : "#F3F5F9"; text: br.modelData.up ? br.modelData.now + " › " + br.modelData.after : br.modelData.now }
                                Rectangle { y: 26; width: parent.width; height: 8; radius: 2; color: "#262D3B"; clip: true
                                    Rectangle { width: parent.width * br.modelData.have; height: 8; color: "#5C6780" }
                                    Rectangle { x: parent.width * br.modelData.have; width: parent.width * br.modelData.add; height: 8; color: br.modelData.up ? "#3DDC7A" : hp.acc } }
                                Hint { width: parent.width; height: 34; tip: br.modelData.tip }
                            } }
                    }
                } }
        }
    }

    // ------------------------------------------------------------ line and form
    Card {
        id: lc
        visible: hp.ok; x: 10; y: hp.topY + hp.nextH + 10; width: 1330; height: hp.ht - hp.nextH - 10
        title: "YOUR LINE"; note: "LINE & GRADES"; link: true; onLinked: win.go("bline")
        Tag { parent: lc; x: 122; y: 14; text: "UNVERIFIED"; tint: "#FFB547"; visible: hp.ok
              tip: hp.ln.exact ? "The scores and your line are read from the save. The limits of the lines you have not played on come from the game's code." : BeAPro.info.unverified || "" }
        Column { x: 17; y: 4
            Lab { text: "NOW" }
            Txt { text: (hp.ln.name || "") + (hp.ln.pos ? " · " + hp.ln.pos : ""); font.pixelSize: 50; font.weight: Font.ExtraBold } }
        Row {
            x: 290; y: 12; spacing: 34
            Column { Lab { text: hp.ln.exact ? "SCORE" : "SCORE · START VALUE" } Num { text: hp.ln.score || ""; font.pixelSize: 32 } }
            Column { visible: !!hp.ln.next; Lab { text: "TO " + (hp.ln.next ? hp.ln.next.name : "") } Num { text: "+" + (hp.ln.next ? hp.ln.next.gap.toLocaleString(Qt.locale("en_US"), "f", 0) : ""); font.pixelSize: 32; color: "#3DDC7A" } }
            Column { visible: !!hp.ln.below; Lab { text: "CUSHION" } Num { text: hp.ln.below ? hp.ln.below.cushion.toLocaleString(Qt.locale("en_US"), "f", 0) : ""; font.pixelSize: 32; color: "#FFB547" } }
        }
        Row {                                      // special teams, from their own scores
            x: 17; y: 84 + Math.max(0, (lc.bodyHeight - 242) * 0.4); spacing: 10
            Repeater { model: hp.ln.units || []
                Rectangle { id: un; required property var modelData; width: 206; height: 56; radius: 3; color: "#171C26"; border.color: "#232936"
                    Lab { x: 12; y: 7; text: un.modelData.name }
                    Txt { x: 12; y: 25; text: un.modelData.unit ? "UNIT " + un.modelData.unit : "NOT USED"; font.pixelSize: 20 }
                    Num { anchors.right: parent.right; anchors.rightMargin: 12; y: 26; font.pixelSize: 16; color: un.modelData.gap ? "#3DDC7A" : hp.mut; text: un.modelData.gap ? "+" + un.modelData.gap.toLocaleString(Qt.locale("en_US"), "f", 0) : "TOP" }
                    Hint { anchors.fill: parent; tip: un.modelData.score.toLocaleString(Qt.locale("en_US"), "f", 0) + " of 10,000" + (un.modelData.gap ? "\n" + un.modelData.gap.toLocaleString(Qt.locale("en_US"), "f", 0) + " to unit " + (un.modelData.unit === 1 ? 1 : un.modelData.unit === 2 ? 1 : 2) : "") } } }
        }
        Item {                                     // form of the last games at this level
            id: fr
            x: 760; y: 0; width: 552; height: lc.bodyHeight - 86
            readonly property real barH: height - 24
            Rectangle { x: -34; y: 8; width: 1; height: parent.height - 12; color: "#232936" }
            Column { y: 4
                Row { spacing: 6; Lab { text: "FORM" + (hp.fm.level ? " · " + hp.fm.level : "") } Info { width: 15; height: 15; tip: hp.fm.tip || ""; anchors.verticalCenter: parent.verticalCenter } }
                Num { visible: hp.fm.avg !== null && hp.fm.avg !== undefined; text: hp.fm.avg || 0; font.pixelSize: 46; color: hp.fm.avg >= hp.fm.bar ? "#3DDC7A" : "#FFB547" }
                Txt { visible: !(hp.fm.n > 0); text: "NO GAMES YET"; font.pixelSize: 24; color: hp.mut; topPadding: 12 }
                Lab { visible: hp.fm.n > 0; text: (hp.fm.n < hp.fm.window ? hp.fm.n + " OF " + hp.fm.window : "LAST " + hp.fm.window) + " GAMES · BAR " + hp.fm.bar } }
            Item {
                visible: hp.fm.n > 0; x: 200; y: 12; width: parent.width - 200; height: parent.height - 14
                Repeater { model: hp.fm.rows || []
                    Item { id: gb; required property var modelData; required property int index
                        readonly property real w: Math.min(40, parent.width / Math.max(8, hp.fm.rows.length))
                        x: index * w; width: w; height: parent.height
                        Rectangle { x: 3; width: parent.width - 6; anchors.bottom: parent.bottom; height: Math.max(3, parent.height * gb.modelData.form / 100); radius: 2
                                    color: gb.modelData.ok ? "#3DDC7A" : "#FFB547"; opacity: gh.hovered ? 1 : gb.modelData["in"] ? 0.85 : 0.35 }
                        Hint { id: gh; anchors.fill: parent; tip: gb.modelData.tip } } }
                Rectangle { width: parent.width; height: 1; y: parent.height * (1 - (hp.fm.bar || 0) / 100); color: "#B4FFFFFF" }
            }
        }
        Item {                                     // where the score sits, from the farm's last line to the top line
            id: strip
            x: 17; y: lc.bodyHeight - 64; width: lc.width - 34; height: 46
            Repeater { model: hp.ln.bands || []
                Rectangle { id: bd; required property var modelData; x: strip.width * modelData.lo; width: Math.max(2, strip.width * modelData.w - 3); height: 46
                    color: modelData.on ? hp.c.main : "#1C2230"; border.width: modelData.on ? 1 : 0; border.color: hp.acc
                    readonly property real mark: modelData.on ? strip.width * ((hp.ln.at || 0) - modelData.lo) : 0      // his band's name keeps clear of the marker
                    Txt { visible: parent.width > 60; anchors.verticalCenter: parent.verticalCenter
                          x: ((bd.mark > bd.width / 2 ? bd.mark : bd.width + bd.mark) - width) / 2; text: bd.modelData.name.replace(" LINE", "").replace(" PAIR", ""); font.pixelSize: 17; font.weight: Font.DemiBold; color: bd.modelData.on ? "white" : "#9AA3B5" }
                    Hint { anchors.fill: parent; tip: bd.modelData.name + "\n" + Math.round(bd.modelData.lo * 10000).toLocaleString(Qt.locale("en_US"), "f", 0) + " – " + Math.round((bd.modelData.lo + bd.modelData.w) * 10000 - 1).toLocaleString(Qt.locale("en_US"), "f", 0) } } }
            Rectangle { visible: !!hp.ln.pos; x: strip.width * (hp.ln.at || 0) - 2; y: -8; width: 4; height: 62; color: "white" }
        }
    }

    // ------------------------------------------------------------ the week
    component WRow: Item { id: wr; property string label: ""; property string tip: ""; x: 0; width: 558; height: 44
                           Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; text: wr.label; font.pixelSize: 19; font.weight: Font.DemiBold } Sep {}
                           Hint { anchors.fill: parent; tip: wr.tip } }
    Card {
        id: wc
        visible: hp.ok; x: 1350; y: hp.topY; width: 560; height: 226
        title: "THIS WEEK"; note: "PLAN"; link: true; onLinked: win.go("benergy")
        Tag { parent: wc; x: 118; y: 14; text: "UNVERIFIED"; tint: "#FFB547"; tip: "Energy and Health are read from the save. The plan counts 12 energy as one point, as seen in a played career." }
        Txt { visible: !hp.wk.has; x: 16; y: 14; text: "NOT IN THIS SAVE"; font.pixelSize: 20; color: hp.mut }
        Column { visible: !!hp.wk.has; width: parent.width
            WRow { label: "ENERGY"; tip: "12 energy = 1 trait point or X-Factor point"
                Row { anchors.right: parent.right; anchors.rightMargin: 82; anchors.verticalCenter: parent.verticalCenter; spacing: 5
                    Repeater { model: hp.wk.cap || 0; Rectangle { required property int index; width: 19; height: 19; radius: 3; color: index < hp.wk.energy ? hp.acc : "#222836" } } }
                Num { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: hp.wk.energy + "/" + hp.wk.cap; font.pixelSize: 18 } }
            WRow { label: "HEALTH"; tip: "Low Health lowers acceleration, agility, durability, endurance, speed and strength"
                readonly property color tint: hp.wk.health >= 90 ? "#3DDC7A" : hp.wk.health >= 75 ? "#FFB547" : "#FF5A5A"
                Rectangle { anchors.right: parent.right; anchors.rightMargin: 82; anchors.verticalCenter: parent.verticalCenter; width: 283; height: 9; radius: 2; color: "#222836"
                            Rectangle { width: parent.width * (hp.wk.health || 0) / 100; height: 9; radius: 2; color: parent.parent.tint } }
                Num { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: hp.wk.health + "%"; font.pixelSize: 18 } }
            WRow { label: "NEXT ENERGY"; tip: hp.wk.lost > 0 ? "Energy stops at " + hp.wk.cap + ": spend " + hp.wk.lost + " before then or it is gone" : ""
                Row { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 12
                    Rectangle { visible: hp.wk.lost > 0; anchors.verticalCenter: parent.verticalCenter; width: lt.implicitWidth + 16; height: 24; radius: 2; color: "#FFB547"
                                Txt { id: lt; anchors.centerIn: parent; text: "SPEND " + hp.wk.lost + " FIRST"; font.pixelSize: 15; color: "#111" } }
                    Txt { anchors.verticalCenter: parent.verticalCenter; text: hp.wk.refill || ""; font.pixelSize: 19 } } }
            Rectangle { width: 558; height: 45; color: Qt.tint("#141821", Qt.alpha(hp.acc, 0.22))
                Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; text: "AFTER " + (hp.wk.weeks || 0) + " WEEK" + (hp.wk.weeks === 1 ? "" : "S"); font.pixelSize: 19; font.weight: Font.DemiBold }
                Num { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 21; color: "#3DDC7A"
                      text: "+" + (hp.wk.tp || 0) + " TP" + (hp.wk.xfp ? "  +" + hp.wk.xfp + " XFP" : "") } }
        }
    }

    // ------------------------------------------------------------ ratings about to rise
    Card {
        id: cc
        visible: hp.ok; x: 1350; y: hp.topY + 236; width: 560; height: hp.ht - 236
        title: "CLOSEST TO +1"; note: "ALL RATINGS"; link: true; onLinked: win.go("bpro")
        Column {
            width: parent.width
            readonly property int n: Math.max(1, Math.min((hp.d.close || []).length, Math.floor(cc.bodyHeight / 54)))
            Repeater { model: (hp.d.close || []).slice(0, parent.n)
                Item { id: cr; required property var modelData; width: 558; height: cc.bodyHeight / parent.n
                    Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; width: 206; elide: Text.ElideRight; text: cr.modelData.name; font.pixelSize: 19; font.weight: Font.DemiBold }
                    Row { x: 236; anchors.verticalCenter: parent.verticalCenter; spacing: 5
                        Num { text: cr.modelData.now; font.pixelSize: 19 } Txt { text: "›"; font.pixelSize: 19; color: hp.mut } Num { text: cr.modelData.next; font.pixelSize: 19; color: "#3DDC7A" } }
                    Rectangle { x: 334; anchors.verticalCenter: parent.verticalCenter; width: 150; height: 9; radius: 2; color: "#222836"
                                Rectangle { width: parent.width * cr.modelData.pct / 100; height: 9; radius: 2; color: hp.acc } }
                    Num { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: cr.modelData.pct + "%"; font.pixelSize: 15; color: hp.mut }
                    Sep {}
                    Hint { anchors.fill: parent; tip: cr.modelData.tip } } }
        }
    }
}
