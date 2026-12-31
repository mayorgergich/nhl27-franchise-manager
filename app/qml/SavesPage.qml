import QtQuick
import Nhl27

Item {
    id: sp
    readonly property var s: App.saves
    readonly property real ex: win.extra          // extra stage height on taller windows
    property string selCopy: ""
    // copies of the slot, grouped by franchise when it held more than one (header rows: modelData.header)
    readonly property var cur: (s.copies || []).find(c => !c.header && c.path === selCopy) || (s.copies || []).find(c => !c.header) || null

    Panel {
        x: 96; y: 200; width: 960; height: 760 + sp.ex; clip: true
        Txt { x: 24; y: 22; visible: !!sp.s.error; width: 912; wrapMode: Text.WordWrap; text: (sp.s.error || "").toUpperCase(); color: "#FF5A5A"; font.pixelSize: 18 }
        Flickable {
            x: 0; y: sp.s.error ? 60 : 8; width: parent.width; height: parent.height - y - 46; clip: true
            contentHeight: col.height + 10; boundsBehavior: Flickable.StopAtBounds
            Column {
                id: col
                width: 960; spacing: 2
                Repeater {
                    model: sp.s.groups || []
                    Column {
                        id: grp
                        required property var modelData
                        width: 960; spacing: 0
                        Item { width: 1; height: 10 }
                        Hdr { x: 24; text: grp.modelData.title; font.pixelSize: 13 }
                        Item { width: 1; height: 6 }
                        Repeater {
                            model: grp.modelData.items
                            Item {
                                id: row
                                required property var modelData
                                readonly property bool sel: modelData.slot === sp.s.sel
                                readonly property color fg: sel ? "#111" : "white"
                                width: 960; height: 40
                                SelBar { visible: row.sel; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8 }
                                Rectangle { visible: row.modelData.open; x: 12; y: 17; width: 6; height: 6; radius: 3; color: row.sel ? "#1E9E38" : "#3DDC5A" }
                                Txt { x: 24; width: 330; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.title; color: row.fg; font.pixelSize: 20 }
                                Txt { x: 360; width: 270; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                                      text: row.modelData.sub === row.modelData.title ? "" : row.modelData.sub; color: row.sel ? "#333" : "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 18 }
                                Txt { x: 640; width: 170; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                                      text: row.modelData.detail.replace("CUSTOM ROSTER SAVE", ""); color: row.fg; font.weight: Font.DemiBold; font.pixelSize: 17 }
                                Txt { x: 818; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.slot; color: row.sel ? "#555" : "#80FFFFFF"; font.weight: Font.Medium; font.pixelSize: 16 }
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                            onClicked: { sp.selCopy = ""; App.selectSaveSlot(row.modelData.slot) }
                                            onDoubleClicked: if (row.modelData.group !== "roster") App.openSlot(row.modelData.slot) }
                            }
                        }
                    }
                }
            }
        }
        Small { x: 24; y: parent.height - 34; width: 912; elide: Text.ElideMiddle; font.pixelSize: 13
                text: "SAVE FOLDER " + (sp.s.folder || "") + "  ·  ● = OPEN IN THE MANAGER  ·  DOUBLE-CLICK TO OPEN" }
    }

    Panel {
        x: 1076; y: 200; width: 810; height: 760 + sp.ex; clip: true
        Hdr { x: 24; y: 22; width: parent.width - 48; elide: Text.ElideRight; text: "BACKUPS & SNAPSHOTS OF " + (sp.s.selTitle || "") + "  ·  " + (sp.s.sel || "") }
        Small { x: 24; y: 44; width: parent.width - 48; elide: Text.ElideMiddle; font.pixelSize: 12; text: "KEPT IN " + (sp.s.home || "").toUpperCase() + " · NEVER DELETED AUTOMATICALLY" }
        ListView {
            id: copies
            x: 0; y: 70; width: parent.width; height: 330 + sp.ex; clip: true
            model: sp.s.copies || []
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: cr
                required property var modelData
                readonly property bool hdr: !!modelData.header
                width: 810; height: hdr ? 60 : 66
                readonly property bool sel: !hdr && sp.cur !== null && sp.cur.path === modelData.path
                SelBar { visible: cr.sel; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8 }
                Rectangle { visible: cr.hdr; x: 24; y: 10; width: 4; height: 40; color: cr.modelData.earlier ? "#FFB547" : App.header.accent }
                Hdr { visible: cr.hdr; x: 38; y: 12; width: 748; elide: Text.ElideRight; text: cr.modelData.title || ""
                      color: cr.modelData.earlier ? "#FFB547" : App.header.accent }
                Small { visible: cr.hdr; x: 38; y: 33; width: 748; elide: Text.ElideRight; font.pixelSize: 14; text: cr.modelData.sub || "" }
                Txt { visible: !cr.hdr; x: 24; y: 8; width: 760; elide: Text.ElideRight; text: cr.modelData.time + "   ·   " + cr.modelData.what + (cr.modelData.same ? "   ·   SAME AS NOW" : ""); color: cr.sel ? "#111" : "white"; font.pixelSize: 22 }
                Txt { visible: !cr.hdr; x: 24; y: 36; width: 760; elide: Text.ElideRight; color: cr.sel ? "#333" : "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 17
                      text: [cr.modelData.detail ? "IN-GAME " + cr.modelData.detail : "", cr.modelData.sub].filter(x => x).join("  ·  ") }
                MouseArea { enabled: !cr.hdr; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: sp.selCopy = cr.modelData.path }
            }
        }
        Txt { x: 24; y: 100; visible: (sp.s.copies || []).length === 0; width: 760; wrapMode: Text.WordWrap; color: "#B9B9C0"; font.pixelSize: 19
              text: "NO COPIES YET" }
        Row {
            x: 24; y: 420 + sp.ex; spacing: 12
            Chip {
                text: "RESTORE"; primary: enabled_
                enabled_: sp.cur !== null && sp.s.writable && sp.s.game === "closed" && !sp.cur.same
                onClicked: win.askRestore(sp.s.sel, sp.cur.path,
                    "PUT THE " + sp.cur.what + " COPY OF " + sp.cur.time + " BACK AS " + sp.s.selTitle + " (" + sp.s.sel + ")? "
                    + (sp.cur.earlier ? "IT HOLDS AN EARLIER FRANCHISE THAT USED THIS SLOT NAME (" + sp.cur.who + "); IT REPLACES "
                                        + (sp.s.now || "WHAT THE SLOT HOLDS NOW") + ", AND ITS OWN HISTORY COMES BACK WITH IT. " : "")
                    + "THE CURRENT FILE IS BACKED UP FIRST, SO THIS CAN BE UNDONE THE SAME WAY.")
            }
            Chip { text: "BACK UP NOW"; enabled_: sp.s.selGroup !== ""; onClicked: App.backupNow(sp.s.sel, "") }
            Chip { text: "OPEN THIS SLOT"; enabled_: sp.s.selGroup === "franchise" || sp.s.selGroup === "backup-pool"; onClicked: App.openSlot(sp.s.sel) }
            Chip { text: "SHOW FOLDER"; enabled_: sp.cur !== null; onClicked: App.openFolder(sp.cur.path) }
        }
        Rectangle { x: 24; y: 486 + sp.ex; width: parent.width - 48; height: 1; color: "#30FFFFFF" }
        Column {
            x: 24; y: 500 + sp.ex; width: parent.width - 48; spacing: 8
            Small { width: parent.width; wrapMode: Text.WordWrap; font.pixelSize: 14
                    text: sp.s.selGroup === "backup-pool" ? "THIS IS THE GAME'S OWN ROTATING BACKUP POOL. THE MANAGER READS IT BUT NEVER WRITES IT: NO RESTORE OR UPDATE HERE; 'SAVE AS A NEW SLOT' STILL WORKS FROM IT."
                        : sp.s.selGroup === "roster" ? "CUSTOM ROSTERS OPEN IN THE ROSTERS MODE (NHL27 ▸ ROSTERS)."
                        : "RESTORE BACKS UP THE CURRENT FILE FIRST, THEN PUTS THE OLD ONE BACK. ONLY WHILE NHL 27 IS CLOSED." }
            Small { text: sp.s.usage || ""; font.pixelSize: 14 }
            Txt { visible: sp.s.game !== "closed"; text: "NHL 27 IS RUNNING: RESTORE WAITS UNTIL YOU QUIT"; color: "#FFB547"; font.pixelSize: 18 }
            Repeater { model: sp.s.notices || []; Txt { required property string modelData; width: 760; wrapMode: Text.WordWrap; text: modelData.toUpperCase(); color: "#FFB547"; font.pixelSize: 16 } }
        }
    }
}
