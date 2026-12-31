import QtQuick
import Nhl27

// Staff (advice only): your coaches' six levels with the XP to the next, vacancies, the end-of-playoffs
// XP forecast (the staff score's four ranked team stats + the playoff case), each coach's year-end potential nudges on
// young players and veterans, the free-agent coach pool, the hot-seat keep chance (nhl27core.staff).
Item {
    id: sp
    readonly property var i: Staff.info || ({})
    readonly property var s: Staff.sel || ({})
    readonly property real ex: win.extra

    Txt {
        x: 420; y: 156; width: 1460; elide: Text.ElideRight; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 20
        text: sp.i.ready ? sp.i.club + (sp.i.affAbbr ? "  ·  AHL " + sp.i.affAbbr : "") + "  ·  LEAGUE DATE " + sp.i.date
                         : (sp.i.error ? "COULD NOT READ THE STAFF: " + sp.i.error : "")
    }

    // ------------------------------------------------------------ coaches / free agents
    Panel {
        id: coP
        x: 96; y: 200; width: 1100; height: 760 + sp.ex; clip: true
        //                  ROLE NAME  LEVELS (6 x 104)
        readonly property var cx: [24, 120, 430]
        Hdr { x: 24; y: 22; text: sp.i.tab === "market" ? "FREE-AGENT COACHES" : "COACHING STAFF" }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 8
            Chip { text: sp.i.abbr || "CLUB"; primary: sp.i.tab !== "market" && sp.i.scope === "club"; height: 32; fontSize: 15
                   onClicked: { Staff.setTab("staff"); Staff.setScope("club") } }
            Chip { visible: !!sp.i.affAbbr; text: "AHL " + (sp.i.affAbbr || ""); primary: sp.i.tab !== "market" && sp.i.scope === "aff"
                   height: 32; fontSize: 15; onClicked: { Staff.setTab("staff"); Staff.setScope("aff") } }
            Chip { text: "FREE AGENTS (" + (sp.i.nFree || 0) + ")"; primary: sp.i.tab === "market"; height: 32; fontSize: 15
                   onClicked: Staff.setTab("market") }
        }
        // column heads
        Item {
            x: 0; y: 62; width: parent.width; height: 20
            Small { x: coP.cx[0]; text: "ROLE"; font.pixelSize: 12 }
            Small { x: coP.cx[1]; text: "COACH"; font.pixelSize: 12 }
            Repeater {
                model: ["OFF", "DEF", "PP", "PK", "TCH", "INF"]
                Small { required property string modelData; required property int index
                        x: coP.cx[2] + index * 104; text: modelData; font.pixelSize: 12 }
            }
        }
        // ---- staff rows
        Column {
            x: 0; y: 86; width: parent.width; spacing: 4; visible: sp.i.tab !== "market"
            Repeater {
                model: sp.i.coaches || []
                Rectangle {
                    id: cr
                    required property var modelData
                    width: coP.width; height: 64; radius: 3
                    color: sp.s.name === modelData.name ? "#26FFFFFF" : (crMa.containsMouse ? "#14FFFFFF" : "transparent")
                    Txt { x: coP.cx[0]; anchors.verticalCenter: parent.verticalCenter; text: cr.modelData.role; font.pixelSize: 17
                          color: "#B9B9C0"; width: 90; elide: Text.ElideRight }
                    Column {
                        x: coP.cx[1]; anchors.verticalCenter: parent.verticalCenter; width: 300
                        Txt { width: 300; elide: Text.ElideRight; text: cr.modelData.name; font.pixelSize: 21; font.weight: Font.ExtraBold }
                        Small { width: 300; elide: Text.ElideRight; font.pixelSize: 13
                                text: (cr.modelData.cat ? "DEVELOPS " + cr.modelData.cat : "")
                                      + (cr.modelData.up ? "  ·  ▲ " + cr.modelData.up : "") + (cr.modelData.down ? "  ·  ▼ " + cr.modelData.down : "") }
                    }
                    Repeater {
                        model: cr.modelData.levels
                        Item {
                            required property var modelData
                            required property int index
                            x: coP.cx[2] + index * 104; width: 92; height: 64
                            Txt { y: 8; text: modelData.level; font.pixelSize: 26; font.weight: Font.ExtraBold
                                  color: modelData.level >= 9 ? "#3DDC5A" : modelData.level <= 3 ? "#FF5A5A" : "white" }
                            Small { x: 34; y: 16; text: modelData.max ? "MAX" : "−" + modelData.toNext; font.pixelSize: 12 }
                            Rectangle { y: 46; width: 88; height: 4; radius: 2; color: "#30FFFFFF"
                                Rectangle { width: parent.width * modelData.pct / 100; height: 4; radius: 2; color: App.header.accent } }
                        }
                    }
                    MouseArea { id: crMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: Staff.select(cr.modelData.i) }
                }
            }
            Repeater {          // empty coaching slots
                model: sp.i.vacancies || 0
                Item {
                    width: coP.width; height: 40
                    Txt { x: coP.cx[0]; anchors.verticalCenter: parent.verticalCenter; text: "VACANT"; color: "#80FFFFFF"; font.pixelSize: 17 }
                }
            }
        }
        // ---- free agents
        Column {
            x: 0; y: 86; width: parent.width; spacing: 2; visible: sp.i.tab === "market"
            Txt { x: 24; visible: (sp.i.nFree || 0) === 0; text: "NO FREE-AGENT COACHES IN THIS SAVE"; color: "#B9B9C0"; font.pixelSize: 19 }
            Repeater {
                model: (sp.i.freeAgents || []).slice(0, 14)
                Item {
                    id: fr
                    required property var modelData
                    width: coP.width; height: 40
                    Txt { x: coP.cx[0]; anchors.verticalCenter: parent.verticalCenter; text: fr.modelData.role; font.pixelSize: 16
                          color: "#B9B9C0"; width: 90; elide: Text.ElideRight }
                    Txt { x: coP.cx[1]; anchors.verticalCenter: parent.verticalCenter; width: 300; elide: Text.ElideRight
                          text: fr.modelData.name; font.pixelSize: 19; font.weight: Font.DemiBold }
                    Repeater {
                        model: fr.modelData.levels
                        Txt { required property var modelData; required property int index
                              x: coP.cx[2] + index * 104; anchors.verticalCenter: parent.verticalCenter; text: modelData; font.pixelSize: 20
                              color: modelData >= 9 ? "#3DDC5A" : modelData <= 3 ? "#FF5A5A" : "white" }
                    }
                }
            }
        }
        // ---- end-of-playoffs XP forecast (your NHL staff)
        Item {
            visible: sp.i.tab !== "market" && !!sp.i.hasForecast
            x: 24; y: 392 + sp.ex; width: parent.width - 48; height: 360
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF" }
            Row {
                y: 14; spacing: 12
                Hdr { text: "END-OF-PLAYOFFS XP"; font.pixelSize: 13 }
                Tag { text: "SCORE " + (sp.i.rankTerms > 0 ? "+" : "") + (sp.i.rankTerms || 0) + " + PLAYOFF BONUS"; tint: "#B9B9C0"
                      tip: "THE STAFF SCORE: FOUR LEAGUE RANKS (GOALS FOR / AGAINST, POWER-PLAY GOALS FOR / AGAINST) PLUS THE PLAYOFF ROUND" }
            }
            Column {          // the four ranked stats
                y: 44; spacing: 6
                Repeater {
                    model: sp.i.stats || []
                    Row {
                        required property var modelData
                        spacing: 0
                        Small { width: 190; text: modelData.name; font.pixelSize: 14 }
                        Txt { width: 60; text: modelData.value; font.pixelSize: 18 }
                        Small { width: 90; text: "RANK " + modelData.rank; font.pixelSize: 14 }
                        Txt { width: 70; text: modelData.term; font.pixelSize: 18
                              color: modelData.term.charAt(0) === "-" ? "#FF5A5A" : "#3DDC5A" }
                    }
                }
            }
            Row {             // heads of the XP-change columns
                x: 520; y: 26; spacing: 0
                Repeater { model: ["OFF", "DEF", "PP", "PK", "TCH", "INF"]
                           Small { required property string modelData; width: 64; text: modelData; font.pixelSize: 11 } }
            }
            Column {          // XP change per case and coach (six attributes)
                x: 440; y: 44; spacing: 6
                Repeater {
                    model: sp.i.cases || []
                    Column {
                        id: cs
                        required property var modelData
                        spacing: 2
                        Row {
                            spacing: 10; height: 22
                            Txt { text: cs.modelData.name; font.pixelSize: 16; font.weight: Font.ExtraBold }
                            Small { text: "SCORE " + cs.modelData.score; font.pixelSize: 13; anchors.verticalCenter: parent.verticalCenter }
                            Tag { visible: cs.modelData.unverified; text: "UNVERIFIED"; tint: "#B9B9C0"; tip: "THE CUP BONUS IS NOT PINNED YET" }
                        }
                        Repeater {
                            model: cs.modelData.rows
                            Row {
                                required property var modelData
                                spacing: 0; height: 17
                                Small { width: 80; text: modelData.who; font.pixelSize: 12 }
                                Repeater {
                                    model: modelData.deltas
                                    Txt { required property string modelData; width: 64; text: modelData; font.pixelSize: 14
                                          color: modelData.charAt(0) === "-" ? "#FF5A5A" : modelData === "0" ? "#B9B9C0" : "#3DDC5A" }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ year-end potential nudges + hot seat
    Panel {
        x: 1216; y: 200; width: 670; height: 760 + sp.ex; clip: true
        Hdr { x: 24; y: 22; width: 620; elide: Text.ElideRight
              text: "YEAR-END POTENTIAL NUDGES" + (sp.s.name ? "  ·  " + sp.s.name : "") }
        Row {
            x: 24; y: 50; spacing: 10
            Small { text: (sp.s.role || "") + (sp.s.teaching !== undefined && sp.s.teaching !== "" ? "  ·  TEACHING " + sp.s.teaching : "")
                          + (sp.s.cat ? "  ·  " + sp.s.cat : ""); font.pixelSize: 14 }
            Tag { text: "END OF THE PLAYOFFS"; tint: "#B9B9C0"; tip: (sp.i.when || "").toUpperCase() }
        }
        Item {
            x: 24; y: 84; width: 622; height: 20
            Small { text: "PLAYER"; font.pixelSize: 12 }
            Small { x: 250; text: "AGE"; font.pixelSize: 12 }
            Small { x: 300; text: "LABEL"; font.pixelSize: 12 }
            Small { x: 480; text: "▲ RAISE"; font.pixelSize: 12 }
            Small { x: 560; text: "▼ DROP"; font.pixelSize: 12 }
        }
        Txt { x: 24; y: 112; visible: !sp.s.anyChance; text: "NO NUDGE CHANCES FOR THIS COACH"; color: "#B9B9C0"; font.pixelSize: 19 }
        Column {
            x: 24; y: 108; width: 622; spacing: 2
            Repeater {
                model: (sp.s.rows || []).slice(0, 12)
                Item {
                    id: nr
                    required property var modelData
                    width: 622; height: 34
                    Txt { width: 240; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                          text: nr.modelData.name; font.pixelSize: 17; font.weight: Font.DemiBold }
                    Txt { x: 250; anchors.verticalCenter: parent.verticalCenter; text: nr.modelData.age + " " + nr.modelData.pos; font.pixelSize: 16 }
                    Small { x: 300; width: 170; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                            text: nr.modelData.label; font.pixelSize: 14 }
                    Txt { x: 480; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 16
                          text: nr.modelData.up ? nr.modelData.up + " %" + (nr.modelData.upSteps > 1 ? " ×" + nr.modelData.upSteps : "") : "—"
                          color: nr.modelData.up ? "#3DDC5A" : "#80FFFFFF" }
                    Txt { x: 560; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 16
                          text: nr.modelData.down ? nr.modelData.down + " %" : "—"
                          color: nr.modelData.down ? "#FF5A5A" : "#80FFFFFF" }
                }
            }
        }
        // hot seat: the head coach's keep chance by the season score
        Item {
            x: 24; y: 560 + sp.ex; width: 622; height: 180
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF" }
            Row {
                y: 14; spacing: 12
                Hdr { text: "HOT SEAT"; font.pixelSize: 13 }
                Tag { text: "KEEP CHANCE BY SCORE"; tint: "#B9B9C0"; tip: "THE SEASON SCORE ITSELF IS NOT IN THE SAVE YET; FIRINGS ARE RARE" }
            }
            Row {
                y: 50; spacing: 0
                Repeater {
                    model: sp.i.hotSeat || []
                    Column {
                        required property var modelData
                        width: 100
                        Small { text: "SCORE " + modelData.score; font.pixelSize: 12 }
                        Txt { text: modelData.keep + " %"; font.pixelSize: 22
                              color: modelData.keep >= 100 ? "#3DDC5A" : modelData.keep <= 0 ? "#FF5A5A" : "#FFB547" }
                    }
                }
            }
        }
    }
}
