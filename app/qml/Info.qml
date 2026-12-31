import QtQuick
import QtQuick.Controls.Basic
// a small (i): the explanation lives in its hover tooltip, not on the page
Rectangle {
    id: inf
    property string tip: ""
    property color tint: "#B9B9C0"
    width: 18; height: 18; radius: 9
    color: ima.containsMouse ? "#33FFFFFF" : "transparent"
    border.color: inf.tint; border.width: 1
    Text { anchors.centerIn: parent; text: "i"; color: inf.tint; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 13 }
    MouseArea { id: ima; anchors.fill: parent; hoverEnabled: true }
    ToolTip {
        visible: ima.containsMouse && inf.tip !== ""
        delay: 150
        text: inf.tip
        contentItem: Text { text: inf.tip; color: "white"; wrapMode: Text.WordWrap; width: Math.min(implicitWidth, 460)
                            font.family: "Noto Sans"; font.pixelSize: 14 }
        background: Rectangle { color: "#F21A1A1E"; radius: 3; border.color: "#40FFFFFF" }
    }
}
