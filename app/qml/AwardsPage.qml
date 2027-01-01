import QtQuick
import Nhl27

// Awards: the live race for every award (the game's own formulas, VERIFIED 13/13 against the
// stored winners) and the stored winners by season (nhl27core.awards). Your club's players in the team colour.
Item {
    id: ap
    readonly property var i: Awards.info || ({})
    readonly property var r: Awards.race || ({})
    readonly property real ex: win.extra
    property bool embedded: false        // a tab of the LEAGUE page: the tab row takes the subtitle's place

    Txt {
        visible: !ap.embedded
        x: 420; y: 156; width: 1460; elide: Text.ElideRight; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 20
        text: ap.i.error ? ap.i.error : "LIVE RACES · THE GAME'S OWN FORMULAS"
    }

    // ------------------------------------------------------------ races / winners
    Panel {
        id: lp
        x: 96; y: 200; width: 880; height: 760 + ap.ex; clip: true
        Hdr { x: 24; y: 22; text: ap.i.tab === "winners" ? "WINNERS · " + (ap.i.nWinners || 0) : "AWARD RACES" }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 8
            Chip { text: "RACES"; primary: ap.i.tab !== "winners"; height: 32; fontSize: 15; onClicked: Awards.setTab("races") }
            Chip { text: "WINNERS"; primary: ap.i.tab === "winners"; height: 32; fontSize: 15; onClicked: Awards.setTab("winners") }
        }
        // ---- races: one row per award, click = its top 10
        Item {
            visible: ap.i.tab !== "winners"
            x: 0; y: 60; width: lp.width; height: lp.height - 60
            Item {
                x: 24; width: 832; height: 18
                Small { text: "AWARD"; font.pixelSize: 15 }
                Small { x: 300; text: ap.i.decided ? "WINNER" : "LEADER"; font.pixelSize: 15 }
                Small { x: 580; text: "CLUB"; font.pixelSize: 15 }
                Small { x: 660; text: "SCORE"; font.pixelSize: 15 }
                Small { x: 750; text: "LEAD"; font.pixelSize: 15 }
            }
            Column {
                y: 24; width: lp.width; spacing: 2
                Repeater {
                    model: ap.i.rows || []
                    Rectangle {
                        id: rr
                        required property var modelData
                        width: lp.width; height: 46; radius: 3
                        color: rr.modelData.sel ? "#26FFFFFF" : (rrMa.containsMouse ? "#14FFFFFF" : "transparent")
                        Txt { x: 24; anchors.verticalCenter: parent.verticalCenter; width: 270; elide: Text.ElideRight
                              text: rr.modelData.title; font.pixelSize: 18; font.weight: Font.ExtraBold }
                        Txt { x: 324; anchors.verticalCenter: parent.verticalCenter; width: 250; elide: Text.ElideRight
                              text: rr.modelData.leader; font.pixelSize: 18; color: rr.modelData.mine ? App.header.accent : (rr.modelData.empty ? "#80FFFFFF" : "white") }
                        Txt { x: 604; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.club; font.pixelSize: 17; color: "#B9B9C0" }
                        Txt { x: 684; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.score; font.pixelSize: 18 }
                        Txt { x: 774; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.gap ? "+" + rr.modelData.gap : ""
                              font.pixelSize: 16; color: "#B9B9C0" }
                        MouseArea { id: rrMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: Awards.setAward(rr.modelData.key) }
                    }
                }
            }
        }
        // ---- winners by season
        Item {
            visible: ap.i.tab === "winners"
            x: 0; y: 60; width: lp.width; height: lp.height - 60
            Txt { x: 24; y: 24; visible: (ap.i.nWinners || 0) === 0; text: "NO SEASON FINISHED IN THIS FRANCHISE YET"; color: "#B9B9C0"; font.pixelSize: 19 }
            Item {
                x: 24; width: 832; height: 18; visible: (ap.i.nWinners || 0) > 0
                Small { text: "SEASON"; font.pixelSize: 15 }
                Small { x: 110; text: "AWARD"; font.pixelSize: 15 }
                Small { x: 430; text: "WINNER"; font.pixelSize: 15 }
            }
            ListView {
                x: 0; y: 24; width: lp.width; height: parent.height - 34; clip: true; boundsBehavior: Flickable.StopAtBounds
                model: ap.i.winners || []
                delegate: Item {
                    required property var modelData
                    width: lp.width; height: 36
                    Small { x: 24; anchors.verticalCenter: parent.verticalCenter; text: modelData.season; font.pixelSize: 17 }
                    Txt { x: 134; anchors.verticalCenter: parent.verticalCenter; width: 310; elide: Text.ElideRight; text: modelData.title
                          font.pixelSize: 17; color: modelData.ahl ? "#B9B9C0" : "white" }
                    Txt { x: 454; anchors.verticalCenter: parent.verticalCenter; width: 400; elide: Text.ElideRight
                          text: modelData.winner + (modelData.coach ? "  (COACH)" : ""); font.pixelSize: 17; font.weight: Font.DemiBold }
                }
            }
        }
    }

    // ------------------------------------------------------------ the selected award's top 10
    Panel {
        x: 996; y: 200; width: 890; height: 760 + ap.ex; clip: true
        Hdr { x: 24; y: 22; width: 840; elide: Text.ElideRight; text: (ap.r.title || "") + " · TOP " + ((ap.r.rows || []).length) }
        Txt { x: 24; y: 70; visible: (ap.r.rows || []).length === 0; text: ap.r.note || "NO CANDIDATES YET"; color: "#B9B9C0"; font.pixelSize: 19 }
        Column {
            x: 24; y: 60; width: 842; spacing: 4
            Repeater {
                model: ap.r.rows || []
                Item {
                    id: tr
                    required property var modelData
                    width: 842; height: 62
                    Txt { y: 4; text: tr.modelData.rank; font.pixelSize: 22; font.weight: Font.ExtraBold; color: "#B9B9C0"; width: 34 }
                    Column {
                        x: 40; y: 4; width: 660
                        Row {
                            spacing: 10
                            Txt { text: tr.modelData.name; font.pixelSize: 22; font.weight: Font.ExtraBold
                                  color: tr.modelData.mine ? App.header.accent : "white" }
                            Small { anchors.baseline: parent.children[0].baseline; text: [tr.modelData.pos, tr.modelData.club].filter(x => x).join(" · "); font.pixelSize: 17 }
                        }
                        Small { width: 660; elide: Text.ElideRight; text: tr.modelData.terms; font.pixelSize: 16 }
                    }
                    Txt { anchors.right: parent.right; y: 8; text: tr.modelData.score; font.pixelSize: 24; font.weight: Font.ExtraBold }
                }
            }
        }
    }
}
