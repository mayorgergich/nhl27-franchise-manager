import QtQuick
import Nhl27
// MUSIC: the parts of the evening. The one with the selected line is open; the number is how many of its lines are set.
Row {
    id: t
    property var groups: []
    property bool team: false
    property int fontSize: 17
    readonly property var open: { for (var n = 0; n < groups.length; n++) if (groups[n].keys.indexOf(Music.selected) >= 0) return groups[n]; return groups.length ? groups[0] : ({ name: "", keys: [] }) }
    spacing: 6
    Repeater {
        model: t.groups
        Item {
            id: b
            required property var modelData
            readonly property bool on: t.open.name === modelData.name
            readonly property int set: modelData.keys.filter(k => { var l = Music.lines[k]; return l && l.source !== "game" && l.source !== "same" }).length
            objectName: "tab-" + modelData.name.toLowerCase().replace(/ /g, "-")
            width: name.implicitWidth + (set ? count.implicitWidth + 8 : 0) + 24; height: 38
            activeFocusOnTab: true
            Keys.onReturnPressed: Music.openTab(modelData.name, t.team)
            Keys.onSpacePressed: Music.openTab(modelData.name, t.team)
            Rectangle { anchors.fill: parent; radius: 3; color: b.on ? "#EDEDED" : ma.containsMouse ? "#26FFFFFF" : "#0CFFFFFF"; border.color: b.activeFocus ? App.header.accent : "transparent"; border.width: 2 }
            Txt { id: name; x: 12; anchors.verticalCenter: parent.verticalCenter; text: b.modelData.name; font.pixelSize: t.fontSize; color: b.on ? "#111" : "white" }
            Txt { id: count; visible: b.set > 0; anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; text: b.set; font.pixelSize: t.fontSize - 2; color: b.on ? "#1A5FA8" : "#6FB7FF" }
            MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Music.openTab(b.modelData.name, t.team) }
        }
    }
}
