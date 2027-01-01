import QtQuick
import QtQuick.Dialogs
import Nhl27

// MUSIC mode: goal songs for single players, the player's own pro first. They are heard in every arena.
Item {
    id: pp
    readonly property var i: Music.info || ({})
    property string name: ""          // who gets the song that is being chosen
    function focusSearch() { find.input.forceActiveFocus() }
    function add(n) { find.text = ""; Music.findMan(""); if (!Music.knowsMan(n)) { name = n; dialog.open() } }
    Component.onCompleted: { Music.openPage("players"); Music.findMan("") }
    MusicNote {}

    Panel {
        x: 96; y: 200; width: 1180; height: 760 + win.extra
        Hdr { x: 24; y: 26; text: "GOAL SONGS FOR PLAYERS" }
        Chip { visible: !!pp.i.undo; objectName: "musicUndo"; x: 640; y: 15; height: 36; fontSize: 15; text: "UNDO"; onClicked: Music.undo() }
        ListView {
            id: list
            x: 14; y: 72; width: 1152; height: parent.height - 118; spacing: 4; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: ["my-goal"].concat(Music.menKeys)
            delegate: Item {
                id: r
                required property string modelData
                readonly property bool pro: modelData === "my-goal"
                readonly property var v: Music.lines[modelData] || ({})
                readonly property bool sel: Music.selected === modelData
                readonly property bool file: v.source === "song" || v.source === "list"
                objectName: "man-" + modelData
                width: 1152; height: 70
                activeFocusOnTab: true
                Keys.onReturnPressed: Music.select(modelData)
                Keys.onSpacePressed: Music.select(modelData)
                Rectangle { anchors.fill: parent; radius: 4; color: r.sel ? "#26FFFFFF" : rma.containsMouse ? "#1AFFFFFF" : "#0CFFFFFF"; border.color: r.activeFocus ? App.header.accent : r.sel ? "#EDEDED" : "transparent"; border.width: r.activeFocus ? 2 : 1 }
                MouseArea { id: rma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Music.select(r.modelData) }
                Face { visible: !!face; readonly property string face: Music.menFaces[r.modelData] || ""; source: face; x: 4; width: 70; y: r.height - height - 1 }
                Rectangle { visible: !Music.menFaces[r.modelData]; x: 14; y: 11; width: 48; height: 48; radius: 24; color: "#1C2230"; Txt { anchors.centerIn: parent; text: r.pro ? "PRO" : (r.v.name || "").split(" ").map(x => x[0]).join("").slice(0, 2); color: r.pro ? "#6FB7FF" : "#A9B0BF"; font.pixelSize: 18 } }
                Txt { x: 80; y: 10; width: 340; elide: Text.ElideRight; text: r.pro ? "MY PRO" : r.v.name || ""; font.pixelSize: 24 }
                Txt { x: 80; y: 41; width: 340; elide: Text.ElideRight; text: r.pro ? "BE A PRO" : (Music.menTeams[r.modelData] || "").toUpperCase(); font.pixelSize: 16; color: "#8D95A6" }
                Rectangle { x: 440; y: 21; width: 9; height: 9; radius: 5; color: r.v.problem ? "#FF8A8A" : r.v.source === "silent" ? "#FFB547" : r.file ? "#6FB7FF" : "#8D95A6" }
                Txt { x: 458; y: 14; width: 440; elide: Text.ElideMiddle; text: r.v.what || ""; font.pixelSize: 19; font.weight: Font.DemiBold; color: r.v.problem ? "#FF8A8A" : r.file || r.v.source === "silent" ? "white" : "#8D95A6" }
                Txt { x: 458; y: 41; text: r.v.source === "song" && r.v.start ? "FROM " + r.v.at : ""; font.pixelSize: 16; color: "#8D95A6" }
                Row { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                      Chip { visible: r.file; height: 34; fontSize: 15; text: pp.i.listening === r.modelData ? "STOP" : "LISTEN"; onClicked: Music.listenTo(r.modelData) }
                      Chip { visible: !r.pro; objectName: "remove-" + r.modelData; height: 34; fontSize: 15; text: "REMOVE"; enabled_: !!pp.i.can; onClicked: Music.removeMan(r.modelData) } }
            }
        }
        Row { x: 24; anchors.bottom: parent.bottom; anchors.bottomMargin: 14; spacing: 10
              Txt { text: "WHEN SEVERAL FIT:"; color: "#8D95A6"; font.pixelSize: 17 }
              Txt { text: "MY PRO  ›  PLAYER  ›  TEAM  ›  DEFAULT"; font.pixelSize: 17; color: "#C6CBD6" } }
        Field { id: find; objectName: "findMan"; x: 740; y: 12; z: 3; width: 420; hint: "ADD A PLAYER BY NAME"; enabled: !!pp.i.can
                onTyped: function(w) { Music.findMan(w); hits.currentIndex = 0 }
                onEntered: if (Music.menFound.length) pp.add(Music.menFound[Math.max(0, hits.currentIndex)].name)
                input.Keys.onDownPressed: hits.incrementCurrentIndex()
                input.Keys.onUpPressed: hits.decrementCurrentIndex() }
        Rectangle {
            visible: find.input.activeFocus && hits.count > 0
            x: find.x; y: find.y + find.height + 4; width: find.width; height: hits.count * 38 + 12; radius: 4; color: "#F2141216"; border.color: "#40FFFFFF"; z: 3
            ListView {
                id: hits
                anchors.fill: parent; anchors.margins: 6; interactive: false; model: Music.menFound
                delegate: Item {
                    id: h
                    required property var modelData
                    required property int index
                    readonly property bool sel: ListView.isCurrentItem
                    objectName: "found-" + index
                    width: 408; height: 38
                    SelBar { anchors.fill: parent; visible: h.sel }
                    Txt { x: 10; width: 386 - ht.width; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: h.modelData.name.toUpperCase(); color: h.sel ? "#111" : "white" }
                    Txt { id: ht; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, 190); elide: Text.ElideRight; font.pixelSize: 16; text: (h.modelData.team || "ADD THIS NAME").toUpperCase(); color: h.sel ? "#444" : "#8D95A6" }
                    MouseArea { anchors.fill: parent; hoverEnabled: true; onEntered: hits.currentIndex = h.index; onClicked: pp.add(h.modelData.name) }
                }
            }
        }
    }
    FileDialog { id: dialog; title: pp.name + ": goal song"; nameFilters: ["Songs (*.mp3 *.flac *.ogg *.oga *.opus *.m4a *.aac *.wav *.wma *.aiff *.aif *.alac *.mka)"]; onAccepted: Music.addMan(pp.name, selectedFile.toString()) }
    MusicStart { id: start }
    MusicDetail { under: start.y + start.height }
    OfflineAsk {}
}
