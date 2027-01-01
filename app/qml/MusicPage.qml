import QtQuick
import Nhl27

// MUSIC mode: every moment of a game and what plays there, the selected one on the right, and NHL 27 started with it. Data only;
// the explanations are in the tooltips.
Item {
    id: mp
    readonly property var i: Music.info || ({})
    readonly property bool can: !!i.can
    Component.onCompleted: Music.openPage("soundtrack")
    MusicNote {}

    Panel {
        x: 96; y: 200; width: 1180; height: 760 + win.extra
        Hdr { x: 24; y: 22; text: "WHAT PLAYS WHEN" }
        Row { anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 10
              Chip { objectName: "musicUndo"; visible: !!mp.i.undo; height: 36; fontSize: 16; text: "UNDO"; onClicked: Music.undo() }
              Chip { objectName: "musicMine"; height: 36; fontSize: 16; text: "MY PLAYER EVERYWHERE"; enabled_: mp.can; onClicked: Music.everywhere(true) }
              Chip { objectName: "musicGame"; height: 36; fontSize: 16; text: "ALL GAME MUSIC"; enabled_: mp.can; onClicked: Music.everywhere(false) } }
        Txt { visible: !mp.i.ready; anchors.centerIn: parent; text: "STARTING…"; color: "#8D95A6" }
        Repeater {
            model: [Music.groups.slice(0, 2), Music.groups.slice(2)]
            Column {
                id: col
                required property var modelData
                required property int index
                x: 14 + index * 580; y: 60; width: 570; spacing: 4
                Repeater {
                    model: col.modelData
                    Column {
                        id: g
                        required property var modelData
                        width: 570
                        Hdr { x: 18; height: 30; verticalAlignment: Text.AlignVCenter; text: g.modelData.name }
                        Repeater {
                            model: g.modelData.keys
                            MusicLine { required property string modelData; key: modelData; width: 570
                                        note: (v.teams || []).length ? "+ " + v.teams.length + (v.teams.length > 1 ? " TEAMS" : " TEAM") : "" }
                        }
                    }
                }
            }
        }
    }

    MusicStart { id: start }
    MusicDetail { under: start.y + start.height }
    OfflineAsk {}
}
