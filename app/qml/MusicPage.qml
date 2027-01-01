import QtQuick
import QtQuick.Dialogs
import Nhl27

// MUSIC mode: every moment of a game and what plays there, the selected one on the right, and NHL 27 started with it. Data only;
// the explanations are in the tooltips.
Item {
    id: mp
    readonly property var i: Music.info || ({})
    readonly property var p: Presets.info || ({})
    readonly property var l: Music.lines[Music.selected] || ({})
    readonly property bool can: !!i.can
    readonly property var hints: ({ "stoppage": "Between whistles, while the puck is not in play", "intermission": "Many intermissions use the songs of Whistles", "team-intro": "Until the puck is dropped",
                                    "goal-home": "Right after the horn, when the home team scores", "goal-away": "When the visitors score", "goal-horn": "When the home team scores",
                                    "my-goal": "Be a Pro: when your own player scores, in every arena" })
    function pick(kind) {
        if (Music.source(kind)) return
        if (kind === "song") songDialog.open(); else folderDialog.open()
    }

    Row {          // what is missing or going on, beside the title
        x: 560; y: 138; width: 1336; spacing: 10; visible: !!mp.i.note
        Txt { objectName: "musicNote"; width: parent.width; horizontalAlignment: Text.AlignRight; elide: Text.ElideLeft; text: mp.i.note || ""; color: "#FFB547"; font.pixelSize: 19 }
    }

    Panel {
        x: 96; y: 200; width: 1180; height: 760 + win.extra
        Hdr { x: 24; y: 22; text: "WHAT PLAYS WHEN" }
        Row { anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 10
              Chip { objectName: "musicUndo"; visible: !!mp.i.undo; height: 36; fontSize: 16; text: "UNDO"; onClicked: Music.undo() }
              Chip { objectName: "musicMine"; height: 36; fontSize: 16; text: "MY PLAYER EVERYWHERE"; enabled_: mp.can; onClicked: Music.everywhere(true) }
              Chip { objectName: "musicGame"; height: 36; fontSize: 16; text: "ALL GAME MUSIC"; enabled_: mp.can; onClicked: Music.everywhere(false) } }
        Txt { visible: !mp.i.ready; anchors.centerIn: parent; text: "STARTING…"; color: "#8D95A6" }
        Repeater {
            model: [Music.groups.slice(0, 2), Music.groups.slice(2)]
            Column {
                id: col
                required property var modelData
                required property int index
                x: 14 + index * 580; y: 60; width: 570; spacing: 4
                Repeater {
                    model: col.modelData
                    Column {
                        id: g
                        required property var modelData
                        width: 570
                        Hdr { x: 18; height: 30; verticalAlignment: Text.AlignVCenter; text: g.modelData.name }
                        Repeater {
                            model: g.modelData.keys
                            Item {
                                id: r
                                required property string modelData
                                readonly property var v: Music.lines[modelData] || ({})
                                readonly property bool sel: Music.selected === modelData
                                readonly property string kind: v.source || "game"
                                objectName: "music-" + modelData
                                width: 570; height: 42
                                activeFocusOnTab: true
                                Keys.onReturnPressed: Music.select(modelData)
                                Keys.onSpacePressed: Music.select(modelData)
                                Rectangle { anchors.fill: parent; anchors.margins: 1; radius: 3; color: r.sel ? "#EDEDED" : rma.containsMouse ? "#26FFFFFF" : "#0CFFFFFF"; border.color: r.activeFocus ? App.header.accent : "transparent"; border.width: 2 }
                                Txt { x: 18; width: 206; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: r.v.name || ""; color: r.sel ? "#111" : "white" }
                                Rectangle { visible: r.sel; x: 232; y: 5; width: 236; height: 32; radius: 3; color: "#171B24" }
                                Rectangle { x: 244; width: 9; height: 9; radius: 5; anchors.verticalCenter: parent.verticalCenter
                                            color: r.v.problem ? "#FF8A8A" : r.kind === "player" ? "#3DDC7A" : r.kind === "silent" ? "#FFB547" : r.kind === "game" ? "#8D95A6" : "#6FB7FF" }
                                Txt { x: 262; width: 200; elide: Text.ElideMiddle; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 18; font.weight: Font.DemiBold
                                      text: r.v.what || ""; color: r.v.problem ? "#FF8A8A" : r.kind === "game" ? "#8D95A6" : "white" }
                                Txt { anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15; color: r.sel ? "#1A5FA8" : "#6FB7FF"
                                      text: (r.v.teams || []).length ? "+ " + r.v.teams.length + (r.v.teams.length > 1 ? " TEAMS" : " TEAM") : "" }
                                MouseArea { id: rma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Music.select(r.modelData) }
                                Tip { visible: rma.containsMouse && text !== ""; text: r.v.problem || mp.hints[r.modelData] || "" }
                            }
                        }
                    }
                }
            }
        }
    }

    Panel {
        id: start
        x: 1296; y: 200; width: 600; height: startCol.height + 74
        Hdr { x: 24; y: 22; text: "START" }
        Column {
            id: startCol
            x: 24; y: 54; width: 552; spacing: 12
            Rectangle {
                objectName: "startGame"
                width: parent.width; height: 74; radius: 4; opacity: mp.p.canStart ? 1 : 0.45
                color: mp.p.canStart ? (gma.containsMouse ? "white" : "#EDEDED") : "#2A303D"; border.color: activeFocus ? App.header.accent : "transparent"; border.width: 3
                activeFocusOnTab: !!mp.p.canStart
                Keys.onReturnPressed: Presets.start()
                Keys.onSpacePressed: Presets.start()
                Big { anchors.centerIn: parent; text: "START NHL 27"; font.pixelSize: 32; color: mp.p.canStart ? "#111" : "white" }
                MouseArea { id: gma; anchors.fill: parent; hoverEnabled: true; enabled: !!mp.p.canStart; cursorShape: Qt.PointingHandCursor; onClicked: Presets.start() }
            }
            Row { spacing: 10; height: 30
                Rectangle { width: 10; height: 10; radius: 5; anchors.verticalCenter: parent.verticalCenter; color: with_.color }
                Txt { id: with_; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, mp.p.waiting ? 420 : 520); elide: Text.ElideRight
                      readonly property int n: (mp.p.on || []).length
                      readonly property string loads: [mp.p.music && mp.i.used ? "MUSIC" : "", n ? n + (n > 1 ? " PRESETS" : " PRESET") : ""].filter(x => x).join(" AND ")
                      text: mp.p.canStart ? "STARTS WITH " + (loads || "THE GAME'S OWN MUSIC") : mp.p.text || ""
                      color: mp.p.bad ? "#FF8A8A" : mp.p.canStart ? "#3DDC7A" : "#FFB547" }
                Chip { objectName: "cancelPlay"; visible: !!mp.p.waiting; height: 30; fontSize: 14; text: "CANCEL"; onClicked: Presets.cancel() } }
            Txt { visible: !!mp.p.error; width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; text: mp.p.error || ""; font.pixelSize: 18; color: "#FF8A8A" }
            Rectangle { width: parent.width; height: 1; color: "#2B3240" }
            Item { width: parent.width; height: 34
                   Row { spacing: 10; anchors.verticalCenter: parent.verticalCenter
                         Txt { text: "OWN MUSIC"; font.pixelSize: 22 }
                         Info { anchors.verticalCenter: parent.verticalCenter; tip: "From the next start of the game with this button. Off: the game's own music." } }
                   Toggle { objectName: "switch-music"; anchors.right: parent.right; on: !!mp.p.music; onClicked: Presets.toggleMusic() } }
            Item { width: parent.width; height: 34
                   Txt { anchors.verticalCenter: parent.verticalCenter; text: "PRESETS"; font.pixelSize: 22 }
                   Txt { objectName: "toPresets"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, 400); elide: Text.ElideRight
                         text: ((mp.p.on || []).join(", ") || "NONE") + "  ›"; color: (mp.p.on || []).length ? "#3DDC7A" : "#A9B0BF"
                         MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: win.setMode("mods") } } }
            Item { width: parent.width; height: 34
                   Row { spacing: 10; anchors.verticalCenter: parent.verticalCenter
                         Txt { text: "MUSIC PLAYER"; font.pixelSize: 22 }
                         Info { anchors.verticalCenter: parent.verticalCenter; tip: "Your music player or browser. A browser gives the sound of all its tabs." + (mp.p.windows ? " Not yet tried on a real Windows PC." : "") } }
                   Drop { objectName: "musicPlayer"; width: Math.min(natural, 300); anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; label: ""; value: mp.i.player || "AUTOMATIC"; options: mp.i.players || []
                          enabled: mp.can; onPicked: function(v) { Music.player(v) } } }
        }
    }

    Panel {
        id: d
        readonly property string kind: mp.l.source || "game"
        readonly property bool own: kind === "player" || kind === "song" || kind === "list"
        x: 1296; y: start.y + start.height + 14; width: 600; height: 960 + win.extra - y
        component Line: Item { property string label; x: 24; width: 552; height: 38; Txt { anchors.verticalCenter: parent.verticalCenter; text: parent.label; color: "#A9B0BF" } }
        visible: !!mp.l.key
        Hdr { x: 24; y: 18; text: "SELECTED LINE" }
        Txt { objectName: "musicSelected"; x: 24; y: 38; width: 552; elide: Text.ElideRight; text: mp.l.name || ""; font.pixelSize: 30 }
        Row {
            x: 24; y: 82; spacing: 6
            Repeater {
                model: [["player", "MY PLAYER"], ["song", "FILE"], ["list", "FOLDER"], ["silent", "SILENCE"], ["game", "GAME"]]
                Chip { required property var modelData; objectName: "source-" + modelData[0]; text: modelData[1]; height: 38; fontSize: 16; primary: d.kind === modelData[0]
                       enabled_: mp.can && (mp.l.sources || []).indexOf(modelData[0]) >= 0; onClicked: mp.pick(modelData[0]) }
            }
        }
        Rectangle { x: 24; y: 132; width: 552; height: 1; color: "#2B3240" }
        Column {
            y: 140; width: parent.width; spacing: 3
            Txt { visible: !!mp.l.problem; x: 24; width: 552; height: 28; elide: Text.ElideRight; text: mp.l.problem || ""; color: "#FF8A8A"; font.pixelSize: 18 }
            Item { visible: d.kind === "song" || d.kind === "list"; x: 24; width: 552; height: 38
                   Txt { objectName: "musicFile"; anchors.verticalCenter: parent.verticalCenter; width: parent.width - fr.width - 16; elide: Text.ElideMiddle; text: mp.l.file || ""; color: "#6FB7FF"; font.pixelSize: 21
                         MouseArea { id: fma; anchors.fill: parent; hoverEnabled: true } Tip { visible: fma.containsMouse; text: mp.l.path || "" } }
                   Row { id: fr; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                         Chip { objectName: "musicListen"; text: mp.i.listening === mp.l.key ? "STOP" : "LISTEN"; height: 34; fontSize: 15; onClicked: Music.listen() }
                         Chip { objectName: "musicChange"; text: d.kind === "list" ? "FOLDER" : "CHANGE"; height: 34; fontSize: 15; enabled_: mp.can; onClicked: if (d.kind === "list") folderDialog.open(); else songDialog.open() }
                         Chip { visible: d.kind === "list"; text: "PLAYLIST"; height: 34; fontSize: 15; enabled_: mp.can; onClicked: playlistDialog.open() } } }
            Line { visible: d.kind === "song"; label: "START AT"
                   Rectangle { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: 90; height: 34; radius: 3; color: "#1AFFFFFF"; border.color: at.activeFocus ? "white" : "#30FFFFFF"
                               TextInput { id: at; objectName: "musicStart"; anchors.fill: parent; horizontalAlignment: TextInput.AlignHCenter; verticalAlignment: TextInput.AlignVCenter; clip: true; enabled: mp.can; activeFocusOnTab: true
                                           color: "white"; selectByMouse: true; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 20; validator: RegularExpressionValidator { regularExpression: /[0-9:.,]{0,8}/ }
                                           text: mp.l.at || ""
                                           onEditingFinished: { var typed = text; text = Qt.binding(() => mp.l.at || ""); Music.startAt(typed) } } } }
            Line { visible: d.kind === "list"; label: "SHUFFLE"; Toggle { objectName: "musicShuffle"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; on: !!mp.l.shuffle; can: mp.can; onClicked: Music.toggleShuffle() } }
            Line { visible: d.kind === "player"; label: "NEW SONG EACH TIME"; Toggle { objectName: "musicFresh"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; on: !!mp.l.fresh; can: mp.can; onClicked: Music.toggleFresh() } }
            Line { visible: d.own; label: "PLAYS"; Drop { objectName: "musicPlays"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; height: 34; label: ""; value: mp.l.plays || ""; options: mp.i.plays || []; enabled: mp.can; onPicked: function(v) { Music.plays(v) } } }
            Line { visible: d.own; label: "VOLUME"
                   Item { id: vol; objectName: "musicVolume"; anchors.right: parent.right; width: 300; height: parent.height; activeFocusOnTab: mp.can; enabled: mp.can
                          property int moved: -1                      // while it is dragged
                          readonly property int value: moved >= 0 ? moved : mp.l.volume || 100
                          function at(x) { return Math.round((10 + 140 * Math.max(0, Math.min(1, (x - 8) / 222))) / 5) * 5 }
                          Connections { target: Music; function onLinesChanged() { if (!vma.pressed) vol.moved = -1 } function onSelectedChanged() { vol.moved = -1 } }
                          Keys.onLeftPressed: Music.volume(mp.l.volume - 5)
                          Keys.onRightPressed: Music.volume(mp.l.volume + 5)
                          Rectangle { x: 8; anchors.verticalCenter: parent.verticalCenter; width: 222; height: 4; radius: 2; color: "#2B3240" }
                          Rectangle { x: 8; anchors.verticalCenter: parent.verticalCenter; width: knob.x; height: 4; radius: 2; color: "#EDEDED" }
                          Rectangle { id: knob; x: 222 * (vol.value - 10) / 140; anchors.verticalCenter: parent.verticalCenter; width: 16; height: 16; radius: 8; color: "white"; border.color: App.header.accent; border.width: vol.activeFocus ? 3 : 0 }
                          MouseArea { id: vma; width: 240; height: parent.height; cursorShape: Qt.PointingHandCursor; preventStealing: true
                                      onPressed: function(e) { vol.moved = vol.at(e.x) } onPositionChanged: function(e) { if (pressed) vol.moved = vol.at(e.x) } onReleased: Music.volume(vol.moved) }
                          Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: vol.value + " %"; font.pixelSize: 17; color: "#C6CBD6" } } }
            Line { visible: !!mp.l.songs; label: d.kind === "game" ? "GAME SONGS" : "IN PLACE OF"; Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: (mp.l.place || "") + (d.kind === "game" ? "" : " GAME " + (mp.l.thing || "").toUpperCase() + (mp.l.songs === 1 ? "" : "S")) } }
            Line { visible: (mp.l.teams || []).length > 0; label: "TEAMS WITH THEIR OWN"; Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: 340; horizontalAlignment: Text.AlignRight; elide: Text.ElideRight; text: (mp.l.teams || []).join(", ").toUpperCase(); color: "#6FB7FF" } }
        }
    }

    FileDialog { id: songDialog; title: "Choose a song"; nameFilters: ["Songs (*.mp3 *.flac *.ogg *.oga *.opus *.m4a *.aac *.wav *.wma *.aiff *.aif *.alac *.mka)"]; onAccepted: Music.choose("song", selectedFile.toString()) }
    FileDialog { id: playlistDialog; title: "Choose a playlist file"; nameFilters: ["Playlists (*.m3u *.m3u8 *.pls)"]; onAccepted: Music.choose("list", selectedFile.toString()) }
    FolderDialog { id: folderDialog; title: "Choose a folder with songs"; onAccepted: Music.choose("list", selectedFolder.toString()) }
    OfflineAsk {}
}
