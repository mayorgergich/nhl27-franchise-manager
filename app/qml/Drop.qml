import QtQuick
import QtQuick.Controls.Basic
// filter chip with a drop-down list ("LEAGUE  NHL  ▾"). `natural` is the width it wants; when the page gives it
// less (a long value in a full filter row), the value is cut with "…" and the label and arrow stay.
Rectangle {
    id: drop
    property string label
    property string value
    property var options: []
    signal picked(string v)
    readonly property real natural: 12 + lt.implicitWidth + 8 + vt.implicitWidth + 8 + at.implicitWidth + 14
    width: natural; height: 38; radius: 3
    color: ma.containsMouse || pop.visible ? "#33FFFFFF" : "#1AFFFFFF"
    border.color: activeFocus ? "white" : "#30FFFFFF"; border.width: activeFocus ? 2 : 1
    activeFocusOnTab: true
    Keys.onReturnPressed: pop.open()
    Keys.onSpacePressed: pop.open()
    Txt { id: lt; x: 12; anchors.verticalCenter: parent.verticalCenter; text: drop.label; font.pixelSize: 17 }
    Txt { id: vt; x: lt.x + lt.implicitWidth + 8; width: Math.max(0, at.x - 8 - x); elide: Text.ElideRight
          anchors.verticalCenter: parent.verticalCenter; text: drop.value.toUpperCase(); font.pixelSize: 17 }
    Txt { id: at; x: drop.width - 14 - implicitWidth; anchors.verticalCenter: parent.verticalCenter; text: "▾"; font.pixelSize: 17 }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: pop.open() }
    Popup {
        id: pop
        y: drop.height + 4; padding: 6
        width: Math.max(drop.width, 300)
        height: 520; transformOrigin: Popup.TopLeft
        // below the chip, or above it when there is more room: the list never leaves the window. It is as large as the page is drawn.
        onAboutToShow: {
            var top = drop.mapToItem(null, 0, 0).y, k = (drop.mapToItem(null, 0, drop.height).y - top) / drop.height
            var above = top / k - 12, below = drop.Window.height / k - top / k - drop.height - 12
            var want = Math.min(drop.options.length * 34 + 12, 520), up = below < want && above > below
            height = Math.min(want, Math.max(80, up ? above : below)); y = up ? -height - 4 : drop.height + 4; scale = k
        }
        background: Rectangle { color: "#F2141216"; radius: 4; border.color: "#40FFFFFF" }
        onOpened: { list.currentIndex = Math.max(0, drop.options.indexOf(drop.value)); list.forceActiveFocus() }
        ListView {
            id: list
            anchors.fill: parent; clip: true; model: drop.options
            boundsBehavior: Flickable.StopAtBounds
            keyNavigationEnabled: true
            Keys.onReturnPressed: { drop.picked(drop.options[currentIndex]); pop.close() }
            // typing jumps to the first option that starts with the letters typed
            property string typed: ""
            Timer { id: forget; interval: 1200; onTriggered: list.typed = "" }
            Keys.onPressed: function(e) {
                if (e.text.length !== 1 || e.text < " ") return
                typed += e.text.toUpperCase(); forget.restart(); e.accepted = true
                var i = drop.options.findIndex(o => o.toUpperCase().startsWith(typed))
                if (i >= 0) currentIndex = i
            }
            delegate: Item {
                required property string modelData
                required property int index
                width: ListView.view.width; height: 34
                readonly property bool sel: ListView.isCurrentItem
                SelBar { anchors.fill: parent; visible: parent.sel }
                Txt { x: 10; width: parent.width - 20; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: modelData.toUpperCase(); color: parent.sel ? "#111" : "white"; font.pixelSize: 18
                      font.weight: modelData === drop.value ? Font.ExtraBold : Font.DemiBold }
                MouseArea {
                    anchors.fill: parent; hoverEnabled: true
                    onEntered: list.currentIndex = index
                    onClicked: { drop.picked(modelData); pop.close() }
                }
            }
        }
    }
}
