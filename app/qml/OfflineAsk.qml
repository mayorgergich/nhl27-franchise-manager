import QtQuick
import Nhl27
// presets, own music or a changed game folder are on and Faceoff can go online: play offline?
Rectangle {
    id: ask
    readonly property var i: Presets.info || ({})
    readonly property bool choose: (ask.i.gameChanges || []).length > 0 && !!ask.i.windows      // only Faceoff can choose the normal folder again
    objectName: "overlay"
    visible: !!ask.i.ask
    x: 31; width: 1920; height: win.stageH; color: "#B8000000"; z: 5
    onVisibleChanged: if (visible) askCancel.forceActiveFocus()
    MouseArea { anchors.fill: parent; hoverEnabled: true }
    Panel {
        x: 510; width: 900; height: 250; y: (win.stageH - height) / 2; color: "#F2141216"; border.color: "#40FFFFFF"
        Row { x: 40; y: 32; spacing: 12
              Big { text: "PLAY OFFLINE?"; font.pixelSize: 32 }
              Info { anchors.verticalCenter: parent.verticalCenter; tip: (ask.i.windows ? "There is an online ID in this Faceoff, so it goes online by itself. " : "ONLINE PLAY is on. ") + (ask.i.musicOnline ? "Presets, scorebugs, headshots, team names and own jerseys must stay out of online play. Your own music can go along." : "Presets, own music, scorebugs, headshots, team names and own jerseys must stay out of online play here. From Faceoff 0.73 on, own music can go along.") } }
        Txt { x: 40; y: 92; width: parent.width - 80; elide: Text.ElideRight; color: "#FFB547"; text: ask.i.windows ? "FACEOFF HAS AN ONLINE ID" : "ONLINE PLAY IS ON" }
        Txt { x: 40; y: 122; width: parent.width - 80; elide: Text.ElideRight; color: "#3DDC7A"; objectName: "askOn"; text: "ON: " + (ask.i.ownMusic ? ["OWN MUSIC"] : []).concat(ask.i.gameChanges || [], ask.i.on || []).join(", ") }
        Txt { visible: ask.choose; x: 40; y: 150; width: parent.width - 80; elide: Text.ElideRight; color: "#A9B0BF"; objectName: "askChoose"; text: "FOR ONLINE PLAY CHOOSE YOUR NORMAL GAME FOLDER IN FACEOFF" }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 40; y: parent.height - 68; spacing: 12
            Chip { id: askCancel; objectName: "askCancel"; text: "CANCEL"; onClicked: Presets.answer("") }
            Chip { objectName: "askOnline"; visible: !ask.choose; text: ask.i.musicOnline && ask.i.ownMusic ? "ONLINE WITH MUSIC ONLY" : ask.i.windows ? "OPEN FACEOFF WITHOUT THEM" : "ONLINE WITHOUT THEM"; onClicked: Presets.answer("online") }
            Chip { objectName: "askOffline"; text: "PLAY OFFLINE"; primary: true; onClicked: Presets.answer("offline") }
        }
    }
}
