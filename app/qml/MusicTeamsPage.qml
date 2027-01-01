import QtQuick
import Nhl27

// MUSIC mode: what plays in one team's arena. A line that is not set here is DEFAULT: as in SOUNDTRACK.
Item {
    id: tp
    readonly property var i: Music.info || ({})
    readonly property var t: Music.teamInfo || ({})
    function focusSearch() { find.input.forceActiveFocus() }
    function show() { for (var n = 0; n < Music.teamRows.length; n++) if (Music.teamRows[n].key === t.key) { list.at = Math.max((n + 1) * 36 - list.height, Math.min(n * 36, list.at)); list.back(); return } }
    Component.onCompleted: { Music.openPage("teams"); Music.findTeam(""); Qt.callLater(show) }
    Connections { target: Music; function onSelectedChanged() { Qt.callLater(tp.show) } }
    MusicNote {}

    Panel {
        x: 96; y: 200; width: 330; height: 760 + win.extra
        Field { id: find; objectName: "findTeam"; x: 16; y: 16; width: parent.width - 32; hint: "FIND A TEAM"; onTyped: function(w) { Music.findTeam(w); if (w === "") Qt.callLater(tp.show) } onEntered: Music.firstTeam() }
        ListView {
            id: list
            objectName: "teamList"
            x: 10; y: 68; width: parent.width - 20; height: parent.height - 78; clip: true; boundsBehavior: Flickable.StopAtBounds
            property real at: 0
            model: Music.teamRows
            onContentYChanged: if (moving || flicking) at = contentY - originY
            function back() { contentY = originY + Math.max(0, Math.min(at, count * 36 - height)) }      // a new model begins at the top
            onModelChanged: Qt.callLater(back)
            delegate: Item {
                id: r
                required property var modelData
                readonly property bool head: modelData.key === ""
                readonly property bool sel: !head && modelData.key === tp.t.key
                objectName: head ? "league-" + modelData.league : "team-" + modelData.key
                width: 310; height: 36
                function act() { list.at = list.contentY - list.originY; if (head) Music.toggleLeague(modelData.league); else Music.team(modelData.key) }
                activeFocusOnTab: true
                Keys.onReturnPressed: act()
                Keys.onSpacePressed: act()
                Rectangle { anchors.fill: parent; radius: 3; color: r.sel ? "#EDEDED" : rma.containsMouse ? "#1AFFFFFF" : "transparent"; border.color: r.activeFocus ? App.header.accent : "transparent"; border.width: 2 }
                Txt { x: r.head ? 12 : 28; width: 282 - x - rt.width; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: r.modelData.name; color: r.sel ? "#111" : r.head ? "#A9B0BF" : "white"; font.pixelSize: r.head ? 17 : 19 }
                Txt { id: rt; anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15
                      text: r.head ? r.modelData.count + (r.modelData.open ? "  ▾" : "  ›") : r.modelData.own ? r.modelData.own + " OWN" : ""
                      color: r.sel ? "#1A5FA8" : r.modelData.own ? "#6FB7FF" : "#8D95A6" }
                MouseArea { id: rma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: r.act() }
            }
        }
        Txt { visible: list.count === 0; anchors.centerIn: parent; text: find.text ? "NO TEAM FOUND" : "READING…"; color: "#8D95A6" }
    }

    Panel {
        x: 446; y: 200; width: 830; height: 760 + win.extra
        Txt { objectName: "teamName"; x: 26; y: 12; width: 780 - buttons.width; elide: Text.ElideRight; text: tp.t.name || ""; font.pixelSize: 32 }
        Txt { x: 26; y: 52; width: 780; elide: Text.ElideRight; text: tp.t.sub || ""; font.pixelSize: 16; color: "#8D95A6" }
        Row { id: buttons; anchors.right: parent.right; anchors.rightMargin: 20; y: 14; spacing: 8
              Chip { objectName: "toArena"; visible: !!tp.i.home; height: 36; fontSize: 15; text: "ARENA: " + (tp.i.home || ""); onClicked: Music.team("") }
              Chip { objectName: "musicUndo"; visible: !!tp.i.undo; height: 36; fontSize: 15; text: "UNDO"; onClicked: Music.undo() }
              Chip { objectName: "musicMine"; height: 36; fontSize: 15; text: "MY PLAYER EVERYWHERE"; enabled_: !!tp.i.can && !!tp.t.key; onClicked: Music.everywhere(true) }
              Chip { objectName: "musicGame"; height: 36; fontSize: 15; text: "DEFAULT"; enabled_: !!tp.i.can && !!tp.t.key; onClicked: Music.everywhere(false)
                     HoverHandler { id: dh } Tip { visible: dh.hovered; text: "All lines of this team as set in SOUNDTRACK" } } }
        Column {
            x: 14; y: 84; width: 802; spacing: 1
            Repeater {
                model: Music.teamGroups
                Column {
                    id: g
                    required property var modelData
                    width: 802
                    Hdr { x: 18; height: 25; verticalAlignment: Text.AlignVCenter; text: g.modelData.name }
                    Repeater {
                        model: g.modelData.keys
                        MusicLine { required property string modelData; key: modelData; width: 802; height: 38; split: 258; sourceW: 360; quiet: v.source === "same"
                                    note: quiet ? "DEFAULT" : "ITS OWN"; noteColor: quiet ? "#6C7486" : "#6FB7FF" }
                    }
                }
            }
        }
    }
    MusicStart { id: start }
    MusicDetail { under: start.y + start.height }
    OfflineAsk {}
}
