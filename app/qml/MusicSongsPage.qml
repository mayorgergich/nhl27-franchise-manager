import QtQuick
import Nhl27

// MUSIC mode: the songs of a line, the game's or those of the player's folder, each with a switch and a way to hear it.
Item {
    id: sp
    readonly property var i: Music.info || ({})
    readonly property var s: Music.songInfo || ({})
    readonly property var h: i.heard || ({})
    function focusSearch() { find.input.forceActiveFocus() }
    Component.onCompleted: Music.openPage("songs")
    MusicNote {}

    Panel {
        x: 96; y: 200; width: 330; height: 760 + win.extra
        Hdr { x: 24; y: 20; text: "LINES" }
        ListView {
            x: 10; y: 46; width: 310; height: parent.height - 54; clip: true; boundsBehavior: Flickable.StopAtBounds; interactive: contentHeight > height
            model: Music.songLines
            delegate: Item {
                id: t
                required property var modelData
                readonly property bool sel: !sp.s.mine && modelData.key === (sp.s.key || "")
                objectName: "songs-" + modelData.key
                width: 310; height: 29
                activeFocusOnTab: true
                Keys.onReturnPressed: Music.showSongs(modelData.key, false)
                Keys.onSpacePressed: Music.showSongs(modelData.key, false)
                Rectangle { anchors.fill: parent; radius: 3; color: t.sel ? "#EDEDED" : tma.containsMouse ? "#1AFFFFFF" : "transparent"; border.color: t.activeFocus ? App.header.accent : "transparent"; border.width: 2 }
                Txt { x: t.modelData.part ? 30 : 14; anchors.verticalCenter: parent.verticalCenter; text: t.modelData.name; color: t.sel ? "#111" : "white"; font.pixelSize: 18 }
                Txt { anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15; text: (t.modelData.off ? t.modelData.songs - t.modelData.off + " / " : "") + t.modelData.songs
                      color: t.sel ? "#333" : t.modelData.off ? "#FFB547" : "#8D95A6" }
                MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Music.showSongs(t.modelData.key, false) }
            }
        }
    }

    Panel {
        x: 446; y: 200; width: 830; height: 760 + win.extra
        Txt { objectName: "songsTitle"; x: 24; y: 10; width: 782 - tools.width - 16; elide: Text.ElideRight; text: sp.s.title || ""; font.pixelSize: 24 }
        Txt { objectName: "songsCount"; x: 24; y: 38; text: Music.songCount; font.pixelSize: 16; color: "#8D95A6" }
        Row { id: tools; anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 8
              Chip { objectName: "songsGame"; visible: !!sp.s.folder; height: 38; fontSize: 15; text: "GAME"; primary: !sp.s.mine; onClicked: Music.showSongs(sp.s.key, false) }
              Chip { objectName: "songsMine"; visible: !!sp.s.folder; height: 38; fontSize: 15; text: "MY FILES"; primary: !!sp.s.mine; onClicked: Music.showSongs(sp.s.key, true) }
              Field { id: find; objectName: "findSong"; width: 210; height: 38; hint: "SEARCH"; text: sp.s.find || ""; onTyped: function(w) { Music.findSong(w) } }
              Chip { objectName: "songsOn"; height: 38; fontSize: 15; text: "ALL ON"; enabled_: !!sp.i.can; onClicked: Music.switchAll(true) }
              Chip { objectName: "songsOff"; height: 38; fontSize: 15; text: "ALL OFF"; enabled_: !!sp.i.can; onClicked: Music.switchAll(false) } }
        ListView {
            id: list
            x: 14; y: 66; width: 802; height: parent.height - 76; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: Music.songRows
            delegate: Item {
                id: r
                required property var modelData
                required property int index
                readonly property bool on: !Music.songsOff[modelData.place]
                readonly property bool play: sp.i.listening === modelData.place
                objectName: "song-" + index
                width: 802; height: 46
                Rectangle { anchors.fill: parent; anchors.margins: 2; radius: 3; color: r.play ? "#26FFFFFF" : rma.containsMouse ? "#1AFFFFFF" : "#0CFFFFFF"; border.color: r.play ? "#603DDC7A" : "transparent" }
                MouseArea { id: rma; anchors.fill: parent; hoverEnabled: true; onDoubleClicked: Music.hear(r.modelData.place) }
                Chip { objectName: "hear-" + r.index; x: 10; anchors.verticalCenter: parent.verticalCenter; width: 66; height: 30; fontSize: 14; text: r.play ? "STOP" : "LISTEN"; onClicked: Music.hear(r.modelData.place) }
                Txt { x: 90; width: r.modelData.artist ? 306 : 560; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: r.modelData.title; color: r.on ? "white" : "#6C7486" }
                Txt { x: 410; width: 240; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: r.modelData.artist; font.pixelSize: 18; font.weight: Font.DemiBold; color: r.on ? "#A9B0BF" : "#5D6577" }
                Txt { anchors.right: parent.right; anchors.rightMargin: 96; anchors.verticalCenter: parent.verticalCenter; text: r.modelData.long; font.pixelSize: 18; color: "#8D95A6" }
                Toggle { objectName: "switch-" + r.index; scale: 0.8; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; on: r.on; can: !!sp.i.can; onClicked: Music.toggleSong(r.modelData.place) }
            }
        }
        Txt { visible: list.count === 0; anchors.centerIn: parent; text: sp.s.find ? "NO SONG FOUND" : "READING…"; color: "#8D95A6" }
    }
    MusicStart { id: start }
    Panel {
        visible: !!sp.h.long
        x: 1296; y: start.y + start.height + 14; width: 600; height: 182
        Hdr { x: 24; y: 20; text: "LISTENING" }
        Txt { objectName: "heardTitle"; x: 24; y: 46; width: 552; elide: Text.ElideRight; text: sp.h.title || ""; font.pixelSize: 28 }
        Txt { x: 24; y: 84; width: 552; elide: Text.ElideRight; text: sp.h.artist || ""; color: "#8D95A6" }
        Rectangle { x: 24; y: 124; width: 552; height: 4; radius: 2; color: "#2B3240"; Rectangle { width: 552 * (sp.h.part || 0); height: 4; radius: 2; color: "#3DDC7A" } }
        Txt { x: 24; y: 138; text: sp.h.at || ""; font.pixelSize: 16; color: "#8D95A6" }
        Txt { anchors.right: parent.right; anchors.rightMargin: 24; y: 138; text: sp.h.long || ""; font.pixelSize: 16; color: "#8D95A6" }
    }
    OfflineAsk {}
}
