import QtQuick
import Nhl27
// wide section header in the team accent (the game's "TOP HEADLINES" style, recoloured per team)
Text {
    color: App.header.accent; font.family: "Archivo"; font.variableAxes: ({ "wdth": 125, "wght": 800 })
    font.pixelSize: 15; font.letterSpacing: 0.5
}
