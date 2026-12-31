// First start: where the game and the saves are, then one read of the game's files.
import QtQuick
import QtQuick.Window
import QtQuick.Dialogs
import Nhl27Setup

Window {
    id: win
    readonly property var s: Setup.info
    readonly property color accent: "#2F7DE1"
    property string asking: ""
    width: 1080; height: 600; minimumWidth: 860; minimumHeight: 520; visible: true; color: "#090B10"
    title: "NHL 27 Franchise Manager"

    FolderDialog { id: dlg; title: win.asking === "game" ? "NHL 27 game folder" : "Faceoff folder"; onAccepted: Setup.choose(win.asking, String(selectedFolder)) }

    component Btn: Rectangle {
        id: b
        property string text; property bool primary: false; property bool on: true
        signal clicked()
        width: bt.implicitWidth + 44; height: 46; radius: 3; opacity: on ? 1 : 0.35; activeFocusOnTab: on
        color: primary ? (bm.containsMouse ? Qt.lighter(win.accent, 1.15) : win.accent) : bm.containsMouse ? "#28303F" : "#171B24"
        border.color: activeFocus ? "white" : primary ? Qt.lighter(win.accent, 1.3) : "#394153"
        Keys.onReturnPressed: if (on) clicked()
        Keys.onSpacePressed: if (on) clicked()
        Txt { id: bt; anchors.centerIn: parent; text: b.text; font.pixelSize: 21 }
        MouseArea { id: bm; anchors.fill: parent; enabled: b.on; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: b.clicked() }
    }
    component Row1: Rectangle {
        id: r
        property string which; property string label; property string hint; property var d
        width: win.width - 96; height: 104; radius: 4; color: "#11141B"; border.color: d.bad ? "#FF5A5A" : "#232936"
        Rectangle { x: 24; anchors.verticalCenter: parent.verticalCenter; width: 14; height: 14; radius: 7
                    color: r.d.bad ? "#FF5A5A" : r.d.ok ? "#3DDC7A" : "#FFB547" }
        Txt { x: 60; y: 20; text: r.label; font.pixelSize: 25; font.weight: Font.ExtraBold }
        Txt { x: 60; y: 56; width: parent.width - 60 - btn.width - 48; elide: Text.ElideMiddle; font.pixelSize: 18; font.weight: Font.DemiBold
              color: r.d.bad ? "#FF8A8A" : r.d.path ? "#C6CBD6" : "#8D95A6"; text: r.d.bad || r.d.path || (win.s.looking ? "LOOKING…" : r.hint) }
        Btn { id: btn; anchors.right: parent.right; anchors.rightMargin: 24; anchors.verticalCenter: parent.verticalCenter
              text: r.d.path ? "CHANGE" : "CHOOSE"; on: !win.s.running; onClicked: { win.asking = r.which; dlg.open() } }
    }

    Rectangle {
        width: parent.width; height: 92; color: "#10131A"
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#232936" }
        Text { x: 48; anchors.verticalCenter: parent.verticalCenter; textFormat: Text.StyledText; color: "white"; text: "NHL<font color=\"#2F7DE1\">27</font>  FRANCHISE MANAGER"
               font.family: "Archivo"; font.variableAxes: ({ "wdth": 125, "wght": 900 }); font.pixelSize: 30 }
    }
    Column {
        x: 48; y: 132; spacing: 16
        Row1 { which: "save"; label: "SAVES"; hint: "YOUR FACEOFF FOLDER"; d: win.s.save }
        Row1 { which: "game"; label: "GAME"; hint: "THE NHL 27 FOLDER FACEOFF STARTS"; d: win.s.game }
    }
    Item {
        x: 48; y: win.height - 48 - 46; width: win.width - 96; height: 46
        Txt { anchors.verticalCenter: parent.verticalCenter; width: parent.width - go.width - 32; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
              visible: win.s.error !== ""; text: win.s.error; color: "#FF8A8A"; font.pixelSize: 18 }
        Rectangle {
            visible: win.s.running; anchors.verticalCenter: parent.verticalCenter; width: parent.width - go.width - 32; height: 8; radius: 4; color: "#1C212C"
            Rectangle { width: parent.width * win.s.pct / 100; height: parent.height; radius: 4; color: win.accent; Behavior on width { NumberAnimation { duration: 150 } } }
        }
        Btn { id: go; anchors.right: parent.right; primary: true; on: win.s.ready; text: win.s.running ? "READING THE GAME  " + win.s.pct + " %" : win.s.error ? "TRY AGAIN" : "START"
              onClicked: Setup.begin() }
    }
}
