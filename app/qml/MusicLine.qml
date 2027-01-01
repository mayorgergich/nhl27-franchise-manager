import QtQuick
import Nhl27
// MUSIC: one moment of a game and what plays there
Item {
    id: r
    property string key
    property real split: 232              // where the source begins
    property real sourceW: 236
    property string note: ""              // at the right end
    property bool quiet: false            // the line says the same as for all teams
    property color noteColor: "#6FB7FF"
    readonly property var v: Music.lines[key] || ({})
    readonly property bool sel: Music.selected === key
    readonly property string kind: v.shows || "game"
    readonly property var hints: ({ "stoppage": "Between whistles, while the puck is not in play", "intermission": "Many intermissions use the songs of Whistles", "team-intro": "From the opening tune until the puck is dropped", "broadcast": "TV music. The opening tune has the song of Team intro, unless this line is set",
                                    "goal-home": "Right after the horn, when the home team scores", "goal-away": "When the visitors score", "goal-horn": "When the home team scores",
                                    "my-goal": "Be a Pro: when your own player scores, in every arena" })
    objectName: "music-" + key
    height: 42
    activeFocusOnTab: true
    Keys.onReturnPressed: Music.select(key)
    Keys.onSpacePressed: Music.select(key)
    Rectangle { anchors.fill: parent; anchors.margins: 1; radius: 3; color: r.sel ? "#EDEDED" : rma.containsMouse ? "#26FFFFFF" : "#0CFFFFFF"; border.color: r.activeFocus ? App.header.accent : "transparent"; border.width: 2 }
    Txt { x: 18; width: r.split - 26; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: r.v.name || ""; color: r.sel ? "#111" : "white" }
    Rectangle { visible: r.sel; x: r.split; y: 5; width: r.sourceW; height: parent.height - 10; radius: 3; color: "#171B24" }
    Rectangle { x: r.split + 12; width: 9; height: 9; radius: 5; anchors.verticalCenter: parent.verticalCenter; opacity: r.quiet && !r.sel ? 0.6 : 1
                color: r.v.problem ? "#FF8A8A" : r.v.team && r.v.changed ? "#FFB547" : r.kind === "player" ? "#3DDC7A" : r.kind === "silent" ? "#FFB547" : r.kind === "game" ? "#8D95A6" : "#6FB7FF" }
    Txt { x: r.split + 30; width: r.sourceW - 36; elide: Text.ElideMiddle; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 18; font.weight: Font.DemiBold
          text: r.v.what || ""; color: r.v.problem ? "#FF8A8A" : r.kind === "game" || r.quiet ? "#8D95A6" : "white" }
    Txt { anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15; color: r.sel ? "#1A5FA8" : r.noteColor; text: r.note }
    MouseArea { id: rma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Music.select(r.key) }
    Tip { visible: rma.containsMouse && text !== ""; text: r.v.problem || r.hints[r.v.moment] || "" }
}
