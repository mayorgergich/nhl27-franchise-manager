import QtQuick
// an on / off switch
Rectangle {
    id: sw
    property bool on: false
    property bool can: true
    signal clicked()
    width: 64; height: 32; radius: 16; opacity: can ? 1 : 0.35
    color: on ? "#3DDC7A" : "#2A303D"; border.color: activeFocus ? "white" : on ? "#3DDC7A" : "#4A5366"; border.width: activeFocus ? 2 : 1
    activeFocusOnTab: can
    Keys.onReturnPressed: if (can) clicked()
    Keys.onSpacePressed: if (can) clicked()
    Rectangle { x: sw.on ? 35 : 4; anchors.verticalCenter: parent.verticalCenter; width: 24; height: 24; radius: 12; color: sw.on ? "#0A2014" : "#A9B0BF" }
    MouseArea { anchors.fill: parent; enabled: sw.can; cursorShape: Qt.PointingHandCursor; onClicked: sw.clicked() }
}
