import QtQuick
import Nhl27

// League (advice only): the game's standings with the playoff line, season leaders, the transaction
// log with trades paired, every club's injuries (nhl27core.league), and the AWARDS tab.
Item {
    id: lg
    readonly property var i: League.info || ({})
    readonly property real ex: win.extra
    readonly property bool busy: i.tab !== "awards" && i.state !== "ready"

    Row {
        x: 440; y: 140; spacing: 8
        Small { anchors.verticalCenter: parent.verticalCenter; visible: lg.i.state === "ready" && lg.i.tab !== "awards"
                text: "  " + (lg.i.season || "") + " · " + (lg.i.date || ""); font.pixelSize: 15 }
    }
    Txt { x: 96; y: 210; visible: lg.busy; color: "#B9B9C0"; font.pixelSize: 19
          text: lg.i.state === "error" ? "COULD NOT READ THE LEAGUE: " + lg.i.error : "READING THE LEAGUE…" }

    // ------------------------------------------------------------ standings: one panel per conference
    Repeater {
        model: lg.i.tab === "standings" && lg.i.state === "ready" ? League.standings : []
        Panel {
            id: cp
            required property var modelData
            required property int index
            x: 96 + index * 900; y: 200; width: 890; height: 760 + lg.ex; clip: true
            Row {
                x: 24; y: 18; spacing: 10
                Hdr { anchors.verticalCenter: parent.verticalCenter; text: cp.modelData.name }
                Info { anchors.verticalCenter: parent.verticalCenter; visible: lg.i.league === "nhl" && cp.index === 0; tip: lg.i.playoffTip }
            }
            Row {
                visible: cp.index === 1
                anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 8
                Chip { text: "NHL"; primary: lg.i.league === "nhl"; height: 32; fontSize: 15; onClicked: League.setLeague("nhl") }
                Chip { text: "AHL"; primary: lg.i.league === "ahl"; height: 32; fontSize: 15; onClicked: League.setLeague("ahl") }
            }
            Item {
                x: 24; y: 58; width: 842; height: 16
                Small { x: 330; text: "GP"; font.pixelSize: 12 }
                Small { x: 380; text: "W"; font.pixelSize: 12 }
                Small { x: 430; text: "L"; font.pixelSize: 12 }
                Small { x: 480; text: "OTL"; font.pixelSize: 12 }
                Small { x: 535; text: "PTS"; font.pixelSize: 12 }
                Small { x: 595; text: "P%"; font.pixelSize: 12 }
                Small { x: 660; text: "RW"; font.pixelSize: 12 }
                Small { x: 715; text: "DIFF"; font.pixelSize: 12 }
            }
            ListView {
                x: 0; y: 80; width: cp.width; height: cp.height - 90; clip: true; boundsBehavior: Flickable.StopAtBounds
                model: cp.modelData.rows
                delegate: Item {
                    id: sr
                    required property var modelData
                    width: cp.width; height: sr.modelData.kind === "cut" ? 8 : (sr.modelData.kind === "hdr" ? 32 : 28)
                    Rectangle { visible: sr.modelData.kind === "cut"; x: 24; y: 3; width: 842; height: 2; color: App.header.accent }
                    Small { visible: sr.modelData.kind === "hdr"; x: 24; anchors.bottom: parent.bottom; anchors.bottomMargin: 6
                            text: sr.modelData.name || ""; font.pixelSize: 13; color: App.header.accent }
                    Item {
                        visible: sr.modelData.kind === "club"; anchors.fill: parent
                        readonly property bool open: League.info.league === "nhl"        // an NHL club opens its team page
                        Rectangle { anchors.fill: parent; color: srm.containsMouse || sr.modelData.mine ? "#1AFFFFFF" : "transparent" }
                        MouseArea { id: srm; anchors.fill: parent; hoverEnabled: true; enabled: parent.open; cursorShape: Qt.PointingHandCursor
                                    onClicked: { Team.select(sr.modelData.row); win.go("team") } }
                        Logo { x: 24; anchors.verticalCenter: parent.verticalCenter; size: 22; letters: false; source: sr.modelData.logo || "" }
                        Txt { x: 54; anchors.verticalCenter: parent.verticalCenter; width: 262; elide: Text.ElideRight
                              text: sr.modelData.name || ""; font.pixelSize: 16; font.weight: sr.modelData.mine ? Font.ExtraBold : Font.DemiBold
                              color: sr.modelData.mine ? App.header.accent : "white" }
                        Txt { x: 354; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.gp ?? ""; font.pixelSize: 15 }
                        Txt { x: 404; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.w ?? ""; font.pixelSize: 15 }
                        Txt { x: 454; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.l ?? ""; font.pixelSize: 15 }
                        Txt { x: 504; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.otl ?? ""; font.pixelSize: 15 }
                        Txt { x: 559; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.pts ?? ""; font.pixelSize: 16; font.weight: Font.ExtraBold }
                        Txt { x: 619; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.pct || ""; font.pixelSize: 15; color: "#B9B9C0" }
                        Txt { x: 684; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.rw ?? ""; font.pixelSize: 15; color: "#B9B9C0" }
                        Txt { x: 739; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.diff || ""; font.pixelSize: 15 }
                        Small { x: 800; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.tag || ""; font.pixelSize: 13 }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ leaders: 9 boxes
    Txt { x: 96; y: 220; visible: lg.i.tab === "leaders" && lg.i.state === "ready" && !lg.i.stats; text: "NO GAMES PLAYED YET"; color: "#B9B9C0"; font.pixelSize: 19 }
    Grid {
        x: 96; y: 200; columns: 3; spacing: 16
        visible: lg.i.tab === "leaders" && lg.i.state === "ready"
        Repeater {
            model: lg.i.tab === "leaders" && lg.i.state === "ready" ? League.leaders : []
            Panel {
                id: lb
                required property var modelData
                width: 586; height: 236 + lg.ex / 3; clip: true
                Hdr { x: 20; y: 16; text: lb.modelData.title }
                Column {
                    x: 20; y: 56; width: 546; spacing: 2
                    Repeater {
                        model: lb.modelData.rows
                        Item {
                            id: lr
                            required property var modelData
                            width: 546; height: 32
                            Small { anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.rank; font.pixelSize: 14 }
                            Txt { x: 34; anchors.verticalCenter: parent.verticalCenter; width: 340; elide: Text.ElideRight
                                  text: lr.modelData.name; font.pixelSize: 17; font.weight: Font.DemiBold
                                  color: lr.modelData.mine ? App.header.accent : "white" }
                            Txt { x: 390; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.club; font.pixelSize: 15; color: "#B9B9C0" }
                            Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.value
                                  font.pixelSize: 19; font.weight: Font.ExtraBold }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ transactions + trades
    Panel {
        id: tp
        visible: lg.i.tab === "transactions" && lg.i.state === "ready"
        x: 96; y: 200; width: 1180; height: 760 + lg.ex; clip: true
        Hdr { x: 24; y: 22; text: "TRANSACTIONS · " + (lg.i.transactions || 0) }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 8
            Repeater {
                model: [["all", "ALL"], ["trades", "TRADES"], ["signings", "SIGNINGS"], ["moves", "ROSTER MOVES"], ["injuries", "INJURIES"]]
                Chip { required property var modelData; text: modelData[1]; height: 32; fontSize: 15
                       primary: lg.i.tx === modelData[0]; onClicked: League.setTx(modelData[0]) }
            }
        }
        ListView {
            x: 0; y: 64; width: tp.width; height: tp.height - 74; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: tp.visible ? League.transactions : []
            delegate: Item {
                id: xr
                required property var modelData
                width: tp.width; height: 30
                Small { x: 24; anchors.verticalCenter: parent.verticalCenter; text: xr.modelData.date; font.pixelSize: 14 }
                Txt { x: 110; anchors.verticalCenter: parent.verticalCenter; width: 140; elide: Text.ElideRight; text: xr.modelData.type
                      font.pixelSize: 15; color: "#B9B9C0" }
                Txt { x: 260; anchors.verticalCenter: parent.verticalCenter; text: xr.modelData.club; font.pixelSize: 15
                      color: xr.modelData.mine ? App.header.accent : "#B9B9C0"; font.weight: Font.DemiBold }
                Txt { x: 330; anchors.verticalCenter: parent.verticalCenter; width: 380; elide: Text.ElideRight; text: xr.modelData.player
                      font.pixelSize: 16; font.weight: Font.DemiBold; color: xr.modelData.mine ? App.header.accent : "white" }
                Txt { x: 730; anchors.verticalCenter: parent.verticalCenter; width: 430; elide: Text.ElideRight; text: xr.modelData.detail
                      font.pixelSize: 14; color: "#B9B9C0" }
            }
        }
    }
    Panel {
        id: trp
        visible: lg.i.tab === "transactions" && lg.i.state === "ready"
        x: 1296; y: 200; width: 590; height: 760 + lg.ex; clip: true
        Hdr { x: 24; y: 22; text: "TRADES · " + League.trades.length }
        ListView {
            x: 0; y: 64; width: trp.width; height: trp.height - 74; clip: true; boundsBehavior: Flickable.StopAtBounds; spacing: 8
            model: trp.visible ? League.trades : []
            delegate: Item {
                id: tr
                required property var modelData
                width: trp.width; height: trc.implicitHeight
                Column {
                    id: trc
                    x: 24; width: 542; spacing: 2
                    Small { text: tr.modelData.date; font.pixelSize: 13; color: tr.modelData.mine ? App.header.accent : "#B9B9C0" }
                    Txt { width: 542; elide: Text.ElideRight; text: tr.modelData.a; font.pixelSize: 15 }
                    Txt { width: 542; elide: Text.ElideRight; text: tr.modelData.b; font.pixelSize: 15 }
                }
            }
        }
    }

    // ------------------------------------------------------------ injuries
    Panel {
        id: ip
        visible: lg.i.tab === "injuries" && lg.i.state === "ready"
        x: 96; y: 200; width: 1790; height: 760 + lg.ex; clip: true
        Hdr { x: 24; y: 22; text: "INJURED · " + League.injuries.length }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 8
            Chip { text: "ALL CLUBS"; primary: lg.i.inj === "all"; height: 32; fontSize: 15; onClicked: League.setInj("all") }
            Chip { text: "MY ORGANISATION"; primary: lg.i.inj === "mine"; height: 32; fontSize: 15; onClicked: League.setInj("mine") }
        }
        Item {
            x: 24; y: 64; width: 1740; height: 16
            Small { text: "CLUB"; font.pixelSize: 12 }
            Small { x: 80; text: "PLAYER"; font.pixelSize: 12 }
            Small { x: 460; text: "POS"; font.pixelSize: 12 }
            Small { x: 520; text: "INJURY"; font.pixelSize: 12 }
            Small { x: 820; text: "SEVERITY"; font.pixelSize: 12 }
            Small { x: 960; text: "DAYS LEFT"; font.pixelSize: 12 }
            Small { x: 1070; text: "BACK"; font.pixelSize: 12 }
        }
        ListView {
            x: 0; y: 86; width: ip.width; height: ip.height - 96; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: ip.visible ? League.injuries : []
            delegate: Item {
                id: jr
                required property var modelData
                width: ip.width; height: 30
                Txt { x: 24; anchors.verticalCenter: parent.verticalCenter; text: jr.modelData.club; font.pixelSize: 15
                      color: jr.modelData.mine ? App.header.accent : "#B9B9C0"; font.weight: Font.DemiBold }
                Txt { x: 104; anchors.verticalCenter: parent.verticalCenter; width: 360; elide: Text.ElideRight; text: jr.modelData.name
                      font.pixelSize: 16; font.weight: Font.DemiBold; color: jr.modelData.mine ? App.header.accent : "white" }
                Txt { x: 484; anchors.verticalCenter: parent.verticalCenter; text: jr.modelData.pos; font.pixelSize: 15; color: "#B9B9C0" }
                Txt { x: 544; anchors.verticalCenter: parent.verticalCenter; width: 280; elide: Text.ElideRight; text: jr.modelData.type; font.pixelSize: 15 }
                Txt { x: 844; anchors.verticalCenter: parent.verticalCenter; text: jr.modelData.severity; font.pixelSize: 15; color: "#B9B9C0" }
                Txt { x: 984; anchors.verticalCenter: parent.verticalCenter; text: jr.modelData.days; font.pixelSize: 16; font.weight: Font.ExtraBold }
                Txt { x: 1094; anchors.verticalCenter: parent.verticalCenter; text: jr.modelData.back; font.pixelSize: 15 }
                Tag { x: 1200; anchors.verticalCenter: parent.verticalCenter; visible: jr.modelData.dtd; text: "DAY-TO-DAY"; tint: "#FFB547" }
            }
        }
    }

    // ------------------------------------------------------------ awards (the former AWARDS page)
    Loader {
        anchors.fill: parent
        active: lg.i.tab === "awards"
        source: "AwardsPage.qml"
        onLoaded: item.embedded = true
    }
}
