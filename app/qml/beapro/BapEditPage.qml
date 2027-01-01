import QtQuick
import Nhl27
import ".."

// BE A PRO · EDIT PRO: ratings by category, X-Factors, points and trait nodes; SAVE writes his save (backup first).
Item {
    id: pg
    readonly property var d: ProEdit.info
    readonly property real ex: win.extra
    readonly property color acc: BeAPro.info.accent || "white"
    readonly property color up: "#3DDC5A"
    readonly property color down: "#FF6B6B"
    readonly property bool dirty: (pg.d.count || 0) > 0
    function tint(was, now) { return now > was ? pg.up : now < was ? pg.down : "white" }

    // ------------------------------------------------------------ what this edit does, and SAVE
    Row {
        x: 640; y: 146; spacing: 14; visible: !!pg.d.ready
        Small { text: "OVERALL"; font.pixelSize: 16; anchors.verticalCenter: parent.verticalCenter }
        Txt { text: pg.d.ovrNow || ""; color: pg.tint(pg.d.ovrWas, pg.d.ovrNow); font.pixelSize: 34; font.weight: Font.ExtraBold; anchors.verticalCenter: parent.verticalCenter }
        Txt { visible: pg.d.ovrNow !== pg.d.ovrWas; text: "WAS " + pg.d.ovrWas; color: "#B9B9C0"; font.pixelSize: 17; anchors.verticalCenter: parent.verticalCenter }
        Tag { visible: !!pg.d.blocked; text: (pg.d.blocked || "").toUpperCase(); anchors.verticalCenter: parent.verticalCenter
              tip: pg.d.blocked === "NHL 27 is running" ? "Quit NHL 27 to save. Your edits stay here." : "The game overwrites this save itself. Open one of the others to edit." }
    }
    Row {
        anchors.right: parent.right; anchors.rightMargin: 24; y: 144; spacing: 10; visible: !!pg.d.ready
        Chip { visible: !!pg.d.undo && !pg.dirty; text: "UNDO LAST SAVE"; enabled_: !pg.d.blocked; onClicked: ProEdit.askUndo() }
        Chip { visible: pg.dirty; text: "RESET"; onClicked: ProEdit.reset() }
        Chip { text: pg.dirty ? "SAVE " + pg.d.count + (pg.d.count === 1 ? " CHANGE" : " CHANGES") : "NO CHANGES"; primary: pg.dirty && !pg.d.blocked
               enabled_: pg.dirty && !pg.d.blocked; onClicked: ProEdit.ask() }
    }
    Txt { visible: !pg.d.ready && !!pg.d.why; x: 96; y: 220; text: (pg.d.why || "").toUpperCase(); color: "#B9B9C0"; font.pixelSize: 24 }

    // ------------------------------------------------------------ ratings
    Repeater {
        model: pg.d.groups || []
        Panel {
            id: gP
            required property var modelData
            required property int index
            readonly property real rowH: 50 + pg.ex / 12
            x: 96 + (index % 3) * 390; y: 200 + Math.floor(index / 3) * (height + 20); width: 370; height: 370 + pg.ex / 2
            BHdr { x: 20; y: 18; text: gP.modelData.name }
            Txt { anchors.right: parent.right; anchors.rightMargin: 20; y: 12; text: gP.modelData.now; font.pixelSize: 25; font.weight: Font.ExtraBold
                  color: pg.tint(gP.modelData.was, gP.modelData.now) }
            Column {
                x: 20; y: 54
                Repeater {
                    model: gP.modelData.rows
                    Item {
                        id: rt
                        required property var modelData
                        readonly property bool moved: modelData.now !== modelData.was
                        width: 330; height: gP.rowH
                        opacity: modelData.locked ? 0.5 : 1
                        Txt { y: 4; text: rt.modelData.name; font.pixelSize: 17 }
                        Txt { visible: rt.moved; anchors.right: bar.right; y: 5; text: "WAS " + rt.modelData.was; color: "#B9B9C0"; font.pixelSize: 14 }
                        Rectangle {                      // drag or click
                            id: bar
                            y: 32; width: 196; height: 6; radius: 3; color: "#26FFFFFF"
                            readonly property real span: Math.max(1, rt.modelData.max - rt.modelData.min)
                            function px(v) { return (v - rt.modelData.min) / span * width }
                            Rectangle { width: bar.px(rt.modelData.now); height: 6; radius: 3; color: rt.moved ? pg.tint(rt.modelData.was, rt.modelData.now) : pg.acc }
                            Rectangle { visible: rt.moved; x: bar.px(rt.modelData.was) - 1; y: -3; width: 2; height: 12; color: "white" }
                            MouseArea {
                                anchors.fill: parent; anchors.margins: -9; enabled: !rt.modelData.locked; cursorShape: Qt.PointingHandCursor
                                preventStealing: true
                                property int last: -1
                                function set(mx) { var v = Math.round(rt.modelData.min + Math.max(0, Math.min(1, (mx - 9) / bar.width)) * bar.span)
                                                   if (v !== last) { last = v; ProEdit.setRating(rt.modelData.attr, v) } }
                                onPressed: function(m) { last = -1; set(m.x) }
                                onPositionChanged: function(m) { if (pressed) set(m.x) }
                            }
                        }
                        Step { visible: !rt.modelData.locked; x: 220; y: 12; spacing: 2; value: rt.modelData.now; tint: pg.tint(rt.modelData.was, rt.modelData.now); mid: 38
                               onStep: function(dd) { ProEdit.stepRating(rt.modelData.attr, dd) } }
                        Txt { visible: rt.modelData.locked; x: 256; y: 14; width: 38; horizontalAlignment: Text.AlignHCenter; text: rt.modelData.now; font.pixelSize: 20 }
                        Tag { visible: rt.modelData.locked; anchors.right: bar.right; y: 4; text: "HEALTH " + pg.d.health + "%"; tip: "Goes up and down with Health. It can be edited at 100% Health." }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ X-Factors
    Panel {
        visible: !!pg.d.ready
        x: 1266; y: 200; width: 630; height: 240
        BHdr { x: 24; y: 18; text: "X-FACTORS" }
        Column {
            x: 24; y: 48; spacing: 4
            Repeater {
                model: pg.d.xf || []
                Item {
                    id: xr
                    required property var modelData
                    required property int index
                    width: 590; height: 58
                    Row {
                    spacing: 8
                    Drop { width: 260; label: ""; value: xr.modelData.name; options: xr.modelData.options; onPicked: function(v) { ProEdit.pickXFactor(xr.index, v) } }
                    Repeater {
                        model: xr.modelData.tier > 0 ? ["SPECIALIST", "ALL-STAR", "ELITE"] : []
                        Chip { required property string modelData; required property int index
                               text: modelData; height: 38; width: 88; fontSize: 15; primary: xr.modelData.tier === index + 1; onClicked: ProEdit.setTier(xr.index, index + 1) }
                    }
                    Info { visible: xr.modelData.tip !== ""; tip: xr.modelData.tip; anchors.verticalCenter: parent.verticalCenter }
                    }
                    Small { visible: !!xr.modelData.needs.text; y: 40; font.pixelSize: 14; color: xr.modelData.needs.ok ? "#B9B9C0" : pg.down
                            text: (xr.modelData.needs.ok ? "NEEDS " : "NOT EQUIPPED  ·  NEEDS ") + (xr.modelData.needs.text || "") }
                }
            }
        }
    }

    // ------------------------------------------------------------ points
    Panel {
        visible: !!pg.d.ready
        x: 1266; y: 456; width: 630; height: 100
        Row {
            x: 24; y: 18; spacing: 34
            Repeater {
                model: pg.d.points || []
                Column {
                    id: pt
                    required property var modelData
                    spacing: 10
                    BHdr { text: pt.modelData.label }
                    Step { value: pt.modelData.now === null || pt.modelData.now === undefined ? 0 : pt.modelData.now; tint: pg.tint(pt.modelData.was, pt.modelData.now)
                           onStep: function(dd) { ProEdit.stepPoint(pt.modelData.key, dd) } }
                }
            }
        }
    }

    // ------------------------------------------------------------ trait nodes
    Panel {
        visible: !!pg.d.ready
        x: 1266; y: 572; width: 630; height: 388 + pg.ex
        Row { x: 24; y: 18; spacing: 10
            BHdr { text: "TRAIT NODES"; anchors.verticalCenter: parent.verticalCenter }
            Info { anchors.verticalCenter: parent.verticalCenter; tip: "Every node he can take next. Adding one here costs no trait points and gives its EXP. A node already in the save cannot be taken back." } }
        ListView {
            id: nl
            x: 0; y: 48; width: parent.width; height: parent.height - 56; clip: true
            model: pg.d.nodes || []
            boundsBehavior: Flickable.StopAtBounds
            property real keep: 0                        // a new model starts at the top: stay where the click was
            onModelChanged: contentY = Math.max(0, Math.min(keep, contentHeight - height))
            delegate: Item {
                id: nr
                required property var modelData
                width: nl.width; height: 48
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#14FFFFFF" }
                Txt { x: 24; y: 3; width: 470; elide: Text.ElideRight; text: nr.modelData.label; font.pixelSize: 18; color: nr.modelData.added ? pg.up : "white" }
                Small { x: 24; y: 26; width: 470; elide: Text.ElideRight; font.pixelSize: 14; text: nr.modelData.exp || nr.modelData.group }
                Chip { anchors.right: parent.right; anchors.rightMargin: 24; y: 8; width: 92; height: 32; fontSize: 15; primary: nr.modelData.added
                       text: nr.modelData.added ? "ADDED" : "ADD"; onClicked: { nl.keep = nl.contentY; ProEdit.toggleNode(nr.modelData.node) } }
            }
        }
    }

    // ------------------------------------------------------------ save / undo
    Rectangle {
        objectName: "overlay"                       // a modal layer: the layout check looks at it on its own
        id: dlg
        readonly property var s: pg.d.save || ({})
        visible: s.state !== undefined && s.state !== "idle"
        x: 31; width: 1920; height: win.stageH; color: "#B8000000"; z: 10
        onVisibleChanged: if (visible) forceActiveFocus()
        Keys.onReturnPressed: dlg.s.state === "ask" ? ProEdit.go() : ProEdit.close()
        Keys.onEnterPressed: dlg.s.state === "ask" ? ProEdit.go() : ProEdit.close()
        Keys.onEscapePressed: ProEdit.close()
        MouseArea { anchors.fill: parent; hoverEnabled: true; onWheel: function(w) { w.accepted = true } }
        Panel {
            anchors.centerIn: parent; width: 760; height: 560; color: "#F2141216"; border.color: "#40FFFFFF"
            Text { x: 40; y: 32; color: "white"; font.family: "Archivo"; font.variableAxes: ({ "wdth": 125, "wght": 900 }); font.pixelSize: 32
                   text: dlg.s.state === "working" ? "SAVING…" : dlg.s.state === "failed" ? "NOT SAVED" : dlg.s.state === "done" ? (dlg.s.undo ? "PUT BACK" : "SAVED")
                         : dlg.s.undo ? "UNDO LAST SAVE" : "SAVE TO " + (pg.d.title || "").toUpperCase() }
            Txt { x: 40; y: 78; color: "#B9B9C0"; font.pixelSize: 18
                  text: pg.d.slot + "  ·  " + (dlg.s.undo ? "THE SAVE FROM BEFORE YOUR LAST EDIT" : dlg.s.state === "done" ? "A BACKUP WAS MADE" : dlg.s.state === "failed" ? "NOTHING WAS CHANGED" : "A BACKUP IS MADE FIRST") }
            ListView {
                visible: !dlg.s.undo && (dlg.s.state === "ask" || dlg.s.state === "working")
                x: 40; y: 122; width: 680; height: 340; clip: true; model: pg.d.changes || []; boundsBehavior: Flickable.StopAtBounds
                delegate: Item {
                    id: cr
                    required property var modelData
                    width: 680; height: 34
                    Txt { width: 370; elide: Text.ElideRight; text: cr.modelData.text; font.pixelSize: 20 }
                    Txt { x: 380; width: 120; horizontalAlignment: Text.AlignRight; text: cr.modelData.was; color: "#B9B9C0"; font.pixelSize: 20 }
                    Txt { x: 516; text: "→"; color: "#B9B9C0"; font.pixelSize: 20 }
                    Txt { x: 552; text: cr.modelData.now; font.pixelSize: 20; color: typeof cr.modelData.now === "number" ? pg.tint(cr.modelData.was, cr.modelData.now) : "white" }
                }
            }
            Txt { visible: dlg.s.state === "failed"; x: 40; y: 130; width: 680; wrapMode: Text.WordWrap; color: "#FF6B6B"; font.pixelSize: 21; text: (dlg.s.why || "").toUpperCase() }
            Txt { visible: dlg.s.state === "done"; x: 40; y: 130; width: 680; wrapMode: Text.WordWrap; font.pixelSize: 21; text: "LOAD " + (pg.d.title || "").toUpperCase() + " IN NHL 27" }
            Row {
                anchors.right: parent.right; anchors.rightMargin: 40; y: 490; spacing: 12
                Chip { visible: dlg.s.state === "ask"; text: "CANCEL"; onClicked: ProEdit.close() }
                Chip { visible: dlg.s.state === "ask"; text: dlg.s.undo ? "PUT IT BACK" : "SAVE"; primary: true; enabled_: !pg.d.blocked; onClicked: ProEdit.go() }
                Chip { visible: dlg.s.state === "done" || dlg.s.state === "failed"; text: "DONE"; primary: true; onClicked: ProEdit.close() }
            }
        }
    }
}
