import QtQuick
import QtQuick.Shapes
import Nhl27
import ".."

// BE A PRO · CAREER: his overall over every save read so far, the coach's goals on the form score, his season totals and
// every game. The days before the open save come from the manager's own career record (nhl27core/beapro/career.py).
Item {
    id: pg
    readonly property var d: BeAPro.career || ({})
    readonly property bool ok: !!BeAPro.info.ready && !!d.points
    readonly property real ex: win.extra
    readonly property color acc: BeAPro.info.accent || "white"
    readonly property string mut: "#8D95A6"
    readonly property string good: "#3DDC7A"
    readonly property string bad: "#FF5A5A"
    component Lab: Txt { font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
    component Line: Rectangle { height: 1; color: "#1B202B" }

    Txt { visible: !pg.ok; x: 96; y: 210; text: BeAPro.info.loading ? "READING THE SAVE…" : (BeAPro.info.error || "NO BE A PRO SAVE"); font.pixelSize: 24; color: pg.mut }

    Tag { visible: pg.ok && text !== ""; x: 1896 - width; y: 158; text: BeAPro.info.untried || ""; tint: "#FFB547"; tip: BeAPro.info.untriedTip || "" }

    // ------------------------------------------------------------ overall over the career
    Card {
        id: ch
        visible: pg.ok; x: 96; y: 200; width: 1010; height: 330
        title: "OVERALL"; note: BeAPro.reading ? "READING OTHER SAVES…" : (pg.d.saves || 0) + (pg.d.saves === 1 ? " DAY" : " DAYS")
        tip: "One point per in-game date the manager has seen a save of. The game overwrites its own backups; the manager remembers what they held."
        readonly property var pts: pg.d.points || []
        readonly property real x0: 66
        readonly property real x1: width - 40
        readonly property real y0: 30
        readonly property real y1: bodyHeight - 70
        function px(t) { return pts.length < 2 ? (x0 + x1) / 2 : x0 + 20 + t * (x1 - x0 - 40) }
        function py(v) { return y1 - (v - pg.d.lo) / Math.max(1, pg.d.hi - pg.d.lo) * (y1 - y0) }
        Item {
            anchors.fill: parent; visible: ch.pts.length > 0
            Repeater {
                model: ch.pts.length ? Math.floor((pg.d.hi - pg.d.lo) / pg.d.step) + 1 : 0
                Item { id: gr; required property int index; readonly property int v: pg.d.lo + index * pg.d.step
                    Rectangle { x: ch.x0; width: ch.x1 - ch.x0; height: 1; y: ch.py(gr.v); color: "#232936" }
                    Num { x: 18; width: 32; horizontalAlignment: Text.AlignRight; y: ch.py(gr.v) - 9; text: gr.v; font.pixelSize: 14; color: pg.mut } } }
            Repeater {
                model: ch.pts.length > 1 ? pg.d.months || [] : []
                Item { id: mk; required property var modelData; required property int index
                    readonly property real at: ch.px(modelData.t)
                    Rectangle { x: mk.at; y: ch.y1; width: 1; height: 6; color: "#394153" }
                    Lab { visible: mk.index === 0 || mk.at - ch.px(pg.d.months[mk.index - 1].t) > 66; x: Math.min(mk.at - implicitWidth / 2, ch.width - implicitWidth - 12); y: ch.y1 + 9; text: mk.modelData.text } } }
            Repeater {                              // where he played: the club from its first day on
                model: pg.d.clubs || []
                Item { id: cl; required property var modelData; required property int index
                    readonly property real at: index === 0 && ch.pts.length > 1 ? ch.x0 : ch.px(modelData.t)
                    readonly property real to: index + 1 < pg.d.clubs.length ? ch.px(pg.d.clubs[index + 1].t) : ch.x1
                    x: at; y: ch.y1 + 34; width: Math.max(4, to - at - 3); height: 28
                    Rectangle { anchors.fill: parent; radius: 2; color: "#1A1F2A"; border.color: "#232936" }
                    Row { x: 6; height: parent.height; spacing: 7; visible: cl.width > 30
                        Logo { size: 20; anchors.verticalCenter: parent.verticalCenter; source: cl.modelData.logo }
                        Lab { anchors.verticalCenter: parent.verticalCenter; visible: cl.width > 40 + implicitWidth; color: "white"
                              text: cl.width > 330 ? cl.modelData.name : cl.modelData.abbr } }
                    MouseArea { id: cma; anchors.fill: parent; hoverEnabled: true }
                    Tip { visible: cma.containsMouse; text: cl.modelData.name } } }
            Shape {
                anchors.fill: parent; preferredRendererType: Shape.CurveRenderer; visible: ch.pts.length > 1
                ShapePath { strokeWidth: -1; fillColor: Qt.alpha(pg.acc, 0.15)
                    PathPolyline { path: ch.pts.length < 2 ? [] : [Qt.point(ch.px(0), ch.y1)].concat(ch.pts.map(p => Qt.point(ch.px(p.t), ch.py(p.ovr))), [Qt.point(ch.px(1), ch.y1)]) } }
                ShapePath { strokeWidth: 4; strokeColor: pg.acc; fillColor: "transparent"; joinStyle: ShapePath.RoundJoin
                    PathPolyline { path: ch.pts.map(p => Qt.point(ch.px(p.t), ch.py(p.ovr))) } }
            }
            Repeater {
                model: ch.pts
                Item { id: pt; required property var modelData; required property int index
                    x: ch.px(modelData.t); y: ch.py(modelData.ovr)
                    Rectangle { x: -6; y: -6; width: 12; height: 12; radius: 6; color: "white"; border.color: pg.acc; border.width: 3 }
                    Num { visible: pt.modelData.said; x: -implicitWidth / 2; y: -32; text: pt.modelData.ovr; font.pixelSize: 18 }
                    Lab { visible: ch.pts.length === 1; x: -implicitWidth / 2; y: ch.y1 - pt.y + 9; text: pt.modelData.date }
                    MouseArea { id: pma; x: -12; y: -12; width: 24; height: 24; hoverEnabled: true }
                    Tip { visible: pma.containsMouse; text: pt.modelData.tip } } }
        }
    }

    // ------------------------------------------------------------ the coach's goals
    Card {
        id: goalCard
        visible: pg.ok; x: 1116; y: 200; width: 780; height: 330
        title: "COACH'S GOALS"; note: (pg.d.goals || {}).level || ""
        tip: "Goals the coach or the GM sets in a talk are judged on the average form score. The save does not say which goals are open."
        Lab { visible: ((pg.d.goals || {}).rows || []).length === 0; anchors.centerIn: parent; text: "NONE AT THIS LEVEL"; font.pixelSize: 18 }
        Column {
            x: 16; y: 2; width: parent.width - 32
            Repeater {
                model: (pg.d.goals || {}).rows || []
                Item {
                    id: go
                    required property var modelData
                    required property int index
                    width: parent.width; height: Math.min(130, (goalCard.bodyHeight - 8) / pg.d.goals.rows.length)
                    Line { visible: go.index > 0; width: parent.width }
                    Row { y: 10; spacing: 8
                        Txt { text: go.modelData.name; font.pixelSize: 18 }
                        Info { anchors.verticalCenter: parent.verticalCenter; tip: go.modelData.tip } }
                    Lab { anchors.right: parent.right; y: 13; text: go.modelData.games + " OF " + go.modelData.n + " GAMES" + (go.modelData.avg != null ? "  ·  AVERAGE " + go.modelData.avg : "") }
                    Row {
                        id: tiles
                        y: 38; spacing: 3
                        readonly property real tw: (430 - 3 * (go.modelData.n - 1)) / go.modelData.n
                        Repeater { model: go.modelData.n
                            Rectangle { required property int index
                                readonly property var f: index < go.modelData.forms.length ? go.modelData.forms[index] : null
                                width: tiles.tw; height: 40; radius: 2; color: f === null ? "#171B24" : f >= go.modelData.bars[0].bar ? "#2E8F55" : "#5A6275"
                                border.color: f === null ? "#232936" : "transparent"
                                Num { anchors.centerIn: parent; visible: parent.f !== null; text: parent.f !== null ? parent.f : ""; font.pixelSize: parent.width > 34 ? 16 : 10 } } }
                    }
                    Column {
                        x: 456; y: go.modelData.bars.length > 1 ? 36 : 47; spacing: 3
                        Repeater { model: go.modelData.bars
                            Item { id: br; required property var modelData; width: 292; height: 21
                                Num { width: 26; text: br.modelData.bar; font.pixelSize: 16; anchors.verticalCenter: parent.verticalCenter }
                                Lab { x: 36; visible: br.modelData.answer !== "ANY"; text: br.modelData.answer; anchors.verticalCenter: parent.verticalCenter }
                                Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 16; font.weight: Font.DemiBold
                                      color: br.modelData.good ? pg.good : br.modelData.bad ? pg.bad : pg.mut
                                      text: br.modelData.status + (br.modelData.need != null && br.modelData.need > 0 && br.modelData.need <= 100 && go.modelData.games > 0 ? "  ·  NEEDS " + br.modelData.need : "") } } }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ season totals
    Card {
        id: sc
        visible: pg.ok; x: 96; y: 540; width: 880; height: 420 + pg.ex
        title: "SEASONS"
        readonly property var cols: pg.d.cols || []
        readonly property real cw: 62
        function cx(i) { return width - 18 - (cols.length + 1 - i) * cw - (i < cols.length - 1 ? 12 : 0) }      // ice time needs more room
        Lab { visible: (pg.d.totals || []).length === 0; anchors.centerIn: parent; text: "NO GAMES YET"; font.pixelSize: 18 }
        Repeater { model: (pg.d.totals || []).length ? sc.cols.concat(["FORM"]) : []
            Lab { required property string modelData; required property int index; x: sc.cx(index); width: sc.cw; horizontalAlignment: Text.AlignRight; y: -26; text: modelData } }
        ListView {
            id: sl
            y: 6; width: parent.width; height: parent.height - 12; clip: true; model: pg.d.totals || []; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: sr
                required property var modelData
                width: sl.width; height: 54
                Line { x: 16; width: parent.width - 32; anchors.bottom: parent.bottom }
                Logo { x: 16; size: 36; anchors.verticalCenter: parent.verticalCenter; source: sr.modelData.logo }
                Column { x: 64; anchors.verticalCenter: parent.verticalCenter; spacing: 1
                    Txt { width: sc.cx(0) - 60; elide: Text.ElideRight; text: sr.modelData.club; font.pixelSize: 18 }
                    Lab { text: sr.modelData.sub } }
                Repeater { model: sr.modelData.cells.concat([sr.modelData.form])
                    Num { required property string modelData; required property int index
                          x: sc.cx(index); width: sc.cw; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: modelData; font.pixelSize: 16
                          color: index < sc.cols.length || modelData === "—" ? "#F3F5F9" : Number(modelData) >= pg.d.bar ? pg.good : pg.mut } }
            }
        }
    }

    // ------------------------------------------------------------ every game
    Card {
        id: lc
        visible: pg.ok; x: 986; y: 540; width: 910; height: 420 + pg.ex
        title: "GAMES"; note: ""
        readonly property var cx: [16, 126, 262, 342, 388, 438, 488, 556, 636]
        Lab { visible: (pg.d.games || []).length === 0; anchors.centerIn: parent; text: "NO GAMES YET"; font.pixelSize: 18 }
        Repeater { model: (pg.d.games || []).length ? [["G", 3], ["A", 4], ["+/-", 5], ["S", 6], ["TOI", 7], ["FO", 8]] : []
            Lab { required property var modelData; x: lc.cx[modelData[1]]; width: 46; horizontalAlignment: Text.AlignRight; y: -26; text: modelData[0] } }
        Lab { visible: (pg.d.games || []).length > 0; x: 724; y: -26; text: "FORM" }
        ListView {
            id: ll
            y: 6; width: parent.width; height: parent.height - 12; clip: true; model: pg.d.games || []; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: gm
                required property var modelData
                readonly property var cells: [modelData.g, modelData.a, (modelData.pm > 0 ? "+" : "") + modelData.pm, modelData.shots, modelData.toi, modelData.fo]
                width: ll.width; height: 37
                Rectangle { anchors.fill: parent; color: "white"; opacity: gma.containsMouse ? 0.05 : 0 }
                Line { x: 16; width: parent.width - 32; anchors.bottom: parent.bottom }
                Txt { x: lc.cx[0]; anchors.verticalCenter: parent.verticalCenter; text: gm.modelData.date; font.pixelSize: 17 }
                Logo { x: lc.cx[1]; size: 26; anchors.verticalCenter: parent.verticalCenter; source: gm.modelData.logo }
                Txt { x: lc.cx[1] + 36; anchors.verticalCenter: parent.verticalCenter; text: gm.modelData.opp; font.pixelSize: 17 }
                Lab { x: lc.cx[2] - 40; anchors.verticalCenter: parent.verticalCenter; text: gm.modelData.level }
                Repeater { model: gm.cells
                    Num { required property var modelData; required property int index
                          x: lc.cx[index + 3]; width: 46; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: modelData; font.pixelSize: 15
                          color: index < 2 && modelData > 0 || index === 2 && gm.modelData.pm > 0 ? pg.good : index === 2 && gm.modelData.pm < 0 ? pg.bad : "#F3F5F9" } }
                Rectangle { x: 724; anchors.verticalCenter: parent.verticalCenter; width: 110; height: 8; radius: 1; color: "#232936"
                    Rectangle { width: parent.width * gm.modelData.form / 100; height: parent.height; radius: 1; color: gm.modelData.ok ? pg.good : "#5A6275" }
                    Rectangle { x: parent.width * (pg.d.bar || 0) / 100; y: -3; width: 1; height: 14; color: "white" } }
                Num { x: 842; width: 48; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: gm.modelData.form; font.pixelSize: 17; color: gm.modelData.ok ? pg.good : "#F3F5F9" }
                MouseArea { id: gma; anchors.fill: parent; hoverEnabled: true }
                Tip { visible: gma.containsMouse; text: gm.modelData.tip }
            }
        }
    }
}
