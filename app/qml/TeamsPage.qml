import QtQuick
import Nhl27

// Clubs ranked by roster strength (left) and the selected club's roster (right): two roomy columns, forwards and
// defense + goalies, one line per player (name, age, overall, the game's trade value, cap hit).
Item {
    id: tp
    readonly property var t: App.teams
    readonly property real ex: win.extra          // extra stage height on taller windows

    Row {
        x: 470; y: 146; spacing: 10
        Chip { text: "NHL"; primary: tp.t.league === "NHL"; height: 36; fontSize: 16; onClicked: App.setTeamsLeague("NHL") }
        Chip { text: "AHL"; primary: tp.t.league === "AHL"; height: 36; fontSize: 16; onClicked: App.setTeamsLeague("AHL") }
    }

    // ------------------------------------------------------------ club list: rank, club, score
    Panel {
        x: 96; y: 200; width: 560; height: 760 + tp.ex; clip: true
        Hdr { x: 24; y: 22; text: tp.t.league + " CLUBS · ROSTER STRENGTH" }
        Small { x: 24; y: 56; text: "#"; color: App.header.accent }
        Small { x: 128; y: 56; text: "TEAM"; color: App.header.accent }
        Small { anchors.right: parent.right; anchors.rightMargin: 28; y: 56; text: "SCORE"; color: App.header.accent }
        Rectangle { x: 16; y: 80; width: parent.width - 32; height: 1; color: "#30FFFFFF" }
        ListView {
            id: clubs
            x: 0; y: 86; width: parent.width; height: parent.height - 94; clip: true
            model: tp.t.list || []
            boundsBehavior: Flickable.StopAtBounds
            keyNavigationEnabled: true
            currentIndex: (tp.t.list || []).findIndex(x => x.row === tp.t.sel)
            onCurrentIndexChanged: if (currentIndex >= 0 && model[currentIndex].row !== tp.t.sel) App.selectTeam(model[currentIndex].row)
            Keys.onReturnPressed: App.showTeamPlayers(tp.t.sel)
            Component.onCompleted: forceActiveFocus()
            delegate: Item {
                id: cr
                required property var modelData
                required property int index
                width: 560; height: 42
                readonly property bool sel: ListView.isCurrentItem
                readonly property color fg: sel ? "#111" : "white"
                SelBar { visible: cr.sel; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8 }
                Rectangle { visible: !cr.sel; x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#14FFFFFF" }
                Txt { x: 24; anchors.verticalCenter: parent.verticalCenter; text: cr.modelData.rank; color: cr.fg; font.weight: Font.DemiBold }
                Rectangle {
                    x: 66; anchors.verticalCenter: parent.verticalCenter; width: 50; height: 26; radius: 2; color: cr.modelData.badge
                    border.color: cr.modelData.ring; border.width: 2
                    Txt { anchors.centerIn: parent; text: cr.modelData.abbr; font.pixelSize: 15 }
                }
                Txt { x: 128; width: 330; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: cr.modelData.team.toUpperCase(); color: cr.modelData.mine && !cr.sel ? App.header.accent : cr.fg; font.pixelSize: 21 }
                Txt { anchors.right: parent.right; anchors.rightMargin: 28; anchors.verticalCenter: parent.verticalCenter
                      text: Number(cr.modelData.score).toFixed(1); color: cr.fg; font.weight: Font.ExtraBold; font.pixelSize: 22 }
                MouseArea { anchors.fill: parent; onClicked: { clubs.currentIndex = cr.index; clubs.forceActiveFocus() }
                            onDoubleClicked: App.showTeamPlayers(cr.modelData.row) }
            }
        }
    }

    // ------------------------------------------------------------ roster: forwards | defense + goalies
    Panel {
        id: rosterP
        x: 676; y: 200; width: 1210; height: 760 + tp.ex; clip: true
        readonly property var team: tp.t.team || ({})
        readonly property var groups: tp.t.groups || []
        readonly property int colW: 545
        readonly property var cx: [0, 250, 306, 384, 440]          // player, age, ovr, value, cap hit (in a column)
        Badge { x: 24; y: 20; size: 58; abbr: parent.team.abbr || ""; fill: parent.team.badge || "#3A3A42"; ring: parent.team.ring || "#1A1A1E" }
        Txt { x: 98; y: 18; width: pageChip.x - 98 - 20; elide: Text.ElideRight; text: (parent.team.team || "").toUpperCase(); font.weight: Font.ExtraBold; font.pixelSize: 34 }
        Small { x: 100; y: 58; width: pageChip.x - 100 - 20; elide: Text.ElideRight; font.pixelSize: 15
                text: parent.team.rank ? "#" + parent.team.rank + " OF " + (tp.t.list || []).length + "   ·   FWD " + Number(parent.team.F).toFixed(1) + "   ·   DEF " + Number(parent.team.D).toFixed(1) + "   ·   G " + parent.team.G + "   ·   " + parent.team.players + " PLAYERS" : "" }
        Chip { id: openChip; anchors.right: parent.right; anchors.rightMargin: 24; y: 22; height: 40; fontSize: 16; text: "OPEN IN PLAYERS  ⟶"; onClicked: App.showTeamPlayers(tp.t.sel) }
        Chip { id: pageChip; visible: tp.t.league === "NHL"; anchors.right: openChip.left; anchors.rightMargin: 10; y: 22; height: 40; fontSize: 16; text: "TEAM PAGE  ›"; onClicked: { Team.select(tp.t.sel); win.go("team") } }
        Rectangle { x: 24; y: 92; width: parent.width - 48; height: 1; color: "#30FFFFFF" }
        Repeater {
            // left: centres, left wings, right wings; right: defense, goalies
            model: [rosterP.groups.slice(0, 3), rosterP.groups.slice(3)]
            Item {
                id: side
                required property var modelData
                required property int index
                x: 24 + index * (rosterP.colW + 64); y: 106; width: rosterP.colW; height: rosterP.height - y - 44
                Repeater {
                    model: ["PLAYER", "AGE", "OVR", "VALUE", "CAP HIT"]
                    Small { required property string modelData; required property int index
                            x: rosterP.cx[index]; text: modelData; color: App.header.accent; font.pixelSize: 13 }
                }
                Flickable {
                    x: 0; y: 24; width: parent.width; height: parent.height - 24; clip: true
                    contentHeight: secCol.height; boundsBehavior: Flickable.StopAtBounds
                    Column {
                        id: secCol
                        width: parent.width
                        Repeater {
                            model: side.modelData
                            Column {
                                id: sec
                                required property var modelData
                                width: rosterP.colW
                                Item { width: 1; height: 10 }
                                Hdr { text: sec.modelData.name + "  " + sec.modelData.players.length; font.pixelSize: 13 }
                                Item { width: 1; height: 6 }
                                Repeater {
                                    model: sec.modelData.players
                                    Rectangle {
                                        id: pr
                                        required property var modelData
                                        width: rosterP.colW; height: 40; radius: 3
                                        color: prMa.containsMouse ? "#22FFFFFF" : "transparent"
                                        Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: "#12FFFFFF" }
                                        Rectangle { visible: pr.modelData.pending; x: -12; y: 17; width: 6; height: 6; radius: 3; color: "#3DDC5A" }
                                        Txt { x: rosterP.cx[0]; width: rosterP.cx[1] - 16; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                                              text: pr.modelData.name; font.pixelSize: 20 }
                                        Txt { x: rosterP.cx[1]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.DemiBold; color: "#D6D6DC"
                                              text: pr.modelData.age === null || pr.modelData.age === undefined ? "–" : pr.modelData.age }
                                        Row {
                                            x: rosterP.cx[2]; anchors.verticalCenter: parent.verticalCenter; spacing: 4
                                            Txt { text: pr.modelData.ovr; font.weight: Font.ExtraBold; font.pixelSize: 22 }
                                            Delta { value: pr.modelData.dOvr; font.pixelSize: 13; anchors.verticalCenter: parent.verticalCenter }
                                        }
                                        Txt { x: rosterP.cx[3]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.DemiBold
                                              text: pr.modelData.tv === undefined ? "–" : pr.modelData.tv }
                                        Txt { x: rosterP.cx[4]; width: rosterP.colW - rosterP.cx[4]; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                                              font.weight: Font.DemiBold; color: "#D6D6DC"; font.pixelSize: 19
                                              text: (pr.modelData.capText || "–") + (pr.modelData.yrs > 0 ? "  × " + pr.modelData.yrs : "") }
                                        MouseArea { id: prMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: App.showPlayer(pr.modelData.rec) }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        Info { x: 24; y: parent.height - 30
               tip: "Click a player to edit him. Double-click a club (or Enter) to open it in Players. Value = the game's trade value (%)." }
    }
}
