import QtQuick
import Nhl27

// MODS mode: the preset editor. Left the areas of the game's settings, in the middle the settings, right the preset being made.
Item {
    id: tp
    readonly property var i: Tuning.info || ({})
    readonly property var d: Tuning.draft || ({})
    readonly property real h: 760 + win.extra
    readonly property bool ready: tp.i.state === "ready"
    function focusSearch() { search.forceActiveFocus(); search.selectAll() }
    Component.onCompleted: Tuning.load()
    Shortcut { sequence: "/"; enabled: !tp.d.ask; onActivated: tp.focusSearch() }
    Shortcut { sequence: "Ctrl+S"; enabled: !tp.d.ask; onActivated: Tuning.save() }
    Connections { target: Tuning; function onSaved() { win.go("presets") } }

    component Field: Rectangle {
        id: f
        property string hint: ""
        property string what: ""
        property alias most: fi.maximumLength
        height: 42; radius: 3; color: fi.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"; border.color: fi.activeFocus ? "white" : "#30FFFFFF"
        Txt { x: 12; width: parent.width - 24; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; visible: fi.text === ""; text: f.hint; color: "#80FFFFFF"; font.pixelSize: 17 }
        TextInput { id: fi; objectName: "draft-" + f.what; x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter; clip: true; activeFocusOnTab: true
                    text: tp.d[f.what] || ""; color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 19; selectionColor: "#EDEDED"; selectedTextColor: "#111"
                    onTextEdited: Tuning.setText(f.what, text) }
    }

    // ------------------------------------------------------------ areas
    Panel {
        x: 96; y: 200; width: 320; height: tp.h
        Hdr { x: 20; y: 22; text: "AREAS" }
        ListView {
            id: areas
            x: 8; y: 56; width: parent.width - 16; height: parent.height - 68 - (more.visible ? 52 : 0); clip: true; model: tp.i.areas || []; boundsBehavior: Flickable.StopAtBounds
            property real keep: 0
            onModelChanged: contentY = Math.max(0, Math.min(keep, contentHeight - height))
            onMovementEnded: keep = contentY
            delegate: Rectangle {
                id: ar
                required property var modelData
                readonly property bool on: modelData.key === (tp.i.area || "")
                objectName: "area-" + modelData.key
                width: areas.width; height: 38; radius: 3; color: on ? "#EDEDED" : ama.containsMouse ? "#1AFFFFFF" : "transparent"
                Txt { x: ar.modelData.sub ? 28 : 12; width: 222 - x; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: ar.modelData.label; font.pixelSize: 17; color: ar.on ? "#111" : ar.modelData.sub ? "#C6CBD6" : "white" }
                Txt { anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; text: ar.modelData.count; font.pixelSize: 16; color: ar.on ? "#444" : "#8D95A6" }
                MouseArea { id: ama; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { areas.keep = areas.contentY; Tuning.setArea(ar.modelData.key) } }
            }
        }
        Item {
            id: more
            objectName: "tuningMore"
            visible: tp.ready && !!tp.i.wide && tp.i.sides > 0
            x: 20; y: parent.height - 50; width: parent.width - 40; height: 38
            activeFocusOnTab: visible
            Keys.onSpacePressed: Tuning.toggleMore()
            Rectangle { y: 7; width: 24; height: 24; radius: 3; color: tp.i.more ? "#3DDC7A" : "#1AFFFFFF"; border.color: more.activeFocus ? "white" : "#50FFFFFF"
                        Txt { anchors.centerIn: parent; visible: !!tp.i.more; text: "✓"; color: "#0A2014"; font.pixelSize: 17 } }
            Txt { x: 36; width: 170; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: "NOT MATCH PLAY"; font.pixelSize: 17; color: "#C6CBD6" }
            Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: tp.i.sides || 0; font.pixelSize: 16; color: "#8D95A6" }
            MouseArea { id: mmo; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Tuning.toggleMore() }
            Tip { visible: mmo.containsMouse; text: "Also list coach feedback, menus, replays, cameras and online settings. They change little or nothing in how a match plays." }
        }
    }

    // ------------------------------------------------------------ settings
    Panel {
        x: 432; y: 200; width: 900; height: tp.h
        Rectangle {
            x: 20; y: 16; width: 560; height: 42; radius: 3; color: search.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"; border.color: search.activeFocus ? "white" : "#30FFFFFF"
            Txt { x: 12; anchors.verticalCenter: parent.verticalCenter; visible: search.text === ""; text: "⌕  SEARCH ALL SETTINGS"; color: "#99FFFFFF"; font.pixelSize: 17 }
            TextInput { id: search; objectName: "tuningSearch"; x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter; clip: true; activeFocusOnTab: true; maximumLength: 80
                        text: tp.i.query || ""; color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 19; selectionColor: "#EDEDED"; selectedTextColor: "#111"
                        onTextEdited: wait.restart()
                        Timer { id: wait; interval: 160; onTriggered: Tuning.search(search.text) } }
        }
        Row { anchors.right: parent.right; anchors.rightMargin: 24; y: 26; spacing: 8
              Txt { text: tp.ready ? tp.i.shown + (tp.i.shown === 1 ? " SETTING" : " SETTINGS") : ""; color: "#A9B0BF"; font.pixelSize: 18 }
              Info { anchors.verticalCenter: parent.verticalCenter; tip: "BASICS are the settings most people look for. ALL SETTINGS lists everything in your game that can be changed. Hover over a name to see what it changes. Try a preset in the game before you share it." } }
        Small { x: 530; y: 72; width: 90; horizontalAlignment: Text.AlignRight; text: "NORMAL" }
        Small { x: 640; y: 72; text: "NEW" }
        ListView {
            id: list
            y: 94; width: parent.width; height: parent.height - 106; clip: true; model: Tuning.model; boundsBehavior: Flickable.StopAtBounds; reuseItems: false; cacheBuffer: 200
            delegate: Item {
                id: row
                required property string s_name
                required property string s_label
                required property string s_area
                required property string s_kind
                required property string s_normal
                required property string s_range
                required property string s_value
                required property string s_error
                required property bool s_fav
                required property string s_tip
                required property int index
                width: list.width; height: 60
                Rectangle { x: 12; y: 2; width: parent.width - 24; height: 56; radius: 3; color: row.s_value !== "" ? "#1EFFFFFF" : "#0AFFFFFF"; border.color: row.s_error !== "" ? "#FF5A5A" : row.s_value !== "" ? "#603DDC7A" : "transparent" }
                Txt { objectName: "fav-" + row.s_name; x: 24; y: 15; text: "★"; font.pixelSize: 24; color: row.s_fav ? "#FFB547" : "#3A4152"
                      MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: Tuning.toggleFavourite(row.s_name) } }
                Txt { x: 62; y: 8; width: 450; elide: Text.ElideRight; text: row.s_label; font.pixelSize: 20 }
                Small { x: 62; y: 35; width: 450; elide: Text.ElideRight; text: row.s_error !== "" ? row.s_error : row.s_area; color: row.s_error !== "" ? "#FF8A8A" : "#8D95A6" }
                MouseArea { id: rma; x: 62; width: 450; height: parent.height; hoverEnabled: true }
                Tip { visible: rma.containsMouse; text: row.s_tip }
                Txt { x: 530; y: 18; width: 90; horizontalAlignment: Text.AlignRight; elide: Text.ElideRight; text: row.s_normal; color: "#A9B0BF" }
                Rectangle {
                    visible: row.s_kind !== "bool"; x: 640; y: 11; width: 110; height: 38; radius: 3; color: vi.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"; border.color: row.s_error !== "" ? "#FF5A5A" : vi.activeFocus ? "white" : "#30FFFFFF"
                    TextInput { id: vi; objectName: "value-" + row.s_name; x: 10; width: parent.width - 20; anchors.verticalCenter: parent.verticalCenter; clip: true; maximumLength: 24; activeFocusOnTab: parent.visible
                                text: row.s_value; color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 20; selectionColor: "#EDEDED"; selectedTextColor: "#111"
                                onActiveFocusChanged: if (activeFocus) list.positionViewAtIndex(row.index, ListView.Contain)
                                onTextEdited: Tuning.setValue(row.s_name, text) }
                }
                Chip { objectName: "flip-" + row.s_name; visible: row.s_kind === "bool"; x: 640; y: 11; width: 110; height: 38; fontSize: 18; text: row.s_value || row.s_normal; primary: row.s_value !== ""; onClicked: Tuning.flip(row.s_name) }
                Small { x: 762; y: 22; width: 118; elide: Text.ElideRight; text: row.s_range; font.pixelSize: 15; color: "#8D95A6" }
            }
        }
        Txt { anchors.centerIn: parent; visible: !tp.ready || tp.i.shown === 0; width: 700; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; font.pixelSize: 24
              text: tp.i.state === "error" ? tp.i.error : !tp.ready ? "READING THE GAME…" : "NOTHING FOUND"; color: tp.i.state === "error" ? "#FF8A8A" : "#A9B0BF" }
    }

    // ------------------------------------------------------------ the preset
    Panel {
        x: 1348; y: 200; width: 548; height: tp.h
        Hdr { x: 24; y: 22; text: tp.d.editing ? "EDIT PRESET" : "NEW PRESET" }
        Chip { objectName: "draftNew"; anchors.right: parent.right; anchors.rightMargin: 20; y: 12; height: 34; fontSize: 15; text: "START OVER"; onClicked: Tuning.new() }
        Field { x: 24; y: 62; width: 500; what: "name"; hint: "PRESET NAME"; most: 60 }
        Field { x: 24; y: 112; width: 380; what: "author"; hint: "AUTHOR (SHOWN TO OTHERS)"; most: 40 }
        Field { x: 412; y: 112; width: 112; what: "mod_version"; hint: "VERSION"; most: 20 }
        Field { x: 24; y: 162; width: 500; what: "description"; hint: "DESCRIPTION"; most: 400 }
        Rectangle {
            id: tb
            objectName: "draftTested"
            x: 24; y: 220; width: 26; height: 26; radius: 3; color: tp.d.tested ? "#3DDC7A" : "#1AFFFFFF"; border.color: activeFocus ? "white" : "#50FFFFFF"; activeFocusOnTab: true
            Keys.onSpacePressed: Tuning.toggleTested()
            Txt { anchors.centerIn: parent; visible: !!tp.d.tested; text: "✓"; color: "#0A2014" }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Tuning.toggleTested() }
        }
        Row { x: 62; y: 221; spacing: 8
              Txt { text: "TESTED IN THE GAME" }
              Info { anchors.verticalCenter: parent.verticalCenter; tip: "Tick this after you have played with these values. It clears itself when you change a value or the game has a new version." } }
        Hdr { x: 24; y: 268; text: "CHANGED VALUES · " + (tp.d.rows || []).length }
        ListView {
            id: mine
            x: 24; y: 296; width: 500; height: parent.height - 296 - 118; clip: true; model: tp.d.rows || []; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: mr
                required property var modelData
                width: mine.width; height: 44
                Rectangle { y: 43; width: parent.width; height: 1; color: "#2B3240" }
                Txt { y: 10; width: 250; elide: Text.ElideRight; text: mr.modelData.label; font.pixelSize: 18; color: mr.modelData.error ? "#FF8A8A" : "#C6CBD6" }
                MouseArea { id: mma; width: 250; height: parent.height; hoverEnabled: true }
                Tip { visible: mma.containsMouse; text: mr.modelData.label + "\n" + mr.modelData.tip + (mr.modelData.error ? "\n" + mr.modelData.error : "") }
                Txt { x: 256; y: 10; width: 100; elide: Text.ElideRight; horizontalAlignment: Text.AlignRight; visible: mr.modelData.was !== ""; text: mr.modelData.was + "  →"; font.pixelSize: 18; color: "#8D95A6" }
                Txt { x: 364; y: 10; width: 92; elide: Text.ElideRight; text: mr.modelData.to; font.pixelSize: 18 }
                Chip { objectName: "drop-" + mr.modelData.name; anchors.right: parent.right; y: 7; width: 32; height: 30; fontSize: 15; text: "✕"; onClicked: Tuning.setValue(mr.modelData.name, "") }
            }
        }
        Txt { x: 24; y: parent.height - 104; width: 500; elide: Text.ElideRight; text: tp.d.problem || ""; font.pixelSize: 17; color: "#FFB547" }
        Chip { objectName: "draftSave"; x: 24; y: parent.height - 70; width: 500; height: 48; fontSize: 20; text: "SAVE PRESET"; primary: true; enabled_: !!tp.d.canSave; onClicked: Tuning.save() }
    }

    Rectangle {
        objectName: "overlay"
        visible: !!tp.d.ask
        x: 31; width: 1920; height: win.stageH; color: "#B8000000"
        MouseArea { anchors.fill: parent }
        Panel {
            x: 560; width: 800; height: 210; y: (win.stageH - height) / 2; color: "#F2141216"; border.color: "#40FFFFFF"
            Big { x: 40; y: 32; font.pixelSize: 30; text: "DISCARD YOUR CHANGES?" }
            Txt { x: 40; y: 88; width: 720; elide: Text.ElideRight; color: "#A9B0BF"; text: (tp.d.name || "UNNAMED PRESET").toUpperCase() + "  ·  " + (tp.d.rows || []).length + " VALUES NOT SAVED" }
            Row { anchors.right: parent.right; anchors.rightMargin: 40; y: 142; spacing: 12
                  Chip { objectName: "askKeep"; text: "KEEP EDITING"; onClicked: Tuning.discard(false) }
                  Chip { objectName: "askDiscard"; text: "DISCARD"; primary: true; onClicked: Tuning.discard(true) } }
        }
    }
}
