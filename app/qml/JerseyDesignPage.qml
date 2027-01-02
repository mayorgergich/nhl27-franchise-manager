import QtQuick
import QtQuick.Dialogs
import Nhl27
// MODS mode: own jerseys. Left the jerseys made so far, in the middle the chosen one on a player, right its parts and the roster it goes into.
Item {
    id: dp
    readonly property var i: Maker.info || ({})
    readonly property var u: Unlock.info || ({})
    readonly property var lg: i.logo || ({})
    readonly property real y0: 76
    readonly property real ht: height - y0 - 10
    readonly property bool logos: i.tab === "logos"
    Shortcut { sequence: "Ctrl+Z"; onActivated: Maker.undo() }
    Timer { running: true; interval: 150; onTriggered: Maker.open() }                                            // the page first

    Card {
        id: left; x: 10; y: dp.y0; width: 310; height: dp.ht; title: "MY JERSEYS"; note: (dp.i.rows || []).length || ""
        tip: "Jerseys from the parts of the game's own editor, with logos anywhere on them.\nADD puts one into the roster chosen on the right, SAVE writes it. In the game it is in the team's jersey menu, called ALTERNATE; JERSEYS > MENU ORDER makes it home or away.\nIt shows while NHL 27 is started from NHL 27 Manager. Offline only."
        ListView {
            id: mine; objectName: "designList"
            readonly property var lines: dp.i.rows || []
            onLinesChanged: { var y = contentY; model = lines; forceLayout(); contentY = Math.max(0, Math.min(y, contentHeight - height)) }
            x: 8; y: 8; width: parent.width - 16; height: left.bodyHeight - 120; clip: true; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: ml
                required property var modelData
                width: mine.width; height: 82
                Rectangle { anchors.fill: parent; anchors.bottomMargin: 4; radius: 3; color: ml.modelData.on ? Qt.alpha(App.header.accent, 0.3) : mma.containsMouse ? "#1F2531" : "#171B24" }
                Rectangle { visible: ml.modelData.on; width: 4; height: 78; color: App.header.accent }
                Image { x: 10; y: 4; width: 70; height: 70; source: ml.modelData.pic; fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true }
                Txt { id: mn; x: 90; y: 8; width: parent.width - 98; elide: Text.ElideRight; text: ml.modelData.name; font.pixelSize: 18 }
                Txt { x: 90; y: 31; width: parent.width - 98; elide: Text.ElideRight; text: ml.modelData.team; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
                Txt { x: 90; y: 52; text: ml.modelData.state; font.pixelSize: 14; font.weight: Font.DemiBold; color: ml.modelData.state === "IN ROSTER" ? "#3DDC5A" : "#FFB547" }
                MouseArea { id: mma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Maker.select(ml.modelData.key) }
                Hint { anchors.fill: parent; tip: mn.truncated ? mn.text : "" }
            }
        }
        Chip { objectName: "designNew"; x: 14; y: left.bodyHeight - 104; width: parent.width - 28; text: "+  NEW JERSEY"; primary: !dp.i.has; enabled_: !!dp.i.ready; onClicked: Maker.create() }
        Chip { objectName: "designCopy"; x: 14; y: left.bodyHeight - 54; width: 136; fontSize: 16; text: "COPY"; enabled_: !!dp.i.has && !!dp.i.ready; onClicked: Maker.copy() }
        Chip { objectName: "designDelete"; x: 158; y: left.bodyHeight - 54; width: 136; fontSize: 16; text: "DELETE"; enabled_: !!dp.i.has && !!dp.i.canRemove
               onClicked: win.ask("DELETE " + dp.i.name.toUpperCase() + "?", "ITS PICTURES GO TOO", "DELETE", function() { Maker.remove() })
               Hint { anchors.fill: parent; tip: dp.i.has && !dp.i.canRemove ? "Take it out of the roster first" : "" } }
    }

    Card {
        id: mid; x: 330; y: dp.y0; width: 860; height: dp.ht
        Txt { anchors.centerIn: parent; visible: !!dp.i.reading || !!dp.i.ready && !dp.i.has || !dp.i.ready && !!dp.i.msg; text: dp.i.reading || (dp.i.ready ? "NO JERSEY YET" : dp.i.msg) || ""; font.pixelSize: 22; color: "#8D95A6" }
        Item {
            anchors.fill: parent; visible: !!dp.i.has && !!dp.i.ready
            Field { id: nm; objectName: "designName"; x: 12; y: 12; width: 300; input.maximumLength: 40; onEntered: { Maker.rename(text); input.focus = false }
                    readonly property string now: dp.i.name || ""
                    onNowChanged: text = now
                    input.onActiveFocusChanged: if (!input.activeFocus) { Maker.rename(text); text = now } }
            Drop { objectName: "designTeam"; x: 322; y: 14; width: 400; label: "TEAM"; value: dp.i.team || "CHOOSE"; options: dp.i.teams || []; onPicked: function(v) { Maker.setTeam(v) } }
            Chip { objectName: "designUndo"; anchors.right: parent.right; anchors.rightMargin: 12; y: 12; text: "UNDO"; fontSize: 16; enabled_: !!dp.i.canUndo; onClicked: Maker.undo() }
            Row {
                x: 12; y: 64; spacing: 6
                Repeater { model: dp.i.views || []
                    Chip { required property var modelData; objectName: "view-" + modelData.key; height: 34; fontSize: 15; text: modelData.label; primary: modelData.on; onClicked: Maker.setView(modelData.key) } }
            }
            Row {
                anchors.right: parent.right; anchors.rightMargin: 12; y: 64; spacing: 6
                Chip { objectName: "designTeamColours"; height: 34; fontSize: 15; text: "TEAM COLOURS"; onClicked: Maker.teamColours() }
                Chip { objectName: "designShuffle"; height: 34; fontSize: 15; text: "SHUFFLE"; onClicked: Maker.shuffle() }
            }
            Item {
                id: stage; objectName: "designStage"
                readonly property real side: Math.min(mid.width - 24, mid.bodyHeight - 116)
                x: (mid.width - side) / 2; y: 106; width: side; height: side; focus: true
                Image { anchors.fill: parent; source: "image://maker/glow"; fillMode: Image.Stretch }
                Image { anchors.fill: parent; cache: false; source: dp.i.stage || ""; fillMode: Image.Stretch; smooth: true; mipmap: true }
                Txt { visible: !dp.i.stage; anchors.centerIn: parent; text: "…"; font.pixelSize: 40; color: "#8D95A6" }
                Keys.onPressed: function(e) {
                    var s = e.modifiers & Qt.ShiftModifier ? 8 : 1, d = ({ [Qt.Key_Left]: [-s, 0], [Qt.Key_Right]: [s, 0], [Qt.Key_Up]: [0, -s], [Qt.Key_Down]: [0, s] })[e.key]
                    if (d) { Maker.nudge(d[0], d[1]); e.accepted = true }
                    else if (e.key === Qt.Key_Delete && dp.logos) { Maker.dropLogo(); e.accepted = true }
                }
                MouseArea {
                    property bool held: false
                    anchors.fill: parent; cursorShape: pressed && held ? Qt.ClosedHandCursor : Qt.ArrowCursor
                    onPressed: function(m) { stage.forceActiveFocus(); held = Maker.grab(m.x / width, m.y / height) }
                    onPositionChanged: function(m) { if (held) Maker.drag(m.x / width, m.y / height) }
                    onReleased: { held = false; Maker.drop() }
                    onWheel: function(w) { if (dp.lg.name !== undefined) Maker.zoom(w.angleDelta.y > 0 ? 1.05 : 1 / 1.05) }
                }
            }
        }
    }

    Card {
        id: right; x: 1200; y: dp.y0; width: 710; height: dp.ht - ros.height - 10; title: dp.i.has && dp.i.ready ? "PARTS" : ""; tabs: dp.i.has && dp.i.ready ? dp.i.tabs || [] : []; onPicked: function(k) { Maker.setTab(k) }
        Item {
            anchors.fill: parent; visible: !!dp.i.has && !!dp.i.ready
            Drop { id: cutDrop; objectName: "designCut"; x: 14; y: 12; width: 190; visible: dp.i.tab === "design"; label: "CUT"; value: dp.i.cut || ""; options: ["ADIDAS", "CLASSIC"]; onPicked: function(v) { Maker.setCut(v) } }
            Flow {
                id: swr; objectName: "designSwatches"; x: cutDrop.visible ? 218 : 14; y: 12; width: parent.width - x - 14; spacing: 8; visible: !dp.logos && dp.i.tab !== "gear"
                Repeater { model: swr.visible ? dp.i.swatches || [] : []
                    Column { id: sc; required property var modelData; required property int index; spacing: 2
                        TeamSwatch { objectName: "sw" + sc.index; value: sc.modelData.value; was: sc.modelData.value; choices: dp.i.palette || []; onChosen: function(c) { Maker.setColour(sc.modelData.part, sc.modelData.zone, c) } }
                        Txt { visible: text !== ""; width: 52; text: sc.modelData.label; font.pixelSize: 12; font.weight: Font.DemiBold; color: "#8D95A6" } } }
            }
            // ------------------------------------------------ logos on the jersey
            Item {
                id: lo; visible: dp.logos; x: 14; y: 10; width: parent.width - 28; height: 226
                Row {
                    spacing: 8
                    ListView {
                        id: placed; objectName: "placedLogos"; width: lo.width - 174; height: 62; orientation: ListView.Horizontal; spacing: 6; clip: true; boundsBehavior: Flickable.StopAtBounds
                        readonly property var lines: dp.i.logos || []
                        onLinesChanged: { var x = contentX, more = lines.length > count; model = lines; forceLayout(); contentX = Math.max(0, more ? contentWidth - width : Math.min(x, contentWidth - width)) }
                        delegate: Rectangle { id: pl; required property var modelData; required property int index; width: 62; height: 62; radius: 3; color: "#2B3240"; border.color: modelData.on ? "white" : "#394153"; border.width: modelData.on ? 2 : 1
                            Image { anchors.fill: parent; anchors.margins: 6; source: pl.modelData.pic; fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Maker.pickLogo(pl.index) } }
                        Txt { visible: placed.count === 0; y: 22; text: "NO LOGO YET"; font.pixelSize: 17; color: "#8D95A6" }
                    }
                    Chip { objectName: "logoOwn"; width: 166; height: 62; text: "+  OWN PICTURE"; onClicked: pictureDialog.open()
                           Hint { anchors.fill: parent; tip: "A PNG with a clear background looks best" } }
                }
                Item {
                    visible: dp.lg.name !== undefined; y: 72; width: parent.width; height: 154
                    Txt { y: 7; width: 44; text: "SIZE"; font.pixelSize: 16; color: "#8D95A6" }
                    Slide { objectName: "logoSize"; x: 48; width: 290; from: 0.01; to: 0.4; step: 0.005; now: dp.lg.size || 0; say: v => Math.round(v * 1000 / 4) + " %"; onPicked: function(v) { Maker.setSize(v) } }
                    Txt { x: 352; y: 7; width: 44; text: "TURN"; font.pixelSize: 16; color: "#8D95A6" }
                    Slide { objectName: "logoTurn"; x: 400; width: 282; from: 0; to: 360; step: 1; now: (dp.lg.turn || 0) + 180; say: v => Math.round(v - 180) + "°"; onPicked: function(v) { Maker.setTurn(Math.abs(v - 180) < 4 ? 0 : v - 180) } }
                    Row {
                        y: 42; spacing: 6
                        Drop { objectName: "logoSpot"; width: 190; label: "PUT ON"; value: ""; options: dp.i.spots || []; onPicked: function(v) { Maker.toSpot(v) } }
                        Chip { objectName: "logoCopy"; height: 38; fontSize: 15; text: "COPY"; onClicked: Maker.copyLogo(false) }
                        Chip { objectName: "logoOther"; height: 38; fontSize: 15; text: "TO OTHER SIDE"; onClicked: Maker.copyLogo(true); Hint { anchors.fill: parent; tip: "A copy on the other side of the jersey" } }
                        Chip { height: 38; width: 42; fontSize: 15; text: "▲"; enabled_: !dp.lg.last; onClicked: Maker.raiseLogo(1); Hint { anchors.fill: parent; tip: "In front" } }
                        Chip { height: 38; width: 42; fontSize: 15; text: "▼"; enabled_: !dp.lg.first; onClicked: Maker.raiseLogo(-1); Hint { anchors.fill: parent; tip: "Behind" } }
                        Chip { objectName: "logoRemove"; height: 38; fontSize: 15; text: "REMOVE"; onClicked: Maker.dropLogo() }
                    }
                    Row {
                        y: 92; spacing: 8
                        Repeater { model: dp.lg.colours || []
                            TeamSwatch { required property var modelData; required property int index; objectName: "logoSw" + index; value: modelData.value; was: modelData.value; choices: dp.i.palette || []; onChosen: function(c) { Maker.setLogoColour(modelData.zone, c) } } }
                        Txt { visible: !(dp.lg.colours || []).length; height: 34; verticalAlignment: Text.AlignVCenter; text: (dp.lg.name || "").toUpperCase(); font.pixelSize: 15; color: "#8D95A6" }
                    }
                }
            }
            Field { id: fnd; objectName: "logoSearch"; visible: dp.logos; x: 14; y: 242; width: parent.width - 28; height: 38; hint: "⌕  LOGO OF THE GAME"; Component.onCompleted: text = Maker.info.query || ""; onTyped: wait.restart()
                    Timer { id: wait; interval: 160; onTriggered: Maker.search(fnd.text) } }
            // ------------------------------------------------ helmet and gloves
            Row {
                visible: dp.i.tab === "gear"; x: 14; y: 14; spacing: 20
                Repeater { model: ["helmet", "gloves"]
                    Column { id: gcol; required property string modelData; spacing: 10
                        Txt { text: gcol.modelData.toUpperCase(); font.pixelSize: 18 }
                        Image { width: 320; height: Math.min(464, right.bodyHeight - 190); source: ((dp.i.gear || []).find(g => g.key === gcol.modelData) || { pic: "" }).pic; cache: false; fillMode: Image.PreserveAspectFit; smooth: true }
                        Flow { width: 330; spacing: 8
                            Repeater { model: dp.i.tab === "gear" ? (dp.i.swatches || []).filter(s => s.part === gcol.modelData) : []
                                TeamSwatch { required property var modelData; objectName: "gear-" + modelData.part + modelData.zone; value: modelData.value; was: modelData.value; choices: dp.i.palette || []; onChosen: function(c) { Maker.setColour(modelData.part, modelData.zone, c) } } } } } }
            }
            // ------------------------------------------------ what there is to choose from
            GridView {
                id: grid; objectName: "designTiles"
                readonly property int across: dp.logos ? 7 : dp.i.tab === "text" ? 3 : dp.i.tab === "design" ? 4 : 6
                visible: dp.i.tab !== "gear"; x: 10; y: dp.logos ? 288 : Math.max(62, swr.y + swr.height + 12); width: parent.width - 20; height: right.bodyHeight - y - 6; clip: true; boundsBehavior: Flickable.StopAtBounds
                cellWidth: Math.floor(width / across); cellHeight: dp.i.tab === "text" ? 84 : cellWidth
                readonly property var lines: Maker.tiles
                property string shownTab: ""
                onLinesChanged: { var y = shownTab === dp.i.tab ? contentY : 0; shownTab = dp.i.tab || ""; model = lines; forceLayout(); contentY = Math.max(0, Math.min(y, contentHeight - height)) }
                delegate: Item {
                    id: tl
                    objectName: "tile" + modelData.id
                    required property var modelData
                    readonly property bool on: modelData.id === dp.i.chosen && !dp.logos
                    width: grid.cellWidth; height: grid.cellHeight
                    Rectangle { anchors.fill: parent; anchors.margins: 3; radius: 3; color: tma.containsMouse ? "#39435A" : "#2B3240"; border.color: tl.on ? "white" : "#394153"; border.width: tl.on ? 3 : 1
                        Image { anchors.fill: parent; anchors.margins: dp.logos || dp.i.tab === "text" ? 8 : 4; source: tl.modelData.url; fillMode: Image.PreserveAspectFit; smooth: true; mipmap: true } }
                    MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Maker.choose(tl.modelData.id) }
                }
            }
        }
    }

    Card {
        id: ros; x: 1200; y: dp.y0 + dp.ht - height; width: 710; height: 158
        readonly property bool warn: !dp.u.msg && dp.u.pending > 0
        Drop { objectName: "designRoster"; x: 14; y: 12; width: 420; label: "ROSTER"; value: dp.u.roster || ""; options: dp.u.rosters || []; onPicked: function(v) { Unlock.setRoster(v) } }
        Chip { objectName: "designAdd"; x: 446; y: 10; width: 250; visible: !!dp.i.has; enabled_: !!dp.i.canAdd; primary: !dp.i.inRoster && !!dp.i.canAdd; text: dp.i.inRoster ? "TAKE OUT OF ROSTER" : "ADD TO ROSTER"; onClicked: Maker.toggle() }
        Chip { id: sv; objectName: "designSave"; x: 14; y: 62; text: "SAVE NEW ROSTER  ⟶"; primary: !!dp.u.canSave; enabled_: !!dp.u.canSave; onClicked: Unlock.save() }
        Chip { id: so; objectName: "designOver"; visible: !!dp.u.over; x: sv.x + sv.width + 10; y: 62; text: "SAVE OVER"; enabled_: !!dp.u.canOver; onClicked: win.askOver(dp.u, function() { Unlock.saveOver() }) }
        Txt { x: (so.visible ? so.x + so.width : sv.x + sv.width) + 12; width: parent.width - x - 12; y: 62; height: 42; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; font.pixelSize: 15; font.weight: Font.DemiBold
              text: dp.u.msg || (!ros.warn ? "" : dp.u.locked ? "QUIT THE GAME TO SAVE" : dp.u.target ? dp.u.target : "ALL 11 CUSTOM ROSTERS ARE USED")
              color: dp.u.msg ? (dp.u.ok ? "#3DDC5A" : "#FF8A8A") : dp.u.locked || !dp.u.target ? "#FFB547" : "#8D95A6" }
        readonly property string say: dp.i.ready && dp.i.msg ? dp.i.msg : dp.i.working || dp.i.gameMsg || (!dp.i.inGame ? "CHANGED SINCE IT WENT INTO THE GAME" : dp.i.start && !ros.choose ? (dp.u.step || "IN THE GAME") + "  ·  " + dp.i.start : dp.i.start || dp.u.step || "")
        readonly property bool choose: (dp.i.start || "").indexOf("CHOOSE") === 0
        Txt { objectName: "designSay"; x: 16; y: 118; width: parent.width - (up.visible ? 210 : 30); elide: ros.choose ? Text.ElideMiddle : Text.ElideRight; font.pixelSize: 16; font.weight: Font.DemiBold; text: ros.say
              color: dp.i.ready && dp.i.msg && !dp.i.ok || !dp.i.working && dp.i.gameMsg ? "#FF8A8A" : dp.i.working || !dp.i.inGame || ros.choose ? "#FFB547" : "#3DDC5A" }
        Chip { id: up; objectName: "designToGame"; visible: dp.i.inGame === false && !dp.i.working; anchors.right: parent.right; anchors.rightMargin: 14; y: 110; height: 38; fontSize: 16; text: "UPDATE GAME"; primary: true; onClicked: Maker.toGame() }
    }
    FileDialog { id: pictureDialog; title: "Choose a logo"; nameFilters: ["Pictures (*.png *.webp *.jpg *.jpeg *.svg)", "All files (*)"]; onAccepted: Maker.addPicture(selectedFile.toString()) }
}
