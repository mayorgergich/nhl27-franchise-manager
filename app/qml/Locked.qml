import QtQuick
// panel content for features the save format does not support yet
Item {
    property string what
    property string phase
    Column {
        anchors.centerIn: parent; spacing: 8
        Image {
            anchors.horizontalCenter: parent.horizontalCenter; width: 30; height: 30; sourceSize: Qt.size(60, 60)
            source: "lock.svg"; opacity: 0.7
        }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; text: what; color: "#B9B9C0"; font.pixelSize: 19 }
        Small { anchors.horizontalCenter: parent.horizontalCenter; text: phase }
    }
}
