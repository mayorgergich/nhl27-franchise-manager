import QtQuick
import QtQuick.Shapes
import Nhl27
// One club on a page of its own: every club in the strip, the banner, then tabs.
Item {
    id: tp
    readonly property var i: Team.info || ({})
    readonly property var h: Team.hero || ({})
    readonly property var c: h.colors || ({ main: "#2B3140", dark: "#171B24", side: "#1C2029" })
    readonly property string mut: "#8D95A6"
    readonly property real x0: 64
    readonly property real wd: 1846
    readonly property real topY: 380
    readonly property real ht: height - topY - 10
    function lines() { Lines.setClub(i.name); Lines.setGroup(({ F: "fwd", D: "def", PP: "pp", PK: "pk" })[unit] || "fwd"); win.go("lines") }
    readonly property string unit: { var t = (Team.lines || {}).tabs || []; for (var k = 0; k < t.length; k++) if (t[k].on) return t[k].key; return "F" }
    component Sep: Rectangle { x: 0; width: parent.width; height: 1; color: "#1B202B"; anchors.bottom: parent.bottom }
    component Lab: Txt { font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
    component Hover: Rectangle { anchors.fill: parent; color: "#14FFFFFF"; visible: false }
    component Empty: Txt { anchors.centerIn: parent; font.pixelSize: 18; color: "#8D95A6" }

    // ------------------------------------------------------------ every club
    Rectangle {
        y: 64; width: 54; height: tp.height - 64; color: "#0A0C11"
        Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: "#232936" }
        Repeater {
            model: tp.i.clubs || []
            Item {
                id: cl
                required property var modelData
                required property int index
                width: 54; height: (tp.height - 64) / Math.max(1, (tp.i.clubs || []).length); y: index * height
                Rectangle { anchors.fill: parent; visible: cl.modelData.on || ch.hovered; color: cl.modelData.on ? Qt.alpha(App.header.accent, 0.3) : "#14FFFFFF" }
                Rectangle { width: 4; height: parent.height; visible: cl.modelData.on || cl.modelData.mine; color: cl.modelData.on ? App.header.accent : "#5A6274" }
                Logo { anchors.centerIn: parent; size: ch.hovered || cl.modelData.on ? 30 : 26; wide: 1.45; source: cl.modelData.logo }
                MouseArea { id: cma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Team.select(cl.modelData.row) }
                Hint { id: ch; anchors.fill: parent; tip: cl.modelData.name; beside: true }
            }
        }
    }

    // ------------------------------------------------------------ banner
    Rectangle {
        id: bn
        x: tp.x0; y: 74; width: tp.wd; height: 232; clip: true; color: tp.c.dark
        Shape {
            anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
            ShapePath { strokeWidth: -1
                fillGradient: LinearGradient { x1: 0; y1: 0; x2: 1240; y2: 232
                    GradientStop { position: 0; color: tp.c.dark } GradientStop { position: 0.6; color: tp.c.main } GradientStop { position: 1; color: tp.c.dark } }
                startX: 0; startY: 0
                PathLine { x: 1246; y: 0 } PathLine { x: 1206; y: 232 } PathLine { x: 0; y: 232 } PathLine { x: 0; y: 0 } }
            ShapePath { strokeWidth: -1
                fillGradient: LinearGradient { x1: 1220; y1: 0; x2: 1846; y2: 232
                    GradientStop { position: 0; color: tp.c.side } GradientStop { position: 1; color: Qt.darker(tp.c.side, 1.5) } }
                startX: 1246; startY: 0
                PathLine { x: 1846; y: 0 } PathLine { x: 1846; y: 232 } PathLine { x: 1206; y: 232 } PathLine { x: 1246; y: 0 } }
        }
        Rink { anchors.fill: parent }
        Logo { x: 14; y: 6; size: 220; source: tp.h.logo || "" }
        Txt { x: 262; y: 44; width: 380; height: 68; verticalAlignment: Text.AlignVCenter; text: tp.h.city || ""; font.pixelSize: 66; font.weight: Font.ExtraBold; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 34 }
        Txt { x: 262; y: 108; width: 380; height: 48; verticalAlignment: Text.AlignVCenter; text: tp.h.nick || ""; font.pixelSize: 44; font.weight: Font.Medium; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 28 }
        Txt { x: 262; y: 166; width: 390; text: tp.h.record || ""; font.pixelSize: 20; font.weight: Font.DemiBold; elide: Text.ElideRight }
        Row {
            x: 660; y: 20; spacing: 20
            Repeater {
                model: tp.h.rings || []
                Item {
                    id: rg
                    required property var modelData
                    width: 108; height: 108
                    Shape {
                        anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
                        ShapePath { strokeWidth: 8; strokeColor: "#30FFFFFF"; fillColor: "transparent"
                                    PathAngleArc { centerX: 54; centerY: 54; radiusX: 48; radiusY: 48; startAngle: 0; sweepAngle: 360 } }
                        ShapePath { strokeWidth: 8; strokeColor: "white"; fillColor: "transparent"
                                    PathAngleArc { centerX: 54; centerY: 54; radiusX: 48; radiusY: 48; startAngle: -90; sweepAngle: 360 * rg.modelData.share } }
                    }
                    Num { anchors.horizontalCenter: parent.horizontalCenter; y: 21; text: rg.modelData.text; font.pixelSize: 32 }
                    Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 57; text: rg.modelData.label; font.pixelSize: 14 }
                    Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 74; text: rg.modelData.rank; font.pixelSize: 13; font.weight: Font.DemiBold; color: "#C8FFFFFF" }
                    Hint { anchors.fill: parent; tip: rg.modelData.tip }
                }
            }
        }
        Row {
            x: 660; y: 150; spacing: 32
            Repeater {
                model: tp.h.stats || []
                Column { required property var modelData
                         Lab { text: parent.modelData.k; color: "#B4FFFFFF" }
                         Num { text: parent.modelData.v; font.pixelSize: 26 } }
            }
        }
        Grid {
            x: 1320; y: 34; columns: 3; rowSpacing: 26
            Repeater {
                model: tp.h.facts || []
                Item {
                    id: fc
                    required property var modelData
                    width: 172; height: 58
                    Lab { text: fc.modelData.k; color: "#B4FFFFFF" }
                    Num { y: 18; width: 160; height: 38; verticalAlignment: Text.AlignVCenter; text: fc.modelData.v; font.pixelSize: 25; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 16
                          color: fc.modelData.bad ? "#FF9A9A" : "#F3F5F9" }
                    Hint { anchors.fill: parent; tip: fc.modelData.tip }
                }
            }
        }
    }

    // ------------------------------------------------------------ tabs, then the club's other pages
    Rectangle {
        x: tp.x0; y: 316; width: tp.wd; height: 54; color: "#0C0E13"; border.color: "#232936"; radius: 3
        Row { x: 9; height: 53
            Repeater { model: tp.i.tabs || []
                Item { id: tb; required property var modelData; width: tt.implicitWidth + 34; height: 53
                    Txt { id: tt; anchors.centerIn: parent; text: tb.modelData.label; font.pixelSize: 20; font.weight: Font.DemiBold; color: tb.modelData.on || tma.containsMouse ? "white" : tp.mut }
                    Rectangle { visible: tb.modelData.on; x: 17; width: parent.width - 34; height: 4; anchors.bottom: parent.bottom; color: App.header.accent }
                    MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Team.setTab(tb.modelData.key) } } } }
        Row { anchors.right: parent.right; anchors.rightMargin: 12; height: 53
            component Go: Item {
                id: g
                property string label
                signal hit()
                width: gt.implicitWidth + 28; height: 53
                Txt { id: gt; anchors.centerIn: parent; text: g.label + "  ›"; font.pixelSize: 18; font.weight: Font.DemiBold; color: gma.containsMouse ? "white" : tp.mut }
                MouseArea { id: gma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: g.hit() }
            }
            Go { label: "LINES"; onHit: tp.lines() }
            Go { visible: !!tp.i.mine; label: "MORALE"; onHit: win.go("morale") }
            Go { visible: !!tp.i.mine; label: "TALKS"; onHit: win.go("talks") }
            Go { visible: !!tp.i.mine; label: "STAFF"; onHit: win.go("staff") }
            Go { visible: !!tp.i.mine && !!(Owner.info && Owner.info.ownerOn); label: "OWNER"; onHit: win.go("owner") }
            Go { visible: !tp.i.mine && tp.i.own >= 0; label: "YOUR CLUB"; onHit: Team.select(tp.i.own) }
        }
    }

    Loader { x: tp.x0; y: tp.topY; width: tp.wd; height: tp.ht
             sourceComponent: !tp.i.ready ? null : ({ overview: overview, roster: roster, schedule: schedule, prospects: prospects, jerseys: jerseys })[tp.i.tab] }

    // ------------------------------------------------------------ OVERVIEW
    component Cell: Rectangle {                    // one player of a unit
        id: ce
        property var d: ({})
        readonly property bool wide: (d.facts || []).length > 0
        color: (cem.containsMouse || cxh.hovered) && ce.d.rec >= 0 ? "#1F2531" : "#171B24"; border.color: "#232936"; radius: 3; clip: true
        Face { id: cf; x: 6; anchors.bottom: parent.bottom; anchors.bottomMargin: 1; width: Math.min(parent.height * 1.12, parent.width * 0.27, 150); source: ce.d.face || ""; visible: ce.d.rec >= 0 }
        Column {
            x: cf.x + cf.width + 12; width: (ce.wide ? 330 : ce.width - 76) - x; anchors.verticalCenter: parent.verticalCenter; spacing: 1
            Txt { width: parent.width; text: (ce.wide ? ce.d.name : ce.d.short) || ""; font.pixelSize: 21; elide: Text.ElideRight; color: ce.d.rec >= 0 ? "white" : tp.mut }
            Lab { width: parent.width; text: (ce.d.pos || "") + (ce.d.type ? "  ·  " + ce.d.type : ""); font.pixelSize: 15; elide: Text.ElideRight }
            Item { width: 1; height: 4 }
            Row { id: xr; height: 12; spacing: 7
                Repeater { model: ce.d.xf || []
                    Rectangle { required property var modelData; width: 9; height: 9; rotation: 45; y: 1; color: modelData.tier >= 3 ? "#FFD166" : modelData.tier === 2 ? "#6FB1FF" : "#6B7385" } } }
        }
        Row { x: 420; anchors.verticalCenter: parent.verticalCenter; spacing: 46; visible: ce.wide
            Repeater { model: ce.d.facts || []
                Column { required property var modelData
                         Lab { text: parent.modelData.k }
                         Num { text: parent.modelData.v; font.pixelSize: 26 } } } }
        Num { anchors.right: parent.right; anchors.rightMargin: 14; width: 60; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: ce.d.ovr || ""; font.pixelSize: 31; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; color: ce.d.edited ? "#FFB547" : "#F3F5F9" }
        MouseArea { id: cem; anchors.fill: parent; hoverEnabled: true; enabled: ce.d.rec >= 0; cursorShape: Qt.PointingHandCursor; onClicked: App.showPlayer(ce.d.rec) }
        Hint { id: cxh; x: cf.x + cf.width + 6; width: 90; height: 26; y: parent.height / 2 + 14; tip: (ce.d.xf || []).map(x => x.name + (x.tier >= 3 ? " (gold)" : x.tier === 2 ? " (blue)" : "")).join(", ") }
    }
    Component {
        id: overview
        Item {
            id: ov
            readonly property real low: 176
            Card {
                id: lc
                readonly property var d: Team.lines || ({})
                readonly property var rows: d.rows || []
                readonly property int deep: rows.reduce((n, r) => n + r.deep, 0)
                readonly property real rh: Math.min((bodyHeight - 12) / Math.max(1, deep), (bodyHeight - 12) / 3)
                width: 1406; height: ov.height - ov.low - 10; title: "LINES"; note: "BEST LINES"; link: true; tabs: d.tabs || []
                onPicked: function(k) { Team.setUnit(k) }
                onLinked: { Lines.setView("best"); tp.lines() }
                Empty { visible: lc.rows.length === 0; text: "NO LINES SET" }
                Repeater {
                    model: lc.rows
                    Item {
                        id: un
                        required property var modelData
                        required property int index
                        readonly property bool goalie: modelData.chem === ""
                        y: 6 + lc.rows.slice(0, index).reduce((n, r) => n + r.deep, 0) * lc.rh; width: 1404; height: modelData.deep * lc.rh
                        Num { width: 64; anchors.verticalCenter: parent.verticalCenter; horizontalAlignment: Text.AlignHCenter; text: un.modelData.line; font.pixelSize: 22 }
                        Repeater {
                            model: un.modelData.cells
                            Cell {
                                required property var modelData
                                readonly property real unitW: (un.goalie ? 1326 : 1218) / 6
                                d: modelData
                                x: 64 + modelData.gx * unitW; y: modelData.gy * lc.rh + 4; width: modelData.gw * unitW - 10; height: lc.rh - 8
                            }
                        }
                        Column {
                            visible: !un.goalie; x: 1284; width: 106; anchors.verticalCenter: parent.verticalCenter; spacing: 3
                            Lab { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: "CHEMISTRY"; font.pixelSize: 13 }
                            Num { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: un.modelData.chem; font.pixelSize: 29; color: un.modelData.color || "white" }
                            Rectangle { width: parent.width; height: 5; color: "#222836"; Rectangle { height: 5; width: parent.width * un.modelData.share; color: un.modelData.color || "white" } }
                            Lab { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: un.modelData.boost; visible: text !== ""; font.pixelSize: 14; color: "#B4BAC7" }
                        }
                    }
                }
            }
            Card {
                id: sc
                readonly property var d: Team.scorers || ({})
                readonly property int fit: Math.max(1, Math.min((d.rows || []).length, Math.floor(bodyHeight / 80)))
                x: 1416; width: 430; height: ov.height - ov.low - 10; title: d.title || ""; note: d.sub || "STATISTICS"; link: !d.sub
                onLinked: { League.setTab("leaders"); win.go("league") }
                Empty { visible: (sc.d.rows || []).length === 0; text: "NO PLAYERS" }
                Repeater {
                    model: (sc.d.rows || []).slice(0, sc.fit)
                    Item {
                        id: sr
                        required property var modelData
                        required property int index
                        width: 428; height: sc.bodyHeight / Math.max(5, sc.fit); y: index * height
                        Hover { visible: sma.containsMouse || srh.hovered }
                        Num { x: 16; width: 22; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.rank; font.pixelSize: 16; color: tp.mut }
                        Face { x: 40; width: 74; anchors.bottom: parent.bottom; anchors.bottomMargin: 1; source: sr.modelData.face }
                        Column { x: 122; width: 230; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                            Txt { width: parent.width; text: sr.modelData.name; font.pixelSize: 20; elide: Text.ElideRight; color: sr.modelData.gone ? tp.mut : "white" }
                            Lab { width: parent.width; text: sr.modelData.pos + "  ·  " + sr.modelData.sub; font.pixelSize: 15; elide: Text.ElideRight } }
                        Num { anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.value; font.pixelSize: 25; width: 66; horizontalAlignment: Text.AlignRight; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13 }
                        Sep {}
                        MouseArea { id: sma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: App.showPlayer(sr.modelData.rec) }
                        Hint { id: srh; x: 122; width: 230; height: parent.height; tip: sr.modelData.gone }
                    }
                }
            }
            Card {
                id: la
                readonly property var d: Team.last || ({})
                y: ov.height - ov.low; width: 1276; height: ov.low; title: d.title || ""; note: d.record || ""
                Empty { visible: (la.d.rows || []).length === 0; text: "NO GAMES PLAYED YET" }
                Row {
                    x: 15; y: 8; spacing: 7
                    Repeater {
                        model: la.d.rows || []
                        Rectangle {
                            id: lg
                            required property var modelData
                            width: (1244 - 63) / 10; height: la.bodyHeight - 20; color: lgh.hovered ? "#1F2531" : "#151922"
                            Logo { anchors.horizontalCenter: parent.horizontalCenter; y: 6; size: 34; source: lg.modelData.logo }
                            Lab { anchors.horizontalCenter: parent.horizontalCenter; y: 42; text: lg.modelData.at + " " + lg.modelData.abbr; font.pixelSize: 13 }
                            Row { anchors.horizontalCenter: parent.horizontalCenter; y: 60; spacing: 5
                                  Num { text: lg.modelData.score; font.pixelSize: 17 }
                                  Lab { visible: text !== ""; anchors.verticalCenter: parent.verticalCenter; text: lg.modelData.extra; font.pixelSize: 13 } }
                            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 5; color: lg.modelData.win ? "#2FA866" : "#C43B4C" }
                            MouseArea { id: lgm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Team.select(lg.modelData.row) }
                            Hint { id: lgh; anchors.fill: parent; tip: lg.modelData.date }
                        }
                    }
                }
            }
            Card {
                id: nx
                readonly property var rows: (Team.next || []).slice(0, 4)
                x: 1286; y: ov.height - ov.low; width: 560; height: ov.low; title: "NEXT"; note: "SCHEDULE"; link: true
                onLinked: Team.setTab("schedule")
                Empty { visible: nx.rows.length === 0; text: "NO GAMES LEFT" }
                Repeater {
                    model: nx.rows
                    Item {
                        id: nr
                        required property var modelData
                        required property int index
                        width: 558; height: nx.bodyHeight / 4; y: index * height
                        Hover { visible: nma.containsMouse }
                        Lab { x: 16; width: 92; anchors.verticalCenter: parent.verticalCenter; text: nr.modelData.day; font.pixelSize: 16 }
                        Logo { x: 118; anchors.verticalCenter: parent.verticalCenter; size: 28; letters: false; source: nr.modelData.logo }
                        Txt { x: 160; width: 290; anchors.verticalCenter: parent.verticalCenter; text: nr.modelData.at + " " + nr.modelData.name; font.pixelSize: 18; elide: Text.ElideRight }
                        Lab { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: nr.modelData.tag || nr.modelData.record; font.pixelSize: 16 }
                        Sep { visible: nr.index < 3 }
                        MouseArea { id: nma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Team.select(nr.modelData.row) }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ ROSTER
    component PlayerList: Card {                   // a position group with this season's numbers
        id: pl
        property var rows: []
        property var heads: ["GP", "G", "A", "PTS", "+/-"]
        note: rows.length > 0 ? rows.length : ""
        readonly property var at: heads.map((h, k) => 246 + (heads.length - 1 - k) * 54)       // right edges, from the right
        Repeater { model: pl.heads
            Lab { required property string modelData; required property int index; x: pl.width - 2 - pl.at[index] - 50; width: 50; horizontalAlignment: Text.AlignRight; text: modelData; font.pixelSize: 13 } }
        Lab { x: pl.width - 2 - 516 - 40; width: 40; horizontalAlignment: Text.AlignRight; text: "AGE"; font.pixelSize: 13 }
        Lab { x: pl.width - 2 - 132 - 90; width: 90; horizontalAlignment: Text.AlignRight; text: "CAP HIT"; font.pixelSize: 13 }
        Lab { x: pl.width - 2 - 84 - 40; width: 40; horizontalAlignment: Text.AlignRight; text: "YRS"; font.pixelSize: 13 }
        Lab { x: pl.width - 2 - 18 - 50; width: 50; horizontalAlignment: Text.AlignRight; text: "OVR"; font.pixelSize: 13 }
        Empty { visible: pl.rows.length === 0; text: "NO PLAYERS" }
        ListView {
            id: plv
            y: 20; width: pl.width - 2; height: pl.bodyHeight - 22; clip: true; boundsBehavior: Flickable.StopAtBounds; model: pl.rows
            readonly property real rh: Math.max(36, Math.min(50, height / Math.max(1, pl.rows.length)))
            delegate: Item {
                id: pr
                required property var modelData
                width: plv.width; height: plv.rh
                Hover { visible: pma.containsMouse || prh.hovered }
                Face { x: 12; width: 48; anchors.bottom: parent.bottom; anchors.bottomMargin: 1; source: pr.modelData.face }
                Txt { id: pn; x: 70; width: Math.min(implicitWidth, plv.width - 556 - 70 - (pr.modelData.hurt ? 150 : 128)); anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.name; font.pixelSize: 19; elide: Text.ElideRight }
                Lab { x: pn.x + pn.width + 10; width: plv.width - 564 - x - (pr.modelData.hurt ? 28 : 0); anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight
                      text: pr.modelData.pos === "G" || pr.modelData.pos === "D" ? pr.modelData.type : pr.modelData.pos + "  ·  " + pr.modelData.type }
                Rectangle { visible: !!pr.modelData.hurt; x: plv.width - 582; width: 20; height: 20; radius: 3; anchors.verticalCenter: parent.verticalCenter; color: "#C43B4C"
                            Rectangle { anchors.centerIn: parent; width: 12; height: 4; color: "white" } Rectangle { anchors.centerIn: parent; width: 4; height: 12; color: "white" } }
                Num { x: plv.width - 516 - 40; width: 40; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.age !== undefined ? pr.modelData.age : ""; font.pixelSize: 15; color: tp.mut }
                Repeater { model: pr.modelData.cells
                    Num { required property string modelData; required property int index; x: plv.width - pl.at[index] - 54; width: 54; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter
                          text: modelData; font.pixelSize: 15; color: modelData === "–" ? "#4A5264" : pl.heads[index] === "PTS" ? "white" : "#C6CCD8" } }
                Num { x: plv.width - 132 - 90; width: 90; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.cap; font.pixelSize: 15; color: "#C6CCD8" }
                Num { x: plv.width - 84 - 40; width: 40; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.yrs; font.pixelSize: 15; color: pr.modelData.yrs === "1" ? "#FFB547" : "#C6CCD8" }
                Num { x: plv.width - 18 - 62; width: 62; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 12; text: pr.modelData.ovr; font.pixelSize: 21; color: pr.modelData.edited ? "#FFB547" : "#F3F5F9" }
                Sep {}
                MouseArea { id: pma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: App.showPlayer(pr.modelData.rec) }
                Hint { id: prh; x: plv.width - 586; width: 28; height: parent.height; tip: pr.modelData.hurt || "" }
            }
        }
    }
    Component {
        id: roster
        Item {
            id: ro
            readonly property var d: Team.roster || ({})
            readonly property real gh: Math.min(height * 0.42, 74 + Math.max(2, (d.goalies || []).length) * 46)
            Row { spacing: 8; height: 38
                Repeater { model: tp.i.leagues || []
                    Chip { required property var modelData; height: 36; fontSize: 17; text: modelData.label; primary: modelData.on; onClicked: Team.setLeague(modelData.key) } }
                Lab { visible: text !== ""; anchors.verticalCenter: parent.verticalCenter; leftPadding: 10; text: ro.d.season ? "STATISTICS OF " + ro.d.season : ""; font.pixelSize: 16 } }
            PlayerList { y: 46; width: 918; height: ro.height - 46; title: "FORWARDS"; rows: ro.d.forwards || [] }
            PlayerList { x: 928; y: 46; width: 918; height: ro.height - 56 - ro.gh; title: "DEFENSE"; rows: ro.d.defense || [] }
            PlayerList { x: 928; y: ro.height - ro.gh; width: 918; height: ro.gh; title: "GOALIES"; rows: ro.d.goalies || []; heads: ["GP", "W", "SV %", "GAA"] }
        }
    }

    // ------------------------------------------------------------ SCHEDULE
    Component {
        id: schedule
        Card {
            id: sd
            readonly property var d: Team.schedule || ({})
            readonly property var months: d.months || []
            readonly property real cw: (width - 22) / Math.max(1, months.length)
            readonly property real rh: Math.min(40, (bodyHeight - 38) / Math.max(1, d.most || 1))
            title: "SCHEDULE " + (d.season || ""); note: d.record || ""
            Empty { visible: sd.months.length === 0; text: "NOT SCHEDULED YET" }
            Repeater {
                model: sd.months
                Item {
                    id: mo
                    required property var modelData
                    required property int index
                    x: 10 + index * sd.cw; width: sd.cw; height: sd.bodyHeight
                    Txt { x: 8; text: mo.modelData.name; font.pixelSize: 19 }
                    Num { anchors.right: parent.right; anchors.rightMargin: 10; y: 4; text: mo.modelData.record; font.pixelSize: 14; color: tp.mut }
                    Repeater {
                        model: mo.modelData.games
                        Rectangle {
                            id: gm
                            required property var modelData
                            required property int index
                            x: 4; width: mo.width - 8; height: sd.rh - 4; y: 30 + index * sd.rh
                            color: gmh.hovered ? "#1F2531" : modelData.played ? "#151922" : "#0D1016"; border.width: 1; border.color: modelData.next ? App.header.accent : "#1B202B"
                            Rectangle { width: 4; height: parent.height; color: !gm.modelData.played ? (gm.modelData.next ? App.header.accent : "transparent") : gm.modelData.win ? "#2FA866" : "#C43B4C" }
                            Lab { x: 11; width: 24; anchors.verticalCenter: parent.verticalCenter; text: gm.modelData.wd; font.pixelSize: 13 }
                            Num { x: 32; width: 24; anchors.verticalCenter: parent.verticalCenter; horizontalAlignment: Text.AlignRight; text: gm.modelData.day; font.pixelSize: 14; color: gm.modelData.b2b ? "#FFB547" : "#C6CCD8" }
                            Logo { x: 62; anchors.verticalCenter: parent.verticalCenter; size: Math.min(26, gm.height - 4); letters: false; source: gm.modelData.logo; opacity: gm.modelData.tag === "PRE" ? 0.55 : 1 }
                            Lab { x: 94; anchors.verticalCenter: parent.verticalCenter; text: (gm.modelData.at === "@" ? "@ " : "") + gm.modelData.abbr; font.pixelSize: 15; color: gm.modelData.at === "@" ? tp.mut : "white" }
                            Row { anchors.right: parent.right; anchors.rightMargin: 9; anchors.verticalCenter: parent.verticalCenter; spacing: 4
                                Lab { visible: text !== ""; anchors.verticalCenter: parent.verticalCenter; text: gm.modelData.tag || gm.modelData.extra; font.pixelSize: 12 }
                                Num { visible: text !== ""; text: gm.modelData.score; font.pixelSize: 15 } }
                            MouseArea { id: gma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Team.select(gm.modelData.row) }
                            Hint { id: gmh; anchors.fill: parent; tip: gm.modelData.name + (gm.modelData.b2b ? " · back-to-back" : "") }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ PROSPECTS & PICKS
    Component {
        id: prospects
        Item {
            id: ps
            readonly property var rows: Team.prospects || []
            readonly property var years: Team.picks || []
            Card {
                id: pc
                width: 1060; height: ps.height; title: "PROSPECTS"; note: ps.rows.length > 0 ? ps.rows.length : ""; tip: "Unsigned draft picks and AHL players up to age 23."
                Lab { x: 476; width: 40; horizontalAlignment: Text.AlignRight; text: "AGE"; font.pixelSize: 13 }
                Lab { x: 536; text: "DRAFTED"; font.pixelSize: 13 }
                Lab { x: 748; text: "POTENTIAL"; font.pixelSize: 13 }
                Lab { x: 890; width: 60; horizontalAlignment: Text.AlignRight; text: "PROJ"; font.pixelSize: 13 }
                Lab { x: 990; width: 50; horizontalAlignment: Text.AlignRight; text: "OVR"; font.pixelSize: 13 }
                Empty { visible: ps.rows.length === 0; text: "NO PROSPECTS" }
                ListView {
                    id: pv
                    y: 20; width: 1058; height: pc.bodyHeight - 22; clip: true; boundsBehavior: Flickable.StopAtBounds; model: ps.rows
                    readonly property real rh: Math.max(42, Math.min(54, height / Math.max(1, ps.rows.length)))
                    delegate: Item {
                        id: pw
                        required property var modelData
                        width: pv.width; height: pv.rh
                        Hover { visible: pwm.containsMouse }
                        Face { x: 12; width: 50; anchors.bottom: parent.bottom; anchors.bottomMargin: 1; source: pw.modelData.face }
                        Txt { id: wn; x: 72; width: Math.min(implicitWidth, 218); anchors.verticalCenter: parent.verticalCenter; text: pw.modelData.name; font.pixelSize: 19; elide: Text.ElideRight }
                        Lab { x: wn.x + wn.width + 10; width: 390 - x; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight; text: pw.modelData.pos === "G" ? "G" : pw.modelData.pos + "  ·  " + pw.modelData.type }
                        Rectangle { x: 398; width: wt.implicitWidth + 14; height: 22; radius: 3; anchors.verticalCenter: parent.verticalCenter; color: "transparent"; border.color: pw.modelData.unsigned ? "#FFB547" : "#3A4254"
                                    Txt { id: wt; anchors.centerIn: parent; text: pw.modelData.where; font.pixelSize: 13; color: pw.modelData.unsigned ? "#FFB547" : "#C6CCD8" } }
                        Num { x: 476; width: 40; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: pw.modelData.age; font.pixelSize: 15; color: tp.mut }
                        Lab { x: 536; width: 206; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight; text: pw.modelData.draft + (pw.modelData.via ? "  ·  " + pw.modelData.via : ""); font.pixelSize: 15; color: "#C6CCD8" }
                        Txt { id: tr; x: 748; width: Math.min(implicitWidth, 110); anchors.verticalCenter: parent.verticalCenter; text: pw.modelData.tier; font.pixelSize: 17; elide: Text.ElideRight }
                        Lab { x: tr.x + tr.width + 8; width: 896 - x; anchors.verticalCenter: parent.verticalCenter; text: pw.modelData.acc; elide: Text.ElideRight }
                        Num { x: 890; width: 60; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: pw.modelData.proj; font.pixelSize: 17; color: "#C6CCD8" }
                        Num { x: 962; width: 78; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 12; text: pw.modelData.ovr; font.pixelSize: 21; color: pw.modelData.edited ? "#FFB547" : "#F3F5F9" }
                        Sep {}
                        MouseArea { id: pwm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: App.showPlayer(pw.modelData.rec) }
                    }
                }
            }
            Card {
                id: dp
                x: 1070; width: 776; height: ps.height; title: "DRAFT PICKS"; note: tp.i.mine ? "DRAFT BOARD" : ""; link: !!tp.i.mine
                onLinked: win.go("draft")
                readonly property real rh: Math.min(112, (bodyHeight - 32) / Math.max(1, ps.years.length))
                Repeater { model: 7
                    Lab { required property int index; x: 92 + index * 96; width: 90; horizontalAlignment: Text.AlignHCenter; text: "ROUND " + (index + 1); font.pixelSize: 13 } }
                Repeater {
                    model: ps.years
                    Item {
                        id: yr
                        required property var modelData
                        required property int index
                        y: 24 + index * dp.rh; width: 774; height: dp.rh
                        Num { x: 16; anchors.verticalCenter: parent.verticalCenter; anchors.verticalCenterOffset: -8; text: yr.modelData.year; font.pixelSize: 22 }
                        Lab { x: 16; anchors.verticalCenter: parent.verticalCenter; anchors.verticalCenterOffset: 14; text: yr.modelData.count + (yr.modelData.count === 1 ? " PICK" : " PICKS") }
                        Repeater {
                            model: yr.modelData.cells
                            Rectangle {
                                id: pk
                                required property var modelData
                                required property int index
                                x: 92 + index * 96; y: 3; width: 90; height: dp.rh - 6; radius: 3; color: modelData.length > 0 ? "#171B24" : "#0B0D12"; border.color: modelData.length > 0 ? "#232936" : "#151922"
                                Row {
                                    anchors.centerIn: parent; spacing: 4
                                    readonly property int n: pk.modelData.length
                                    readonly property int size: n > 2 ? 24 : n === 2 ? 36 : 46
                                    Repeater { model: pk.modelData
                                        Column { id: po; required property var modelData; spacing: 1
                                            Logo { size: po.parent.size; source: po.modelData.logo }
                                            Num { visible: text !== ""; width: po.parent.size; horizontalAlignment: Text.AlignHCenter; text: po.modelData.num; font.pixelSize: po.parent.n > 1 ? 11 : 14; color: "#C6CCD8" } } }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ JERSEYS
    component Hidden: Rectangle {                  // a jersey no menu of the game offers
        width: ht.implicitWidth + 14; height: 20; radius: 3; color: "#FF9A3C"
        Txt { id: ht; anchors.centerIn: parent; text: "HIDDEN"; font.pixelSize: 14; font.weight: Font.Bold; color: "#111" }
    }
    component Shirt: Item {                        // the game's picture, or a word where it has none
        id: sh
        property string source
        property int pixels: 380
        Image { id: shi; anchors.fill: parent; source: sh.source; asynchronous: true; fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true; sourceSize: Qt.size(sh.pixels, sh.pixels) }
        Empty { visible: sh.source === "" || shi.status === Image.Error; text: "NO PICTURE"; font.pixelSize: 15 }
    }
    Component {
        id: jerseys
        Item {
            id: je
            readonly property var d: Team.jerseys || ({})
            readonly property var s: Team.jersey || ({})
            readonly property bool two: (d.clubs || []).length > 1
            Row { spacing: 8; height: 38; visible: je.two
                Repeater { model: je.d.clubs || []
                    Chip { required property var modelData; height: 36; fontSize: 17; text: modelData.label; primary: modelData.on; onClicked: Team.setJerseyClub(modelData.key) } } }
            Card {
                id: jc
                y: je.two ? 46 : 0; width: 1356; height: je.height - y; title: "JERSEYS"; tabs: je.d.tabs || []
                onPicked: function(k) { Team.setJerseyShow(k) }
                Empty { visible: (je.d.rows || []).length === 0; text: "NO JERSEYS" }
                GridView {
                    id: jg
                    x: 8; y: 8; width: 1340; height: jc.bodyHeight - 10; clip: true; boundsBehavior: Flickable.StopAtBounds
                    cellWidth: Math.floor(width / 8); cellHeight: 232; model: je.d.rows || []
                    delegate: Item {
                        id: jt
                        required property var modelData
                        readonly property bool on: modelData.key === je.s.key
                        width: jg.cellWidth; height: jg.cellHeight
                        Rectangle {
                            anchors.fill: parent; anchors.margins: 4; radius: 3; color: jt.on || jma.containsMouse ? "#1F2531" : "#171B24"
                            border.width: jt.on ? 2 : 1; border.color: jt.on ? App.header.accent : "#232936"
                            Shirt { x: 6; y: 6; width: parent.width - 12; height: 164; source: jt.modelData.pic }
                            Hidden { x: 6; y: 6; visible: jt.modelData.hidden }
                            Txt { id: jn; x: 8; y: 172; width: parent.width - 16; horizontalAlignment: Text.AlignHCenter; text: jt.modelData.name; font.pixelSize: 16; elide: Text.ElideRight }
                            Lab { x: 8; y: 194; width: parent.width - 16; horizontalAlignment: Text.AlignHCenter; text: jt.modelData.cut; font.pixelSize: 13 }
                            MouseArea { id: jma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Team.pickJersey(jt.modelData.key) }
                            Hint { anchors.fill: parent; tip: jn.truncated ? jt.modelData.name : "" }
                        }
                    }
                }
            }
            Card {
                x: 1366; y: jc.y; width: 480; height: jc.height; title: je.s.name || ""; note: je.s.count || ""
                Shirt { id: jb; x: 14; y: 6; width: 450; height: Math.min(512, parent.height - 62); source: je.s.big || ""; pixels: 512; visible: !!je.s.key }
                Lab { x: 16; anchors.bottom: parent.bottom; anchors.bottomMargin: 16; text: je.s.cut || ""; font.pixelSize: 18 }
                Hidden { anchors.right: parent.right; anchors.rightMargin: 16; anchors.bottom: parent.bottom; anchors.bottomMargin: 16; visible: !!je.s.hidden }
            }
        }
    }
}
