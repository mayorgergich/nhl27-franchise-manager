import QtQuick
import Nhl27

// The first screen: pick the franchise to open. Nothing is read beyond each slot's header, and nothing is copied,
// until a franchise is picked. Main slots are grouped by team + GM (newest in-game date first, older checkpoints
// under it); the game's own backup pool is apart and collapsed.
Item {
    id: pp
    focus: true
    readonly property var p: App.picker
    readonly property real ex: win.extra
    readonly property var all: (p.groups || []).reduce((a, g) => a.concat([g.lead].concat(g.older)), []).concat(p.pool || [])
    readonly property var cur: all.find(e => e.slot === p.sel) || null
    readonly property bool loading: p.state !== "ready"

    function flagColor(kind) { return kind === "warn" ? "#FFB547" : "#9CC8FF" }
    function hist(e) { return e.state === "loading" ? "READING HISTORY…" : [e.history, e.pending].filter(x => x).join("  ·  ") }
    // keep the selected row in view (after the column has laid out: a row can be created already selected)
    property Item selItem: null
    function show(item) { selItem = item; revealT.restart() }
    function reveal(item) {
        var pt = item.mapToItem(col, 0, 0)
        if (pt.y < fl.contentY) fl.contentY = pt.y
        else if (pt.y + item.height > fl.contentY + fl.height) fl.contentY = Math.max(0, pt.y + item.height - fl.height)
    }
    Timer { id: revealT; interval: 40; onTriggered: if (pp.selItem) pp.reveal(pp.selItem) }

    Keys.onUpPressed: App.movePick(-1)
    Keys.onDownPressed: App.movePick(1)
    Keys.onReturnPressed: App.pickFranchise(p.sel || "")
    Keys.onEnterPressed: App.pickFranchise(p.sel || "")

    // ---------------------------------------------------------------- the list
    Panel {
        x: 96; y: 200; width: 1180; height: 760 + pp.ex
        Hdr { x: 24; y: 22; width: 1000; elide: Text.ElideRight
              text: "YOUR FRANCHISES · " + (pp.p.count || 0) + " SAVE" + (pp.p.count === 1 ? "" : "S") + " · GROUPED BY TEAM AND GM, NEWEST FIRST" }
        Chip { anchors.right: parent.right; anchors.rightMargin: 24; y: 18; height: 30; fontSize: 15; text: "FOLDERS"; onClicked: App.chooseFolders() }
        Small { x: 24; y: 44; width: 1000; elide: Text.ElideMiddle; font.pixelSize: 12
                text: "SAVE FOLDER " + (pp.p.folder || "") + "  ·  NOTHING IS OPENED OR COPIED UNTIL YOU PICK" }
        Txt { x: 24; y: 90; visible: !!pp.p.error; width: 1132; wrapMode: Text.WordWrap; text: pp.p.error || ""; color: "#FF5A5A"; font.pixelSize: 20 }
        Flickable {
            id: fl
            x: 0; y: 66; width: parent.width; height: parent.height - 76; clip: true
            contentHeight: col.height + 10; boundsBehavior: Flickable.StopAtBounds
            Column {
                id: col
                width: 1180; spacing: 0
                onHeightChanged: revealT.restart()
                Repeater {
                    model: pp.p.groups || []
                    Column {
                        id: grp
                        required property var modelData
                        required property int index
                        width: 1180
                        Rectangle { visible: grp.index > 0; x: 24; width: 1132; height: 1; color: "#26FFFFFF" }
                        // the newest save of this team + GM
                        Item {
                            id: lead
                            readonly property var e: grp.modelData.lead
                            readonly property bool sel: e.slot === pp.p.sel
                            onSelChanged: if (sel) pp.show(lead)
                            Component.onCompleted: if (sel) pp.show(lead)   // created selected
                            width: 1180; height: 116
                            SelBar { visible: lead.sel; anchors.fill: parent; anchors.margins: 8 }
                            Badge { x: 24; y: 20; abbr: lead.e.abbr || "?"; fill: lead.e.fill; ring: lead.e.ring; size: 76 }
                            Rectangle { visible: lead.e.open; x: 12; y: 54; width: 6; height: 6; radius: 3; color: lead.sel ? "#1E9E38" : "#3DDC5A" }
                            Txt { x: 120; y: 14; width: 620; elide: Text.ElideRight; text: lead.e.team; font.pixelSize: 34; font.weight: Font.ExtraBold
                                  color: lead.sel ? "#111" : "white" }
                            Txt { x: 120; y: 56; width: 620; elide: Text.ElideRight; font.pixelSize: 20; font.weight: Font.DemiBold
                                  color: lead.sel ? "#333" : "#D6D6DC"
                                  text: [lead.e.title, lead.e.slot, lead.e.gm ? "GM " + lead.e.gm : ""].filter(x => x).join("  ·  ") }
                            Small { x: 120; y: 84; width: 620; elide: Text.ElideRight; font.pixelSize: 15; color: lead.sel ? "#444" : "#B9B9C0"
                                    text: pp.hist(lead.e) }
                            Txt { x: 760; y: 16; width: 396; horizontalAlignment: Text.AlignRight; elide: Text.ElideLeft; text: lead.e.date
                                  font.pixelSize: 26; font.weight: Font.ExtraBold; color: lead.sel ? "#111" : "white" }
                            Small { x: 760; y: 52; width: 396; horizontalAlignment: Text.AlignRight; elide: Text.ElideLeft; font.pixelSize: 14
                                    color: lead.sel ? "#444" : "#B9B9C0"; text: "IN-GAME DATE  ·  SAVED " + lead.e.time + (lead.e.edited ? "  ·  EDITED " + lead.e.edited : "") }
                            Rectangle {
                                visible: !!lead.e.flag; anchors.right: parent.right; anchors.rightMargin: 24; y: 78
                                width: Math.min(396, lft.implicitWidth + 20); height: 26; radius: 3; color: "transparent"; border.color: pp.flagColor(lead.e.flagKind)
                                Txt { id: lft; anchors.centerIn: parent; width: Math.min(implicitWidth, 376); elide: Text.ElideRight; text: lead.e.flag
                                      font.pixelSize: 15; color: lead.sel ? "#111" : pp.flagColor(lead.e.flagKind) }
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                        onClicked: { pp.forceActiveFocus(); App.selectPick(lead.e.slot) }
                                        onDoubleClicked: App.pickFranchise(lead.e.slot) }
                        }
                        // older checkpoints of the same team + GM
                        Repeater {
                            model: grp.modelData.older
                            Item {
                                id: old
                                required property var modelData
                                readonly property bool sel: modelData.slot === pp.p.sel
                                onSelChanged: if (sel) pp.show(old)
                            Component.onCompleted: if (sel) pp.show(old)   // created selected
                                width: 1180; height: 46
                                SelBar { visible: old.sel; anchors.fill: parent; anchors.leftMargin: 112; anchors.rightMargin: 8 }
                                Rectangle { visible: old.modelData.open; x: 106; y: 20; width: 6; height: 6; radius: 3; color: "#3DDC5A" }
                                Txt { x: 120; anchors.verticalCenter: parent.verticalCenter; width: 300; elide: Text.ElideRight; text: old.modelData.title
                                      font.pixelSize: 20; color: old.sel ? "#111" : "white" }
                                Txt { x: 430; anchors.verticalCenter: parent.verticalCenter; width: 200; elide: Text.ElideRight; text: old.modelData.date
                                      font.pixelSize: 18; font.weight: Font.DemiBold; color: old.sel ? "#333" : "#D6D6DC" }
                                Small { x: 640; anchors.verticalCenter: parent.verticalCenter; width: 90; text: old.modelData.slot; font.pixelSize: 15
                                        color: old.sel ? "#555" : "#80FFFFFF" }
                                Small { x: 740; anchors.verticalCenter: parent.verticalCenter; width: old.modelData.flagShort ? 270 : 416; elide: Text.ElideRight
                                        font.pixelSize: 14; color: old.sel ? "#444" : "#B9B9C0"; text: pp.hist(old.modelData) }
                                Small { visible: !!old.modelData.flagShort; x: 1020; width: 136; horizontalAlignment: Text.AlignRight; elide: Text.ElideRight
                                        anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 14; text: old.modelData.flagShort
                                        color: old.sel ? "#111" : pp.flagColor(old.modelData.flagKind) }
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                            onClicked: { pp.forceActiveFocus(); App.selectPick(old.modelData.slot) }
                                            onDoubleClicked: App.pickFranchise(old.modelData.slot) }
                            }
                        }
                        Item { width: 1; height: 6 }
                    }
                }
                // the game's own rotating backup pool: read only, collapsed
                Item {
                    visible: (pp.p.pool || []).length > 0
                    width: 1180; height: 56
                    Rectangle { x: 24; width: 1132; height: 1; color: "#26FFFFFF" }
                    Hdr { x: 24; anchors.verticalCenter: parent.verticalCenter; width: 900; elide: Text.ElideRight; font.pixelSize: 13
                          text: "GAME'S OWN BACKUP POOL · " + (pp.p.pool || []).length + " · OPENS READ ONLY" }
                    Chip { anchors.right: parent.right; anchors.rightMargin: 24; anchors.verticalCenter: parent.verticalCenter; height: 34; fontSize: 15
                           text: pp.p.poolOpen ? "HIDE" : "SHOW"; onClicked: App.togglePickerPool() }
                }
                Repeater {
                    model: pp.p.poolOpen ? (pp.p.pool || []) : []
                    Item {
                        id: pr
                        required property var modelData
                        readonly property bool sel: modelData.slot === pp.p.sel
                        onSelChanged: if (sel) pp.show(pr)
                            Component.onCompleted: if (sel) pp.show(pr)   // created selected
                        width: 1180; height: 46
                        SelBar { visible: pr.sel; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8 }
                        Badge { x: 24; y: 7; abbr: pr.modelData.abbr || "?"; fill: pr.modelData.fill; ring: pr.modelData.ring; size: 32 }
                        Txt { x: 70; anchors.verticalCenter: parent.verticalCenter; width: 420; elide: Text.ElideRight; text: pr.modelData.title
                              font.pixelSize: 19; color: pr.sel ? "#111" : "white" }
                        Txt { x: 500; anchors.verticalCenter: parent.verticalCenter; width: 280; elide: Text.ElideRight
                              text: pr.modelData.team + (pr.modelData.gm ? " · " + pr.modelData.gm : ""); font.pixelSize: 17; font.weight: Font.DemiBold
                              color: pr.sel ? "#333" : "#D6D6DC" }
                        Txt { x: 790; anchors.verticalCenter: parent.verticalCenter; width: 220; elide: Text.ElideRight; text: pr.modelData.date
                              font.pixelSize: 17; font.weight: Font.DemiBold; color: pr.sel ? "#333" : "#D6D6DC" }
                        Small { x: 1020; anchors.verticalCenter: parent.verticalCenter; width: 136; horizontalAlignment: Text.AlignRight
                                text: pr.modelData.slot; font.pixelSize: 15; color: pr.sel ? "#555" : "#80FFFFFF" }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                    onClicked: { pp.forceActiveFocus(); App.selectPick(pr.modelData.slot) }
                                    onDoubleClicked: App.pickFranchise(pr.modelData.slot) }
                    }
                }
            }
        }
    }

    // ---------------------------------------------------------------- the selected franchise
    Panel {
        id: det
        x: 1296; y: 200; width: 590; height: 760 + pp.ex
        readonly property var e: pp.cur
        Hdr { x: 24; y: 22; text: det.e && det.e.group === "backup-pool" ? "GAME BACKUP · READ ONLY" : "SELECTED FRANCHISE" }
        Txt { x: 24; y: 70; visible: !det.e; width: 542; wrapMode: Text.WordWrap; color: "#B9B9C0"; font.pixelSize: 20
              text: pp.loading ? "READING THE SAVE FOLDER…" : "NO FRANCHISE TO OPEN" }
        Item {
            visible: !!det.e
            anchors.fill: parent
            Badge { x: 24; y: 60; abbr: det.e ? (det.e.abbr || "?") : ""; fill: det.e ? det.e.fill : "#3A3A42"; ring: det.e ? det.e.ring : "#1A1A1E"; size: 96 }
            Txt { x: 140; y: 58; width: 426; elide: Text.ElideRight; text: det.e ? det.e.team : ""; font.pixelSize: 32; font.weight: Font.ExtraBold }
            Txt { x: 140; y: 100; width: 426; elide: Text.ElideRight; font.pixelSize: 20; font.weight: Font.DemiBold; color: "#D6D6DC"
                  text: det.e ? det.e.title + "  ·  " + det.e.slot : "" }
            Small { x: 140; y: 130; width: 426; elide: Text.ElideRight; font.pixelSize: 15; text: det.e && det.e.gm ? "GM " + det.e.gm : "" }
            Column {
                x: 24; y: 184; width: 542; spacing: 12
                Repeater {
                    model: det.e ? [["IN-GAME DATE", det.e.date], ["SAVED", det.e.time + (det.e.edited ? "  ·  EDITED " + det.e.edited : "")],
                                    ["HISTORY", det.e.state === "loading" ? "READING…" : det.e.history],
                                    ["PENDING", det.e.state === "loading" ? "READING…" : (det.e.pending || "NONE")]] : []
                    Item {
                        required property var modelData
                        width: 542; height: Math.max(26, val.height)
                        Small { y: 4; width: 150; text: modelData[0]; font.pixelSize: 14 }
                        Txt { id: val; x: 160; width: 382; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; text: modelData[1] || "—"
                              font.pixelSize: 20; font.weight: Font.DemiBold }
                    }
                }
            }
            Rectangle {
                id: flagBox
                visible: det.e !== null && (!!det.e.flag || !!det.e.detail)
                x: 24; y: 380; width: 542; height: Math.min(fbCol.height + 28, 260 + pp.ex); radius: 4; clip: true
                color: "#14FFFFFF"; border.color: det.e && det.e.flagKind ? pp.flagColor(det.e.flagKind) : "#50FFFFFF"
                Column {
                    id: fbCol; x: 16; y: 14; width: 510; spacing: 6
                    Txt { visible: !!(det.e && det.e.flag); width: 510; elide: Text.ElideRight; text: det.e ? det.e.flag : ""; font.pixelSize: 20; font.weight: Font.ExtraBold
                          color: det.e ? pp.flagColor(det.e.flagKind) : "white" }
                    Small { width: 510; wrapMode: Text.WordWrap; maximumLineCount: 8 + Math.floor(pp.ex / 20); elide: Text.ElideRight; font.pixelSize: 15
                            color: "#D6D6DC"; text: det.e ? det.e.detail : "" }
                }
            }
            Small {
                x: 24; y: det.height - 168; width: 542; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; font.pixelSize: 14
                visible: !!pp.p.pending || (det.e !== null && det.e.group === "backup-pool")
                color: pp.p.pending ? "#FFB547" : "#B9B9C0"
                text: pp.p.pending ? pp.p.pending : "THE GAME'S OWN BACKUP: OPENS READ ONLY. 'SAVE AS A NEW SLOT' STILL WORKS FROM IT."
            }
            Row {
                x: 24; y: det.height - 112; spacing: 12
                Chip {
                    text: det.e && det.e.slot === pp.p.current ? "BACK TO IT  ⟶" : "OPEN  ⟶"; primary: true; height: 50; fontSize: 21
                    onClicked: App.pickFranchise(det.e ? det.e.slot : "")
                }
                Chip {
                    visible: !!pp.p.current && !!det.e && det.e.slot !== pp.p.current; height: 50; fontSize: 18
                    text: "STAY ON " + ((pp.p.currentTitle || "").length <= 22 && pp.p.currentTitle ? pp.p.currentTitle : pp.p.current)
                    onClicked: win.back()
                }
            }
            Small { x: 24; y: det.height - 44; width: 542; elide: Text.ElideRight; font.pixelSize: 13
                    text: "ENTER OR DOUBLE-CLICK OPENS  ·  ↑ ↓ CHOOSE" + (pp.p.current ? "  ·  ESC STAYS ON " + pp.p.current : "") }
        }
    }
}
