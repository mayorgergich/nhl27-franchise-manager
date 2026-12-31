import QtQuick
import QtQuick.Controls.Basic
// a hover tooltip over whatever it fills; clicks and the hover of what lies below still work
Item {
    id: hn
    property string tip: ""
    readonly property alias hovered: hh.hovered     // the item's own highlight follows this too
    property bool beside: false                // to the right of the item instead of above it
    HoverHandler { id: hh; enabled: hn.tip !== "" }
    ToolTip {
        visible: hh.hovered && hn.tip !== ""; delay: 150; text: hn.tip
        x: hn.beside ? hn.width + 8 : (hn.width - width) / 2; y: hn.beside ? (hn.height - height) / 2 : -height - 6
        contentItem: Text { text: hn.tip; color: "white"; wrapMode: Text.WordWrap; width: Math.min(implicitWidth, 460)
                            font.family: "Noto Sans"; font.pixelSize: 14 }
        background: Rectangle { color: "#F21A1A1E"; radius: 3; border.color: "#40FFFFFF" }
    }
}
