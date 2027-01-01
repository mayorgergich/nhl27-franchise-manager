import QtQuick
// the game's menu picture of a jersey, a quiet bar while it is read, or a word where the game has none
Item {
    id: jp
    property string source
    property int pixels: 380
    Image { id: im; anchors.fill: parent; source: jp.source; asynchronous: true; fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true; sourceSize: Qt.size(jp.pixels, jp.pixels) }
    Rectangle { visible: im.status === Image.Loading; anchors.centerIn: parent; width: 44; height: 4; radius: 2; color: "#394153" }
    Txt { visible: jp.source === "" || im.status === Image.Error; anchors.centerIn: parent; text: "NO PICTURE"; font.pixelSize: 15; color: "#8D95A6" }
}
