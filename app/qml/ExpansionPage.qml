import QtQuick
import Nhl27

// Expansion (advice only): every club's protected / exposed list and the expansion club's likely
// picks (nhl27core.expansion). 32 clubs = WHAT-IF (the CPU's protection if
// an expansion draft ran today); 33 clubs before the draft = the game's own lists (+0x155); after it = who was taken.
Item {
    id: xp
    readonly property var i: Expansion.info || ({})
    readonly property real ex: win.extra
    readonly property bool lists: i.mode === "pending" || i.mode === "whatif"

    Row {
        x: 560; y: 146; spacing: 10        // clear of the wide page title
        Txt { anchors.verticalCenter: parent.verticalCenter; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 20
              text: xp.i.state === "loading" || xp.i.state === "none" ? "READING THE EXPANSION DRAFT…"
                  : xp.i.state === "error" ? "COULD NOT READ THE EXPANSION DRAFT: " + xp.i.error
                  : xp.i.mode === "whatif" ? "WHAT-IF · AN EXPANSION DRAFT TODAY"
                  : xp.i.mode === "pending" ? "EXPANSION DRAFT · " + xp.i.expClub
                  : xp.i.mode === "taken" ? "EXPANSION DRAFT DONE · " + xp.i.expClub
                  : "EXPANSION FRANCHISE · " + xp.i.expClub }
        Tag { anchors.verticalCenter: parent.verticalCenter; visible: xp.lists
              text: xp.i.mode === "pending" ? "GAME'S LISTS" : "CPU PROTECTION MODEL"; tint: "#3DDC5A"
              tip: xp.i.mode === "pending" ? "Read from the save: the game's own expansion status per player."
                                           : "The game's protection code. Matches 988 of 992 players and 29 of 31 clubs on a real expansion draft." }
        Repeater {
            model: xp.i.mode === "pending" ? (xp.i.tasks || []) : []
            Small { required property var modelData; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15
                    text: modelData.name + " " + modelData.date; color: modelData.past ? "#80FFFFFF" : "#B9B9C0" }
        }
    }

    // ------------------------------------------------------------ one club's list
    Panel {
        id: lp
        visible: xp.lists
        x: 96; y: 200; width: 1180; height: 760 + xp.ex; clip: true
        Row {
            x: 24; y: 16; spacing: 10
            Drop { label: "CLUB"; value: xp.i.club || ""; options: xp.i.clubs || []; width: Math.min(natural, 420)
                   onPicked: (v) => Expansion.setClub(v) }
            Chip { text: "MY CLUB"; visible: !xp.i.mine && !xp.i.mineIsExp; height: 38; fontSize: 15; onClicked: Expansion.mine() }
            Chip { text: "ALL"; primary: xp.i.side === "all"; height: 38; fontSize: 15; onClicked: Expansion.setSide("all") }
            Chip { text: "PROTECTED " + (xp.i.nProtected || 0); primary: xp.i.side === "protected"; height: 38; fontSize: 15
                   onClicked: Expansion.setSide("protected") }
            Chip { text: "EXPOSED " + (xp.i.nExposed || 0); primary: xp.i.side === "exposed"; height: 38; fontSize: 15
                   onClicked: Expansion.setSide("exposed") }
        }
        Row {
            x: 24; y: 64; spacing: 14
            Txt { anchors.verticalCenter: parent.verticalCenter; visible: !!xp.i.loss; text: xp.i.loss || ""; color: "#FFB547"
                  font.pixelSize: 17; font.weight: Font.ExtraBold }
            Small { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 14
                    text: xp.i.exempt ? "EXEMPT CLUB" : [xp.i.scheme, xp.i.payroll ? "PAYROLL " + xp.i.payroll : "", xp.i.rules].filter(x => x).join("  ·  ") }
        }
        Item {
            x: 24; y: 96; width: 1130; height: 18
            Small { text: "PLAYER"; font.pixelSize: 14 }
            Small { x: 340; text: "POS"; font.pixelSize: 14 }
            Small { x: 400; text: "AGE"; font.pixelSize: 14 }
            Small { x: 460; text: "CAP HIT"; font.pixelSize: 14 }
            Small { x: 650; text: "TRADE VALUE"; font.pixelSize: 14 }
            Small { x: 760; text: "STATUS"; font.pixelSize: 14 }
            Small { x: 900; text: "KEEP"; font.pixelSize: 14 }
            Info { x: 940; y: -3; tip: "The CPU's keep score: the higher, the sooner the club protects him." }
            Small { x: 990; text: "LIKELY PICK"; font.pixelSize: 14 }
        }
        ListView {
            x: 0; y: 120; width: lp.width; height: lp.height - 130; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: xp.i.rows || []
            delegate: Item {
                id: pr
                required property var modelData
                width: lp.width; height: 34
                Rectangle { anchors.fill: parent; color: pr.modelData.likely ? "#1AFFB547" : "transparent" }
                Txt { x: 24; anchors.verticalCenter: parent.verticalCenter; width: 330; elide: Text.ElideRight
                      text: pr.modelData.name; font.pixelSize: 17; font.weight: Font.DemiBold }
                Txt { x: 364; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.pos; font.pixelSize: 16; color: "#B9B9C0" }
                Txt { x: 424; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.age; font.pixelSize: 16 }
                Txt { x: 484; anchors.verticalCenter: parent.verticalCenter; width: 180; elide: Text.ElideRight; text: pr.modelData.hit; font.pixelSize: 16 }
                Txt { x: 674; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.tv; font.pixelSize: 16 }
                Tag { x: 784; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.status; tint: pr.modelData.statusColor
                      tip: pr.modelData.statusTip }
                Small { x: 905; anchors.verticalCenter: parent.verticalCenter; visible: pr.modelData.differs; text: "≠"; font.pixelSize: 16; color: "#FFB547" }
                Txt { x: 924; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.keep; font.pixelSize: 16 }
                Txt { x: 1014; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.likely; font.pixelSize: 15; color: "#FFB547"
                      font.weight: Font.DemiBold }
            }
        }
    }

    // ------------------------------------------------------------ the likely picks (31)
    Panel {
        id: rp
        visible: xp.lists
        x: 1296; y: 200; width: 590; height: 760 + xp.ex; clip: true
        Row {
            x: 24; y: 22; spacing: 10
            Hdr { text: "LIKELY PICKS · " + ((xp.i.picks || []).length) }
            Tag { anchors.verticalCenter: parent.verticalCenter; text: "LIKELY"; tint: "#FFB547"
                  tip: "The CPU's selection code: the right clubs and position split, 18 of 31 players exact on a real expansion draft." }
        }
        ListView {
            x: 0; y: 70; width: rp.width; height: rp.height - 80; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: xp.i.picks || []
            delegate: Item {
                id: kr
                required property var modelData
                width: rp.width; height: 30
                Small { x: 24; anchors.verticalCenter: parent.verticalCenter; text: "#" + kr.modelData.n; font.pixelSize: 14 }
                Txt { x: 74; anchors.verticalCenter: parent.verticalCenter; text: kr.modelData.club; font.pixelSize: 16
                      color: kr.modelData.mine ? App.header.accent : "#B9B9C0"; font.weight: Font.DemiBold }
                Txt { x: 144; anchors.verticalCenter: parent.verticalCenter; width: 340; elide: Text.ElideRight; text: kr.modelData.name
                      font.pixelSize: 16; color: kr.modelData.mine ? App.header.accent : "white" }
                Small { x: 500; anchors.verticalCenter: parent.verticalCenter; text: kr.modelData.pos; font.pixelSize: 14 }
            }
        }
    }

    // ------------------------------------------------------------ after the draft: who was taken
    Panel {
        id: tp
        visible: xp.i.mode === "taken" || xp.i.mode === "done"
        x: 96; y: 200; width: 1180; height: xp.i.mode === "done" ? 130 : 760 + xp.ex; clip: true
        Hdr { x: 24; y: 22; text: xp.i.mode === "taken" ? "TAKEN · " + (xp.i.nTaken || 0) : "EXPANSION DRAFT DONE" }
        Txt { x: 24; y: 70; visible: xp.i.mode === "done"; text: "NO EXPANSION LISTS IN THIS SAVE ANY MORE"
              color: "#B9B9C0"; font.pixelSize: 19 }
        ListView {
            visible: xp.i.mode === "taken"
            x: 0; y: 76; width: tp.width; height: tp.height - 80; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: xp.i.taken || []
            delegate: Item {
                id: tr
                required property var modelData
                width: tp.width; height: 32
                Txt { x: 24; anchors.verticalCenter: parent.verticalCenter; width: 380; elide: Text.ElideRight; text: tr.modelData.name
                      font.pixelSize: 17; font.weight: Font.DemiBold }
                Txt { x: 424; anchors.verticalCenter: parent.verticalCenter; text: tr.modelData.pos; font.pixelSize: 16; color: "#B9B9C0" }
                Txt { x: 494; anchors.verticalCenter: parent.verticalCenter; text: tr.modelData.age; font.pixelSize: 16 }
                Txt { x: 564; anchors.verticalCenter: parent.verticalCenter; width: 220; elide: Text.ElideRight; text: tr.modelData.hit; font.pixelSize: 16 }
            }
        }
        Small { x: 24; y: 48; visible: xp.i.mode === "taken"; text: xp.i.takenSummary || ""; font.pixelSize: 14 }
    }

    // ------------------------------------------------------------ the expansion franchise's log
    Panel {
        id: mp
        visible: xp.i.mode === "taken" || xp.i.mode === "done"
        x: 1296; y: 200; width: 590; height: 760 + xp.ex; clip: true
        Hdr { x: 24; y: 22; width: 540; elide: Text.ElideRight; text: xp.i.expClub || "EXPANSION FRANCHISE" }
        Column {
            x: 24; y: 70; width: 540; spacing: 14
            Repeater {
                model: (xp.i.tasks || []).map(t => ({ label: t.name, value: t.date })).concat(xp.i.milestones || [])
                Column {
                    required property var modelData
                    width: 540; spacing: 2
                    Small { text: modelData.label; font.pixelSize: 14 }
                    Txt { width: 540; elide: Text.ElideRight; text: modelData.value; font.pixelSize: 18; font.weight: Font.DemiBold }
                }
            }
        }
    }
}
