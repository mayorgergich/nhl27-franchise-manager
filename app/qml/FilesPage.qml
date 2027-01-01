import QtQuick
import QtQuick.Controls.Basic
import Nhl27
// MODS mode: what is in the game. Left the folders, in the middle what lies in one, right the picked one. A table takes the whole width.
Item {
    id: fp
    readonly property var i: Files.info || ({})
    readonly property real y0: 76
    readonly property real ht: height - y0 - 10
    readonly property bool tables: i.kind === "tables"
    function focusSearch() { search.forceActiveFocus(); search.selectAll() }
    Shortcut { sequence: "/"; onActivated: fp.focusSearch() }
    Timer { running: true; interval: 60; onTriggered: Files.open() }                                              // the page first

    Card {
        x: 10; y: fp.y0; width: 430; height: fp.ht; title: "GAME FILES"; tabs: fp.i.tabs || []
        tip: "What is in your own copy of the game. Nothing in the game is changed."
        onPicked: function(k) { search.text = ""; Files.setKind(k) }
        Rectangle {
            x: 10; y: 10; width: 408; height: 42; radius: 3; color: search.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"; border.color: search.activeFocus ? "white" : "#30FFFFFF"
            Txt { x: 12; anchors.verticalCenter: parent.verticalCenter; visible: search.text === ""; text: "⌕  NAME OR FOLDER"; color: "#99FFFFFF"; font.pixelSize: 17 }
            TextInput { id: search; objectName: "filesSearch"; x: 12; width: parent.width - 54; anchors.verticalCenter: parent.verticalCenter; clip: true; activeFocusOnTab: true; maximumLength: 60
                        text: fp.i.query || ""; color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 19; selectionColor: "#EDEDED"; selectedTextColor: "#111"
                        function clear_() { text = ""; wait.stop(); Files.search("") }
                        onTextEdited: wait.restart()
                        Keys.onShortcutOverride: function(e) { e.accepted = e.key === Qt.Key_Escape && text !== "" }
                        Keys.onEscapePressed: clear_()
                        Timer { id: wait; interval: 300; onTriggered: Files.search(search.text) } }
            Txt { anchors.right: parent.right; width: 38; height: 42; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; visible: search.text !== ""; text: "×"; font.pixelSize: 24
                  MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: search.clear_() } }
        }
        ListView {
            id: tree; objectName: "filesTree"
            readonly property var lines: fp.i.tree || []
            onLinesChanged: { var y = contentY; model = lines; forceLayout(); contentY = Math.max(0, Math.min(y, contentHeight - height)) }
            x: 6; y: 62; width: 416; height: parent.height - 70; clip: true; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: ln
                required property var modelData
                width: tree.width; height: 36
                Rectangle { anchors.fill: parent; radius: 3; color: ln.modelData.on ? Qt.alpha(App.header.accent, 0.3) : lma.containsMouse ? "#1F2531" : "transparent" }
                Rectangle { visible: ln.modelData.on; width: 4; height: parent.height; color: App.header.accent }
                Txt { id: lnn; x: 14; width: 318; anchors.verticalCenter: parent.verticalCenter; text: ln.modelData.name; elide: Text.ElideMiddle; font.pixelSize: 17; font.weight: Font.DemiBold; color: ln.modelData.on || lma.containsMouse ? "white" : "#C6CBD6" }
                Num { anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; text: String(ln.modelData.count); font.pixelSize: 15; color: "#C6CCD8" }
                MouseArea { id: lma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Files.choose(ln.modelData.key) }
                Hint { anchors.fill: parent; tip: lnn.truncated ? ln.modelData.name : "" }
            }
        }
    }
    Card {
        id: mid
        x: 450; y: fp.y0; width: fp.tables ? 430 : 980; height: fp.ht; title: fp.i.title || " "; note: fp.i.shown || ""
        Txt { anchors.centerIn: parent; visible: !(fp.i.rows || []).length; text: fp.i.busy || "NOTHING FOUND"; font.pixelSize: 18; color: "#8D95A6" }
        JerseyGrid { objectName: "filesGrid"; visible: fp.i.kind === "pictures"; x: 8; y: 8; width: 960; height: mid.bodyHeight - 10; across: 6; model: visible ? fp.i.rows || [] : []; picked: fp.i.pick || ""; onPick: function(id) { Files.pick(id) } }
        ListView {
            id: names; objectName: "filesNames"
            readonly property var lines: fp.i.kind !== "pictures" ? fp.i.rows || [] : []
            property string place: ""
            onLinesChanged: { var y = place === fp.i.title ? contentY : 0; place = fp.i.title || ""; model = lines; forceLayout(); contentY = Math.max(0, Math.min(y, contentHeight - height)) }
            visible: fp.i.kind !== "pictures"; x: 8; y: 8; width: mid.width - 18; height: mid.bodyHeight - 12; clip: true; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: fl
                required property var modelData
                readonly property bool on: modelData.id === fp.i.pick
                width: names.width; height: 38
                Rectangle { anchors.fill: parent; anchors.bottomMargin: 2; radius: 3; color: fl.on ? Qt.alpha(App.header.accent, 0.3) : fma.containsMouse ? "#1F2531" : "#171B24" }
                Txt { id: fn; x: 12; width: parent.width - 24 - (fs.visible ? fs.width + 12 : 0); anchors.verticalCenter: parent.verticalCenter; text: fl.modelData.name; elide: Text.ElideMiddle; font.pixelSize: 17; font.weight: Font.DemiBold }
                Txt { id: fs; visible: text !== "" && !fp.tables; anchors.right: parent.right; anchors.rightMargin: 12; width: Math.min(implicitWidth, 380); anchors.verticalCenter: parent.verticalCenter; text: fl.modelData.sub; elide: Text.ElideMiddle; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
                MouseArea { id: fma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Files.pick(fl.modelData.id) }
                Hint { anchors.fill: parent; tip: fn.truncated ? fl.modelData.name : "" }
            }
        }
    }
    Card {
        id: one
        x: fp.tables ? 890 : 1440; y: fp.y0; width: fp.tables ? 1020 : 470; height: fp.ht; title: (fp.i.pickName || "").toUpperCase() || " "; note: fp.i.size || ""
        readonly property real low: bodyHeight - 112
        Txt { anchors.centerIn: parent; visible: !fp.i.pick; text: "PICK ONE"; font.pixelSize: 18; color: "#8D95A6" }
        JerseyPicture { visible: !!fp.i.pic; x: 14; y: 12; width: parent.width - 28; height: Math.min(460, one.low - 60); source: fp.i.pic || ""; pixels: 1024 }
        Txt { visible: !!fp.i.pick && !fp.tables; x: 16; y: fp.i.pic ? Math.min(460, one.low - 60) + 24 : 12; width: parent.width - 32; text: fp.i.pickPlace || ""; elide: Text.ElideMiddle; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#8D95A6" }
        ListView {
            id: tk; objectName: "filesTakes"
            visible: fp.i.kind === "sounds"; x: 14; y: 42; width: parent.width - 28; height: one.low - 50; clip: true; boundsBehavior: Flickable.StopAtBounds; model: fp.i.takes || []
            delegate: Item {
                id: tl
                required property var modelData
                width: tk.width; height: 42
                Rectangle { anchors.fill: parent; anchors.bottomMargin: 2; radius: 3; color: tma.containsMouse ? "#1F2531" : "#171B24" }
                Txt { x: 14; anchors.verticalCenter: parent.verticalCenter; text: "▾"; rotation: -90; font.pixelSize: 19 }
                Txt { x: 40; anchors.verticalCenter: parent.verticalCenter; text: tl.modelData.name; font.pixelSize: 17 }
                Num { anchors.right: parent.right; anchors.rightMargin: 90; anchors.verticalCenter: parent.verticalCenter; text: tl.modelData.length; font.pixelSize: 16; color: "#C6CCD8" }
                MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Files.play(tl.modelData.n) }
                Chip { anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter; height: 32; width: 72; fontSize: 15; text: "SAVE"; enabled_: !fp.i.busy; onClicked: Files.save(tl.modelData.n) }
            }
        }
        HorizontalHeaderView {
            id: hh; visible: fp.tables && !!fp.i.pick; syncView: grid; x: 10; y: 6; width: parent.width - 20; height: 34; clip: true; interactive: false
            delegate: Item { required property string display; implicitHeight: 34; implicitWidth: 60
                             Txt { id: hd; x: 8; width: parent.width - 10; anchors.verticalCenter: parent.verticalCenter; text: parent.display; elide: Text.ElideRight; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
                             Hint { anchors.fill: parent; tip: hd.truncated ? hd.text : "" } }
        }
        TableView {
            id: grid; objectName: "filesTable"
            visible: fp.tables && !!fp.i.pick; x: 10; y: 42; width: parent.width - 20; height: one.low - 48; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: Files.table; columnWidthProvider: function(c) { return Files.table.width(c) }; rowHeightProvider: function() { return 30 }
            Connections { target: Files.table; function onModelReset() { grid.contentX = 0; grid.contentY = 0; grid.forceLayout() } }
            ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            delegate: Rectangle { required property string display; required property int row; implicitHeight: 30; implicitWidth: 60; color: row % 2 ? "#171B24" : "#12161E"
                                  Txt { x: 8; width: parent.width - 10; anchors.verticalCenter: parent.verticalCenter; text: parent.display; elide: Text.ElideRight; font.pixelSize: 15; font.weight: Font.DemiBold } }
        }
        Row {
            x: 14; y: one.bodyHeight - 98; spacing: 10
            Chip { objectName: "filesPlay"; visible: fp.i.kind === "videos"; text: "PLAY"; primary: !!fp.i.pick && !fp.i.busy; enabled_: !!fp.i.pick && !fp.i.busy; onClicked: Files.play() }
            Chip { objectName: "filesSave"; text: fp.tables ? "SAVE CSV" : fp.i.kind === "pictures" ? "SAVE PNG" : "SAVE"; enabled_: !!fp.i.pick && !fp.i.busy; onClicked: Files.save() }
            Chip { objectName: "filesAll"; readonly property bool going: (fp.i.busy || "").indexOf("SAVING") === 0; text: going ? "STOP" : "SAVE ALL  ·  " + (fp.i.count || 0); enabled_: going || (!fp.i.busy && !!fp.i.count); onClicked: going ? Files.stop() : Files.saveAll() }
            Chip { visible: !!fp.i.saved; text: "FOLDER"; onClicked: App.openFolder(fp.i.saved) }
        }
        Txt { x: 16; y: one.bodyHeight - 44; width: parent.width - 30; elide: Text.ElideRight; font.pixelSize: 16; font.weight: Font.DemiBold
              text: fp.i.busy || fp.i.msg || ""; color: fp.i.busy ? "#C6CCD8" : fp.i.ok ? "#3DDC5A" : "#FF8A8A" }
    }
}
