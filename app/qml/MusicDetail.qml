import QtQuick
import QtQuick.Dialogs
import Nhl27
// MUSIC: the selected line and everything that can be set for it
Panel {
    id: d
    property real under: 541
    readonly property var i: Music.info || ({})
    readonly property var l: Music.lines[Music.selected] || ({})
    readonly property bool can: !!i.can
    function pick(kind) {
        if (Music.source(kind)) return
        if (kind === "song") songDialog.open(); else folderDialog.open()
    }
    readonly property string kind: d.l.source || "game"
    readonly property bool ofTeam: !!d.l.team && d.l.moment !== "player-goal"
    readonly property bool own: kind === "player" || kind === "song" || kind === "list"
    x: 1296; y: under + 14; width: 600; height: 960 + win.extra - y
    component Line: Item { property string label; x: 24; width: 552; height: 38; Txt { anchors.verticalCenter: parent.verticalCenter; text: parent.label; color: "#A9B0BF" } }
    visible: !!d.l.key
    Hdr { x: 24; y: 18; text: "SELECTED LINE" }
    Txt { objectName: "musicSelected"; x: 24; y: 38; width: 552; elide: Text.ElideRight; text: (d.l.moment === "player-goal" ? d.l.name + "'S GOAL" : d.l.name || "") + (d.ofTeam ? "  ·  " + Music.teamInfo.name : ""); font.pixelSize: 30 }
    Row {
        x: 24; y: 82; spacing: 5
        Repeater {
            model: [["player", "MY PLAYER"], ["song", "FILE"], ["list", "FOLDER"], ["silent", "SILENCE"], ["game", "GAME"]].concat(d.ofTeam ? [["same", "DEFAULT"]] : [])
            Chip { required property var modelData; objectName: "source-" + modelData[0]; text: modelData[1]; height: 38; fontSize: 16; primary: d.kind === modelData[0]
                   enabled_: d.can && (modelData[0] === "same" || (d.l.sources || []).indexOf(modelData[0]) >= 0); onClicked: d.pick(modelData[0]) }
        }
    }
    Rectangle { x: 24; y: 132; width: 552; height: 1; color: "#2B3240" }
    Flickable {
        y: 138; width: parent.width; height: parent.height - 146; contentHeight: lines.height; interactive: contentHeight > height; clip: true; boundsBehavior: Flickable.StopAtBounds
    Column {
        id: lines
        width: parent.width; spacing: 2
        Txt { visible: !!d.l.problem; x: 24; width: 552; height: 28; elide: Text.ElideRight; text: d.l.problem || ""; color: "#FF8A8A"; font.pixelSize: 18 }
        Row { objectName: "musicChanged"; visible: !!d.l.changed; x: 24; height: 34; spacing: 10
              Txt { anchors.verticalCenter: parent.verticalCenter; text: "CHANGED BY ANOTHER MOD" + (d.ofTeam ? "" : ": " + d.l.changed); color: "#FFB547"; font.pixelSize: 18 }
              Info { anchors.verticalCenter: parent.verticalCenter; tip: "Another mod put its own sound in the game here. This app doesn't know that sound, so it may be heard whatever you choose." } }
        Item { visible: d.kind === "song" || d.kind === "list"; x: 24; width: 552; height: 38
               Txt { objectName: "musicFile"; anchors.verticalCenter: parent.verticalCenter; width: parent.width - fr.width - 16; elide: Text.ElideMiddle; text: d.l.file || ""; color: "#6FB7FF"; font.pixelSize: 21
                     MouseArea { id: fma; anchors.fill: parent; hoverEnabled: true } Tip { visible: fma.containsMouse; text: d.l.path || "" } }
               Row { id: fr; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                     Chip { objectName: "musicListen"; text: d.i.listening === d.l.key ? "STOP" : "LISTEN"; height: 34; fontSize: 15; onClicked: Music.listen() }
                     Chip { objectName: "musicChange"; text: d.kind === "list" ? "FOLDER" : "CHANGE"; height: 34; fontSize: 15; enabled_: d.can; onClicked: if (d.kind === "list") folderDialog.open(); else songDialog.open() }
                     Chip { visible: d.kind === "list"; text: "PLAYLIST"; height: 34; fontSize: 15; enabled_: d.can; onClicked: playlistDialog.open() } } }
        Line { visible: d.kind === "song"; label: "START AT"
               Rectangle { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: 90; height: 34; radius: 3; color: "#1AFFFFFF"; border.color: at.activeFocus ? "white" : "#30FFFFFF"
                           TextInput { id: at; objectName: "musicStart"; anchors.fill: parent; horizontalAlignment: TextInput.AlignHCenter; verticalAlignment: TextInput.AlignVCenter; clip: true; enabled: d.can; activeFocusOnTab: true
                                       color: "white"; selectByMouse: true; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 20; validator: RegularExpressionValidator { regularExpression: /[0-9:.,]{0,8}/ }
                                       text: d.l.at || ""
                                       onEditingFinished: { var typed = text; text = Qt.binding(() => d.l.at || ""); Music.startAt(typed) } } } }
        Line { visible: d.kind === "list"; label: "SHUFFLE"; Toggle { objectName: "musicShuffle"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; on: !!d.l.shuffle; can: d.can; onClicked: Music.toggleShuffle() } }
        Line { visible: d.kind === "player"; label: "NEW SONG EACH TIME"; Toggle { objectName: "musicFresh"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; on: !!d.l.fresh; can: d.can; onClicked: Music.toggleFresh() } }
        Line { visible: d.own; label: "PLAYS"; Drop { objectName: "musicPlays"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; height: 34; label: ""; value: d.l.plays || ""; options: d.i.plays || []; enabled: d.can; onPicked: function(v) { Music.plays(v) } } }
        Line { visible: d.own; label: "VOLUME"
               Item { id: vol; objectName: "musicVolume"; anchors.right: parent.right; width: 300; height: parent.height; activeFocusOnTab: d.can; enabled: d.can
                      property int moved: -1                      // while it is dragged
                      readonly property int value: moved >= 0 ? moved : d.l.volume || 100
                      function at(x) { return Math.round((10 + 140 * Math.max(0, Math.min(1, (x - 8) / 222))) / 5) * 5 }
                      Connections { target: Music; function onLinesChanged() { if (!vma.pressed) vol.moved = -1 } function onSelectedChanged() { vol.moved = -1 } }
                      Keys.onLeftPressed: Music.volume(d.l.volume - 5)
                      Keys.onRightPressed: Music.volume(d.l.volume + 5)
                      Rectangle { x: 8; anchors.verticalCenter: parent.verticalCenter; width: 222; height: 4; radius: 2; color: "#2B3240" }
                      Rectangle { x: 8; anchors.verticalCenter: parent.verticalCenter; width: knob.x; height: 4; radius: 2; color: "#EDEDED" }
                      Rectangle { id: knob; x: 222 * (vol.value - 10) / 140; anchors.verticalCenter: parent.verticalCenter; width: 16; height: 16; radius: 8; color: "white"; border.color: App.header.accent; border.width: vol.activeFocus ? 3 : 0 }
                      MouseArea { id: vma; width: 240; height: parent.height; cursorShape: Qt.PointingHandCursor; preventStealing: true
                                  onPressed: function(e) { vol.moved = vol.at(e.x) } onPositionChanged: function(e) { if (pressed) vol.moved = vol.at(e.x) } onReleased: Music.volume(vol.moved) }
                      Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: vol.value + " %"; font.pixelSize: 17; color: "#C6CBD6" } } }
        Line { visible: d.kind === "list"; label: "SONGS"
               Chip { objectName: "toMine"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; height: 34; fontSize: 15; text: (d.l.mine || "0") + "  ›"; onClicked: { Music.showSongs(d.l.key, true); win.go("msongs") } } }
        Line { visible: !(d.ofTeam && d.l.changed) && (!!d.l.songs); label: d.l.shows === "game" ? "GAME SONGS" : "IN PLACE OF"
               Chip { objectName: "toSongs"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; height: 34; fontSize: 15
                      text: (d.l.place || "") + (d.l.shows === "game" ? "" : " GAME " + (d.l.thing || "").toUpperCase() + (d.l.songs === 1 ? "" : "S")) + "  ›"
                      onClicked: { Music.showSongs(d.l.moment === "my-goal" || d.l.moment === "player-goal" ? "goal-home" : d.l.key, false); win.go("msongs") } } }
        Line { visible: (d.l.teams || []).length > 0; label: "TEAMS WITH THEIR OWN"
               Chip { objectName: "toTeams"; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitW, 330); readonly property real implicitW: tt.implicitWidth + 36; height: 34; text: ""
                      Txt { id: tt; anchors.centerIn: parent; width: Math.min(implicitWidth, 300); elide: Text.ElideRight; font.pixelSize: 15; color: "#6FB7FF"; text: (d.l.owns || "") + "  ›" }
                      onClicked: { Music.showTeam(d.l.team_keys[0], d.l.key); win.go("mteams") } } }
    }
    }
    FileDialog { id: songDialog; title: "Choose a song"; nameFilters: ["Songs (*.mp3 *.flac *.ogg *.oga *.opus *.m4a *.aac *.wav *.wma *.aiff *.aif *.alac *.mka)"]; onAccepted: Music.choose("song", selectedFile.toString()) }
    FileDialog { id: playlistDialog; title: "Choose a playlist file"; nameFilters: ["Playlists (*.m3u *.m3u8 *.pls)"]; onAccepted: Music.choose("list", selectedFile.toString()) }
    FolderDialog { id: folderDialog; title: "Choose a folder with songs"; onAccepted: Music.choose("list", selectedFolder.toString()) }
}
