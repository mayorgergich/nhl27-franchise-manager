import QtQuick
import QtQuick.Controls.Basic
// tactics fit to your coach's system: GOOD = a filled green dot, OKAY = a half-filled amber dot,
// POOR = a red ring; nothing for "" (goalies, no club). The number and the settings live in the tooltip.
Item {
    id: fi
    property string label: ""          // GOOD | OKAY | POOR | ""
    property string tip: ""
    property int size: 16
    readonly property color tint: label === "GOOD" ? "#3DDC5A" : label === "OKAY" ? "#FFB547" : "#FF5A5A"
    width: size; height: size
    visible: label !== ""
    Rectangle {
        anchors.fill: parent; radius: width / 2
        color: fi.label === "GOOD" ? fi.tint : "transparent"
        border.color: fi.tint; border.width: 2
    }
    Item {          // OKAY: the left half filled
        visible: fi.label === "OKAY"; width: fi.size / 2; height: fi.size; clip: true
        Rectangle { width: fi.size; height: fi.size; radius: width / 2; color: fi.tint }
    }
    MouseArea { id: fma; anchors.fill: parent; anchors.margins: -3; hoverEnabled: fi.tip !== "" }
    ToolTip {
        visible: fma.containsMouse && fi.tip !== ""
        delay: 150
        text: fi.tip
        contentItem: Text { text: fi.tip; color: "white"; wrapMode: Text.WordWrap; width: Math.min(implicitWidth, 460)
                            font.family: "Noto Sans"; font.pixelSize: 14 }
        background: Rectangle { color: "#F21A1A1E"; radius: 3; border.color: "#40FFFFFF" }
    }
}
