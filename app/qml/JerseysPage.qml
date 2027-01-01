import QtQuick
import Nhl27
// MODS mode: every jersey of the game. Left the leagues and their teams, in the middle the jerseys, right one of them large.
Item {
    id: jp
    readonly property var i: Jerseys.info || ({})
    readonly property var s: Jerseys.jersey || ({})
    readonly property real y0: 76
    readonly property real ht: height - y0 - 10
    function focusSearch() { search.forceActiveFocus(); search.selectAll() }
    Shortcut { sequence: "/"; onActivated: jp.focusSearch() }

    Card {
        x: 10; y: jp.y0; width: 430; height: jp.ht
        Rectangle {
            x: 10; y: 10; width: 408; height: 42; radius: 3; color: search.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"; border.color: search.activeFocus ? "white" : "#30FFFFFF"
            Txt { x: 12; anchors.verticalCenter: parent.verticalCenter; visible: search.text === ""; text: "⌕  TEAM, LEAGUE OR JERSEY"; color: "#99FFFFFF"; font.pixelSize: 17 }
            TextInput { id: search; objectName: "jerseySearch"; x: 12; width: parent.width - 54; anchors.verticalCenter: parent.verticalCenter; clip: true; activeFocusOnTab: true; maximumLength: 60
                        text: jp.i.query || ""; color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 19; selectionColor: "#EDEDED"; selectedTextColor: "#111"
                        function clear_() { text = ""; wait.stop(); Jerseys.search("") }
                        onTextEdited: wait.restart()
                        Keys.onShortcutOverride: function(e) { e.accepted = e.key === Qt.Key_Escape && text !== "" }      // before "Esc = back"
                        Keys.onEscapePressed: clear_()
                        Timer { id: wait; interval: 160; onTriggered: Jerseys.search(search.text) } }
            Txt { anchors.right: parent.right; width: 38; height: 42; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; visible: search.text !== ""; text: "×"; font.pixelSize: 24
                  MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: search.clear_() } }
        }
        Txt { anchors.right: parent.right; anchors.rightMargin: 78; y: 62; text: "JERSEYS"; font.pixelSize: 13; font.weight: Font.DemiBold; color: "#8D95A6" }
        Txt { anchors.right: parent.right; anchors.rightMargin: 16; y: 62; text: "HIDDEN"; font.pixelSize: 13; font.weight: Font.DemiBold; color: "#FF9A3C" }
        ListView {
            id: tree; objectName: "jerseyTree"
            readonly property var lines: Jerseys.tree
            onLinesChanged: { var y = contentY; model = lines; forceLayout(); contentY = Math.max(0, Math.min(y, contentHeight - height)) }      // keeps its place
            Component.onCompleted: Qt.callLater(function() { tree.forceLayout(); tree.positionViewAtIndex(tree.lines.findIndex(t => t.on), ListView.Contain) })     // opened on a team far down
            x: 6; y: 84; width: 416; height: parent.height - 92; clip: true; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: ln
                required property var modelData
                readonly property bool team: modelData.kind === "team"
                width: tree.width; height: 36
                Rectangle { anchors.fill: parent; radius: 3; color: ln.modelData.on ? Qt.alpha(App.header.accent, 0.3) : lma.containsMouse ? "#1F2531" : "transparent" }
                Rectangle { visible: ln.modelData.on; width: 4; height: parent.height; color: App.header.accent }
                Txt { visible: ln.modelData.kind === "league"; x: 12; anchors.verticalCenter: parent.verticalCenter; text: "▾"; rotation: ln.modelData.open ? 0 : -90; font.pixelSize: 15; color: "#8D95A6" }
                Txt { id: lnn; x: ln.team ? 46 : ln.modelData.kind === "all" ? 12 : 30; width: 296 - x; anchors.verticalCenter: parent.verticalCenter; text: ln.modelData.name; elide: Text.ElideRight
                      font.pixelSize: ln.team ? 17 : 19; font.weight: ln.team ? Font.DemiBold : Font.Bold; color: ln.modelData.on || lma.containsMouse || !ln.team ? "white" : "#C6CBD6" }
                Num { x: 294; width: 56; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: String(ln.modelData.count).replace(/(\d)(\d{3})$/, "$1,$2"); font.pixelSize: 15; color: "#C6CCD8" }
                Num { x: 356; width: 50; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: ln.modelData.hidden || "–"; font.pixelSize: 15; color: ln.modelData.hidden ? "#FF9A3C" : "#4A5264" }
                MouseArea { id: lma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Jerseys.choose(ln.modelData.key) }
                Hint { anchors.fill: parent; tip: lnn.truncated ? ln.modelData.name : "" }
            }
        }
    }
    Card {
        id: mid
        x: 450; y: jp.y0; width: 980; height: jp.ht; title: jp.i.title || ""; note: jp.i.shown || ""; tabs: jp.i.tabs || []
        onPicked: function(k) { Jerseys.setShow(k) }
        Txt { anchors.centerIn: parent; visible: grid.count === 0; text: "NO JERSEYS"; font.pixelSize: 18; color: "#8D95A6" }
        JerseyGrid { id: grid; objectName: "jerseyGrid"; x: 8; y: 8; width: 960; height: mid.bodyHeight - 10; across: 6; model: Jerseys.rows; unlocked: Unlock.info.unlocked || ({}); picked: jp.s.id || ""; onPick: function(id) { Jerseys.pick(id) } }
    }
    JerseyCard { x: 1440; y: jp.y0; width: 470; height: jp.ht - un.height - 10; d: jp.s; unlocked: Unlock.info.unlocked || ({}) }
    JerseyUnlock { id: un; x: 1440; y: jp.y0 + jp.ht - height; width: 470; height: sorting ? jp.ht - 380 : Math.max(380, jp.ht - 660) }
    Timer { running: true; interval: 200; onTriggered: Unlock.refresh() }                                         // the page first
}
