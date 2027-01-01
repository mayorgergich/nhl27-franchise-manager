import QtQuick
import Nhl27
// MUSIC: what is missing or going on, beside the page's title
Txt { objectName: "musicNote"; x: 560; y: 138; width: 1336; visible: text !== ""; horizontalAlignment: Text.AlignRight; elide: Text.ElideLeft; text: Music.info.note || ""; color: "#FFB547"; font.pixelSize: 19 }
