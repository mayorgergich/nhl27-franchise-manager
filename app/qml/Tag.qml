import QtQuick
import QtQuick.Controls.Basic
// a small outlined status badge ("FIT HINT", "ESTIMATE", ...) whose explanation is a hover tooltip
Rectangle {
    id: tag
    property string text: ""
    property string tip: ""
    property color tint: "#FFB547"
    width: tt.implicitWidth + 14; height: 22; radius: 3
    color: tma.containsMouse ? "#22FFFFFF" : "transparent"
    border.color: tag.tint; border.width: 1
    Text { id: tt; anchors.centerIn: parent; text: tag.text; color: tag.tint; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 13 }
    MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true }
    ToolTip {
        visible: tma.containsMouse && tag.tip !== ""
        delay: 150
        text: tag.tip
        contentItem: Text { text: tag.tip; color: "white"; wrapMode: Text.WordWrap; width: Math.min(implicitWidth, 460)
                            font.family: "Noto Sans"; font.pixelSize: 14 }
        background: Rectangle { color: "#F21A1A1E"; radius: 3; border.color: "#40FFFFFF" }
    }
}
