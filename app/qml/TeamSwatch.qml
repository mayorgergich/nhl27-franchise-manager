import QtQuick
import QtQuick.Controls.Basic
import Nhl27
// one colour of a team: click for the palette, a field for any other (#RRGGBB) and the colour it had
Rectangle {
    id: sw
    property string value: "#000000"
    property string was: value
    property var choices: []
    signal chosen(string colour)
    function pick(colour) { pop.close(); chosen(colour) }        // the page makes its swatches anew with the colour: close first
    width: 46; height: 34; radius: 3; color: value; activeFocusOnTab: true
    border.width: pop.visible || activeFocus || value !== was ? 2 : 1
    border.color: pop.visible || activeFocus ? "white" : value !== was ? App.header.accent : ma.containsMouse ? "#C6CCD8" : "#4A5262"
    Keys.onReturnPressed: pop.open()
    Keys.onSpacePressed: pop.open()
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: pop.open() }
    Hint { anchors.fill: parent; tip: sw.value }
    Popup {
        id: pop
        objectName: "palette"
        padding: 12; width: 340; height: 250; transformOrigin: Popup.TopLeft
        // as large as the page is drawn, and never outside the window
        onAboutToShow: {
            var p = sw.mapToItem(null, 0, 0), k = (sw.mapToItem(null, 0, sw.height).y - p.y) / sw.height
            scale = k
            x = Math.min(0, (sw.Window.width - p.x) / k - width - 12)
            y = (sw.Window.height - p.y) / k - sw.height - 12 < height ? -height - 4 : sw.height + 4
        }
        background: Rectangle { color: "#F2141216"; radius: 4; border.color: "#40FFFFFF" }
        Column {
            spacing: 12
            Grid {
                columns: 8; spacing: 6
                Repeater {
                    model: sw.choices
                    Rectangle {
                        required property string modelData
                        required property int index
                        objectName: "pick" + index
                        width: 34; height: 34; radius: 3; color: modelData; border.width: modelData === sw.value ? 3 : 1; border.color: modelData === sw.value ? "white" : pma.containsMouse ? "#C6CCD8" : "#4A5262"
                        MouseArea { id: pma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: sw.pick(parent.modelData) }
                    }
                }
            }
            Row { spacing: 10
                  Rectangle { width: 42; height: 42; radius: 3; color: sw.value; border.color: "#4A5262" }
                  Field { id: fd; objectName: "hex"; width: 150; hint: sw.value; onEntered: if (/^\s*#?[0-9a-f]{6}\s*$/i.test(text)) sw.pick(text) } }
            Row { spacing: 10; visible: sw.value !== sw.was
                  Rectangle { width: 42; height: 38; radius: 3; color: sw.was; border.color: "#4A5262" }
                  Chip { objectName: "pickBack"; height: 38; fontSize: 16; text: "BACK TO " + sw.was; onClicked: sw.pick(sw.was) } }
        }
        onOpened: { fd.text = ""; fd.input.forceActiveFocus() }
    }
}
