import QtQuick
import QtQuick.Shapes
import Nhl27
// One player on a page of his own: banner, then tabs. RATINGS edits him right here.
Item {
    id: pp
    readonly property var i: Player.info || ({})
    readonly property bool gv: !!i.gv                      // GAME VIEW of a scouted player: his hidden numbers stay hidden
    readonly property var c: i.colors || ({ main: "#2B3140", dark: "#171B24", side: "#1C2029" })
    readonly property real topY: 420
    readonly property real ht: height - topY - 10
    readonly property string mut: "#8D95A6"
    component Sep: Rectangle { x: 0; width: parent.width; height: 1; color: "#1B202B"; anchors.bottom: parent.bottom }
    component Lab: Txt { font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
    component Gain: Num { property int v: 0; text: v > 0 ? "+" + v : v < 0 ? "−" + Math.abs(v) : "–"; color: v > 0 ? "#3DDC7A" : v < 0 ? "#FF5A5A" : "#8D95A6"; font.pixelSize: 15 }

    // ------------------------------------------------------------ banner
    Rectangle {
        id: bn
        y: 64; width: 1920; height: 292; clip: true; color: pp.c.dark
        Shape {
            anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
            ShapePath { strokeWidth: -1
                fillGradient: LinearGradient { x1: 0; y1: 0; x2: 1500; y2: 292
                    GradientStop { position: 0; color: pp.c.dark } GradientStop { position: 0.55; color: pp.c.main } GradientStop { position: 1; color: pp.c.dark } }
                startX: 0; startY: 0
                PathLine { x: 1421; y: 0 } PathLine { x: 1370; y: 292 } PathLine { x: 0; y: 292 } PathLine { x: 0; y: 0 } }
            ShapePath { strokeWidth: -1
                fillGradient: LinearGradient { x1: 1400; y1: 0; x2: 1920; y2: 292
                    GradientStop { position: 0; color: pp.c.side } GradientStop { position: 1; color: Qt.darker(pp.c.side, 1.5) } }
                startX: 1421; startY: 0
                PathLine { x: 1920; y: 0 } PathLine { x: 1920; y: 292 } PathLine { x: 1370; y: 292 } PathLine { x: 1421; y: 0 } }
        }
        Rink { anchors.fill: parent }
        Logo { x: 330; y: -46; size: 400; opacity: 0.2; letters: false; source: pp.i.logo || "" }
        Num { x: 20; y: 14; text: pp.i.jersey || ""; font.pixelSize: 150; font.letterSpacing: -6; color: "#33FFFFFF" }
        Image { x: 36; anchors.bottom: parent.bottom; height: 282; width: height * 512 / 340; source: pp.i.face || ""; asynchronous: true; smooth: true; mipmap: true; fillMode: Image.PreserveAspectFit }
        Txt { x: 500; y: 32; text: pp.i.first || ""; font.pixelSize: 44; font.weight: Font.Medium }
        Txt { id: ln; x: 500; y: 78; width: 740; height: 84; text: pp.i.last || ""; font.pixelSize: 80; font.weight: Font.ExtraBold; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 40; verticalAlignment: Text.AlignVCenter }
        Rectangle { x: 500; y: 164; width: Math.min(740, ln.contentWidth); height: 5; color: "white" }
        Row { x: 500; y: 184; spacing: 14
            Logo { size: 36; letters: false; source: pp.i.logo || ""; visible: !!pp.i.logo }
            Txt { anchors.verticalCenter: parent.verticalCenter; text: pp.i.team || ""; font.pixelSize: 23; font.weight: Font.DemiBold; font.underline: tma2.containsMouse
                  MouseArea { id: tma2; anchors.fill: parent; anchors.leftMargin: -50; anchors.topMargin: -6; anchors.bottomMargin: -6; hoverEnabled: true; enabled: pp.i.club >= 0; cursorShape: Qt.PointingHandCursor
                              onClicked: { Team.select(pp.i.club); win.go("team") } } }
            Repeater { model: pp.i.tags || []
                Rectangle { required property var modelData; anchors.verticalCenter: parent.verticalCenter; width: tg.implicitWidth + 16; height: 24; radius: 2; color: modelData.color
                            Txt { id: tg; anchors.centerIn: parent; text: parent.modelData.text; font.pixelSize: 15; color: "#111" } } } }
        Row { x: 500; y: 236; spacing: 17
            Repeater { model: pp.i.bits || []
                Row { required property string modelData; required property int index; spacing: 17
                      Rectangle { visible: parent.index > 0; width: 1; height: 14; anchors.verticalCenter: parent.verticalCenter; color: "#80FFFFFF" }
                      Txt { text: parent.modelData; font.pixelSize: 20; font.weight: Font.DemiBold } } } }
        Item {                                     // the overall
            x: 1222; y: 40; width: 260; height: 230
            Txt { anchors.horizontalCenter: parent.horizontalCenter; text: "OVERALL"; font.pixelSize: 21; font.weight: Font.DemiBold; color: "#B4FFFFFF" }
            Num { width: parent.width; height: 150; y: 24; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; text: pp.i.ovr || ""
                  font.pixelSize: 146; font.letterSpacing: -6; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 50 }
            Num { anchors.horizontalCenter: parent.horizontalCenter; y: 184; font.pixelSize: 19
                  readonly property var s: pp.i.since || ({})
                  readonly property bool edited: (pp.i.d || 0) !== 0
                  visible: edited || (s.d !== undefined && s.d !== 0)
                  readonly property int v: edited ? pp.i.d : s.d || 0
                  text: (v > 0 ? "▲ " : "▼ ") + Math.abs(v) + (edited ? " PENDING" : " SINCE " + s.when)
                  color: v > 0 ? "#7CF0A8" : "#FF9A9A" }
        }
        Grid {
            x: 1566; y: 44; columns: 2; columnSpacing: 0; rowSpacing: 0
            Repeater { model: pp.i.facts || []
                Item { id: fc; required property var modelData; width: 164; height: 73
                    Txt { text: fc.modelData[0]; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#B4FFFFFF" }
                    Txt { y: 17; width: 156; height: 38; verticalAlignment: Text.AlignVCenter; text: fc.modelData[1]; font.pixelSize: 29; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 15 } } }
        }
    }

    // ------------------------------------------------------------ tabs
    Rectangle {
        y: 356; width: 1920; height: 54; color: "#0C0E13"
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#232936" }
        Row { x: 9; height: 53
            Repeater { model: pp.i.tabs || []
                Item { id: tb; required property var modelData; width: tt.implicitWidth + 34; height: 53
                    Txt { id: tt; anchors.centerIn: parent; text: tb.modelData.label; font.pixelSize: 20; font.weight: Font.DemiBold; color: tb.modelData.on || tma.containsMouse ? "white" : pp.mut }
                    Rectangle { visible: tb.modelData.on; x: 17; width: parent.width - 34; height: 4; anchors.bottom: parent.bottom; color: App.header.accent }
                    MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Player.setTab(tb.modelData.key) } } } }
        Row { anchors.right: parent.right; anchors.rightMargin: 20; height: 53; spacing: 8
            Chip { anchors.verticalCenter: parent.verticalCenter; height: 34; width: 38; text: "‹"; fontSize: 22; enabled_: !!pp.i.prev; onClicked: Player.step(-1) }
            Lab { anchors.verticalCenter: parent.verticalCenter; width: 92; horizontalAlignment: Text.AlignHCenter; text: pp.i.place || ""; font.pixelSize: 16 }
            Chip { anchors.verticalCenter: parent.verticalCenter; height: 34; width: 38; text: "›"; fontSize: 22; enabled_: !!pp.i.next; onClicked: Player.step(1) }
            Item { width: 6; height: 1 }
            Chip { anchors.verticalCenter: parent.verticalCenter; height: 34; fontSize: 16; text: "ALL PLAYERS"; onClicked: win.go("players") } }
    }
    Txt { visible: !pp.i.ready; x: 65; y: pp.topY + 30; text: "NO PLAYER SELECTED"; font.pixelSize: 24; color: pp.mut }

    component Hidden: Column {                     // a scouted player: nothing the game would not show
        anchors.centerIn: parent; spacing: 14
        Txt { anchors.horizontalCenter: parent.horizontalCenter; text: "HIDDEN IN GAME VIEW"; font.pixelSize: 22; color: pp.mut }
        Chip { anchors.horizontalCenter: parent.horizontalCenter; text: "SHOW TRUE VALUES"; onClicked: View.toggle() }
    }

    // ------------------------------------------------------------ the growth chart
    component Chart: Card {
        id: ch
        readonly property var g: Player.growth || ({})
        readonly property var pts: g.points || []
        readonly property real x0: 60
        readonly property real x1: width - 46
        readonly property real y0: 22
        readonly property real y1: bodyHeight - 48
        function px(t) { return x0 + 34 + t * (x1 - x0 - 68) }
        function py(v) { return y1 - (v - g.lo) / Math.max(1, g.hi - g.lo) * (y1 - y0) }
        title: "GROWTH"
        Row { visible: !pp.gv; parent: ch; anchors.right: parent.right; anchors.rightMargin: 16; y: 18; spacing: 8
            Rectangle { width: 16; height: 3; anchors.verticalCenter: parent.verticalCenter; color: App.header.accent }
            Lab { text: "OVERALL"; font.pixelSize: 15 }
            Item { width: 6; height: 1 }
            Repeater { model: 2; Rectangle { width: 7; height: 2; anchors.verticalCenter: parent ? parent.verticalCenter : undefined; color: pp.mut } }
            Lab { text: "PROJECTED"; font.pixelSize: 15 } }
        Hidden { visible: pp.gv }
        Item {
            anchors.fill: parent; visible: !pp.gv && ch.pts.length > 0
            Repeater {                              // grid
                model: ch.pts.length ? Math.floor((ch.g.hi - ch.g.lo) / ch.g.step) + 1 : 0
                Item { id: gr; required property int index; readonly property int v: ch.g.lo + index * ch.g.step
                    Rectangle { x: ch.x0; width: ch.x1 - ch.x0; height: 1; y: ch.py(gr.v); color: "#232936" }
                    Num { x: 14; width: 32; horizontalAlignment: Text.AlignRight; y: ch.py(gr.v) - 9; text: gr.v; font.pixelSize: 14; color: pp.mut } } }
            Repeater {                              // the season's dates
                model: ch.g.marks || []
                Item { id: mk; required property var modelData; required property int index
                    readonly property bool room: index === 0 || ch.px(modelData.t) - ch.px(ch.g.marks[index - 1].t) > 74
                    Column { x: ch.px(mk.modelData.t); y: ch.y0; spacing: 5; Repeater { model: Math.max(0, Math.floor((ch.y1 - ch.y0) / 10)); Rectangle { width: 1; height: 5; color: "#2D3444" } } }
                    Lab { visible: mk.room; x: ch.px(mk.modelData.t) - implicitWidth / 2; y: ch.y1 + 10; text: mk.modelData.text; font.pixelSize: 15 } } }
            Shape {
                anchors.fill: parent; preferredRendererType: Shape.CurveRenderer; visible: ch.pts.length > 1
                ShapePath { strokeWidth: -1; fillColor: Qt.alpha(App.header.accent, 0.15)
                    PathPolyline { path: ch.pts.length < 2 ? [] : [Qt.point(ch.px(ch.pts[0].t), ch.y1)].concat(ch.pts.map(p => Qt.point(ch.px(p.t), ch.py(p.ovr))), [Qt.point(ch.px(ch.pts[ch.pts.length - 1].t), ch.y1), Qt.point(ch.px(ch.pts[0].t), ch.y1)]) } }
                ShapePath { strokeWidth: 2; strokeColor: "#8D95A6"; fillColor: "transparent"; strokeStyle: ShapePath.DashLine; dashPattern: [4, 3]
                    PathPolyline { path: ch.pts.map(p => Qt.point(ch.px(p.t), ch.py(p.proj))) } }
                ShapePath { strokeWidth: 4; strokeColor: App.header.accent; fillColor: "transparent"; joinStyle: ShapePath.RoundJoin
                    PathPolyline { path: ch.pts.map(p => Qt.point(ch.px(p.t), ch.py(p.ovr))) } }
            }
            Repeater {
                model: ch.pts
                Item { id: pt; required property var modelData; required property int index
                    readonly property bool said: index === 0 || index === ch.pts.length - 1 || modelData.ovr !== ch.pts[index - 1].ovr
                    x: ch.px(modelData.t); y: ch.py(modelData.ovr)
                    Rectangle { visible: ch.pts.length === 1; x: -5; width: 10; height: 2; y: ch.py(pt.modelData.proj) - pt.y - 1; color: pp.mut }
                    Rectangle { x: -7; y: -7; width: 14; height: 14; radius: 7; color: "white"; border.color: App.header.accent; border.width: 3 }
                    Num { visible: pt.said && !pma.containsMouse; x: -implicitWidth / 2; y: -34; text: pt.modelData.ovr; font.pixelSize: 18 }
                    Lab { visible: ch.pts.length === 1; x: -implicitWidth / 2; y: ch.y1 - pt.y + 10; text: pt.modelData.date; font.pixelSize: 15 }
                    Rectangle { visible: pma.containsMouse; z: 5; objectName: "overlay"; x: Math.min(-width / 2, ch.width - pt.x - width - 12); y: -52; width: pl.implicitWidth + 24; height: 34; radius: 3; color: "#F21A1F2A"; border.color: "#394153"
                                Txt { id: pl; anchors.centerIn: parent; font.pixelSize: 16; text: pt.modelData.date + "  ·  " + pt.modelData.ovr + "  ·  PROJECTED " + pt.modelData.proj } }
                    MouseArea { id: pma; x: -14; y: -14; width: 28; height: 28; hoverEnabled: true } } }
        }
    }
    component StatBoxes: Card {
        id: sb
        readonly property var bx: (Player.stats || {}).boxes || []
        Row { visible: sb.bx.length > 0
            Repeater { model: sb.bx
                Item { id: bx; required property var modelData; required property int index; width: (sb.width - 2) / sb.bx.length; height: sb.bodyHeight
                    Rectangle { visible: bx.index > 0; width: 1; height: parent.height; color: "#232936" }
                    Lab { x: 16; y: 11; text: bx.modelData.k }
                    Num { x: 16; y: 32; text: bx.modelData.v; font.pixelSize: 30; color: bx.modelData.good > 0 ? "#3DDC7A" : bx.modelData.good < 0 ? "#FF5A5A" : "#F3F5F9" }
                    Lab { x: 16; y: 74; text: bx.modelData.sub; font.pixelSize: 15 } } } }
        Lab { visible: sb.bx.length === 0; anchors.centerIn: parent; text: "NO GAMES PLAYED YET"; font.pixelSize: 18 }
    }
    component Cats: Card {
        id: ct
        readonly property var g: Player.growth || ({})
        readonly property var rows: g.cats || []
        title: "RATINGS"; note: pp.gv ? "SCOUTED" : g.since ? "SINCE " + g.since : ""
        Repeater { model: ct.rows
            Item { id: cr; required property var modelData; required property int index
                readonly property int d: modelData.d
                y: index * height; width: ct.width - 2; height: ct.bodyHeight / Math.max(1, ct.rows.length)
                Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; width: 124; elide: Text.ElideRight; text: cr.modelData.name; font.pixelSize: 18; font.weight: Font.DemiBold }
                Rectangle { id: bar; x: 146; anchors.verticalCenter: parent.verticalCenter; width: ct.width - 146 - (pp.gv ? 96 : 116); height: 9; radius: 2; color: "#222836"
                    function w(v) { return width * Math.max(0, Math.min(1, pp.gv ? v / 99 : (v - 50) / 49)) }
                    Rectangle { height: 9; radius: 2; width: bar.w(cr.modelData.value); color: cr.d > 0 ? App.header.accent : Qt.darker(App.header.accent, 1.7) }
                    Rectangle { visible: cr.d !== 0; height: 9; radius: 2; width: bar.w(Math.min(cr.modelData.value, cr.modelData.was)); color: Qt.darker(App.header.accent, 1.7) } }
                Num { anchors.right: parent.right; anchors.rightMargin: pp.gv ? 16 : 60; anchors.verticalCenter: parent.verticalCenter; text: cr.modelData.text }
                Gain { visible: !pp.gv && !!ct.g.since; anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; v: cr.d }
                Sep { visible: cr.index < ct.rows.length - 1 } } }
    }
    component Levers: Card {
        id: lv
        readonly property var rows: (App.cardValues.levers || []).slice(0, 5)
        title: "RAISES HIS OVERALL FASTEST"; note: "PER +1"
        Lab { visible: lv.rows.length === 0; anchors.centerIn: parent; text: "ALL AT THEIR CAP"; font.pixelSize: 18 }
        Repeater { model: lv.rows
            Item { id: lr; required property var modelData; required property int index; y: index * height; width: lv.width - 2; height: Math.min(64, lv.bodyHeight / lv.rows.length)
                Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.label; font.pixelSize: 18 }
                Num { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.gain; font.pixelSize: 18; color: "#3DDC7A" }
                Sep { visible: lr.index < lv.rows.length - 1 } } }
    }

    Loader {
        x: 0; y: pp.topY; width: 1920; height: pp.ht; active: !!pp.i.ready
        sourceComponent: ({ overview: overview, ratings: ratings, stats: stats, growth: growth, contract: contract, lines: lines, morale: morale })[pp.i.tab] || overview
    }

    // ------------------------------------------------------------ OVERVIEW
    Component {
        id: overview
        Item {
            Chart { x: 10; width: 1172; height: parent.height - 120 }
            StatBoxes { x: 10; y: parent.height - 110; width: 1172; height: 110 }
            Cats { id: cts; x: 1192; width: 718; height: pp.gv ? parent.height : Math.round((parent.height - 10) * 0.59) }
            Levers { visible: !pp.gv; x: 1192; y: cts.height + 10; width: 718; height: parent.height - cts.height - 10 }
        }
    }

    // ------------------------------------------------------------ RATINGS (editing)
    Component {
        id: ratings
        Item {
            id: rt
            readonly property var lay: App.cardLayout
            readonly property var val: App.cardValues
            readonly property var seen: val.gv && val.gv.v ? val.gv.v : null
            readonly property var unknown: ({ text: "?", mark: "", bar: 0 })      // no report on it: never the true number
            readonly property var bl: lay.blocks || []
            readonly property real blockH: height - 132
            Repeater {
                model: rt.bl
                Card {
                    id: blk
                    required property var modelData
                    required property int index
                    readonly property var cv: rt.val.v ? rt.val.v[modelData.code] : undefined
                    readonly property var sv: rt.seen ? rt.seen[modelData.code] || rt.unknown : undefined
                    width: (1900 - 10 * (rt.bl.length - 1)) / Math.max(1, rt.bl.length); height: rt.blockH
                    x: 10 + index * (width + 10)
                    title: modelData.name
                    Row { parent: blk; anchors.right: parent.right; anchors.rightMargin: 16; y: 12; spacing: 8
                        Delta { visible: !blk.sv && value !== 0; value: blk.cv ? blk.cv.d : 0; anchors.verticalCenter: parent.verticalCenter }
                        Num { text: blk.sv ? blk.sv.text + " ★" : blk.cv ? blk.cv.value : ""; font.pixelSize: 24 } }
                    Rectangle { x: 16; y: 4; width: parent.width - 32; height: 5; radius: 2; color: "#222836"
                        Rectangle { height: 5; radius: 2; width: parent.width * (blk.sv ? blk.sv.bar : blk.cv ? blk.cv.value : 0) / 99; color: App.header.accent } }
                    Repeater { model: blk.modelData.items
                        Item { id: it; required property var modelData; required property int index
                            readonly property var rv: rt.val.v ? rt.val.v[modelData.code] : undefined
                            readonly property var sv: rt.seen ? rt.seen[modelData.code] || rt.unknown : undefined
                            y: 24 + index * height; width: blk.width - 2; height: Math.min(66, (blk.bodyHeight - 30) / Math.max(5, blk.modelData.items.length))
                            Txt { x: 16; width: parent.width - 134; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: it.modelData.label; font.pixelSize: 19; font.weight: Font.DemiBold }
                            Row { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                                Delta { visible: !it.sv && value !== 0; value: it.rv ? it.rv.d : 0; anchors.verticalCenter: parent.verticalCenter }
                                Txt { visible: !!it.sv && it.sv.mark !== ""; text: it.sv ? it.sv.mark : ""; color: "#FFB547"; font.pixelSize: 15; anchors.verticalCenter: parent.verticalCenter }
                                RatingBox { width: 56; height: 34; code: it.modelData.code; value: it.rv ? it.rv.value : 0; delta: it.sv ? 0 : it.rv ? it.rv.d : 0
                                            shown: it.sv ? it.sv.text : ""; locked: rt.lay.consistent === false } }
                            Sep { visible: it.index < blk.modelData.items.length - 1 } } }
                }
            }
            Card {                                 // growth target, potential, and what to do with the edits
                x: 10; y: rt.height - 122; width: 1900; height: 122
                readonly property var g: rt.val.growth || ({})
                readonly property var pot: rt.val.potential || ({})
                id: ed
                Hidden { visible: pp.gv }
                Lab { visible: !pp.gv; x: 20; y: 16; text: "GROWTH TARGET"; font.pixelSize: 15 }
                Row { visible: !pp.gv && !!ed.g.available; x: 20; y: 42; spacing: 8
                    Chip { text: "−"; width: 42; height: 42; fontSize: 22; enabled_: ed.g.target > 0; onClicked: App.bumpTarget(-1) }
                    Rectangle { width: 74; height: 42; radius: 3; color: ed.g.explicit ? "#2A3DDC7A" : "#14FFFFFF"; border.color: ed.g.reached === false ? "#FFB547" : ed.g.explicit ? "#3DDC7A" : "#28FFFFFF"
                        Num { anchors.centerIn: parent; text: ed.g.target === undefined ? "" : ed.g.target; font.pixelSize: 25 }
                        MouseArea { anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton; onWheel: function(w) { App.bumpTarget(w.angleDelta.y > 0 ? 1 : -1) }
                                    onClicked: function(m) { if (m.button === Qt.RightButton) App.clearTarget() } } }
                    Chip { text: "+"; width: 42; height: 42; fontSize: 22; enabled_: ed.g.target < 99; onClicked: App.bumpTarget(1) }
                    Chip { visible: !!ed.g.explicit; text: "RESET"; height: 42; fontSize: 16; onClicked: App.clearTarget() } }
                Txt { visible: !pp.gv; x: ed.g.explicit ? 300 : 220; y: 42; width: pots.x - x - 20; height: 42; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; font.pixelSize: 18
                      color: ed.g.available === false || ed.g.reached === false ? "#FFB547" : "#C6CBD6"
                      text: ed.g.available === false ? "NO GROWTH TARGET FOR THIS PLAYER TYPE YET" : ed.g.reached === false ? "CAN'T REACH " + ed.g.target + " · CLOSEST " + ed.g.closest
                          : (ed.g.target !== ed.g.stored ? ed.g.stored + " → " + ed.g.target + "  ·  " : "") + (ed.g.plus >= 0 ? "+" : "") + ed.g.plus + " THIS SEASON"
                            + ((ed.g.ceiling || {}).written && ed.g.ceiling.then !== ed.g.ceiling.now ? "  ·  CEILING " + ed.g.ceiling.now + " → " + ed.g.ceiling.then : "") }
                Row { id: pots; visible: !pp.gv; x: 700; y: 42; spacing: 10
                    Drop { height: 42; width: Math.min(natural, 250); opacity: ed.pot.tier && !ed.pot.tier.shown ? 0.45 : 1; label: "POTENTIAL"; value: ed.pot.tier ? ed.pot.tier.text : ""
                           options: ed.pot.tier ? ed.pot.tier.options : []; onPicked: (v) => App.setPotential("tier", v) }
                    Drop { height: 42; width: Math.min(natural, 230); opacity: ed.pot.accuracy && !ed.pot.accuracy.shown ? 0.45 : 1; label: "CONFIDENCE"; value: ed.pot.accuracy ? ed.pot.accuracy.text : ""
                           options: ed.pot.accuracy ? ed.pot.accuracy.options : []; onPicked: (v) => App.setPotential("accuracy", v) }
                    Tag { readonly property bool th: !!ed.pot.tier && !ed.pot.tier.shown
                          readonly property bool ah: !!ed.pot.accuracy && !ed.pot.accuracy.shown
                          visible: th || ah; anchors.verticalCenter: parent.verticalCenter
                          text: th && ah ? "IN-GAME: BY OVERALL · EXACT" : th ? "IN-GAME: BY OVERALL" : "IN-GAME: EXACT"
                          tip: "The game shows these labels only for developing players. From age 26 the label follows his overall." } }
                Lab { visible: !pp.gv; x: 700; y: 16; text: "LABELS"; font.pixelSize: 15 }
                Row { visible: !pp.gv; anchors.right: parent.right; anchors.rightMargin: 20; y: 42; spacing: 10
                    Chip { text: "REVERT"; enabled_: !!rt.val.pending; onClicked: App.revertPlayer(rt.lay.rec) }
                    Chip { text: "IDENTITY…"; onClicked: win.identityRec = rt.lay.rec }
                    Chip { text: "REVIEW CHANGES"; enabled_: App.header.pendingRatings > 0; onClicked: win.go("review") } }
                Lab { visible: !pp.gv; x: 20; y: 94; width: 1860; elide: Text.ElideRight; font.pixelSize: 15
                      readonly property bool old: App.review.mode === "current"
                      color: rt.lay.lockText || old ? "#FFB547" : "#8D95A6"
                      text: rt.lay.lockText ? rt.lay.lockText : old ? "'THIS SEASON ONLY' EDITS FADE AS THE GAME SIMS · USE 'KEEP PROGRESS' (REVIEW)"
                          : (rt.val.levers || []).length ? "PER +1:   " + rt.val.levers.map(l => l.label + " " + l.gain).join("   ·   ") : "ALL OVERALL RATINGS AT THEIR CAP" }
            }
        }
    }

    // ------------------------------------------------------------ STATISTICS
    Component {
        id: stats
        Item {
            id: sp
            readonly property var s: Player.stats || ({})
            StatBoxes { x: 10; width: 1172; height: 110 }
            Card {
                id: tbl
                x: 10; y: 120; width: 1172; height: parent.height - 120; title: "SEASONS"
                readonly property var cols: sp.s.cols || []
                readonly property real cw: (width - 330) / Math.max(1, cols.length)
                Repeater { model: tbl.cols; Lab { required property string modelData; required property int index; x: 320 + index * tbl.cw; width: tbl.cw - 14; horizontalAlignment: Text.AlignRight; y: 2; text: modelData } }
                Lab { visible: (sp.s.rows || []).length === 0; anchors.centerIn: parent; text: "NO GAMES IN THIS SAVE YET"; font.pixelSize: 18 }
                ListView {
                    y: 26; width: parent.width; height: parent.height - 26; clip: true; model: sp.s.rows || []; boundsBehavior: Flickable.StopAtBounds
                    delegate: Item { id: sr; required property var modelData; width: tbl.width - 2; height: 50
                        Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.season; font.pixelSize: 19 }
                        Logo { x: 96; size: 30; letters: false; anchors.verticalCenter: parent.verticalCenter; source: sr.modelData.logo }
                        Txt { x: 136; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.abbr; font.pixelSize: 18 }
                        Lab { x: 186; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.po ? "PLAYOFFS" : sr.modelData.league === "NHL" ? "REGULAR SEASON" : sr.modelData.league + " SEASON"; font.pixelSize: 15; color: sr.modelData.po ? "#D8B25A" : pp.mut }
                        Repeater { model: sr.modelData.cells; Num { required property string modelData; required property int index; x: 320 + index * tbl.cw; width: tbl.cw - 14; horizontalAlignment: Text.AlignRight
                                   anchors.verticalCenter: parent ? parent.verticalCenter : undefined; text: modelData; font.pixelSize: 17 } }
                        Sep {} }
                }
            }
            Card {
                id: rk
                x: 1192; width: 718; height: parent.height; title: "NHL RANK"; note: sp.s.season || ""
                readonly property var rows: sp.s.ranks || []
                Lab { visible: rk.rows.length === 0; anchors.centerIn: parent; text: "NO NHL GAMES THIS SEASON"; font.pixelSize: 18 }
                Repeater { model: rk.rows
                    Item { id: rr; required property var modelData; required property int index; y: index * height; width: rk.width - 2; height: Math.min(96, rk.bodyHeight / rk.rows.length)
                        Num { x: 16; width: 92; anchors.verticalCenter: parent.verticalCenter; text: "#" + rr.modelData.rank; font.pixelSize: 25; color: rr.modelData.rank <= 25 ? App.header.accent : "#F3F5F9" }
                        Txt { x: 116; y: rr.height / 2 - 24; text: rr.modelData.name; font.pixelSize: 18; font.weight: Font.DemiBold }
                        Lab { anchors.right: parent.right; anchors.rightMargin: 96; y: rr.height / 2 - 20; text: "OF " + rr.modelData.of }
                        Rectangle { x: 116; y: rr.height / 2 + 8; width: rk.width - 116 - 98; height: 7; radius: 2; color: "#222836"; Rectangle { height: 7; radius: 2; width: parent.width * rr.modelData.bar; color: App.header.accent } }
                        Num { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.value; font.pixelSize: 21 }
                        Sep { visible: rr.index < rk.rows.length - 1 } } }
            }
        }
    }

    // ------------------------------------------------------------ GROWTH: every recorded save
    Component {
        id: growth
        Item {
            Card {
                id: gt
                readonly property var g: Player.growth || ({})
                readonly property var cols: ["OVERALL", "PROJECTED"].concat(g.names || [])
                readonly property real cw: (width - 200) / Math.max(1, cols.length)
                x: 10; width: 1392; height: parent.height; title: "RECORD"
                tip: "One line for every in-game date you have opened this franchise on. Open or refresh the manager after a sim to add one."
                Hidden { visible: pp.gv }
                Repeater { model: pp.gv ? [] : gt.cols; Lab { required property string modelData; required property int index; x: 190 + index * gt.cw; width: gt.cw - 14; horizontalAlignment: Text.AlignRight; y: 2; text: modelData } }
                ListView {
                    visible: !pp.gv; y: 26; width: parent.width; height: parent.height - 26; clip: true; model: gt.g.rows || []; boundsBehavior: Flickable.StopAtBounds
                    delegate: Item { id: rw; required property var modelData; width: gt.width - 2; height: 52
                        Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; text: rw.modelData.date; font.pixelSize: 19 }
                        Repeater { model: rw.modelData.cells
                            Item { id: gcell; required property var modelData; required property int index; x: 190 + index * gt.cw; width: gt.cw - 14; height: 52
                                Num { id: gn; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: gcell.modelData.v; font.pixelSize: gcell.index === 0 ? 22 : 18; color: gcell.index === 0 ? "#F3F5F9" : "#C6CBD6" }
                                Gain { visible: gcell.modelData.d !== 0; anchors.right: gn.left; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; v: gcell.modelData.d; font.pixelSize: 14 } } }
                        Sep {} }
                }
            }
            Card {
                id: ol
                readonly property var rows: Player.outlook
                x: 1412; width: 498; height: parent.height; title: "OUTLOOK"
                Hidden { visible: pp.gv }
                Repeater { model: ol.rows
                    Item { id: or; required property var modelData; required property int index; y: index * 92; width: ol.width - 2; height: 92
                        Lab { x: 16; y: 17; text: or.modelData.k; font.pixelSize: 16 }
                        Row { x: 16; y: 38; spacing: 10; Num { id: ov; text: or.modelData.v; font.pixelSize: 31 }
                              Gain { visible: !!or.modelData.d; v: or.modelData.d || 0; font.pixelSize: 19; anchors.verticalCenter: ov.verticalCenter } }
                        Txt { anchors.right: parent.right; anchors.rightMargin: 16; y: 48; text: or.modelData.sub; font.pixelSize: 17; color: or.modelData.sub === "BREAKOUT" ? "#3DDC7A" : or.modelData.sub === "SLIDE" ? "#FF5A5A" : "#FFB547" }
                        Tag { visible: !!or.modelData.est; anchors.right: parent.right; anchors.rightMargin: 16; y: 14; text: "ESTIMATE"; tip: "Worked out from the game's own rules with his numbers of today." }
                        Sep {} } }
                Row { visible: !pp.gv; x: 16; anchors.bottom: parent.bottom; anchors.bottomMargin: 18; Chip { text: "SET HIS GROWTH TARGET  ›"; onClicked: Player.setTab("ratings") } }
            }
        }
    }

    // ------------------------------------------------------------ CONTRACT
    Component {
        id: contract
        Item {
            id: cp
            readonly property var k: Player.contract || ({})
            Card {
                x: 10; width: 1900; height: 128
                Row { Repeater { model: cp.k.facts || []
                    Item { id: cf; required property var modelData; required property int index; width: 1898 / Math.max(1, (cp.k.facts || []).length); height: 126
                        Rectangle { visible: cf.index > 0; width: 1; height: parent.height; color: "#232936" }
                        Lab { x: 20; y: 16; text: cf.modelData.k; font.pixelSize: 15 }
                        Num { x: 20; y: 38; text: cf.modelData.v; font.pixelSize: 31 }
                        Lab { x: 20; y: 88; text: cf.modelData.sub; font.pixelSize: 16 } } } }
            }
            Card {
                id: cs
                readonly property var rows: cp.k.seasons || []
                x: 10; y: 138; width: 1900; height: Math.min(330, parent.height - 138 - 64); title: "SEASON BY SEASON"
                Lab { visible: cs.rows.length === 0; anchors.centerIn: parent; text: "NO CONTRACT"; font.pixelSize: 20 }
                Row { x: 16; y: 10; spacing: 10
                    Repeater { model: cs.rows
                        Rectangle { id: cy; required property var modelData; required property int index
                            width: Math.min(300, (cs.width - 34 - 10 * (cs.rows.length - 1)) / cs.rows.length); height: cs.bodyHeight - 26; radius: 3
                            color: index === 0 ? Qt.alpha(App.header.accent, 0.16) : "#171B24"; border.color: index === 0 ? App.header.accent : "#232936"
                            Txt { x: 16; y: 16; text: cy.modelData.season; font.pixelSize: 22 }
                            Lab { x: 16; y: 46; text: cy.modelData.age; font.pixelSize: 16 }
                            Num { x: 16; y: 84; width: parent.width - 24; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 14; text: cy.modelData.hit; font.pixelSize: 26 }
                            Rectangle { visible: cy.modelData.clause !== ""; x: 16; y: 136; width: ccl.implicitWidth + 18; height: 28; radius: 2; color: "#C9A0FF"; Txt { id: ccl; anchors.centerIn: parent; text: cy.modelData.clause; font.pixelSize: 17; color: "#111" } }
                            Lab { x: 16; y: 172; text: cy.modelData.teams; font.pixelSize: 16 } } } }
            }
            Row { x: 10; y: cs.y + cs.height + 14; spacing: 10
                Chip { visible: !!cp.k.own && !!cp.k.nhl; text: "BUYOUT & RETAINED SALARY  ›"; onClicked: { Contracts.select(pp.i.rec); Contracts.setTool("buyout"); win.go("contracts") } }
                Chip { visible: !!cp.k.nhl; text: "TRADE BUILDER  ›"; onClicked: win.go("trades") } }
        }
    }

    // ------------------------------------------------------------ LINES & FIT
    Component {
        id: lines
        Item {
            id: lp
            readonly property var l: Player.lines || ({})
            Lab { visible: (lp.l.units || []).length === 0; x: 40; y: 40; text: "NOT ON A LINE"; font.pixelSize: 20 }
            Repeater {
                model: lp.l.units || []
                Card {
                    id: uc
                    required property var modelData
                    required property int index
                    readonly property int n: lp.l.units.length
                    x: 10; width: 1172; height: Math.min(250, (lp.height - 10 * (n - 1)) / Math.max(1, n)); y: index * (height + 10)
                    title: modelData.name
                    Row { parent: uc; anchors.right: parent.right; anchors.rightMargin: 16; y: 12; spacing: 12
                        Num { anchors.verticalCenter: parent.verticalCenter; text: uc.modelData.boost; font.pixelSize: 16; color: "#8D95A6" }
                        Lab { anchors.verticalCenter: parent.verticalCenter; text: "CHEMISTRY"; font.pixelSize: 15 }
                        Num { text: uc.modelData.chem; font.pixelSize: 24; color: uc.modelData.color } }
                    Row { x: 16; y: 2; spacing: 10
                        Repeater { model: uc.modelData.mates
                            Rectangle { id: mt; required property var modelData; width: (uc.width - 34 - 10 * (uc.modelData.mates.length - 1)) / uc.modelData.mates.length; height: uc.bodyHeight - 16; radius: 3; clip: true
                                color: modelData.me ? Qt.alpha(App.header.accent, 0.16) : "#171B24"; border.color: modelData.me ? App.header.accent : "#232936"
                                Face { id: mf; x: 8; anchors.bottom: parent.bottom; width: Math.min(116, parent.width * 0.42, parent.height * 1.1); source: mt.modelData.face }
                                Txt { x: mf.x + mf.width + 10; y: parent.height / 2 - 34; width: parent.width - x - 8; elide: Text.ElideRight; text: mt.modelData.name; font.pixelSize: 19 }
                                Num { x: mf.x + mf.width + 10; y: parent.height / 2 - 6; text: mt.modelData.ovr; font.pixelSize: 24 }
                                MouseArea { anchors.fill: parent; enabled: !mt.modelData.me; cursorShape: Qt.PointingHandCursor; onClicked: App.showPlayer(mt.modelData.rec) } } } }
                }
            }
            Card {
                id: ft
                readonly property var f: lp.l.fit || ({})
                readonly property var dims: lp.l.dims || []
                x: 1192; width: 718; height: parent.height; title: "FIT TO YOUR COACH"; note: f.value !== undefined ? f.line + "  ·  " + f.label : ""
                tip: "How well his style suits your head coach's system. A hint: it has no effect on your games."
                Lab { visible: ft.dims.length === 0; anchors.centerIn: parent; text: App.cardLayout.kind === "goalie" ? "GOALIES HAVE NO FIT" : "NOT SCOUTED"; font.pixelSize: 18 }
                Num { visible: ft.dims.length > 0; x: 16; y: 8; text: ft.f.value === undefined ? "" : ft.f.value; font.pixelSize: 54 }
                Rectangle { visible: ft.dims.length > 0; x: 130; y: 34; width: ft.width - 150; height: 12; radius: 2; color: "#222836"; Rectangle { height: 12; radius: 2; width: parent.width * (ft.f.value || 0) / 100; color: ft.f.label === "GOOD" ? "#3DDC7A" : ft.f.label === "OKAY" ? "#FFB547" : "#FF5A5A" } }
                Lab { visible: ft.dims.length > 0; x: 236; y: 88; text: "HIS STYLE" }
                Lab { visible: ft.dims.length > 0; x: 430; y: 88; text: "YOUR COACH" }
                Repeater { model: ft.dims
                    Item { id: fd; required property var modelData; required property int index; y: 108 + index * height; width: ft.width - 2; height: Math.min(76, (ft.bodyHeight - 112) / ft.dims.length)
                        Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; width: 214; elide: Text.ElideRight; text: fd.modelData.dim; font.pixelSize: 18; font.weight: Font.DemiBold; color: pp.mut }
                        Txt { x: 236; anchors.verticalCenter: parent.verticalCenter; width: 184; elide: Text.ElideRight; text: fd.modelData.player; font.pixelSize: 19 }
                        Txt { x: 430; anchors.verticalCenter: parent.verticalCenter; width: 190; elide: Text.ElideRight; text: fd.modelData.coach; font.pixelSize: 19 }
                        Num { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: fd.modelData.value; color: fd.modelData.color }
                        Sep { visible: fd.index < ft.dims.length - 1 } } }
            }
        }
    }

    // ------------------------------------------------------------ MORALE
    Component {
        id: morale
        Item {
            id: mp
            readonly property var m: Player.morale || ({})
            Card {
                id: mm
                x: 10; width: 580; height: parent.height; title: "MORALE"; note: mp.m.personality || ""
                Num { x: 16; y: 4; text: mp.m.morale === undefined ? "" : mp.m.morale; font.pixelSize: 84; font.letterSpacing: -3; color: mp.m.color || "white" }
                Txt { x: 190; y: 24; text: mp.m.band || ""; font.pixelSize: 26; color: mp.m.color || "white" }
                Lab { x: 190; y: 60; width: 370; elide: Text.ElideRight; text: mp.m.effect ? mp.m.effect : "NO CHANGE TO HIS RATINGS"; font.pixelSize: 17; color: mp.m.effect ? (mp.m.bad ? "#FF5A5A" : "#3DDC7A") : pp.mut }
                Repeater { model: mp.m.parts || []
                    Item { id: pr; required property var modelData; required property int index; y: 118 + index * 62; width: mm.width - 2; height: 62
                        Txt { x: 16; y: 8; text: pr.modelData.name; font.pixelSize: 18; font.weight: Font.DemiBold }
                        Lab { anchors.right: parent.right; anchors.rightMargin: 82; y: 11; text: pr.modelData.weight }
                        Rectangle { x: 16; y: 38; width: mm.width - 100; height: 8; radius: 2; color: "#222836"; Rectangle { height: 8; radius: 2; width: parent.width * pr.modelData.value / 100; color: App.header.accent } }
                        Num { anchors.right: parent.right; anchors.rightMargin: 16; y: 22; text: pr.modelData.value } } }
                Row { x: 16; y: 388; spacing: 34
                    Repeater { model: mp.m.games || []; Column { required property var modelData; Lab { text: parent.modelData[0]; font.pixelSize: 15 } Num { text: parent.modelData[1]; font.pixelSize: 24; color: text[0] === "-" ? "#FF5A5A" : "#3DDC7A" } } } }
                Txt { x: 16; y: 462; width: mm.width - 32; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; text: mp.m.demand || ""; font.pixelSize: 17; font.weight: Font.DemiBold; color: mp.m.asked ? "#FF5A5A" : pp.mut }
            }
            Card {
                id: lg
                x: 600; width: 870; height: parent.height; title: "WHAT CHANGED IT"
                Lab { visible: (mp.m.log || []).length === 0; anchors.centerIn: parent; text: "NOTHING YET"; font.pixelSize: 18 }
                ListView { anchors.fill: parent; clip: true; model: mp.m.log || []; boundsBehavior: Flickable.StopAtBounds
                    delegate: Item { id: le; required property var modelData; width: lg.width - 2; height: 50
                        Lab { x: 16; anchors.verticalCenter: parent.verticalCenter; text: le.modelData.date; font.pixelSize: 16 }
                        Txt { x: 100; anchors.verticalCenter: parent.verticalCenter; width: 440; elide: Text.ElideRight; text: le.modelData.text; font.pixelSize: 19 }
                        Lab { x: 552; anchors.verticalCenter: parent.verticalCenter; width: 220; elide: Text.ElideRight; text: le.modelData.part; font.pixelSize: 15 }
                        Num { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: le.modelData.delta; color: le.modelData.down ? "#FF5A5A" : "#3DDC7A" }
                        Sep {} } }
            }
            Card {
                id: fr
                x: 1480; width: 430; height: parent.height; title: "FRIENDS"
                Lab { visible: (mp.m.friends || []).length === 0; anchors.horizontalCenter: parent.horizontalCenter; y: 60; text: "NONE ON RECORD"; font.pixelSize: 18 }
                Repeater { model: (mp.m.friends || []).slice(0, Math.floor((fr.bodyHeight - 80) / 48))
                    Item { id: fi; required property string modelData; required property int index; y: index * 48; width: fr.width - 2; height: 48; Txt { x: 16; width: parent.width - 32; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: fi.modelData; font.pixelSize: 19 } Sep {} } }
                Chip { visible: !!mp.m.nhl; x: 16; anchors.bottom: parent.bottom; anchors.bottomMargin: 18; text: "WHAT TO SAY TO HIM  ›"; onClicked: { Talks.setTab("players"); Talks.select(pp.i.rec); win.go("talks") } }
            }
        }
    }
}
