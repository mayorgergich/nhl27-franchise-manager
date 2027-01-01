import QtQuick
import Nhl27
// section header: wide, in the team accent (the game's "TOP HEADLINES" style). In FRANCHISE, BE A PRO, ROSTERS and MUSIC the title of Card.qml, `sub` = a smaller one
Text {
    readonly property bool card: typeof win !== "undefined" && (win.fr || win.bp || win.mus || win.ros) === true
    property bool sub: false
    height: 18; verticalAlignment: Text.AlignVCenter
    color: card ? "white" : App.header.accent
    font.family: card ? "Barlow Condensed" : "Archivo W125"; font.weight: card ? Font.Bold : Font.ExtraBold
    font.pixelSize: card ? (sub ? 19 : 23) : (sub ? 13 : 15); font.letterSpacing: card ? 0 : 0.5
}
