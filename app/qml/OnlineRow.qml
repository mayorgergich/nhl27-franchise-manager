import QtQuick
import Nhl27
// online play: a switch on Linux; on Windows Faceoff decides, by its online ID
Item {
    id: onl
    readonly property var i: Presets.info || ({})
    width: parent.width; height: 34
    Row { spacing: 10; anchors.verticalCenter: parent.verticalCenter
          Txt { text: "ONLINE PLAY"; font.pixelSize: 22 }
          Info { anchors.verticalCenter: parent.verticalCenter
                 tip: (onl.i.canOnline ? (onl.i.windows ? "Faceoff has an online ID, so its PLAY goes online. " : "On: the game signs in with your online ID. ")
                                       : (onl.i.windows ? "Faceoff has no online ID yet. Make one on its Play tab. " : onl.i.noOnline ? "This Faceoff has no online play yet: use 0.73 or later. " : "No online ID yet. Make one with Faceoff's online.py. "))
                      + (onl.i.musicOnline ? "Your own music plays there too. Presets, scorebugs, headshots, team names and own jerseys stay out." : "Own music, presets, scorebugs, headshots, team names and own jerseys stay out. From Faceoff 0.73 on, own music plays there too.") } }
    Toggle { objectName: "switch-online"; visible: !!onl.i.canOnline && !onl.i.windows; anchors.right: parent.right; on: !!onl.i.online; onClicked: Presets.toggleOnline() }
    Txt { visible: !onl.i.canOnline || !!onl.i.windows; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; color: onl.i.canOnline ? "#3DDC7A" : "#A9B0BF"
          text: onl.i.canOnline ? "ONLINE ID FOUND" : onl.i.noOnline ? "NEEDS FACEOFF 0.73" : "NO ONLINE ID" }
}
