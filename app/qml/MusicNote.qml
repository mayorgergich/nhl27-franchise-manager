import QtQuick
import Nhl27
// MUSIC: what is missing or going on, beside the page's title, and the button that gets FFmpeg
Item {
    id: n
    readonly property var get: Music.info.get || ({})
    x: 584; y: 130; width: 1312; height: 38
    Txt { objectName: "musicNote"; width: parent.width - (b.visible ? b.width + 14 : 0); anchors.verticalCenter: parent.verticalCenter; visible: text !== ""; horizontalAlignment: Text.AlignRight; elide: Text.ElideRight
          text: Music.info.note || ""; color: "#FFB547"; font.pixelSize: 19 }
    Chip { id: b; objectName: "getFfmpeg"; anchors.right: parent.right; visible: !!n.get.button; height: 38; fontSize: 16; text: n.get.button || ""; enabled_: !!n.get.can; onClicked: Music.getFfmpeg()
           HoverHandler { id: hh } Tip { visible: hh.hovered && text !== ""; text: n.get.tip || "" } }
}
