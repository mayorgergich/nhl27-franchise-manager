import QtQuick
import Nhl27
// a choice of colours and a field for any other (#RRGGBB): `chosen` with the colour
Row {
    id: cr
    property var colours: []
    property string value: ""
    signal chosen(string colour)
    spacing: 6
    Repeater {
        model: cr.colours
        Rectangle {
            id: sw
            required property string modelData
            readonly property bool on: modelData === cr.value
            objectName: "swatch" + modelData
            width: 38; height: 38; radius: 3; color: modelData; activeFocusOnTab: true
            border.width: on || activeFocus ? 3 : 1; border.color: on ? "white" : activeFocus ? App.header.accent : sma.containsMouse ? "#C6CCD8" : "#4A5262"
            Keys.onReturnPressed: cr.chosen(modelData)
            Keys.onSpacePressed: cr.chosen(modelData)
            MouseArea { id: sma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: cr.chosen(sw.modelData) }
        }
    }
    Item { width: 6; height: 1 }
    Field { id: fd; width: 130; height: 38; hint: cr.value; onEntered: { cr.chosen(text); text = "" } }
}
