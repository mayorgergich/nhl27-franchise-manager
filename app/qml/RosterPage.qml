import QtQuick
import Nhl27

// Roster (advice only): roster alerts for your club and its AHL affiliate, the injury list and
// the game's own roster rules (nhl27core.roster): who it sends down first when the healthy NHL roster passes 23, who
// needs waivers and would likely be claimed, and who it calls up when a group is short.
Item {
    id: rp
    readonly property var i: Roster.info || ({})
    readonly property real ex: win.extra
    readonly property var sevColor: ["#B9B9C0", "#B9B9C0", "#FFD25A", "#FF8A3D", "#FF5A5A"]

    Txt {
        x: 420; y: 156; width: 1460; elide: Text.ElideRight; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 20
        text: rp.i.ready ? rp.i.club + (rp.i.aff ? "  ·  AHL " + rp.i.aff : "") + "  ·  LEAGUE DATE " + rp.i.date
                         : (rp.i.error ? "COULD NOT READ THE ROSTER: " + rp.i.error : "")
    }

    // ------------------------------------------------------------ alerts
    Panel {
        id: alP
        x: 96; y: 200; width: 600; height: 760 + rp.ex
        Hdr { x: 24; y: 22; text: "ROSTER ALERTS · " + Roster.alerts.length + (rp.i.newCount ? " · " + rp.i.newCount + " NEW" : "") }
        Small {
            x: 24; y: 44; width: parent.width - 48; elide: Text.ElideRight; font.pixelSize: 12
            text: rp.i.changes === "ok" ? "NEW = CHANGED SINCE THE SNAPSHOT OF " + rp.i.since + " · CLICK A PLAYER TO OPEN HIM"
                : rp.i.changes === "loading" ? "COMPARING WITH THE LAST SNAPSHOT…"
                : rp.i.changes === "error" ? "COULD NOT COMPARE WITH THE LAST SNAPSHOT: " + rp.i.changesError
                : "NO EARLIER SNAPSHOT YET: CHANGES SHOW AFTER THE GAME SAVES AGAIN"
        }
        Txt { x: 24; y: 92; visible: rp.i.ready && Roster.alerts.length === 0; text: "NOTHING TO FLAG ON YOUR CLUB RIGHT NOW"; color: "#B9B9C0"; font.pixelSize: 19 }
        ListView {
            id: alL
            x: 0; y: 66; width: parent.width; height: parent.height - 66 - 10; clip: true
            model: Roster.alerts
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: ar
                required property var modelData
                readonly property bool named: (modelData.name || "") !== ""
                width: alL.width; height: Math.max(44, (named ? 34 : 10) + at.implicitHeight + 10)
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                Rectangle {
                    x: 24; y: 10; width: 82; height: 22; radius: 3; color: ar.modelData.color
                    Text { anchors.centerIn: parent; text: ar.modelData.tag; color: "#111"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 14 }
                }
                Txt { x: 118; y: 6; width: parent.width - 118 - 70; elide: Text.ElideRight; visible: ar.named; text: ar.modelData.name; font.pixelSize: 21 }
                Txt { anchors.right: parent.right; anchors.rightMargin: 24; y: 9; visible: ar.modelData["new"]; text: "NEW"; color: App.header.accent; font.pixelSize: 16 }
                Txt {
                    id: at
                    x: 118; y: ar.named ? 34 : 10; width: parent.width - 118 - (ar.named ? 24 : 70); wrapMode: Text.WordWrap
                    text: ar.modelData.text; color: ar.named ? "#C9C9D0" : "white"; font.weight: Font.DemiBold; font.pixelSize: ar.named ? 16 : 18
                }
                MouseArea { anchors.fill: parent; enabled: ar.modelData.rec >= 0; cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: Roster.openPlayer(ar.modelData.rec) }
            }
        }
    }

    // ------------------------------------------------------------ injuries
    Panel {
        id: injP
        x: 716; y: 200; width: 560; height: 760 + rp.ex
        //                      PLAYER TEAM INJURY OUT  BACK
        readonly property var cx: [24,  214, 270,   420, 478]
        Hdr { x: 24; y: 22; text: "INJURIES" }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 8
            Chip { text: "YOUR CLUB (" + (rp.i.injOrg || 0) + ")"; primary: rp.i.scope === "org"; height: 32; fontSize: 15; onClicked: Roster.setScope("org") }
            Chip { text: "LEAGUE (" + (rp.i.injAll || 0) + ")"; primary: rp.i.scope === "league"; height: 32; fontSize: 15; onClicked: Roster.setScope("league") }
        }
        Repeater {
            model: ["PLAYER", "TEAM", "INJURY", "OUT", "BACK"]
            Small { required property string modelData; required property int index; x: injP.cx[index]; y: 62; text: modelData; color: App.header.accent }
        }
        Txt { x: 24; y: 100; visible: rp.i.ready && Roster.injuries.length === 0; text: rp.i.scope === "org" ? "NOBODY HURT ON YOUR CLUB OR ITS AFFILIATE" : "NOBODY HURT IN THE LEAGUE"; color: "#B9B9C0"; font.pixelSize: 19 }
        ListView {
            id: injL
            x: 0; y: 86; width: parent.width; height: Math.floor((parent.height - 86 - 52) / 36) * 36; clip: true
            model: Roster.injuries
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: ir
                required property var modelData
                width: injL.width; height: 36
                readonly property color fg: modelData.ahl ? "#B9B9C0" : "white"
                Rectangle { x: 12; y: 7; width: 4; height: 22; radius: 1; color: rp.sevColor[ir.modelData.sev] || "#B9B9C0" }
                Txt { x: injP.cx[0]; width: 182; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: ir.modelData.short; color: ir.modelData.mine && rp.i.scope === "league" ? App.header.accent : ir.fg; font.pixelSize: 20 }
                Txt { x: injP.cx[1]; anchors.verticalCenter: parent.verticalCenter; text: ir.modelData.abbr; color: ir.fg; font.weight: Font.DemiBold; font.pixelSize: 18 }
                Txt { x: injP.cx[2]; width: 144; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: ir.modelData.what; color: ir.fg; font.weight: Font.DemiBold; font.pixelSize: 18 }
                Txt { x: injP.cx[3]; anchors.verticalCenter: parent.verticalCenter; text: ir.modelData.dtd ? "DTD" : ir.modelData.days; color: ir.modelData.dtd ? "#3DDC5A" : ir.fg; font.pixelSize: 19 }
                Txt { x: injP.cx[4]; anchors.verticalCenter: parent.verticalCenter; text: ir.modelData.back; color: ir.fg; font.weight: Font.DemiBold; font.pixelSize: 18 }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Roster.openPlayer(ir.modelData.rec) }
            }
        }
        Row {
            x: 24; y: parent.height - 40; spacing: 12
            Repeater {
                model: [[1, "MINOR"], [2, "MODERATE"], [3, "SERIOUS"], [4, "SEVERE"]]
                Row {
                    required property var modelData
                    spacing: 5
                    Rectangle { width: 4; height: 14; y: 1; color: rp.sevColor[modelData[0]] }
                    Small { text: modelData[1]; font.pixelSize: 12 }
                }
            }
            Small { text: "· OUT = DAYS LEFT · DTD = DAY-TO-DAY, CAN DRESS · GREY = AHL"; font.pixelSize: 12 }
        }
    }

    // ------------------------------------------------------------ send-down order + call-ups
    Panel {
        id: sdP
        x: 1296; y: 200; width: 600; height: 760 + rp.ex
        //                      #   PLAYER POS OVR  KEEP WAIVERS IF WAIVED
        readonly property var cx: [24, 56,   234, 282, 334, 394,    498]
        property int hover: -1
        Row { x: 24; y: 22; spacing: 8
              Hdr { text: "SEND-DOWN ORDER · " + ((rp.i.nhl || 0) - (rp.i.hurt || 0)) + " HEALTHY OF 23" }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "The lowest keep score goes down first; ▌ marks the first of each group. Keep = rating, cut below 80 (harder for waiver-exempt players) × position depth. Call-ups = the best healthy rating in the group. If waived, a CPU club claims at trade value 30+." } }
        Small { x: 24; y: 44; width: parent.width - 48; elide: Text.ElideRight; font.pixelSize: 12; text: rp.i.counts || "" }
        Repeater {
            model: ["#", "PLAYER", "POS", "OVR", "KEEP", "WAIVERS", "IF WAIVED"]
            Small { required property string modelData; required property int index; x: sdP.cx[index]; y: 70; text: modelData; color: App.header.accent }
        }
        ListView {
            id: sdL
            x: 0; y: 94; width: parent.width; height: Math.floor((parent.height - 94 - 236) / 34) * 34; clip: true
            model: Roster.downs
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: sr
                required property var modelData
                required property int index
                width: sdL.width; height: 34
                readonly property color fg: modelData.hurt ? "#80FFFFFF" : "white"
                Rectangle { x: 10; y: 6; width: 4; height: 22; visible: sr.modelData.next; color: App.header.accent }
                Txt { x: sdP.cx[0]; anchors.verticalCenter: parent.verticalCenter; text: sr.index + 1; color: "#B9B9C0"; font.pixelSize: 18 }
                Txt { x: sdP.cx[1]; width: 170; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: sr.modelData.short + (sr.modelData.hurt ? "  (INJ)" : ""); color: sr.fg; font.pixelSize: 20 }
                Txt { x: sdP.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.pos; color: sr.fg; font.weight: Font.DemiBold; font.pixelSize: 18 }
                Txt { x: sdP.cx[3]; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.ovr; color: sr.fg; font.pixelSize: 19 }
                Txt { x: sdP.cx[4]; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.keep; color: sr.fg; font.weight: Font.ExtraBold; font.pixelSize: 19 }
                Txt { x: sdP.cx[5]; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.waiver; color: sr.modelData.required ? "#FFB547" : "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Txt { x: sdP.cx[6]; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.claim ? sr.modelData.claim + " · " + sr.modelData.value : "–"
                      color: sr.modelData.claim === "CLAIMED" ? "#FF5A5A" : (sr.modelData.claim === "CLEARS" ? "#3DDC5A" : "#B9B9C0"); font.weight: Font.DemiBold; font.pixelSize: 17 }
                MouseArea { anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onContainsMouseChanged: sdP.hover = containsMouse ? sr.index : (sdP.hover === sr.index ? -1 : sdP.hover)
                            onClicked: Roster.openPlayer(sr.modelData.rec) }
            }
        }
        Small {      // the hovered player's waiver detail (exempt until when)
            x: 24; y: sdL.y + sdL.height + 6; width: parent.width - 48; elide: Text.ElideRight; font.pixelSize: 13
            readonly property var row: sdP.hover >= 0 && sdP.hover < Roster.downs.length ? Roster.downs[sdP.hover] : null
            text: row ? row.short + ": " + (row.required ? "NEEDS WAIVERS NOW · TRADE VALUE " + row.value : (row.detail || "EXEMPT")) : "POINT AT A PLAYER FOR HIS WAIVER STATUS"
        }
        Rectangle { x: 24; y: parent.height - 206; width: parent.width - 48; height: 1; color: "#30FFFFFF" }
        Hdr { x: 24; y: parent.height - 192; text: "NEXT CALL-UPS" + (rp.i.affAbbr ? " FROM " + rp.i.affAbbr : "") }
        Row {
            x: 24; y: parent.height - 164; spacing: 24
            Repeater {
                model: Roster.ups
                Column {
                    required property var modelData
                    width: 168; spacing: 2
                    Small { text: modelData.word; color: App.header.accent }
                    Repeater {
                        model: modelData.rows
                        Txt { required property var modelData; width: 168; elide: Text.ElideRight; text: modelData.short + "  " + modelData.ovr; font.pixelSize: 18 }
                    }
                    Txt { visible: modelData.rows.length === 0; text: "NOBODY HEALTHY"; color: "#B9B9C0"; font.pixelSize: 18 }
                }
            }
        }

    }
}
