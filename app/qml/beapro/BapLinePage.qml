import QtQuick
import Nhl27
import ".."

// BE A PRO · LINE & GRADES: the line-score bands (0-10,000), where the pro sits, the gap to the next line, the
// coach's targets per line, and the Coach Feedback letters with their EXP multiplier.
Item {
    id: pg
    readonly property var d: BeAPro.line || ({})
    readonly property real ex: win.extra
    readonly property color acc: BeAPro.info.accent || "white"
    function n(v) { return v === undefined || v === null ? "—" : Number(v).toLocaleString(Qt.locale("en_US"), "f", 0) }

    // ------------------------------------------------------------ line score bar
    Panel {
        id: sP
        visible: !!BeAPro.info.ready
        x: 96; y: 200; width: 1100; height: 430
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "LINE SCORE · PRIMARY · " + (pg.d.kind === "D" ? "DEFENSE" : pg.d.kind === "G" ? "GOALIE" : "FORWARD") }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "0-10,000 per line kind (primary, PP, PK, extra attacker, shootout). The score is read from the save; the limits of the lines you have not played on come from the game's code." }
            Unv { anchors.verticalCenter: parent.verticalCenter }
        }
        Item {
            id: bar
            x: 24; y: 76; width: 1052; height: 58
            Row {
                anchors.fill: parent; spacing: 0
                Repeater {
                    model: (pg.d.bands || []).slice().reverse()
                    Rectangle {
                        id: bd
                        required property var modelData
                        readonly property real mark: modelData.current ? bar.width * (pg.d.score || 0) / 10000 - x : 0      // his band's name keeps clear of the marker
                        width: bar.width * modelData.w; height: bar.height
                        color: modelData.current ? pg.acc : (modelData.name.indexOf("AHL") === 0 ? "#14FFFFFF" : "#2AFFFFFF")
                        border.color: "#40000000"; border.width: 1
                        Column {
                            visible: bd.width > 70; anchors.verticalCenter: parent.verticalCenter; spacing: 0
                            x: ((bd.mark > bd.width / 2 ? bd.mark : bd.width + bd.mark) - width) / 2
                            Txt { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.name.replace("AHL ", "AHL ")
                                  color: "white"; font.pixelSize: 14
                                  width: Math.min(implicitWidth, bar.width * modelData.w - 8); elide: Text.ElideRight }
                            Small { anchors.horizontalCenter: parent.horizontalCenter; text: pg.n(modelData.lo); color: modelData.current ? "white" : "#B9B9C0"; font.pixelSize: 14 }
                        }
                    }
                }
            }
            Rectangle {      // the working score
                x: bar.width * (pg.d.score || 0) / 10000 - 1; y: -10; width: 3; height: bar.height + 20; color: "white"
            }
            Rectangle {      // the NHL / AHL cut
                x: bar.width * (pg.d.nhlCut || 0) / 10000 - 1; y: -4; width: 2; height: bar.height + 8; color: "#FF8A3D"
            }
        }
        Small { x: 24; y: 142; text: "0"; font.pixelSize: 14 }
        Small { x: 24 + 1052 - implicitWidth; y: 142; text: "10,000"; font.pixelSize: 14 }
        Small { x: 24 + 1052 * (pg.d.nhlCut || 0) / 10000 - implicitWidth / 2; y: 142; text: "NHL CUT"; color: "#FF8A3D"; font.pixelSize: 14 }
        Row {
            x: 24; y: 176; spacing: 46
            Column { Small { text: "LINE NOW"; color: pg.acc; font.pixelSize: 14 }
                     Big { text: pg.d.current ? pg.d.current.name : "—"; font.pixelSize: 36 }
                     Small { text: pg.d.current ? pg.n(pg.d.current.lo) + " – " + pg.n(pg.d.current.hi) : ""; font.pixelSize: 14 } }
            Column { Small { text: pg.d.exact ? "SCORE" : "SCORE · START VALUE"; color: pg.acc; font.pixelSize: 14 }
                     Big { text: pg.n(pg.d.score); font.pixelSize: 36 }
                     Small { text: pg.d.exact ? "FROM THE SAVE" : "NOT IN THE SAVE YET"; font.pixelSize: 14 } }
            Column { Small { text: pg.d.next ? "TO " + pg.d.next.name : "TOP LINE"; color: pg.acc; font.pixelSize: 14 }
                     Big { text: pg.d.next ? "+" + pg.n(pg.d.next.gap) : "—"; font.pixelSize: 36; color: "#3DDC5A" }
                     Small { text: pg.d.next ? "AT " + pg.n(pg.d.next.at) : ""; font.pixelSize: 14 } }
            Column { Small { text: pg.d.below ? "CUSHION OVER " + pg.d.below.name : "CUSHION"; color: pg.acc; font.pixelSize: 14 }
                     Big { text: pg.d.below ? pg.n(pg.d.below.cushion) : "—"; font.pixelSize: 36; color: "#FFB547" }
                     Small { text: pg.d.below ? "BELOW " + pg.n(pg.d.below.under) + " = DOWN" : ""; font.pixelSize: 14 } }
            Column { Small { text: "NHL CUT"; color: pg.acc; font.pixelSize: 14 }
                     Big { text: pg.n(pg.d.nhlCut); font.pixelSize: 36 }
                     Small { text: pg.d.aboveCut ? "ABOVE" : "BELOW"; font.pixelSize: 14 } }
        }
        Rectangle { x: 24; y: 290; width: 1052; height: 1; color: "#22FFFFFF" }
        Item {
            x: 24; y: 302; width: 1052; height: 60
            Small { y: 4; text: "ROSTER SLOTS"; color: pg.acc; font.pixelSize: 14 }
            Flow {
                x: 150; width: 902; spacing: 6
                Repeater { model: pg.d.slots || []
                    Tag { required property string modelData; text: modelData; tint: "#C9C9D0"; tip: "His place in the lineup, from the save" } }
            }
        }
        Item {
            x: 24; y: 372; width: 1052; height: 40
            Row { y: 4; spacing: 6
                Small { text: "START VALUES"; color: pg.acc; font.pixelSize: 14 }
                Info { tip: "Primary line score the game sets: a new pro, after a call-up to the NHL, after a send-down to the AHL." } }
            Row {
                x: 150; spacing: 26
                Repeater { model: pg.d.starts || []
                    Row { required property var modelData; spacing: 8
                        Small { text: modelData.label; font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
                        Txt { text: pg.n(modelData.v); font.pixelSize: 19 } } }
            }
        }
    }

    // ------------------------------------------------------------ bands + coach targets
    Panel {
        id: bP
        visible: !!BeAPro.info.ready
        x: 96; y: 650; width: 1100; height: 310 + pg.ex
        Row {
            x: 24; y: 18; spacing: 10
            BHdr { text: "BANDS" }
            Unv { anchors.verticalCenter: parent.verticalCenter }
        }
        Column {
            x: 24; y: 50; width: 420
            Repeater {
                model: pg.d.bands || []
                Item {
                    required property var modelData
                    width: 420; height: 27
                    Rectangle { visible: modelData.current; x: -8; y: 2; width: 3; height: 23; color: pg.acc }
                    Txt { text: modelData.name; font.pixelSize: 16; color: modelData.current ? pg.acc : "white"; anchors.verticalCenter: parent.verticalCenter }
                    Txt { x: 180; text: pg.n(modelData.lo) + " – " + pg.n(modelData.hi); font.pixelSize: 16; color: "#C9C9D0"; anchors.verticalCenter: parent.verticalCenter }
                }
            }
        }
        Row {
            visible: (pg.d.mods || []).length > 0; x: 500; y: 18; spacing: 10
            BHdr { text: "COACH'S GRADE TARGETS · " + (pg.d.level || "") }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "The coach shifts his offense, defense and team-play targets by the pro's line: a 1st-liner is graded harder on offense, a 4th-liner on team play." }
        }
        Repeater {
            model: (pg.d.mods || []).length > 0 ? ["LINE", "OFFENSE", "DEFENSE", "TEAM PLAY"] : []
            Small { required property string modelData; required property int index
                    x: 500 + [0, 130, 250, 370][index]; y: 52; text: modelData; color: pg.acc; font.pixelSize: 14 }
        }
        Column {
            x: 500; y: 74
            Repeater {
                model: pg.d.mods || []
                Item {
                    required property var modelData
                    width: 560; height: 28
                    Txt { text: modelData.line; font.pixelSize: 17; anchors.verticalCenter: parent.verticalCenter }
                    Txt { x: 130; text: (modelData.off > 0 ? "+" : "") + modelData.off; font.pixelSize: 17; anchors.verticalCenter: parent.verticalCenter }
                    Txt { x: 250; text: (modelData.def > 0 ? "+" : "") + modelData.def; font.pixelSize: 17; anchors.verticalCenter: parent.verticalCenter }
                    Txt { x: 370; text: (modelData.team > 0 ? "+" : "") + modelData.team; font.pixelSize: 17; anchors.verticalCenter: parent.verticalCenter }
                }
            }
        }
        Column {
            x: 500; y: 200; width: 576
            Kv { lw: 240; label: "PER-GAME CHANGE"; value: "±1,000 MAX" }
            Kv { lw: 240; label: "PRIMARY SCORE MOVES BY"; value: "TALK IMPACTS" }
            Kv { lw: 240; label: "COACH REVIEW"; value: "EVERY ~5 GAMES" }
        }
    }

    // ------------------------------------------------------------ grades
    Panel {
        id: gP
        visible: !!BeAPro.info.ready
        x: 1216; y: 200; width: 680; height: 760 + pg.ex
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "GAME GRADES · EXP" }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "Coach Feedback letter from a score on -1…+1 (offense, defense, team play by the targets of the pro's league, archetype and line); the letter multiplies the game's EXP. GOOD GAME = about 120 EXP × the letter, an estimate. Win +0.2 / loss -0.2 on the score." }
            Unv { anchors.verticalCenter: parent.verticalCenter }
        }
        Small { anchors.right: parent.right; anchors.rightMargin: 24; y: 22; font.pixelSize: 14
                text: "GRADED GAMES IN SAVE: " + (pg.d.games !== undefined ? pg.d.games : "") }
        Repeater {
            model: ["GRADE", "SCORE ≥", "EXP ×", "GOOD GAME EXP"]
            Small { required property string modelData; required property int index
                    x: [24, 170, 320, 440][index]; y: 58; text: modelData; color: pg.acc; font.pixelSize: 14 }
        }
        Column {
            x: 0; y: 82; width: parent.width
            Repeater {
                model: pg.d.letters || []
                Item {
                    id: lr
                    required property var modelData
                    width: gP.width; height: 47
                    Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#12FFFFFF" }
                    Big { x: 24; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.letter; font.pixelSize: 30
                          color: lr.modelData.mult > 1 ? "#3DDC5A" : lr.modelData.mult < 1 ? "#FF5A5A" : "white" }
                    Txt { x: 170; anchors.verticalCenter: parent.verticalCenter; text: (lr.modelData.min > 0 ? "+" : "") + Number(lr.modelData.min).toFixed(2); font.pixelSize: 19 }
                    Txt { x: 320; anchors.verticalCenter: parent.verticalCenter; text: "×" + Number(lr.modelData.mult).toFixed(2); font.pixelSize: 21; font.weight: Font.ExtraBold }
                    Rectangle { x: 440; anchors.verticalCenter: parent.verticalCenter; width: 120 * lr.modelData.mult; height: 10; radius: 2; color: "#40FFFFFF" }
                    Txt { width: gP.width - 24; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.exp; font.pixelSize: 19 }
                }
            }
        }
    }
}
