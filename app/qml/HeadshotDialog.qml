import QtQuick
import QtQuick.Dialogs
import Nhl27

// A player's picture (Heads): the player's own photo, cut out and placed like the game's portraits. Drag moves it, the wheel sizes it.
Rectangle {
    id: hd
    objectName: "overlay"                       // a modal layer: the layout check looks at it on its own
    readonly property var i: Heads.info || ({})
    visible: i.pid >= 0
    color: "#B8000000"
    focus: visible
    onVisibleChanged: if (visible) forceActiveFocus()
    Keys.onShortcutOverride: function(e) { e.accepted = e.key === Qt.Key_Escape }      // before "Esc = back"
    Keys.onEscapePressed: Heads.close()
    MouseArea { anchors.fill: parent; onWheel: function(w) { w.accepted = true } }

    Panel {
        x: 410; y: 170 + win.extra / 2; width: 1100; height: 700; color: "#F2141216"; border.color: "#40FFFFFF"
        MouseArea { anchors.fill: parent }
        Text { x: 40; y: 30; width: 1020; elide: Text.ElideRight; color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Black; font.pixelSize: 40; text: "HEADSHOT  ·  " + (hd.i.name || "") }
        Rectangle {
            id: stage; objectName: "headStage"
            x: 40; y: 96; width: 768; height: 510; radius: 4; clip: true; color: App.header.primary || "#7A1024"; border.color: "#30FFFFFF"
            Rectangle { x: 1; width: parent.width - 2; y: 414; height: 95; color: "#F2F2F4" }          // the game's white line behind a player
            Image { id: pic; anchors.fill: parent; cache: false; source: hd.i.picture || ""; fillMode: Image.PreserveAspectFit; smooth: true }
            Txt { visible: !hd.i.picture && !hd.i.busy; anchors.horizontalCenter: parent.horizontalCenter; y: 220; text: "NO PICTURE"; font.pixelSize: 30; color: "#CCFFFFFF" }
            Txt { visible: !!hd.i.busy; anchors.horizontalCenter: parent.horizontalCenter; y: 24; text: hd.i.busy || ""; font.pixelSize: 24 }
            MouseArea {
                property point last
                anchors.fill: parent; enabled: !!hd.i.own; cursorShape: !hd.i.own ? Qt.ArrowCursor : pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                onPressed: function(m) { last = Qt.point(m.x, m.y) }
                onPositionChanged: function(m) { Heads.move((m.x - last.x) / 1.5, (m.y - last.y) / 1.5); last = Qt.point(m.x, m.y) }
                onWheel: function(w) { Heads.zoom(w.angleDelta.y > 0 ? 1.04 : 1 / 1.04) }
            }
        }
        Column {
            x: 836; y: 96; width: 224; spacing: 12
            Chip { objectName: "headChoose"; width: 224; text: hd.i.own ? "CHANGE PHOTO" : "CHOOSE A PHOTO"; primary: !hd.i.own; enabled_: !hd.i.busy; onClicked: photoDialog.open() }
            Chip { objectName: "headCut"; visible: !!hd.i.own && !hd.i.clear; width: 224; text: "CUT OUT BACKGROUND"; primary: !!hd.i.cut && !!hd.i.plain; enabled_: !!hd.i.plain; onClicked: Heads.toggleCut()
                   Hint { anchors.fill: parent; tip: hd.i.plain ? "" : "This background is not plain enough. Use a photo with a plain background, or a PNG that is already cut out." } }
            Row {
                visible: !!hd.i.own; spacing: 8
                Chip { objectName: "headSmaller"; text: "−"; width: 48; fontSize: 22; onClicked: Heads.zoom(1 / 1.04) }
                Txt { width: 112; height: 42; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; text: "SIZE"; font.pixelSize: 18 }
                Chip { objectName: "headBigger"; text: "+"; width: 48; fontSize: 22; onClicked: Heads.zoom(1.04) }
            }
            Chip { objectName: "headReset"; visible: !!hd.i.own; width: 224; text: "PLACE AGAIN"; onClicked: Heads.reset() }
            Chip { visible: !!hd.i.folder; width: 224; text: "SHOW FILES"; onClicked: App.openFolder(hd.i.folder) }
            Chip { objectName: "headRemove"; visible: !!hd.i.own; width: 224; text: "REMOVE"; enabled_: !hd.i.busy; onClicked: Heads.remove() }
        }
        Txt { x: 40; y: 634; width: 768; elide: Text.ElideRight; font.pixelSize: 17; font.weight: Font.DemiBold; text: hd.i.msg || ""; color: "#FF8A8A" }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 40; y: 624; spacing: 12
            Info { anchors.verticalCenter: parent.verticalCenter; tip: "Drag the picture to move it, the wheel sizes it. It goes into the game when you save the roster, and shows while NHL 27 is started from NHL 27 Manager, on this PC. The 3D face does not change." }
            Chip { objectName: "headDone"; text: "DONE"; primary: !!hd.i.own; width: 150; onClicked: Heads.close() }
        }
    }
    FileDialog { id: photoDialog; title: "Choose a photo"; nameFilters: ["Pictures (*.png *.jpg *.jpeg *.webp)", "All files (*)"]; onAccepted: Heads.choose(selectedFile.toString()) }
}
