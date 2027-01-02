import QtQuick
import Nhl27
// The top menu: brand + mode, the named menus with their pages, the club, and the buttons.
// Hovering a menu lists its pages, a click opens the one last used. `open` = the key of the open list.
Item {
    id: tb
    property string open: ""
    readonly property var cur: { for (var i = 0; i < win.nav.length; i++) if (win.nav[i].key === open) return win.nav[i]; return null }
    readonly property bool ready: App.header.ready && win.page !== "picker"
    readonly property bool closed: App.header.game === "closed"
    readonly property color accent: win.bp && BeAPro.info.accent ? BeAPro.info.accent : App.header.accent
    width: 1920; height: 64
    function close() { open = "" }
    function menuX(key) { for (var i = 0; i < menus.count; i++) if (menus.itemAt(i) && menus.itemAt(i).modelData.key === key) return 246 + menus.itemAt(i).x + 6; return 246 }
    Timer { id: closer; interval: 260; onTriggered: if (!dropHover.hovered && !barHover.hovered) tb.close() }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient { GradientStop { position: 0; color: "#10131A" } GradientStop { position: 1; color: "#0A0C11" } }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#232936" }
        HoverHandler { id: barHover; onHoveredChanged: if (!hovered) closer.restart() }
    }

    // ------------------------------------------------------------ brand = the mode menu
    component Chevron: Text { text: "▾"; color: "#5D6577"; font.family: "Barlow Condensed"; font.pixelSize: 15 }
    Item {
        id: brand
        width: 236; height: 63
        Rectangle { anchors.fill: parent; color: "#171B24"; visible: tb.open === "mode" || bma.containsMouse }
        Text { id: nm; x: 22; anchors.verticalCenter: parent.verticalCenter; textFormat: Text.StyledText; color: "white"
               text: "NHL<font color=\"" + String(tb.accent) + "\">27</font>"
               font.family: "Archivo W118"; font.weight: Font.ExtraBold; font.pixelSize: 22 }
        Txt { x: 23; y: 43; text: Updates.small; font.pixelSize: 13; font.weight: Font.DemiBold; color: "#8D95A6" }
        Txt { id: md; x: nm.x + nm.implicitWidth + 10; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15; color: "#A9B0BF"
              text: win.fr ? "FRANCHISE" : win.bp ? "BE A PRO" : win.mus ? "MUSIC" : win.mods ? "MODS" : "ROSTERS" }
        Chevron { x: md.x + md.implicitWidth + 7; anchors.verticalCenter: parent.verticalCenter }
        Rectangle { visible: Updates.known; x: md.x + md.implicitWidth - 1; y: 17; width: 8; height: 8; radius: 4; color: "#3DDC7A" }      // a newer version was found
        Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: "#232936" }
        MouseArea { id: bma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: tb.open = tb.open === "mode" ? "" : "mode" }
    }

    // ------------------------------------------------------------ the menus
    Row {
        x: 246; height: 63; visible: win.page !== "picker"
        Repeater {
            id: menus
            model: win.nav
            Item {
                id: mi
                required property var modelData
                readonly property bool on: win.groupOf(win.page) === modelData.key
                readonly property bool lit: on || mma.containsMouse || tb.open === modelData.key
                readonly property bool drops: modelData.tabs.length > 1
                width: ml.implicitWidth + (drops ? 20 : 0) + 38; height: 63
                Txt { id: ml; x: 19; anchors.verticalCenter: parent.verticalCenter; text: mi.modelData.label; font.pixelSize: 20
                      font.weight: Font.DemiBold; color: mi.lit ? "white" : "#A9B0BF" }
                Chevron { visible: mi.drops; x: ml.x + ml.implicitWidth + 7; anchors.verticalCenter: parent.verticalCenter }
                Rectangle { visible: mi.on; x: 14; width: parent.width - 28; height: 4; anchors.bottom: parent.bottom; color: tb.accent }
                Rectangle {      // pending changes wait under TOOLS, new roster alerts under TEAM
                    visible: (mi.modelData.key === "tools" && App.header.pendingRatings > 0) || (mi.modelData.key === "team" && (Roster.info.newCount || 0) > 0)
                    x: ml.x + ml.implicitWidth - 1; y: 17; width: 8; height: 8; radius: 4
                    color: mi.modelData.key === "tools" ? "#3DDC7A" : tb.accent
                }
                MouseArea {
                    id: mma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onPositionChanged: tb.open = mi.drops ? mi.modelData.key : ""      // a pointer that merely rests here opens nothing
                    onClicked: { tb.close(); win.openGroup(mi.modelData) }
                }
            }
        }
    }

    // ------------------------------------------------------------ right side
    Row {
        id: right
        anchors.right: parent.right; anchors.rightMargin: 20; height: 63; spacing: 10
        Item {                                   // the club and the date; hovering shows the franchise
            id: club
            visible: win.fr && tb.ready; width: cl.width + 62 + 24; height: 63
            Rectangle { anchors.fill: parent; color: "#171B24"; visible: tb.open === "club" || cma.containsMouse }
            Rectangle { width: 1; height: parent.height; color: "#232936" }
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: "#232936" }
            Logo { x: 14; anchors.verticalCenter: parent.verticalCenter; size: 42; source: App.header.logo || "" }
            Column {
                id: cl; x: 66; anchors.verticalCenter: parent.verticalCenter
                Txt { text: App.header.date; font.pixelSize: 20; font.weight: Font.DemiBold }
                Row {
                    spacing: 6
                    Rectangle { visible: !tb.closed; width: 8; height: 8; radius: 4; color: "#FF9A00"; anchors.verticalCenter: parent.verticalCenter }
                    Txt { font.pixelSize: 14; font.weight: Font.DemiBold; color: tb.closed && App.header.busy === "" ? "#8D95A6" : "#FFB547"
                          text: App.header.busy !== "" ? App.header.busy + "…" : tb.closed ? (Home.info.season || "") + " SEASON" : "NHL 27 IS RUNNING" }
                }
            }
            MouseArea { id: cma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onPositionChanged: tb.open = "club"; onClicked: tb.open = "club" }
        }
        TopBtn { visible: win.fr && tb.ready; anchors.verticalCenter: parent.verticalCenter   // GAME VIEW <-> TRUE VALUES (Ctrl+G)
                 text: View.game ? "GAME VIEW" : "TRUE VALUES"; onClicked: View.toggle() }
        TopBtn { visible: win.fr && tb.ready; anchors.verticalCenter: parent.verticalCenter
                 text: "ALERTS"; count: Home.alerts.length; onClicked: win.go("roster") }
        Item {                                   // Be a Pro: the pro's club, the save's date
            visible: win.bp && !!BeAPro.info.ready; width: bcl.width + 62 + 20; height: 63
            Rectangle { width: 1; height: parent.height; color: "#232936" }
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: "#232936" }
            Logo { x: 14; anchors.verticalCenter: parent.verticalCenter; size: 42; source: BeAPro.info.logo || "" }
            Column {
                id: bcl; x: 64; anchors.verticalCenter: parent.verticalCenter
                Txt { text: BeAPro.info.day || ""; font.pixelSize: 20; font.weight: Font.DemiBold }
                Txt { text: "●  " + (ProEdit.info.blocked === "NHL 27 is running" ? "NHL 27 RUNNING" : ProEdit.info.blocked ? "READ ONLY" : "READY TO EDIT") + ((BeAPro.info.slots || []).length > 1 ? "" : "  ·  " + (BeAPro.info.title || "").toUpperCase()); color: ProEdit.info.blocked ? "#FFB547" : "#3DDC7A"; font.pixelSize: 14; font.weight: Font.DemiBold }
            }
        }
        Drop { visible: win.bp && (BeAPro.info.slots || []).length > 1; anchors.verticalCenter: parent.verticalCenter      // which Be a Pro save
               width: 300; label: "SAVE"; value: BeAPro.info.slotLabel || ""; options: BeAPro.info.slots || []; onPicked: function(v) { BeAPro.setSlot(v) } }
        Txt { visible: !win.fr && !win.bp && !win.mods; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 16; rightPadding: 6
              text: tb.closed ? "●  SAFE TO SAVE ROSTERS" : "●  SAVE AFTER YOU QUIT NHL 27"; color: tb.closed ? "#3DDC7A" : "#FFB547" }
        Row { visible: win.mus; anchors.verticalCenter: parent.verticalCenter; spacing: 12; rightPadding: 6       // MUSIC: what is heard in the game now
              Rectangle { width: 10; height: 10; radius: 5; anchors.verticalCenter: parent.verticalCenter; color: Music.info.connected ? "#3DDC7A" : "#6C7486" }
              Column { anchors.verticalCenter: parent.verticalCenter
                       Txt { objectName: "musicNow"; width: Math.min(implicitWidth, 560); elide: Text.ElideRight; text: Music.info.title || ""; font.pixelSize: 18; font.weight: Font.DemiBold; color: Music.info.connected ? "white" : "#A9B0BF" }
                       Txt { visible: text !== ""; text: Music.info.sub || ""; font.pixelSize: 14; font.weight: Font.DemiBold; color: Music.info.mine ? "#3DDC7A" : "#8D95A6" } } }
        TopBtn { readonly property bool fresh: win.bp ? !!BeAPro.info.diskChanged : win.fr && !!App.header.diskChanged    // the game has saved since the load
                 visible: win.fr ? (App.header.ready || win.page === "picker") : !win.mus && win.page !== "jerseys"; anchors.verticalCenter: parent.verticalCenter
                 text: fresh ? "NEW SAVE · REFRESH" : "REFRESH"; primary: fresh
                 onClicked: win.fr ? win.refreshSaves() : win.bp ? BeAPro.refresh() : win.mods ? Presets.refresh() : Rosters.refresh() }
        TopBtn { visible: win.fr && tb.ready; anchors.verticalCenter: parent.verticalCenter; primary: App.header.canApply; warn: App.header.conflicts > 0
                 text: App.header.conflicts > 0 ? "CHECK · " + App.header.conflicts : "APPLY · " + App.header.pendingRatings
                 onClicked: { win.go("review"); if (App.header.canApply) App.prepareApply() } }
    }

    // ------------------------------------------------------------ the open list
    Rectangle {
        id: drop
        objectName: "overlay"
        visible: tb.open !== "" && (tb.open === "mode" || tb.open === "club" || !!tb.cur)
        x: tb.open === "club" ? Math.min(1920 - width - 10, right.x + club.x) : tb.open === "mode" ? 0 : tb.menuX(tb.open)
        y: 63; radius: 4; color: "#11141B"; border.color: "#394153"
        width: tb.open === "club" ? 470 : tb.open === "mode" ? 236 : 292
        height: (tb.open === "club" ? clubCol.height + 34 : (tb.open === "mode" ? Updates.known ? 8 : 7 : tb.cur ? tb.cur.tabs.filter(win.tabShown).length : 0) * 42 + 12 + (tb.open === "mode" ? 11 : 0))
        HoverHandler { id: dropHover; onHoveredChanged: if (!hovered) closer.restart() }
        MouseArea { anchors.fill: parent }       // clicks between the rows stay here
        component Line: Item {
            id: ln
            property string label; property string hint: ""; property bool on: false; property bool stay: false
            signal clicked()
            width: drop.width; height: 42
            Rectangle { anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 6; radius: 3; color: lma.containsMouse ? "#28303F" : "transparent" }
            Rectangle { visible: ln.on; x: 6; y: 8; width: 4; height: 26; color: tb.accent }
            Txt { x: 22; anchors.verticalCenter: parent.verticalCenter; text: ln.label; font.pixelSize: 19; font.weight: Font.DemiBold; color: ln.on || lma.containsMouse ? "white" : "#C6CBD6" }
            Txt { anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter; text: ln.hint; font.pixelSize: 13; color: "#6C7486" }
            MouseArea { id: lma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { ln.clicked(); if (!ln.stay) tb.close() } }      // close last: closing destroys this line
        }
        Column {
            y: 6; visible: tb.open !== "club"
            Repeater {
                model: tb.open === "mode" || !tb.cur ? [] : tb.cur.tabs.filter(win.tabShown)
                Line { required property var modelData; label: modelData.label; hint: modelData.hint || ""; on: win.tabOn(modelData); onClicked: win.openTab(modelData) }
            }
            Repeater {
                model: tb.open === "mode" ? [["franchise", "FRANCHISE"], ["rosters", "ROSTERS"], ["beapro", "BE A PRO"], ["mods", "MODS"], ["music", "MUSIC"]] : []
                Line { required property var modelData; label: modelData[1]; on: win.mode === modelData[0]; onClicked: win.setMode(modelData[0]) }
            }
            Item { visible: tb.open === "mode"; width: 236; height: 11; Rectangle { x: 22; y: 5; width: 192; height: 1; color: "#394153" } }
            Line { visible: tb.open === "mode"; width: 236; stay: true; on: Updates.known
                   label: Updates.label; hint: Updates.state === "loading" ? "✕" : Updates.known ? "" : Updates.version; onClicked: Updates.press() }
            Line { visible: tb.open === "mode" && Updates.known; width: 236; label: "WHAT'S NEW"; hint: "›"; onClicked: Updates.news() }
            Line { visible: tb.open === "mode"; width: 236; label: "REPORT A PROBLEM"; hint: Report.info.log ? "LOG ON" : ""; onClicked: Report.open() }
        }
        Column {                                 // the franchise: name, GM, its settings, the game's state
            id: clubCol
            x: 22; y: 16; width: drop.width - 44; spacing: 8; visible: tb.open === "club"
            Txt { width: parent.width; elide: Text.ElideRight; text: App.header.team; font.pixelSize: 26 }
            Txt { width: parent.width; elide: Text.ElideRight; font.pixelSize: 16; font.weight: Font.DemiBold; color: "#8D95A6"
                  text: App.header.title + "  ·  " + App.header.slot + (App.header.gm ? "  ·  GM " + App.header.gm : "") + (App.header.readOnly ? "  ·  GAME BACKUP, READ ONLY" : "") }
            Flow {
                width: parent.width; spacing: 6
                Repeater { model: App.settingsStrip.items || []
                    Tag { required property var modelData; text: modelData.text; tip: modelData.tip; tint: modelData.unproven ? "#FFB547" : "#8D95A6" } }
            }
            Row { spacing: 8
                Rectangle { width: 10; height: 10; radius: 5; anchors.verticalCenter: parent.verticalCenter; color: tb.closed ? "#3DDC7A" : "#FF9A00" }
                Txt { font.pixelSize: 16; color: tb.closed ? "#3DDC7A" : "#FFB547"
                      text: tb.closed ? "NHL 27 IS CLOSED · SAFE TO APPLY" : "NHL 27 IS RUNNING · APPLY AT THE MAIN MENU" } }
            TopBtn { text: "SWITCH FRANCHISE"; onClicked: { App.showPicker(); tb.close() } }
        }
    }
}
