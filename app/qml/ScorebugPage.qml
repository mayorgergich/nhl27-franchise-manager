import QtQuick
import QtQuick.Dialogs
import Nhl27
// MODS mode: score clocks. Left the imported and the own ones, right the picked one (an own one with its values) and START.
Item {
    id: sp
    readonly property var i: Scorebug.info || ({})
    readonly property real y0: 76
    readonly property real ht: height - y0 - 10
    readonly property var d: i.design || ({})
    readonly property bool own: d.name !== undefined
    readonly property bool parts: own && !d.whole      // made here from a logo, colours and texts
    readonly property bool line: sp.d.layout === "line"
    readonly property bool full: sp.d.place === "full"      // a bar over the whole lower edge of the screen
    readonly property string pick: i.pick || ""
    property bool clubs: false                         // the clubs of the picked one in place of its values
    function fill() { nameField.text = own ? d.name : ""; leftField.text = own ? d.left : ""; rightField.text = own ? d.right : "" }
    onPickChanged: { clubs = false; fill() }
    Component.onCompleted: { Presets.refresh(); if (pick) Scorebug.pick(pick); fill() }

    Card {
        id: list
        x: 10; y: sp.y0; width: 620; height: sp.ht; title: "SCOREBUGS"
        tip: "NEW: your own, from a logo, colours and two texts.\nIMPORT: a file made with EXPORT (.nhlmbug), a score clock of another tool (.swf or .nhl27mod), or a finished picture (.png, 600 x 136, or 1920 x 96 for the full bar; see-through where the score is).\nThe installed game is not changed. Offline only.\nWhile one of your own is in use, the score clock of 3-on-3 looks wrong."
        ListView {
            id: lv; objectName: "scorebugList"
            readonly property var lines: sp.i.rows || []
            onLinesChanged: { var y = contentY; model = lines; forceLayout(); contentY = Math.max(0, Math.min(y, contentHeight - height)) }
            x: 10; y: 10; width: parent.width - 20; height: list.bodyHeight - 86; clip: true; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: ln
                required property var modelData
                width: lv.width; height: 54
                Rectangle { anchors.fill: parent; anchors.bottomMargin: 4; radius: 3; color: ln.modelData.picked ? Qt.alpha(App.header.accent, 0.3) : lma.containsMouse ? "#1F2531" : "#171B24" }
                Rectangle { visible: ln.modelData.picked; width: 4; height: parent.height - 4; color: App.header.accent }
                Txt { id: nm; x: 16; width: parent.width - 32 - (sb.visible ? sb.width + 12 : 0) - (us.visible ? us.width + 12 : 0); y: 14; text: ln.modelData.name; elide: Text.ElideRight; font.pixelSize: 19 }
                Txt { id: sb; visible: text !== ""; anchors.right: us.visible ? us.left : parent.right; anchors.rightMargin: 14; y: 17; text: ln.modelData.sub; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
                Txt { id: us; visible: ln.modelData.on; anchors.right: parent.right; anchors.rightMargin: 14; y: 16; text: "IN USE"; font.pixelSize: 15; color: "#3DDC7A" }
                MouseArea { id: lma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Scorebug.pick(ln.modelData.key) }
                Hint { anchors.fill: parent; tip: nm.truncated ? ln.modelData.name : "" }
            }
        }
        Row {
            x: 14; y: list.bodyHeight - 58; spacing: 10
            Chip { objectName: "scorebugNew"; text: "NEW"; primary: (sp.i.rows || []).length < 2; enabled_: !sp.i.busy; onClicked: Scorebug.new() }
            Chip { objectName: "scorebugImport"; text: "IMPORT"; enabled_: !sp.i.busy; onClicked: dialog.open() }
            Chip { objectName: "scorebugExportAll"; visible: (sp.i.owns || 0) > 1; text: "EXPORT ALL"; enabled_: !sp.i.busy; onClicked: Scorebug.exportFile(true) }
        }
    }
    Card {
        id: one
        x: 640; y: sp.y0; width: 1270; height: sp.ht; title: sp.i.name || " "; note: sp.i.inUse ? "IN USE" : ""
        Image { objectName: "scorebugPreview"; visible: sp.own; x: 23; y: 16; width: 1222; height: 312; cache: false; source: sp.d.picture || "" }
        component Line: Row {
            property string label: ""
            spacing: 12; height: 42
            Txt { width: 150; anchors.verticalCenter: parent.verticalCenter; text: parent.label; font.pixelSize: 17; font.weight: Font.DemiBold; color: "#8D95A6" }
        }
        component Pick: Row {
            id: pk
            property string what: ""
            property var choices: []                     // [[value, label]]
            spacing: 4
            Repeater {
                model: pk.choices
                Chip { required property var modelData; objectName: "scorebug-" + pk.what + "-" + modelData[0]; text: modelData[1]; primary: sp.d[pk.what] === modelData[0]; onClicked: Scorebug.set(pk.what, modelData[0]) }
            }
        }
        Column {
            visible: sp.own && !sp.clubs; x: 20; y: 342; spacing: 7
            Line {
                label: "NAME"
                Field { id: nameField; input.font.capitalization: Font.AllUppercase; objectName: "scorebugName"; width: 340; onTyped: function(t) { Scorebug.set("name", t) } }
                Item { width: 10; height: 1 }
                Pick { visible: !(sp.d.whole && sp.full); what: "place"; choices: [["top", "TOP LEFT"], ["bottom", "BOTTOM LEFT"]].concat(sp.d.whole ? [] : [["full", "FULL BAR"]]) }
                Item { visible: !sp.full; width: 10; height: 1 }
                Pick { visible: !sp.full; what: "layout"; choices: [["rows", "TWO ROWS"], ["line", "ONE LINE"]] }
            }
            Line {
                visible: sp.parts; label: "LOGO"
                Chip { objectName: "scorebugLogo"; text: sp.d.art ? "CHANGE" : "CHOOSE A PICTURE"; primary: !sp.d.art; onClicked: logoDialog.open() }
                Chip { objectName: "scorebugCut"; visible: !!sp.d.art; text: "CUT OUT BACKGROUND"; primary: !!sp.d.cut; onClicked: Scorebug.set("cut", !sp.d.cut) }
                Chip { objectName: "scorebugFrame"; visible: sp.line; text: "BOX"; primary: !!sp.d.frame; onClicked: Scorebug.set("frame", !sp.d.frame) }
            }
            Line {
                visible: sp.parts; label: sp.line ? "BAR" : "STRIP"
                Chip { objectName: "scorebugTop"; visible: !sp.line; width: 74; text: sp.d.top ? "ON" : "OFF"; primary: !!sp.d.top; onClicked: Scorebug.set("top", !sp.d.top) }
                ColourRow { objectName: "scorebugStrip"; visible: sp.line || !!sp.d.top; y: 2; colours: sp.d.strips || []; value: sp.d.strip || ""; onChosen: function(c) { Scorebug.set("strip", c) } }
            }
            Line {
                visible: sp.parts && (sp.full || !sp.line && !!sp.d.top); label: sp.full ? "BAR TEXT" : "STRIP TEXT"
                Field { id: leftField; input.font.capitalization: Font.AllUppercase; objectName: "scorebugLeft"; width: 420; hint: "LEFT"; onTyped: function(t) { Scorebug.set("left", t) } }
                Field { id: rightField; input.font.capitalization: Font.AllUppercase; objectName: "scorebugRight"; width: 420; hint: "RIGHT"; onTyped: function(t) { Scorebug.set("right", t) } }
            }
            Line {
                label: "BOXES"
                ColourRow { objectName: "scorebugBox"; y: 2; colours: sp.d.boxes || []; value: sp.d.box || ""; onChosen: function(c) { Scorebug.set("box", c) } }
                Item { width: 10; height: 1 }
                Pick { what: "solid"; choices: [[100, "SOLID"], [85, "TINTED"], [65, "GLASS"]] }
                Item { width: 10; height: 1 }
                Chip { objectName: "scorebugLight"; visible: sp.line || sp.parts && !!sp.d.art; text: sp.line ? "LIGHT TIME" : "LIGHT LOGO BOX"; primary: !!sp.d.light; onClicked: Scorebug.set("light", !sp.d.light) }
            }
            Line {
                label: "CORNERS"
                Pick { what: "corner"; choices: [[0, "SQUARE"], [5, "SMALL"]].concat(sp.full ? [] : [[14, "ROUND"]]) }
                Item { visible: early.visible || joined.visible; width: 10; height: 1 }
                Chip { id: early; objectName: "scorebugEarly"; visible: !sp.full && (!sp.line || !!sp.d.art); text: sp.line ? "LOGO FIRST" : "TIME FIRST"; primary: !!sp.d.early; onClicked: Scorebug.set("early", !sp.d.early) }
                Chip { objectName: "scorebugShots"; visible: sp.parts && sp.line && !sp.full; text: "SHOTS"; primary: !!sp.d.shots; onClicked: Scorebug.set("shots", !sp.d.shots) }
                Chip { id: joined; objectName: "scorebugJoined"; visible: sp.line; text: "SCORE IN CLUB COLOUR"; primary: !!sp.d.joined; onClicked: Scorebug.set("joined", !sp.d.joined) }
            }
            Line {
                label: "CLUB ROWS"
                Pick { what: "team"; choices: [["full", "FULL COLOUR"], ["fade", "FADE"], ["bar", "BAR"]] }
                Item { width: 10; height: 1 }
                Chip { objectName: "scorebugClubs"; text: "LOGOS"; primary: !!sp.d.clubs; onClicked: Scorebug.set("clubs", !sp.d.clubs) }
                Chip { objectName: "scorebugGold"; text: "GOLD SCORE"; primary: sp.d.score === "gold"; onClicked: Scorebug.set("score", sp.d.score === "gold" ? "white" : "gold") }
            }
        }
        Grid {
            visible: sp.own && sp.clubs; x: 23; y: 346; columns: 8; spacing: 6
            Repeater {
                model: sp.clubs ? sp.i.teams || [] : []
                Rectangle {
                    id: tl
                    required property var modelData
                    objectName: "scorebugClub-" + modelData.club
                    width: 147; height: 78; radius: 3; activeFocusOnTab: true
                    color: modelData.mine ? Qt.alpha(App.header.accent, 0.3) : tma.containsMouse ? "#1F2531" : "#171B24"
                    border.width: activeFocus ? 3 : modelData.mine ? 2 : 0; border.color: activeFocus ? "white" : App.header.accent
                    Keys.onReturnPressed: Scorebug.club(modelData.club)
                    Keys.onSpacePressed: Scorebug.club(modelData.club)
                    Logo { x: 12; y: tl.modelData.other ? 8 : 17; size: 44; source: tl.modelData.logo }
                    Txt { x: 68; y: tl.modelData.other ? 18 : 27; text: tl.modelData.club; font.pixelSize: 20 }
                    Txt { visible: text !== ""; x: 10; y: 54; width: parent.width - 20; elide: Text.ElideRight; text: tl.modelData.other; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
                    MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true; enabled: !sp.i.busy; cursorShape: Qt.PointingHandCursor; onClicked: Scorebug.club(tl.modelData.club) }
                    Hint { anchors.fill: parent; tip: tl.modelData.name + (tl.modelData.other ? "\n" + tl.modelData.other : "") }
                }
            }
        }
        Column {
            visible: !sp.own; x: 20; y: 18; spacing: 14
            Repeater {
                model: sp.i.facts || []
                Row { required property var modelData; spacing: 12
                      Txt { width: 190; text: modelData.label; font.pixelSize: 17; font.weight: Font.DemiBold; color: "#8D95A6" }
                      Txt { width: 1010; text: modelData.value; elide: Text.ElideMiddle; font.pixelSize: 19 } }
            }
        }
        Row {
            x: 20; y: sp.own ? 696 : 210; spacing: 10
            Chip { objectName: "scorebugUse"; readonly property bool can: !!sp.i.can && !sp.i.busy && !sp.i.running
                   text: sp.i.stale ? "USE THE CHANGES" : sp.i.old && sp.i.pick ? "MAKE AGAIN" : "USE"; primary: can; enabled_: can; onClicked: Scorebug.use() }
            Chip { objectName: "scorebugRemove"; visible: !!sp.i.pick; text: "REMOVE"; enabled_: !sp.i.default && !sp.i.busy; onClicked: Scorebug.remove() }
            Chip { objectName: "scorebugClubsOf"; visible: sp.own; text: sp.clubs ? "DONE" : sp.i.clubs ? "CLUBS: " + sp.i.clubs : "CLUBS"; primary: sp.clubs; onClicked: sp.clubs = !sp.clubs
                   Hint { anchors.fill: parent; tip: "The clubs this scorebug belongs to. It shows when one of them plays; the home club's comes first." } }
            Chip { objectName: "scorebugPng"; visible: sp.parts && !(sp.line && !sp.full && sp.d.shots); text: "SAVE AS PNG"; enabled_: !sp.i.busy; onClicked: Scorebug.saveTemplate() }
            Chip { objectName: "scorebugExport"; visible: sp.own; text: "EXPORT"; enabled_: !sp.i.busy; onClicked: Scorebug.exportFile(false) }
            Chip { visible: !!sp.i.saved; text: "SHOW THE FILE"; onClicked: App.openFolder(sp.i.saved) }
            Chip { visible: !!sp.i.folder; text: "GAME FOLDER"; onClicked: App.openFolder(sp.i.folder) }
        }
        Txt { x: 22; y: sp.own ? 746 : 272; width: parent.width - 44; elide: Text.ElideRight; font.pixelSize: 17; font.weight: Font.DemiBold
              text: sp.i.busy || sp.i.msg || (sp.i.old ? "THE GAME WAS UPDATED: MAKE IT AGAIN" : ""); color: sp.i.busy ? "#C6CCD8" : sp.i.msg && sp.i.ok ? "#3DDC5A" : "#FF8A8A" }
        Txt { visible: !!sp.i.folder && !sp.i.told; x: 22; y: sp.own ? 772 : 312; width: parent.width - 44; elide: Text.ElideMiddle; font.pixelSize: 17; font.weight: Font.DemiBold; color: "#FFB547"; text: "CHOOSE THIS GAME IN FACEOFF:  " + sp.i.folder }
        Rectangle {
            id: go; objectName: "scorebugStart"
            x: 20; y: one.bodyHeight - 142; width: 520; height: 78; radius: 4; opacity: sp.i.canStart ? 1 : 0.45; activeFocusOnTab: !!sp.i.canStart
            color: sp.i.canStart ? (gma.containsMouse ? "white" : "#EDEDED") : "#2A303D"; border.color: activeFocus ? App.header.accent : "transparent"; border.width: 3
            Keys.onReturnPressed: Presets.start()
            Keys.onSpacePressed: Presets.start()
            Big { anchors.centerIn: parent; text: "START NHL 27"; font.pixelSize: 32; color: sp.i.canStart ? "#111" : "white" }
            MouseArea { id: gma; anchors.fill: parent; hoverEnabled: true; enabled: !!sp.i.canStart; cursorShape: Qt.PointingHandCursor; onClicked: Presets.start() }
        }
        Txt { x: 22; y: one.bodyHeight - 50; width: parent.width - 44; elide: Text.ElideRight; font.pixelSize: 17; font.weight: Font.DemiBold; text: sp.i.startText || ""; color: sp.i.startBad ? "#FF8A8A" : sp.i.canStart ? "#3DDC7A" : "#FFB547" }
    }
    OfflineAsk {}
    FileDialog { id: dialog; title: "Choose a scorebug"; nameFilters: ["Scorebugs (*.nhlmbug *.swf *.nhl27mod *.png)", "All files (*)"]; onAccepted: Scorebug.importFile(selectedFile.toString()) }
    FileDialog { id: logoDialog; title: "Choose a logo"; nameFilters: ["Pictures (*.png *.jpg *.jpeg *.svg)", "All files (*)"]; onAccepted: Scorebug.logo(selectedFile.toString()) }
}
