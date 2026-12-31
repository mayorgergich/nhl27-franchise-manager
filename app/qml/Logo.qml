import QtQuick
// a club's logo without the badge ring, from "club:MTL:#C8102E:#192168:8" (letters, colour, ring, the logo's number). Without
// the picture a mark in the club's colours: its letters, or a swatch where the club's name stands next to it (letters: false);
// in the big places large faint letters
Item {
    id: lg
    property string source
    property int size: 30
    property bool letters: true
    property real wide: 1                                    // the mark's width / size
    readonly property var club: source.startsWith("club:") ? source.split(":") : null
    readonly property bool mark: !!club && (!club[4] || im.status === Image.Error)
    readonly property bool big: size > 140
    width: size; height: size
    Image {
        id: im
        anchors.fill: parent; source: lg.club && lg.club[4] ? "image://game/" + (lg.big ? "logo/" : "mark/") + lg.club[4] : ""; visible: status === Image.Ready
        asynchronous: lg.big; smooth: true; mipmap: true       // the small ones take no time and should not queue behind the faces
        fillMode: Image.PreserveAspectFit; sourceSize: Qt.size(lg.big ? 512 : 128, lg.big ? 512 : 128)
    }
    Rectangle {
        visible: lg.mark && !lg.big; anchors.centerIn: parent; radius: 3; antialiasing: true
        width: lg.letters ? Math.round(lg.size * lg.wide) : Math.round(lg.size * 0.6); height: lg.letters ? Math.round(width * 0.56) : width
        color: lg.club ? lg.club[2] : "transparent"; border.color: lg.club ? lg.club[3] : "transparent"; border.width: lg.size > 27 ? 2 : 1
        Text {
            visible: lg.letters; anchors.centerIn: parent; text: lg.club ? lg.club[1] : ""; color: "white"
            font.family: "Archivo W110"; font.weight: Font.Black; font.pixelSize: Math.max(7, Math.round(parent.width * (text.length > 3 ? 0.27 : 0.33)))
        }
    }
    Text {
        visible: lg.mark && lg.big && lg.letters; anchors.centerIn: parent; width: lg.size; horizontalAlignment: Text.AlignHCenter
        text: lg.club ? lg.club[1] : ""; color: "#40FFFFFF"; font.family: "Archivo W125"; font.weight: Font.Black
        font.pixelSize: Math.round(lg.size * 0.4); fontSizeMode: Text.HorizontalFit
    }
}
