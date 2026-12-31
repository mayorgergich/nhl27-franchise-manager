import QtQuick
// a player's portrait cropped to head and shoulders, standing on the bottom edge; a plain silhouette without one
Item {
    id: f
    property string source: ""
    property bool wait: false                                // the silhouette also stands in for a face that takes a moment
    width: 62; height: Math.round(width * 0.8); clip: true
    Image {
        id: im
        width: f.width * 1.5; height: width * 340 / 512; x: -f.width * 0.25; y: f.height - height
        source: f.source; visible: status === Image.Ready; asynchronous: true; smooth: true; mipmap: true
        sourceSize: Qt.size(256, 170); fillMode: Image.PreserveAspectFit
        onStatusChanged: if (status !== Image.Loading) f.wait = false
    }
    Timer { interval: 150; running: im.status === Image.Loading; onTriggered: f.wait = true }
    Item {
        anchors.fill: parent; visible: f.source === "" || im.status === Image.Error || f.wait; opacity: 0.35
        Rectangle { width: f.height * 0.42; height: width; radius: width / 2; color: "#8D95A6"; x: (f.width - width) / 2; y: f.height * 0.14 }
        Rectangle { width: f.height * 0.9; height: width; radius: width / 2; color: "#8D95A6"; x: (f.width - width) / 2; y: f.height * 0.62 }
    }
}
