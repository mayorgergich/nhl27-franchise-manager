import QtQuick
import QtQuick.Controls.Basic
import Nhl27
import ".."

// BE A PRO · RATINGS: who the pro is, and his ratings with their EXP.
Item {
    id: pg
    readonly property var d: BeAPro.pro || ({})
    readonly property real ex: win.extra
    readonly property color acc: BeAPro.info.accent || "white"

    Txt { x: 96; y: 210; visible: !BeAPro.info.ready; text: BeAPro.info.loading ? "READING THE SAVE…" : (BeAPro.info.error || "NO BE A PRO SAVE")
          color: "#B9B9C0"; font.pixelSize: 22 }

    // ------------------------------------------------------------ identity
    Panel {
        id: idP
        visible: !!BeAPro.info.ready
        x: 96; y: 200; width: 600; height: 760 + pg.ex
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "PRO · " + (BeAPro.info.slot || "") }
            Small { anchors.verticalCenter: parent.verticalCenter; text: BeAPro.info.backup ? "GAME BACKUP" : ""; color: "#FFB547" }
        }
        Big { x: 24; y: 44; width: 552; height: 53; text: pg.d.name || ""; font.pixelSize: 44; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 24; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter }
        Row {
            x: 24; y: 104; spacing: 10
            Txt { text: "#" + (pg.d.jersey || "") + "  ·  " + (pg.d.pos || ""); font.pixelSize: 22; anchors.verticalCenter: parent.verticalCenter }
            Rectangle { visible: at.text !== ""; width: at.implicitWidth + 16; height: 26; radius: 3; color: pg.acc; anchors.verticalCenter: parent.verticalCenter
                Text { id: at; anchors.centerIn: parent; text: pg.d.archetype || ""; color: "#111"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 16 } }
            Info { visible: !!pg.d.archetypeTip; tip: pg.d.archetypeTip || ""; anchors.verticalCenter: parent.verticalCenter }
            Tag { visible: text !== ""; anchors.verticalCenter: parent.verticalCenter; text: BeAPro.info.untried || ""; tint: "#FFB547"; tip: BeAPro.info.untriedTip || "" }
        }
        Column {
            x: 24; y: 140; width: 552; spacing: 0
            Kv { label: "AGE"; value: (pg.d.age || "") + "  ·  BORN " + (pg.d.born || "") }
            Kv { label: "HEIGHT"; value: pg.d.height || "" }
            Kv { label: "TEAM"; value: pg.d.team || "" }
            Item {
                width: 552; height: 28
                Small { anchors.verticalCenter: parent.verticalCenter; text: "ORGANIZATION"; font.pixelSize: 14 }
                Row {
                    x: 130; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                    Txt { text: (pg.d.org || []).join("  ·  ") || "—"; font.pixelSize: 19; width: Math.min(implicitWidth, 380); elide: Text.ElideRight }
                }
            }
            Kv { label: "DATE"; value: pg.d.date || "" }
            Kv { label: "STAGE"; value: pg.d.stage || "" }
            Kv { label: "DRAFT"; value: pg.d.draft || "" }
            Kv { label: "INJURED"; value: pg.d.injured ? "YES" : "NO"; tint: pg.d.injured ? "#FF5A5A" : "white" }
            Kv { label: "LINE"; value: pg.d.line || "—" }
        }
        Flow {
            x: 154; y: 391; width: 422; spacing: 3
            Repeater { model: pg.d.slots || []
                Tag { required property string modelData; text: modelData; tint: "#C9C9D0"; tip: "His place in the lineup, from the save" } }
        }
        Rectangle { x: 24; y: 470; width: 552; height: 1; color: "#22FFFFFF" }
        // overall + categories
        Column {
            x: 24; y: 482; spacing: 0
            Small { text: "OVERALL"; color: pg.acc; font.pixelSize: 14 }
            Row {
                spacing: 10
                Big { text: pg.d.overall || ""; font.pixelSize: 56 }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    Delta { value: (pg.d.overall || 0) - (pg.d.overallBase || 0) }
                    Small { text: "START " + (pg.d.overallBase || ""); font.pixelSize: 14 }
                }
            }
        }
        Row {
            x: 196; y: 492; spacing: 8
            Repeater { model: pg.d.cats || []
                Column {
                    required property var modelData
                    width: 56; spacing: 0
                    Small { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.label; font.pixelSize: 14 }
                    Txt { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.value; font.pixelSize: 26; font.weight: Font.ExtraBold }
                } }
        }
        Rectangle { x: 24; y: 566; width: 552; height: 1; color: "#22FFFFFF" }
        Row {
            x: 24; y: 578; spacing: 34
            Column { Small { text: "TRAIT POINTS"; color: pg.acc; font.pixelSize: 14 }
                     Big { text: pg.d.tp !== undefined ? pg.d.tp : ""; font.pixelSize: 40 } }
            Column { Small { text: "TP OVERALL MARK"; font.pixelSize: 14 }
                     Txt { text: pg.d.lastOverall || ""; font.pixelSize: 26 } }
            Column { Small { text: "GAMES THIS SEASON"; font.pixelSize: 14 }
                     Txt { text: pg.d.games !== undefined ? pg.d.games : ""; font.pixelSize: 26 } }
            Column { Small { text: "COACH FEEDBACK"; font.pixelSize: 14 }
                     Txt { text: pg.d.feedback !== undefined ? pg.d.feedback : ""; font.pixelSize: 26 } }
        }
        Item {
            x: 24; y: 650; width: 552; height: 46
            Small { y: 2; text: "TRAIT NODES"; color: pg.acc; font.pixelSize: 14 }
            Flow {
                x: 130; width: 422; spacing: 6
                Repeater { model: pg.d.nodes || []
                    Tag { required property var modelData; text: modelData.label; tint: modelData.tone ? "#3DDC5A" : "white"; tip: modelData.tip } }
            }
        }
        Item {
            x: 24; y: 702; width: 552; height: 20
            Row { spacing: 6; anchors.verticalCenter: parent.verticalCenter
                Small { text: "NOW"; font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
                Info { tip: "X-Factors, X-Factor points, Energy and Health as saved. Likeability is not in the save until its first change."; anchors.verticalCenter: parent.verticalCenter } }
        }
        Flow {
            x: 154; y: 702; width: 422; spacing: 6
            Repeater { model: pg.d.stored || []
                Tag { required property var modelData; text: modelData.label; tint: "white"; tip: modelData.tip } }
        }
    }

    // ------------------------------------------------------------ ratings
    Panel {
        id: rtP
        visible: !!BeAPro.info.ready
        x: 716; y: 200; width: 1180; height: 760 + pg.ex
        //                  ATTR CURVE BASE LIVE  Δ   PROJ  EXP  NEXT EXP/PT PROGRESS
        readonly property var cx: [24, 236, 340, 410, 476, 536, 616, 730, 846, 960]
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "RATINGS · EXP" }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "LIVE = the rating now; START = the archetype's starting rating; PROJ = the game's projection for the season's end. EXP = the attribute's EXP in all (at most 55,000); the rating follows from it on the attribute's curve. TO NEXT = EXP still needed for +1; EXP/PT = what +1 costs at this rating." }
        }
        Small { anchors.right: parent.right; anchors.rightMargin: 24; y: 22; font.pixelSize: 14
                text: "EXP GAINED IN PLAY: " + (pg.d.expGained !== undefined ? pg.d.expGained : "") }
        Repeater {
            model: ["ATTRIBUTE", "CURVE", "START", "LIVE", "", "PROJ", "EXP", "TO NEXT", "EXP / PT", "PROGRESS"]
            Small { required property string modelData; required property int index
                    x: rtP.cx[index]; y: 56; text: modelData; color: pg.acc; font.pixelSize: 14 }
        }
        Column {
            x: 0; y: 80; width: parent.width
            Repeater {
                model: pg.d.rows || []
                Item {
                    id: rr
                    required property var modelData
                    width: rtP.width; height: 25.5
                    Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#12FFFFFF" }
                    Rectangle { visible: !!rr.modelData.identity; x: 16; y: 4; width: 3; height: parent.height - 8; color: pg.acc }
                    Txt { x: rtP.cx[0]; width: 200; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.name
                          font.pixelSize: 17; font.weight: rr.modelData.overall ? Font.ExtraBold : Font.Bold }
                    Txt { x: rtP.cx[1]; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.curve; color: rr.modelData.identity ? pg.acc : "#B9B9C0"; font.pixelSize: 15 }
                    MouseArea {
                        id: cma; x: rtP.cx[1]; width: 80; height: parent.height; hoverEnabled: true
                        ToolTip { visible: cma.containsMouse && rr.modelData.curveTip !== ""; delay: 150; text: rr.modelData.curveTip
                                  contentItem: Text { text: rr.modelData.curveTip; color: "white"; font.family: "Noto Sans"; font.pixelSize: 14 }
                                  background: Rectangle { color: "#F21A1A1E"; radius: 3; border.color: "#40FFFFFF" } }
                    }
                    Txt { x: rtP.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.base; color: "#C9C9D0"; font.pixelSize: 17 }
                    Txt { x: rtP.cx[3]; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.live; font.pixelSize: 19; font.weight: Font.ExtraBold }
                    Delta { x: rtP.cx[4]; anchors.verticalCenter: parent.verticalCenter; value: rr.modelData.delta || 0 }
                    Txt { x: rtP.cx[5]; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.proj; color: "#C9C9D0"; font.pixelSize: 17 }
                    Txt { x: rtP.cx[6]; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.exp; color: "#EDEDED"; font.pixelSize: 17; font.weight: Font.DemiBold }
                    Txt { x: rtP.cx[7]; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.next; font.pixelSize: 17 }
                    Txt { x: rtP.cx[8]; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.cost; color: "#C9C9D0"; font.pixelSize: 17 }
                    Rectangle {
                        visible: rr.modelData.prog >= 0
                        x: rtP.cx[9]; anchors.verticalCenter: parent.verticalCenter; width: 150; height: 8; radius: 2; color: "#26FFFFFF"
                        Rectangle { width: parent.width * Math.max(0, rr.modelData.prog) / 100; height: parent.height; radius: 2; color: pg.acc }
                    }
                    Txt { visible: rr.modelData.prog >= 0; x: rtP.cx[9] + 160; anchors.verticalCenter: parent.verticalCenter
                          text: rr.modelData.prog + " %"; color: "#C9C9D0"; font.pixelSize: 15 }
                }
            }
        }
    }
}
