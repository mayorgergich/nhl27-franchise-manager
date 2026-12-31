import QtQuick
// button in the game's menu style; primary = the light selected look
Rectangle {
    id: chip
    property alias text: ct.text
    property bool primary: false
    property bool enabled_: true
    property alias fontSize: ct.font.pixelSize
    signal clicked()
    width: ct.implicitWidth + 36; height: 42; radius: 3
    opacity: enabled_ ? 1 : 0.45
    color: primary ? (ma.containsMouse && enabled_ ? "white" : "#EDEDED")
                   : (ma.containsMouse && enabled_ ? "#33FFFFFF" : "#1AFFFFFF")
    border.color: activeFocus ? "white" : (primary ? "white" : "#30FFFFFF")
    border.width: activeFocus ? 2 : 1
    activeFocusOnTab: enabled_
    Keys.onReturnPressed: if (enabled_) chip.clicked()
    Keys.onSpacePressed: if (enabled_) chip.clicked()
    Text {
        id: ct; anchors.centerIn: parent; color: chip.primary ? "#111" : "white"
        font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 18
    }
    MouseArea {
        id: ma; anchors.fill: parent; hoverEnabled: true
        cursorShape: chip.enabled_ ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: if (chip.enabled_) chip.clicked()
    }
}
