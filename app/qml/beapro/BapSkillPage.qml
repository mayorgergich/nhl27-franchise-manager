import QtQuick
import Nhl27
import ".."

// BE A PRO · SKILL POINTS: every trait node the pro can buy next, what it does to his ratings and on
// the ice, ranked by value per TP for his archetype and position; a TP plan; the tone nodes.
Item {
    id: pg
    readonly property var d: BeAPro.adv || ({})
    readonly property real ex: win.extra
    readonly property color acc: BeAPro.info.accent || "white"

    Row {
        x: 640; y: 150; spacing: 18; visible: !!BeAPro.info.ready
        Row { spacing: 8; anchors.verticalCenter: parent.verticalCenter
            Small { text: "TP"; font.pixelSize: 16; anchors.verticalCenter: parent.verticalCenter }
            Txt { text: pg.d.tp !== undefined ? pg.d.tp : ""; font.pixelSize: 30; font.weight: Font.ExtraBold } }
        Small { text: (pg.d.archetype ? pg.d.archetype + " · " : "") + (pg.d.pos || ""); font.pixelSize: 16; anchors.verticalCenter: parent.verticalCenter }
        Tag { visible: text !== ""; anchors.verticalCenter: parent.verticalCenter; text: BeAPro.info.untried || ""; tint: "#FFB547"; tip: BeAPro.info.untriedTip || "" }
    }

    // ------------------------------------------------------------ next nodes, rating trees
    Panel {
        id: nP
        visible: !!BeAPro.info.ready
        x: 96; y: 200; width: 1190; height: 760 + pg.ex
        //                  #   NODE  TP  ATTRIBUTE  EXP  RATING SHAPE WEIGHT VALUE TOTAL PER TP
        readonly property var cx: [24, 58, 300, 352, 540, 628, 724, 838, 916, 1010, 1100]
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "NEXT NODES · RATING TREES" }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "Every node the pro can buy now (prerequisites owned). EXP: what the node adds. RATING: before → after from his saved EXP. VALUE: how much of each skill's range on the ice those EXP buy, in percent (wrist accuracy is full at 94, passing nearly full at 65, power pays most at the top), times the coach's weight for his build (WEIGHT). Ranked by value per TP." }
            Unv { anchors.verticalCenter: parent.verticalCenter }
        }
        Repeater {
            model: ["#", "NODE", "TP", "ATTRIBUTE", "EXP", "RATING", "ON ICE", "WEIGHT", "VALUE", "TOTAL", "PER TP"]
            Small { required property string modelData; required property int index
                    x: nP.cx[index]; y: 56; text: modelData; color: pg.acc; font.pixelSize: 14 }
        }
        ListView {
            id: nl
            x: 0; y: 78; width: parent.width; height: parent.height - 88; clip: true
            model: pg.d.rating || []
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: nr
                required property var modelData
                width: nl.width; height: Math.max(42, nr.modelData.attrs.length * 21) + 10
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                Txt { x: nP.cx[0]; y: 6; text: nr.modelData.rank; color: "#B9B9C0"; font.pixelSize: 17 }
                Column {
                    x: nP.cx[1]; y: 4; width: 232
                    Txt { width: parent.width; elide: Text.ElideRight; text: nr.modelData.label; font.pixelSize: 18 }
                    Row { spacing: 6
                        Small { text: nr.modelData.group; font.pixelSize: 14 }
                        Tag { visible: nr.modelData.affordable; text: "AFFORDABLE"; tint: "#3DDC5A"; tip: "Costs no more than the TP balance"; height: 18 }
                        Small { visible: nr.modelData.unlocks > 0; text: "OPENS " + nr.modelData.unlocks; font.pixelSize: 14 } }
                }
                Txt { x: nP.cx[2]; y: 4; text: nr.modelData.tp; font.pixelSize: 19; font.weight: Font.ExtraBold }
                Column {
                    x: nP.cx[3]; y: 5; spacing: 0
                    Repeater {
                        model: nr.modelData.attrs
                        Item {
                            id: ar
                            required property var modelData
                            width: 760; height: 21
                            Txt { x: 0; width: 180; elide: Text.ElideRight; text: ar.modelData.name; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#EDEDED" }
                            Txt { x: nP.cx[4] - nP.cx[3]; text: ar.modelData.exp; font.pixelSize: 16; color: "#C9C9D0" }
                            Row { x: nP.cx[5] - nP.cx[3]; spacing: 6
                                Txt { text: ar.modelData.before + " → " + ar.modelData.after; font.pixelSize: 16
                                      color: ar.modelData.gain > 0 ? "#3DDC5A" : "#C9C9D0" } }
                            Tag { x: nP.cx[6] - nP.cx[3]; height: 18; text: ar.modelData.shape; tint: "#B9B9C0"; tip: ar.modelData.shapeTip }
                            Txt { x: nP.cx[7] - nP.cx[3]; text: ar.modelData.weight; font.pixelSize: 16; color: "#C9C9D0" }
                            Txt { x: nP.cx[8] - nP.cx[3]; text: ar.modelData.value; font.pixelSize: 16 }
                        }
                    }
                }
                Txt { x: nP.cx[9]; y: 4; text: nr.modelData.value; font.pixelSize: 19 }
                Txt { x: nP.cx[10]; y: 4; text: nr.modelData.perTp; font.pixelSize: 21; font.weight: Font.ExtraBold; color: nr.modelData.rank === 1 ? pg.acc : "white" }
            }
        }
    }

    // ------------------------------------------------------------ TP plan
    Panel {
        id: plP
        visible: !!BeAPro.info.ready
        x: 1306; y: 200; width: 590; height: 470 + pg.ex
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "PLAN · " + (pg.d.budget || 0) + " TP" }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "The best value per TP for a budget, one node at a time (looking one node ahead, so a cheap root that opens a rich node is not skipped)." }
            Unv { anchors.verticalCenter: parent.verticalCenter }
        }
        Row {
            x: 24; y: 52; spacing: 8
            Repeater { model: pg.d.budgets || []
                Chip { required property int modelData; text: modelData + " TP"; height: 32; fontSize: 15
                       primary: modelData === pg.d.budget; onClicked: BeAPro.setBudget(modelData) } }
        }
        Small { x: 24; y: 98; text: "NODE"; color: pg.acc; font.pixelSize: 14 }
        Small { x: 300; y: 98; text: "TP"; color: pg.acc; font.pixelSize: 14 }
        Small { x: 344; y: 98; text: "EXP"; color: pg.acc; font.pixelSize: 14 }
        ListView {
            id: pl
            x: 0; y: 118; width: parent.width; height: 196; clip: true
            model: (pg.d.plan || {}).steps || []
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: ps
                required property var modelData
                required property int index
                width: pl.width; height: 28
                Txt { x: 24; width: 268; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: (ps.index + 1) + ".  " + ps.modelData.label; font.pixelSize: 17 }
                Txt { x: 300; anchors.verticalCenter: parent.verticalCenter; text: ps.modelData.tp; font.pixelSize: 17 }
                Txt { x: 344; width: 222; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: ps.modelData.attrs; color: "#C9C9D0"; font.pixelSize: 14 }
            }
        }
        Rectangle { x: 24; y: 320; width: 542; height: 1; color: "#22FFFFFF" }
        Small { x: 24; y: 330; text: "RATINGS AFTER THE PLAN"; color: pg.acc; font.pixelSize: 14 }
        Small { anchors.right: parent.right; anchors.rightMargin: 24; y: 330; font.pixelSize: 14
                text: ((pg.d.plan || {}).spent || 0) + " TP · VALUE " + ((pg.d.plan || {}).value || "0") }
        Flow {
            x: 24; y: 354; width: 542; height: 104 + pg.ex; spacing: 8; clip: true
            Repeater { model: (pg.d.plan || {}).changed || []
                Rectangle {
                    required property var modelData
                    width: ct.implicitWidth + 16; height: 30; radius: 3; color: "#1AFFFFFF"
                    Txt { id: ct; anchors.centerIn: parent; font.pixelSize: 16
                          text: modelData.name + "  " + modelData.before + " → " + modelData.after } } }
        }
    }

    // ------------------------------------------------------------ tone nodes (social trees)
    Panel {
        id: tnP
        visible: !!BeAPro.info.ready
        x: 1306; y: 690 + pg.ex; width: 590; height: 270
        Row {
            x: 24; y: 18; spacing: 10
            BHdr { text: "TONE NODES · SOCIAL TREES" }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "No rating EXP. Leader L1, Influential L1 and Confidence L1 unlock those answers in conversations; Importance L1-4 unlock answers that keep a spot. The game opens them at the Year 1 NHL preseason." }
        }
        Column {
            x: 0; y: 50; width: parent.width
            Repeater {
                model: pg.d.social || []
                Item {
                    id: sr
                    required property var modelData
                    width: tnP.width; height: 34
                    Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#12FFFFFF" }
                    Txt { x: 24; width: 230; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.label; font.pixelSize: 18 }
                    Txt { x: 262; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.tp + " TP"; font.pixelSize: 17 }
                    Row {
                        x: 330; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                        Tag { visible: sr.modelData.tones.length > 0; text: sr.modelData.tones.length ? sr.modelData.tones[0] : ""
                              tint: sr.modelData.toneColor || "#B9B9C0"; tip: sr.modelData.toneTip }
                        Info { tip: sr.modelData.desc; anchors.verticalCenter: parent.verticalCenter }
                    }
                }
            }
        }
    }
}
