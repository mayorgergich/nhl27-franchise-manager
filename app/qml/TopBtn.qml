import QtQuick
import Nhl27
// a button of the top bar; count = a badge behind the text, primary = filled in the club's colour
Rectangle {
    id: b
    property string text: ""
    property int count: 0
    property bool primary: false
    property bool warn: false
    signal clicked()
    width: bt.implicitWidth + (count > 0 ? cnt.width + 8 : 0) + 30; height: 38; radius: 3
    color: primary ? (bma.containsMouse ? Qt.lighter(App.header.badge, 1.2) : App.header.badge) : bma.containsMouse ? "#28303F" : "#171B24"
    border.color: activeFocus ? "white" : warn ? "#FFB547" : primary ? Qt.lighter(App.header.badge, 1.3) : "#394153"
    activeFocusOnTab: true
    Keys.onReturnPressed: b.clicked()
    Keys.onSpacePressed: b.clicked()
    Txt { id: bt; x: 15; anchors.verticalCenter: parent.verticalCenter; text: b.text; font.pixelSize: 17
          color: b.warn ? "#FFB547" : "white" }
    Rectangle {
        id: cnt; visible: b.count > 0; x: bt.x + bt.implicitWidth + 8; anchors.verticalCenter: parent.verticalCenter
        width: Math.max(20, ct.implicitWidth + 12); height: 20; radius: 10; color: App.header.badge
        Num { id: ct; anchors.centerIn: parent; text: b.count; font.pixelSize: 12 }
    }
    MouseArea { id: bma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: b.clicked() }
}
