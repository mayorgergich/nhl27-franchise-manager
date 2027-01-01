import QtQuick
// the game's menu picture of a jersey, a quiet bar while it is read, or a word where the game has none
Item {
    id: jp
    property string source
    property int pixels: 380
    property bool go: true                       // false: wait before reading it
    readonly property bool done: source === "" || im.status === Image.Ready || im.status === Image.Error
    Image { id: im; anchors.fill: parent; source: jp.go ? jp.source : ""; asynchronous: true; fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true; sourceSize: Qt.size(jp.pixels, jp.pixels) }
    Rectangle { visible: !jp.done; anchors.centerIn: parent; width: 44; height: 4; radius: 2; color: "#394153" }
    Txt { visible: jp.source === "" || im.status === Image.Error; anchors.centerIn: parent; text: "NO PICTURE"; font.pixelSize: 15; color: "#8D95A6" }
}
