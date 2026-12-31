import QtQuick
import Nhl27
// section header in the pro's team accent (BE A PRO mode; Hdr follows the franchise's team)
Text {
    color: BeAPro.info.accent || "#FFFFFF"; font.family: "Archivo W125"; font.weight: Font.ExtraBold
    font.pixelSize: 15; font.letterSpacing: 0.5
}
