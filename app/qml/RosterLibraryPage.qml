import QtQuick
import Nhl27

// Roster Manager: the library (the game's default roster, the custom rosters of the save folder, downloaded ones) and the
// active roster (the game loads it at every boot; a new franchise copies it when Custom is picked at creation).
Item {
    id: rl
    readonly property var i: Rosters.info || ({})
    readonly property real ex: win.extra

    Txt {
        x: 560; y: 146; width: 1320; elide: Text.ElideRight; color: "#FF8A8A"; font.weight: Font.DemiBold; font.pixelSize: 20
        text: rl.i.error ? "COULD NOT OPEN THE ROSTER: " + rl.i.error : ""
    }

    Panel {
        id: libP
        x: 96; y: 200; width: 880; height: 760 + rl.ex
        Row { x: 24; y: 22; spacing: 8
              Hdr { text: "ROSTERS  ·  " + Rosters.library.length }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "Click a roster to open it, and once more to go to its players. Your edits never change it: they become a new custom roster (Ctrl+S). The game lists custom rosters only as \"Custom Roster N\"; the names you give them show here." } }
        Txt { x: 24; y: 92; width: parent.width - 48; wrapMode: Text.WordWrap; visible: Rosters.library.length === 0
              text: "NO ROSTERS YET"
              color: "#B9B9C0"; font.pixelSize: 18 }
        ListView {
            id: libL
            x: 0; y: 58; width: parent.width; height: parent.height - 68; clip: true
            model: Rosters.library
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: lr
                required property var modelData
                width: libL.width; height: 70
                Rectangle { anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; anchors.topMargin: 4; anchors.bottomMargin: 4
                            radius: 3; color: lr.modelData.open ? "#22FFFFFF" : (lma.containsMouse ? "#14FFFFFF" : "transparent") }
                Rectangle { x: 12; y: 14; width: 4; height: 42; radius: 1; visible: lr.modelData.active; color: "#FFB547" }
                opacity: lr.modelData.locked ? 0.6 : 1
                Txt { x: 28; y: 10; width: parent.width - 300; elide: Text.ElideRight; text: lr.modelData.title; font.pixelSize: 22 }
                Small { x: 28; y: 42; width: parent.width - 300; elide: Text.ElideRight; font.pixelSize: 13
                        text: (lr.modelData.game ? "IN THE GAME: " + lr.modelData.game + "  ·  " : "") + (lr.modelData.slot ? lr.modelData.slot + "  ·  " : "") + lr.modelData.when }
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 24; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                    Rectangle { visible: lr.modelData.active; width: at.implicitWidth + 16; height: 24; radius: 3; color: "#FFB547"
                        Text { id: at; anchors.centerIn: parent; text: "ACTIVE"; color: "#111"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 14 } }
                    Rectangle { visible: lr.modelData.base; width: bt.implicitWidth + 16; height: 24; radius: 3; color: "#B9B9C0"
                        Text { id: bt; anchors.centerIn: parent; text: "READ-ONLY"; color: "#111"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 14 } }
                    Rectangle { visible: lr.modelData.open; width: ot.implicitWidth + 16; height: 24; radius: 3; color: "#EDEDED"
                        Text { id: ot; anchors.centerIn: parent; text: "✓ OPEN"; color: "#111"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 14 } }
                }
                MouseArea { id: lma; anchors.fill: parent; enabled: !lr.modelData.locked; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: if (lr.modelData.open) win.go("rplayers"); else Rosters.openRoster(lr.modelData.key) }
                Tag { visible: !!lr.modelData.locked; anchors.right: parent.right; anchors.rightMargin: lr.modelData.active ? 96 : 24; anchors.verticalCenter: parent.verticalCenter
                      text: lr.modelData.online ? "ENCRYPTED" : "CAN'T BE READ"; tint: "#B9B9C0"
                      tip: lr.modelData.online ? "A roster the game downloaded is stored encrypted, so only the game can open it. Start from the default roster instead." : "This save has no roster in it that the app can read." }
            }
        }
    }

    Panel {
        id: actP
        x: 996; y: 200; width: 900; height: actC.y + actC.height + 20
        Hdr { x: 24; y: 22; text: "ACTIVE IN THE GAME" }
        Column {
            id: actC
            x: 24; y: 52; width: parent.width - 48; spacing: 6
            Txt { width: parent.width; elide: Text.ElideRight; text: rl.i.active || ""; font.weight: Font.ExtraBold; font.pixelSize: 30
                  color: rl.i.activeSlot ? "#FFB547" : "white" }
            Row {
                spacing: 8
                Txt { text: rl.i.activeWarn || ""; color: "#C6CCD8"; font.weight: Font.DemiBold; font.pixelSize: 18 }
                Info { anchors.verticalCenter: parent.verticalCenter
                       tip: "Creating a franchise asks for the Default or a Custom roster; Custom copies the active custom roster. The game also loads the active roster at every boot. Load a custom roster in the game to make it active." }
            }
            Txt { width: parent.width; wrapMode: Text.WordWrap; visible: !!rl.i.baseMissing; color: "#FF8A8A"; font.weight: Font.DemiBold; font.pixelSize: 16
                  text: "NO DEFAULT ROSTER FROM YOUR GAME: SAVE IT ONCE IN THE GAME AS A CUSTOM ROSTER" }
        }
    }
    Panel {                                      // the open roster's leagues: a click shows the players
        x: 996; y: actP.y + actP.height + 16; width: 900; height: csvP.y - 16 - y; visible: !!rl.i.ready
        Hdr { x: 24; y: 22; text: "PLAYERS BY LEAGUE" }
        GridView {
            id: lgs; objectName: "rosterLeagues"
            x: 16; y: 54; width: parent.width - 32; height: Math.floor((parent.height - 64) / 32) * 32; clip: true; boundsBehavior: Flickable.StopAtBounds
            cellWidth: width / 2; cellHeight: 32; model: Rosters.leagues
            delegate: Item {
                id: lg
                required property var modelData
                width: lgs.cellWidth; height: 32
                Rectangle { anchors.fill: parent; anchors.rightMargin: 8; radius: 3; color: gma.containsMouse ? "#14FFFFFF" : "transparent" }
                Txt { id: lgn; x: 8; width: parent.width - 90; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: lg.modelData.name; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Num { anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter; text: String(lg.modelData.count); font.pixelSize: 16; color: "#C6CCD8" }
                MouseArea { id: gma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { Rosters.showLeague(lg.modelData.name); win.go("rplayers") } }
                Hint { anchors.fill: parent; tip: lgn.truncated ? lg.modelData.name : "" }
            }
        }
    }
    Panel {
        id: csvP
        x: 996; y: 960 + rl.ex - height; width: 900; height: csv.height + 44
        RosterCsv { id: csv; x: 24; y: 22; width: parent.width - 48 }
    }
}
