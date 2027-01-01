import QtQuick
import Nhl27
import ".."

// BE A PRO · CONVERSATIONS: tone -> reward guide (which tones the pro has unlocked), every talk of a speaker,
// the answers of one talk with their tone, lock and effects.
Item {
    id: pg
    readonly property var d: BeAPro.conv || ({})
    readonly property real ex: win.extra
    readonly property color acc: BeAPro.info.accent || "white"

    Row {
        x: 720; y: 150; spacing: 8; visible: !!BeAPro.info.ready
        Repeater { model: pg.d.speakers || []
            Chip { required property var modelData; text: modelData.name + "  " + modelData.talks; height: 36; fontSize: 15
                   primary: modelData.speaker === pg.d.speaker; onClicked: BeAPro.setSpeaker(modelData.speaker) } }
    }

    // ------------------------------------------------------------ tones
    Panel {
        id: tP
        visible: !!BeAPro.info.ready
        x: 96; y: 200; width: 620; height: 760 + pg.ex
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "TONES" }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "Almost every Be a Pro talk is: pick a tone, get a fixed reward, no dice. Here: the typical reward of each tone over every talk; × = how many answers. Meters in points of -100…+100, line scores on 0-10,000. Influential, Confident and Leader answers need their trait node." }
            Unv { anchors.verticalCenter: parent.verticalCenter }
        }
        Column {
            x: 0; y: 54; width: parent.width; spacing: 0
            Repeater {
                model: pg.d.tones || []
                Item {
                    id: tc
                    required property var modelData
                    width: tP.width; height: 136
                    Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                    Rectangle { x: 16; y: 8; width: 4; height: parent.height - 18; color: tc.modelData.color; opacity: tc.modelData.open ? 1 : 0.35 }
                    Row {
                        x: 30; y: 6; spacing: 10
                        Txt { text: tc.modelData.tone; color: tc.modelData.color; font.pixelSize: 24; font.weight: Font.ExtraBold
                              opacity: tc.modelData.open ? 1 : 0.6 }
                        Tag { anchors.verticalCenter: parent.verticalCenter; text: tc.modelData.open ? "OPEN" : "LOCKED · " + tc.modelData.lockText
                              tint: tc.modelData.open ? "#3DDC5A" : "#FF8A3D"
                              tip: tc.modelData.lock.length ? (tc.modelData.open ? "The pro owns " : "Needs the trait node ") + tc.modelData.lockText : "No trait node needed" }
                        Small { anchors.verticalCenter: parent.verticalCenter; text: tc.modelData.answers + " ANSWERS"; font.pixelSize: 14 }
                    }
                    Small { x: 30; y: 38; text: "FEEDS  " + tc.modelData.feeds; color: "#EDEDED"; font.pixelSize: 14 }
                    Grid {
                        x: 30; y: 60; columns: 2; columnSpacing: 18; rowSpacing: 0
                        Repeater {
                            model: tc.modelData.effects.slice(0, 6)
                            Item {
                                required property var modelData
                                width: 272; height: 22
                                Txt { width: 104; elide: Text.ElideRight; text: modelData.name; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#C9C9D0" }
                                Txt { x: 106; width: 128; elide: Text.ElideRight; text: modelData.text; font.pixelSize: 15 }
                                Small { x: 238; text: "×" + (modelData.pos + modelData.neg); font.pixelSize: 14 }
                            }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ talks of the speaker
    Panel {
        id: lP
        visible: !!BeAPro.info.ready
        x: 736; y: 200; width: 500; height: 760 + pg.ex
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "TALKS · " + ((pg.d.speakers || []).filter(function(s) { return s.speaker === pg.d.speaker }).map(function(s) { return s.name })[0] || "") }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "Every talk of this speaker: its first line, the tones on offer and how many answers are locked for the pro." }
        }
        ListView {
            id: tl
            x: 0; y: 56; width: parent.width; height: parent.height - 66; clip: true
            model: pg.d.talks || []
            boundsBehavior: Flickable.StopAtBounds
            function showSel() {
                var ts = pg.d.talks || []
                for (var i = 0; i < ts.length; i++) if (ts[i].block === pg.d.sel) { positionViewAtIndex(i, ListView.Contain); return }
            }
            onCountChanged: Qt.callLater(showSel)
            Connections { target: BeAPro; function onChanged() { Qt.callLater(tl.showSel) } }
            delegate: Item {
                id: tr
                required property var modelData
                readonly property bool sel: tr.modelData.block === pg.d.sel
                width: tl.width; height: 52
                SelBar { x: 12; y: 2; width: parent.width - 24; height: parent.height - 4; visible: tr.sel }
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#12FFFFFF"; visible: !tr.sel }
                Txt { x: 24; y: 5; width: 40; text: tr.modelData.block; color: tr.sel ? "#555" : "#90FFFFFF"; font.pixelSize: 14 }
                Txt { x: 66; y: 4; width: parent.width - 90; elide: Text.ElideRight; text: tr.modelData.line; color: tr.sel ? "#111" : "white"
                      font.pixelSize: 16; font.weight: Font.DemiBold }
                Row {
                    x: 66; y: 28; spacing: 6
                    Repeater { model: tr.modelData.tones
                        Rectangle { required property string modelData; width: 10; height: 10; radius: 5; anchors.verticalCenter: parent.verticalCenter
                                    color: ({ HUMBLE: "#5AC8FA", SWAGGER: "#FF8A3D", LEADER: "#FFD24A", INFLUENTIAL: "#B48CFF", CONFIDENT: "#3DDC5A" })[modelData] } }
                    Small { text: tr.modelData.answers + " ANSWERS" + (tr.modelData.locked ? "  ·  " + tr.modelData.locked + " LOCKED" : "")
                            color: tr.sel ? "#333" : "#B9B9C0"; font.pixelSize: 14 }
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: BeAPro.selectTalk(tr.modelData.block) }
            }
        }
    }

    // ------------------------------------------------------------ the selected talk
    Panel {
        id: aP
        visible: !!BeAPro.info.ready
        x: 1256; y: 200; width: 640; height: 760 + pg.ex
        readonly property var t: pg.d.talk || ({})
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "TALK " + (aP.t.block !== undefined ? aP.t.block : "") }
            Small { anchors.verticalCenter: parent.verticalCenter; text: aP.t.days ? "OPEN " + aP.t.days + " DAYS" : ""; font.pixelSize: 14 }
            Unv { anchors.verticalCenter: parent.verticalCenter }
        }
        Txt { id: npc; x: 24; y: 52; width: 592; wrapMode: Text.WordWrap; maximumLineCount: 9; elide: Text.ElideRight
              text: aP.t.line || "(NO TEXT)"; color: "#D6D6DC"; font.pixelSize: 17; font.weight: Font.DemiBold; font.italic: true }
        Rectangle { x: 24; y: npc.y + npc.height + 10; width: 592; height: 1; color: "#22FFFFFF" }
        ListView {
            id: al
            x: 0; y: npc.y + npc.height + 18; width: parent.width; height: parent.height - y - 10; clip: true
            model: aP.t.answers || []
            boundsBehavior: Flickable.StopAtBounds
            spacing: 2
            delegate: Item {
                id: ar
                required property var modelData
                width: al.width; height: effT.y + effT.height + 10
                opacity: ar.modelData.locked ? 0.55 : 1
                Row {
                    x: 24; y: 4; spacing: 8
                    Tag { text: ar.modelData.label; tint: ar.modelData.color; tip: ar.modelData.when; height: 22 }
                    Tag { visible: ar.modelData.locked; text: "NEEDS " + ar.modelData.lockName; tint: "#FF8A3D"; tip: "Locked: the pro doesn't own this trait node" }
                }
                Txt { id: ansT; x: 24; y: 30; width: 592; wrapMode: Text.WordWrap; maximumLineCount: 5; elide: Text.ElideRight; text: ar.modelData.text ? "“" + ar.modelData.text + "”" : ""
                      font.pixelSize: 15; color: "#EDEDED"; font.weight: Font.Medium; height: text ? implicitHeight : 0 }
                Txt { id: effT; x: 24; y: ansT.y + ansT.height + 2; width: 592; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                      text: ar.modelData.effects.length ? ar.modelData.effects.join("   ·   ") : "NO CHANGE TO THE PRO"
                      color: ar.modelData.effects.length ? ar.modelData.color : "#80FFFFFF"; font.pixelSize: 15 }
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#12FFFFFF" }
            }
        }
    }
}
