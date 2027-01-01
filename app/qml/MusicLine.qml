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
    property bool soft: false             // room for the fades
    property color noteColor: "#6FB7FF"
    readonly property var v: Music.lines[key] || ({})
    readonly property bool sel: Music.selected === key
    readonly property string kind: v.shows || "game"
    objectName: "music-" + key
    height: 42
    activeFocusOnTab: true
    Keys.onReturnPressed: Music.select(key)
    Keys.onSpacePressed: Music.select(key)
    Rectangle { anchors.fill: parent; anchors.margins: 1; radius: 3; color: r.sel ? "#EDEDED" : rma.containsMouse ? "#26FFFFFF" : "#0CFFFFFF"; border.color: r.activeFocus ? App.header.accent : "transparent"; border.width: 2 }
    readonly property int step: v.part ? 20 : 0          // a moment within a line
    Txt { x: 18 + r.step; width: r.split - 26 - r.step; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: r.v.name || ""; color: r.sel ? "#111" : "white" }
    Rectangle { x: r.split + 12; width: 9; height: 9; radius: 5; anchors.verticalCenter: parent.verticalCenter; opacity: r.quiet && !r.sel ? 0.6 : 1
                color: r.v.problem ? (r.sel ? "#C62F2F" : "#FF8A8A") : (r.v.team && r.v.changed) || r.kind === "silent" ? (r.sel ? "#C77700" : "#FFB547") : r.kind === "player" ? (r.sel ? "#138A4B" : "#3DDC7A") : r.kind === "game" ? "#8D95A6" : r.sel ? "#1A5FA8" : "#6FB7FF" }
    Txt { x: r.split + 30; width: r.sourceW - 36; elide: Text.ElideMiddle; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 18; font.weight: Font.DemiBold
          text: r.v.what || ""; color: r.v.problem ? (r.sel ? "#C62F2F" : "#FF8A8A") : r.kind === "game" || r.quiet ? (r.sel ? "#444B59" : "#8D95A6") : r.sel ? "#111" : "white" }
    Txt { anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15; color: r.sel ? "#1A5FA8" : r.noteColor; text: r.note }
    Txt { visible: r.soft; x: r.split + r.sourceW + 20; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15; color: r.sel ? "#444B59" : "#8D95A6"; text: r.v.soft || "" }
    MouseArea { id: rma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Music.select(r.key) }
    Tip { visible: rma.containsMouse && text !== ""; text: r.v.problem || r.v.hint || "" }
}
