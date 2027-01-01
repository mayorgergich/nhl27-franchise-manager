import QtQuick
import QtQuick.Controls.Basic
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

    component Bar: ScrollBar { policy: size < 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff; width: 8; padding: 2
                               contentItem: Rectangle { radius: 2; color: parent.pressed ? "#A9B0BF" : "#4A5266" } }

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
            ScrollBar.vertical: Bar {}
            delegate: Rectangle {
                id: ar
                required property var modelData
                readonly property bool on: modelData.key === (tp.i.area || "")
                objectName: "area-" + modelData.key
                width: areas.width - 10; height: 38; radius: 3; color: on ? "#EDEDED" : ama.containsMouse ? "#1AFFFFFF" : "transparent"
                Txt { x: ar.modelData.sub ? 28 : 12; width: 218 - x; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: ar.modelData.label; font.pixelSize: 17; color: ar.on ? "#111" : ar.modelData.sub ? "#C6CBD6" : "white" }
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
        Small { x: 436; y: 72; width: 76; horizontalAlignment: Text.AlignRight; text: "NORMAL" }
        Small { x: 532; y: 72; text: "LESS" }
        Small { x: 532; y: 72; width: 196; horizontalAlignment: Text.AlignRight; text: "MORE" }
        Small { x: 748; y: 72; text: "NEW" }
        ListView {
            id: list
            y: 94; width: parent.width; height: parent.height - 106; clip: true; model: Tuning.model; boundsBehavior: Flickable.StopAtBounds; reuseItems: false; cacheBuffer: 200
            ScrollBar.vertical: Bar {}
            delegate: Item {
                id: row
                required property string s_name
                required property string s_label
                required property string s_hint
                required property string s_least
                required property string s_most
                required property real s_spot
                required property real s_mid
                required property string s_kind
                required property string s_normal
                required property string s_value
                required property string s_error
                required property bool s_fav
                required property string s_tip
                required property int index
                width: list.width; height: 60
                Rectangle { x: 12; y: 2; width: parent.width - 24; height: 56; radius: 3; color: row.s_value !== "" ? "#1EFFFFFF" : "#0AFFFFFF"; border.color: row.s_error !== "" ? "#FF5A5A" : row.s_value !== "" ? "#603DDC7A" : "transparent" }
                Txt { objectName: "fav-" + row.s_name; x: 24; y: 15; text: "★"; font.pixelSize: 24; color: row.s_fav ? "#FFB547" : "#3A4152"
                      MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: Tuning.toggleFavourite(row.s_name) } }
                Txt { x: 62; y: 8; width: 366; elide: Text.ElideRight; text: row.s_label; font.pixelSize: 20 }
                Small { x: 62; y: 35; width: 366; elide: Text.ElideRight; text: row.s_error !== "" ? row.s_error : row.s_hint; color: row.s_error !== "" ? "#FF8A8A" : "#8D95A6" }
                MouseArea { id: rma; x: 62; width: 366; height: parent.height; hoverEnabled: true }
                Tip { visible: rma.containsMouse; text: row.s_tip }
                Txt { x: 436; y: 18; width: 76; horizontalAlignment: Text.AlignRight; elide: Text.ElideRight; text: row.s_normal; color: "#A9B0BF" }
                Rectangle {
                    visible: row.s_kind !== "bool"; x: 744; y: 11; width: 92; height: 38; radius: 3; color: vi.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"; border.color: row.s_error !== "" ? "#FF5A5A" : vi.activeFocus ? "white" : "#30FFFFFF"
                    TextInput { id: vi; objectName: "value-" + row.s_name; x: 10; width: parent.width - 20; anchors.verticalCenter: parent.verticalCenter; clip: true; maximumLength: 24; activeFocusOnTab: parent.visible
                                text: sl.moved >= 0 ? sl.say : row.s_value; color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 20; selectionColor: "#EDEDED"; selectedTextColor: "#111"
                                onActiveFocusChanged: if (activeFocus) list.positionViewAtIndex(row.index, ListView.Contain); else Tuning.settle(row.s_name)
                                Keys.onUpPressed: Tuning.nudge(row.s_name, 1)
                                Keys.onDownPressed: Tuning.nudge(row.s_name, -1)
                                Keys.onReturnPressed: nextItemInFocusChain().forceActiveFocus()
                                onTextEdited: Tuning.setValue(row.s_name, text) }
                }
                Item {                       // less - the game's own value in the middle - more
                    id: sl
                    objectName: "slide-" + row.s_name
                    visible: row.s_mid >= 0; x: 524; y: 8; width: 212; height: 44
                    property real moved: -1
                    readonly property real t: moved >= 0 ? moved : row.s_spot
                    readonly property bool set: moved >= 0 ? sl.say !== row.s_normal : row.s_value !== ""
                    readonly property string say: moved >= 0 ? Tuning.at(row.s_name, moved) : ""
                    function place(x) { return Math.max(0, Math.min(1, (x - 8) / 196)) }
                    Rectangle { x: 8; y: 14; width: 196; height: 4; radius: 2; color: "#2B3240" }
                    Rectangle { x: 8 + 196 * Math.min(sl.t, row.s_mid); y: 14; width: 196 * Math.abs(sl.t - row.s_mid); height: 4; color: "#3DDC7A" }
                    Rectangle { x: 7 + 196 * row.s_mid; y: 9; width: 2; height: 14; color: "#8D95A6" }
                    Rectangle { x: 196 * sl.t; y: 8; width: 16; height: 16; radius: 8; color: sl.set ? "white" : "#8D95A6" }
                    Small { x: 8; y: 27; text: row.s_least; font.pixelSize: 13; color: "#8D95A6" }
                    Small { x: 8; y: 27; width: 196; horizontalAlignment: Text.AlignRight; text: row.s_most; font.pixelSize: 13; color: "#8D95A6" }
                    MouseArea { width: 212; height: 32; cursorShape: Qt.PointingHandCursor; preventStealing: true
                                onPressed: function(e) { sl.moved = sl.place(e.x) }
                                onPositionChanged: function(e) { if (pressed) sl.moved = sl.place(e.x) }
                                onCanceled: sl.moved = -1
                                onReleased: { var t = sl.moved; sl.moved = -1; Tuning.slide(row.s_name, t) } }
                }
                Rectangle {                  // ON | OFF
                    id: fl
                    objectName: "flip-" + row.s_name
                    visible: row.s_kind === "bool"; x: 532; y: 11; width: 196; height: 38; radius: 3; color: "#1AFFFFFF"; border.color: activeFocus ? "white" : "#30FFFFFF"; activeFocusOnTab: visible
                    readonly property string now: row.s_value || row.s_normal
                    Keys.onSpacePressed: Tuning.flip(row.s_name)
                    Repeater { model: ["OFF", "ON"]
                        Rectangle { required property string modelData; required property int index
                            x: 3 + 95 * index; y: 3; width: 95; height: 32; radius: 2; color: fl.now !== modelData ? "transparent" : row.s_value !== "" ? "#EDEDED" : "#40FFFFFF"
                            Txt { anchors.centerIn: parent; text: parent.modelData; font.pixelSize: 17; color: fl.now !== parent.modelData ? "#8D95A6" : row.s_value !== "" ? "#111" : "white" } } }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Tuning.flip(row.s_name) }
                }
                Txt { objectName: "reset-" + row.s_name; visible: row.s_value !== ""; x: 850; y: 17; text: "↺"; font.pixelSize: 22; color: rsm.containsMouse ? "white" : "#A9B0BF"
                      MouseArea { id: rsm; anchors.fill: parent; anchors.margins: -8; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Tuning.reset(row.s_name) }
                      Tip { visible: rsm.containsMouse; text: "Back to the game's own value" } }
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
            x: 24; y: 296; width: 508; height: parent.height - 296 - 118; clip: true; model: tp.d.rows || []; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: Bar {}
            delegate: Item {
                id: mr
                required property var modelData
                width: 496; height: 44
                Rectangle { y: 43; width: parent.width; height: 1; color: "#2B3240" }
                Txt { y: 10; width: 222; elide: Text.ElideRight; text: mr.modelData.label; font.pixelSize: 18; color: mr.modelData.error ? "#FF8A8A" : "#C6CBD6" }
                MouseArea { id: mma; width: 222; height: parent.height; hoverEnabled: true }
                Tip { visible: mma.containsMouse; text: mr.modelData.label + "\n" + mr.modelData.tip + (mr.modelData.error ? "\n" + mr.modelData.error : "") }
                Txt { x: 226; y: 10; width: 90; elide: Text.ElideRight; horizontalAlignment: Text.AlignRight; visible: mr.modelData.was !== ""; text: mr.modelData.was + "  →"; font.pixelSize: 18; color: "#8D95A6" }
                Txt { x: 324; y: 10; width: 70; elide: Text.ElideRight; text: mr.modelData.to; font.pixelSize: 18 }
                Txt { x: 396; y: 11; width: 62; horizontalAlignment: Text.AlignRight; elide: Text.ElideRight; text: mr.modelData.by; font.pixelSize: 16; color: "#3DDC7A" }
                Chip { objectName: "drop-" + mr.modelData.name; anchors.right: parent.right; y: 7; width: 32; height: 30; fontSize: 15; text: "✕"; onClicked: Tuning.reset(mr.modelData.name) }
            }
        }
        Txt { x: 24; y: parent.height - 104; width: 500; elide: Text.ElideRight; text: tp.d.problem || ""; font.pixelSize: 17; color: "#FFB547" }
        Chip { objectName: "draftSave"; x: 24; y: parent.height - 70; width: tp.d.on ? 500 : 150; height: 48; fontSize: 20; text: "SAVE"; primary: !!tp.d.on; enabled_: !!tp.d.canSave; onClicked: Tuning.save() }
        Chip { objectName: "draftSaveOn"; visible: !tp.d.on; x: 184; y: parent.height - 70; width: 340; height: 48; fontSize: 20; text: "SAVE AND SWITCH ON"; primary: true; enabled_: !!tp.d.canOn; onClicked: Tuning.saveOn() }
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
