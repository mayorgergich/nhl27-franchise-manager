import QtQuick
import Nhl27
// MUSIC: NHL 27 started with the music and the presets
Panel {
    id: start
    readonly property var i: Music.info || ({})
    readonly property var p: Presets.info || ({})
    readonly property bool can: !!i.can
    x: 1296; y: 200; width: 600; height: startCol.height + 70
    Hdr { x: 24; y: 22; text: "START" }
    Column {
        id: startCol
        x: 24; y: 54; width: 552; spacing: 6
        Rectangle {
            objectName: "startGame"
            width: parent.width; height: 62; radius: 4; opacity: start.p.canStart ? 1 : 0.45
            color: start.p.canStart ? (gma.containsMouse ? "white" : "#EDEDED") : "#2A303D"; border.color: activeFocus ? App.header.accent : "transparent"; border.width: 3
            activeFocusOnTab: !!start.p.canStart
            Keys.onReturnPressed: Presets.start()
            Keys.onSpacePressed: Presets.start()
            Big { anchors.centerIn: parent; text: "START NHL 27"; font.pixelSize: 32; color: start.p.canStart ? "#111" : "white" }
            MouseArea { id: gma; anchors.fill: parent; hoverEnabled: true; enabled: !!start.p.canStart; cursorShape: Qt.PointingHandCursor; onClicked: Presets.start() }
        }
        Row { spacing: 10; height: 30
            Rectangle { width: 10; height: 10; radius: 5; anchors.verticalCenter: parent.verticalCenter; color: with_.color }
            Txt { id: with_; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, start.p.waiting ? 420 : 520); elide: Text.ElideRight
                  readonly property int n: (start.p.on || []).length
                  readonly property string loads: [start.p.music && start.i.used ? "MUSIC" : "", n ? n + (n > 1 ? " PRESETS" : " PRESET") : ""].filter(x => x).join(" AND ")
                  text: start.p.canStart ? "STARTS WITH " + (loads || "THE GAME'S OWN MUSIC") + (start.p.kept && !n ? ", FROM FACEOFF TOO" : "") : start.p.text || ""
                  color: start.p.bad ? "#FF8A8A" : start.p.canStart ? "#3DDC7A" : "#FFB547" }
            Chip { objectName: "cancelPlay"; visible: !!start.p.waiting; height: 30; fontSize: 14; text: "CANCEL"; onClicked: Presets.cancel() } }
        Txt { visible: text !== ""; width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; font.pixelSize: 18; color: "#FF8A8A"
              text: start.p.error || (start.p.keepError ? "NO MUSIC WHEN STARTED IN FACEOFF: " + start.p.keepError : "") }
        Rectangle { width: parent.width; height: 1; color: "#2B3240" }
        Item { width: parent.width; height: 30
               Row { spacing: 10; anchors.verticalCenter: parent.verticalCenter
                     Txt { text: "OWN MUSIC"; font.pixelSize: 22 }
                     Info { anchors.verticalCenter: parent.verticalCenter; tip: start.p.windows ? "While this app is open, every game that Faceoff starts has your music. Off: the game's own music." : "From the next start of the game with this button. Off: the game's own music." } }
               Toggle { objectName: "switch-music"; anchors.right: parent.right; on: !!start.p.music; onClicked: Presets.toggleMusic() } }
        OnlineRow { height: 30 }
        Item { width: parent.width; height: 30
               Txt { anchors.verticalCenter: parent.verticalCenter; text: "PRESETS"; font.pixelSize: 22 }
               Txt { objectName: "toPresets"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, 400); elide: Text.ElideRight
                     text: ((start.p.on || []).join(", ") || "NONE") + "  ›"; color: (start.p.on || []).length ? "#3DDC7A" : "#A9B0BF"
                     MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: win.setMode("mods") } } }
        Item { width: parent.width; height: 30
               Row { spacing: 10; anchors.verticalCenter: parent.verticalCenter
                     Txt { text: "MUSIC PLAYER"; font.pixelSize: 22 }
                     Info { anchors.verticalCenter: parent.verticalCenter; tip: "Your music player or browser. A browser gives the sound of all its tabs." + (start.p.windows ? " Not yet tried on a real Windows PC." : "") } }
               Drop { objectName: "musicPlayer"; width: Math.min(natural, 300); anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; label: ""; value: start.i.player || "AUTOMATIC"; options: start.i.players || []
                      enabled: start.can; onPicked: function(v) { Music.player(v) } } }
        Item { width: parent.width; height: 30
               Row { spacing: 10; anchors.verticalCenter: parent.verticalCenter
                     Txt { text: "MATCH LOG"; font.pixelSize: 22 }
                     Info { anchors.verticalCenter: parent.verticalCenter; tip: "While on, every start of the game writes a text file: what happened, which song played and why. For reporting a problem. The last 20 are kept, on this computer only." } }
               Row { spacing: 14; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                     Chip { objectName: "openLogs"; height: 32; fontSize: 14; text: "OPEN FOLDER"; onClicked: Music.openLogs() }
                     Toggle { objectName: "switch-log"; on: !!start.i.log; can: !!start.i.canLog; onClicked: Music.toggleLog() } } }
    }
}
