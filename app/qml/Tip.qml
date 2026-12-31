import QtQuick
import QtQuick.Controls.Basic
// a hover tooltip in the app's look; the owner of the hover area sets `visible` and `text`
ToolTip {
    id: tip
    delay: 150
    contentItem: Text { text: tip.text; color: "white"; wrapMode: Text.WordWrap; width: Math.min(implicitWidth, 460); font.family: "Noto Sans"; font.pixelSize: 14 }
    background: Rectangle { color: "#F21A1A1E"; radius: 3; border.color: "#40FFFFFF" }
}
