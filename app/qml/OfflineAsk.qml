import QtQuick
import Nhl27
// presets or own music are on and Faceoff can go online: play offline?
Rectangle {
    id: ask
    readonly property var i: Presets.info || ({})
    objectName: "overlay"
    visible: !!ask.i.ask
    x: 31; width: 1920; height: win.stageH; color: "#B8000000"; z: 5
    onVisibleChanged: if (visible) askCancel.forceActiveFocus()
    MouseArea { anchors.fill: parent; hoverEnabled: true }
    Panel {
        x: 510; width: 900; height: 250; y: (win.stageH - height) / 2; color: "#F2141216"; border.color: "#40FFFFFF"
        Row { x: 40; y: 32; spacing: 12
              Big { text: "PLAY OFFLINE?"; font.pixelSize: 32 }
              Info { anchors.verticalCenter: parent.verticalCenter; tip: "There is an online ID in this Faceoff, so it can go online by itself. Presets and own music change the running game and must stay out of online play. If the game doesn't start, Faceoff tried to go online with them." } }
        Txt { x: 40; y: 92; width: parent.width - 80; elide: Text.ElideRight; color: "#FFB547"; text: "FACEOFF HAS AN ONLINE ID" }
        Txt { x: 40; y: 122; width: parent.width - 80; elide: Text.ElideRight; color: "#3DDC7A"; objectName: "askOn"; text: "ON: " + (ask.i.ownMusic ? ["OWN MUSIC"] : []).concat(ask.i.on || []).join(", ") }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 40; y: parent.height - 68; spacing: 12
            Chip { id: askCancel; objectName: "askCancel"; text: "CANCEL"; onClicked: Presets.answer("") }
            Chip { objectName: "askOnline"; text: "OPEN FACEOFF WITHOUT THEM"; onClicked: Presets.answer("online") }
            Chip { objectName: "askOffline"; text: "PLAY OFFLINE"; primary: true; onClicked: Presets.answer("offline") }
        }
    }
}
