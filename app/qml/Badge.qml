import QtQuick
// team badge: the club's logo (the game's own texture) or, without one, the abbreviation in the team's
// colours
Rectangle {
    id: bd
    property string abbr
    property string logo: ""
    readonly property bool hasLogo: lg.status === Image.Ready
    property color fill: "#3A3A42"
    property color ring: "#1A1A1E"
    property int size: 66
    width: size; height: size; radius: size / 2; color: fill; border.color: ring; border.width: Math.max(2, size / 16)
    Rectangle {
        visible: !bd.hasLogo
        anchors.centerIn: parent; width: parent.width * 0.79; height: width; radius: width / 2
        color: "transparent"; border.color: "white"; border.width: Math.max(1, parent.size / 33)
    }
    Image {
        id: lg
        anchors.centerIn: parent; width: parent.width * 0.78; height: width
        source: bd.logo; visible: bd.hasLogo; asynchronous: true; smooth: true; mipmap: true
        fillMode: Image.PreserveAspectFit; sourceSize: Qt.size(128, 128)
    }
    Text {
        visible: !bd.hasLogo
        anchors.centerIn: parent; text: parent.abbr; color: "white"
        font.family: "Archivo"; font.variableAxes: ({ "wdth": 110, "wght": 900 })
        font.pixelSize: Math.round(parent.size * (parent.abbr.length > 3 ? 0.19 : 0.245))
    }
}
