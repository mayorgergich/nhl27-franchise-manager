import QtQuick
import Nhl27
// ROSTERS > TEAMS: left the clubs, right one of them: names, colours, helmets and gloves, arena and rivals
Item {
    id: tp
    readonly property var i: TeamEdit.info || ({})
    readonly property var c: i.club || ({})
    readonly property var n: i.names || ({})
    readonly property real ex: win.extra
    Component.onCompleted: TeamEdit.look()
    function focusSearch() { search.input.forceActiveFocus() }

    component Cap: Small { color: "#8D95A6"; font.pixelSize: 13 }
    component Edit: Rectangle {
        id: ed
        property string value: ""
        property bool fresh: false
        property int most: 40
        signal done(string text)
        height: 40; radius: 3; color: t.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"
        border.color: t.activeFocus ? "white" : fresh ? App.header.accent : "#30FFFFFF"; border.width: t.activeFocus || fresh ? 2 : 1
        onValueChanged: if (!t.activeFocus) t.text = value
        Component.onCompleted: t.text = value
        TextInput {
            id: t
            x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter; clip: true; maximumLength: ed.most; activeFocusOnTab: true; selectByMouse: true
            color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 19; selectionColor: "#EDEDED"; selectedTextColor: "#111"
            onActiveFocusChanged: if (!activeFocus) { if (text !== ed.value) ed.done(text); text = Qt.binding(() => ed.value) }
            Keys.onReturnPressed: focus = false
            Keys.onShortcutOverride: function(e) { e.accepted = e.key === Qt.Key_Slash || e.key === Qt.Key_Escape }
            Keys.onEscapePressed: { text = ed.value; focus = false }
        }
    }

    Panel {
        x: 96; y: 200; width: 420; height: 760 + tp.ex
        Field { id: search; objectName: "teamSearch"; x: 16; y: 16; width: parent.width - 32; hint: "⌕  TEAM"; onTyped: (q) => TeamEdit.search(q) }
        Drop { objectName: "teamLeague"; x: 16; y: 68; width: Math.min(natural, parent.width - 32); label: "LEAGUE"; value: tp.i.league || ""; options: tp.i.leagues || []; onPicked: (v) => { search.text = ""; TeamEdit.setLeague(v) } }
        ListView {
            id: list; objectName: "teamList"
            readonly property var lines: tp.i.clubs || []
            onLinesChanged: { var y = contentY; model = lines; forceLayout(); contentY = Math.max(0, Math.min(y, contentHeight - height)) }      // keeps its place
            x: 8; y: 116; width: parent.width - 16; height: parent.height - 126; clip: true; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: ln
                required property var modelData
                objectName: "team" + modelData.row
                width: list.width; height: 42
                Rectangle { anchors.fill: parent; radius: 3; color: ln.modelData.on ? Qt.alpha(App.header.accent, 0.3) : lma.containsMouse ? "#1F2531" : "transparent" }
                Rectangle { visible: ln.modelData.on; width: 4; height: parent.height; color: App.header.accent }
                Logo { x: 12; y: 6; size: 30; letters: false; source: ln.modelData.logo }
                Txt { x: 54; width: parent.width - 84; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight; text: ln.modelData.name; font.pixelSize: 18 }
                Rectangle { visible: ln.modelData.edited; anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; width: 10; height: 10; radius: 5; color: "#FFB547" }
                MouseArea { id: lma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: TeamEdit.select(ln.modelData.row) }
            }
        }
    }

    Panel {
        x: 536; y: 200; width: 1360; height: 760 + tp.ex
        Txt { x: 24; y: 24; visible: !tp.i.ready; text: "NO ROSTER OPEN"; color: "#B9B9C0"; font.pixelSize: 19 }
        Item {
            anchors.fill: parent; visible: !!tp.i.ready && !!tp.c.name
            Logo { x: 24; y: 16; size: 52; letters: false; source: tp.c.logo || "" }
            Txt { x: 92; y: 14; width: 1000; elide: Text.ElideRight; text: tp.c.name || ""; font.pixelSize: 30 }
            Small { x: 92; y: 50; text: tp.c.league || ""; font.pixelSize: 14 }
            Chip { objectName: "teamRevert"; anchors.right: parent.right; anchors.rightMargin: 24; y: 20; height: 38; fontSize: 16; visible: !!tp.c.edited; text: "UNDO THIS TEAM"; onClicked: TeamEdit.revert() }

            // names
            Row { x: 24; y: 96; spacing: 8
                  Hdr { text: "NAMES" }
                  Info { anchors.verticalCenter: parent.verticalCenter; tip: "For every roster, when NHL 27 is started from NHL 27 Manager. The commentators keep saying the old name." } }
            Grid {
                x: 24; y: 130; columns: 2; columnSpacing: 16; rowSpacing: 12
                Repeater {
                    model: tp.c.names || []
                    Column {
                        id: nm
                        required property var modelData
                        spacing: 4
                        Cap { text: nm.modelData.label }
                        Edit { objectName: "name_" + nm.modelData.key; width: 292; value: nm.modelData.value; fresh: nm.modelData.new; most: nm.modelData.max; onDone: (v) => TeamEdit.rename(nm.modelData.key, v) }
                    }
                }
            }
            Row { x: 24; y: 272; spacing: 12
                  Chip { objectName: "namesToGame"; visible: !!tp.n.wait; text: tp.n.any ? "PUT THE NAMES IN THE GAME" : "PUT THE OLD NAMES BACK"; height: 38; fontSize: 16; primary: true; enabled_: !(Rosters.info || {}).locked; onClicked: TeamEdit.toGame() }
                  Txt { objectName: "namesText"; anchors.verticalCenter: parent.verticalCenter; width: tp.n.wait ? 330 : 600; elide: Text.ElideRight; font.weight: Font.DemiBold; font.pixelSize: 16
                        text: tp.n.working || tp.n.error || (tp.n.choose && tp.n.inGame ? "CHOOSE THIS GAME IN FACEOFF:  " + tp.n.choose : tp.n.inGame ? "IN THE GAME" : "")
                        color: tp.n.working ? "#C6CCD8" : tp.n.error ? "#FF8A8A" : "#3DDC5A" } }

            // arena and rivals
            Hdr { x: 24; y: 340; text: "ARENA" }
            Column {
                x: 24; y: 374; spacing: 12
                Drop { objectName: "arenaOf"; width: Math.min(natural, 600); label: "HOME ARENA"; value: tp.c.arena || ""; options: tp.c.near || []; onPicked: (v) => TeamEdit.setLink("arena", v) }
                Drop { objectName: "hornOf"; visible: !!tp.c.hasArena && !!tp.c.ownArena; width: Math.min(natural, 600); label: "GOAL HORN"; value: tp.c.horn || ""; options: tp.c.near || []; onPicked: (v) => TeamEdit.setLink("horn", v) }
                Column { visible: !!tp.c.hasArena && !!tp.c.ownArena; spacing: 4
                         Cap { text: "ARENA NAME" }
                         Edit { objectName: "arenaName"; width: 600; value: tp.c.arenaName || ""; onDone: (v) => TeamEdit.setArenaName(v) } }
            }
            Hdr { x: 24; y: 570; text: "RIVALS" }
            Column {
                x: 24; y: 604; spacing: 12
                Drop { objectName: "rival"; width: Math.min(natural, 600); label: "FIRST"; value: tp.c.rival || ""; options: tp.c.rivals || []; onPicked: (v) => TeamEdit.setLink("rival", v) }
                Drop { objectName: "rival2"; width: Math.min(natural, 600); label: "SECOND"; value: tp.c.rival2 || ""; options: tp.c.rivals || []; onPicked: (v) => TeamEdit.setLink("rival2", v) }
            }

            Rectangle { x: 664; y: 96; width: 1; height: parent.height - 120; color: "#18FFFFFF" }
            // colours
            Hdr { x: 704; y: 96; text: "COLOURS" }
            Grid {
                x: 704; y: 132; rows: 3; flow: Grid.TopToBottom; columnSpacing: 30; rowSpacing: 10
                Repeater {
                    model: tp.c.colours || []
                    Item {
                        id: cl
                        required property var modelData
                        width: modelData.items.length > 1 ? 330 : 200; height: 36
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: cl.modelData.title; font.pixelSize: 17 }
                        Row { x: 130; spacing: 10
                              Repeater { model: cl.modelData.items
                                         TeamSwatch { required property var modelData
                                                      objectName: modelData.key; value: modelData.value; was: modelData.was; choices: tp.i.palette; onChosen: (v) => TeamEdit.setColour(modelData.key, v) } } }
                    }
                }
            }
            // gear
            Hdr { x: 704; y: 312; text: "HELMET AND GLOVES" }
            Chip { id: toAll; objectName: "gearToAll"; x: 1336 - width; y: 304; height: 38; width: 172; fontSize: 16; enabled_: tp.c.toAll === "wait"; primary: enabled_
                   text: tp.c.toAll === "done" ? "✓ ALL JERSEYS" : "USE FOR ALL JERSEYS"; onClicked: TeamEdit.gearToAll() }
            Drop { objectName: "gearJersey"; x: 884; y: 304; width: Math.min(natural, 1336 - 10 - toAll.width - 884); label: "WITH"; value: tp.c.jersey || ""; options: tp.c.jerseys || []; onPicked: (v) => TeamEdit.setJersey(v) }
            Column {
                x: 704; y: 356; spacing: 10
                Repeater {
                    model: tp.c.gear || []
                    Item {
                        id: gr
                        required property var modelData
                        width: 620; height: 36
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: gr.modelData.title; font.pixelSize: 17 }
                        Rectangle {
                            objectName: gr.modelData.key + "Also"
                            x: 620 - width; anchors.verticalCenter: parent.verticalCenter; visible: gr.modelData.count > 0; width: al.implicitWidth + 20; height: 28; radius: 3; color: "transparent"; border.color: "#4A5262"
                            Txt { id: al; anchors.centerIn: parent; text: "+ " + gr.modelData.count + (gr.modelData.count === 1 ? " JERSEY" : " JERSEYS"); color: "#B9B9C0"; font.pixelSize: 14 }
                            Hint { anchors.fill: parent; tip: "ALSO WITH " + gr.modelData.also }
                        }
                        Row { x: 100; spacing: 6
                              Repeater { model: gr.modelData.items
                                         TeamSwatch { required property var modelData
                                                      objectName: gr.modelData.key + "_" + modelData.key; value: modelData.value; was: modelData.was; choices: tp.i.palette; onChosen: (v) => TeamEdit.setGear(gr.modelData.key, modelData.key, v) } } }
                    }
                }
            }
            Rectangle {
                x: 704; y: 458; width: 632; height: parent.height - y - 24; radius: 4; color: "#262C38"
                Row {
                    id: look
                    anchors.centerIn: parent; height: parent.height - 24
                    readonly property var p: tp.c.pictures || ({})
                    Repeater {
                        model: [tp.c.shirt || "", look.p.helmet || "", look.p.gloves || ""].filter(x => x)
                        Image { required property string modelData
                                width: 202; height: look.height; fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true; asynchronous: false; source: modelData }
                    }
                }
                Txt { anchors.centerIn: parent; anchors.horizontalCenterOffset: 100; visible: !!tp.c.looking; text: "LOADING…"; color: "#8D95A6"; font.pixelSize: 17 }
            }
        }
    }
}
