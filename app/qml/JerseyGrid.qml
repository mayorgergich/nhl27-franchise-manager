import QtQuick
import Nhl27
// the jerseys as tiles; only the rows on screen exist, so long lists scroll as easily as short ones
GridView {
    id: jg
    property int across: 8
    property var picked: ""                      // the id of the one shown large
    property color accent: App.header.accent
    signal pick(string id)
    clip: true; boundsBehavior: Flickable.StopAtBounds; cacheBuffer: 464
    cellWidth: Math.max(60, Math.floor(width / across)); cellHeight: 232
    delegate: Item {
        id: jt
        required property var modelData
        readonly property bool on: modelData.id === jg.picked
        width: jg.cellWidth; height: jg.cellHeight
        Rectangle {
            anchors.fill: parent; anchors.margins: 4; radius: 3; color: jt.on || jma.containsMouse ? "#1F2531" : "#171B24"
            border.width: jt.on ? 2 : 1; border.color: jt.on ? jg.accent : "#232936"
            JerseyPicture { x: 6; y: 6; width: parent.width - 12; height: 164; source: jt.modelData.pic }
            Txt { id: jn; x: 8; y: 172; width: parent.width - 16; horizontalAlignment: Text.AlignHCenter; text: jt.modelData.name; font.pixelSize: 16; elide: Text.ElideRight }
            Txt { id: js; x: 8; y: 194; width: parent.width - 16; horizontalAlignment: Text.AlignHCenter; text: jt.modelData.sub || jt.modelData.cut; elide: Text.ElideRight
                  font.pixelSize: 13; font.weight: Font.DemiBold; color: "#8D95A6" }
            MouseArea { id: jma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: jg.pick(jt.modelData.id) }
            Hint { anchors.fill: parent; tip: [jn.truncated ? jt.modelData.name : "", js.truncated ? js.text : ""].filter(t => t !== "").join("\n") }
            JerseyMarks { x: 6; y: 6; marks: jt.modelData.marks }
        }
    }
    Rectangle {                                  // where in a long list
        visible: jg.visibleArea.heightRatio < 1; parent: jg.parent; x: jg.x + jg.width - 1; width: 4; radius: 2; color: "#4A5366"
        y: jg.y + jg.visibleArea.yPosition * jg.height; height: Math.max(24, jg.visibleArea.heightRatio * jg.height)
    }
}
