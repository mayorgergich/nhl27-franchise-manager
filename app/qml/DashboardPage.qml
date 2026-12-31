import QtQuick
import Nhl27

Item {
    id: dash
    readonly property var d: App.dashboard
    readonly property var mine: d.mine || ({})
    readonly property real ex: win.extra          // extra stage height on taller windows: goes to the bottom row

    Panel {
        x: 96; y: 200; width: 560; height: 290
        Row { x: 24; y: 22; spacing: 8
              Hdr { text: "TEAM STRENGTH" }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "Average overall of the top 12 forwards, top 6 defensemen and the best goalie, including your pending changes." } }
        // the three averages sit at the right edge; the rank gets the room left of them and shrinks to fit it
        Row {
            id: strRow
            anchors.right: parent.right; anchors.rightMargin: 24; y: 64; spacing: 26
            Repeater {
                model: [["FORWARDS", dash.mine.F, dash.mine.rF], ["DEFENSE", dash.mine.D, dash.mine.rD],
                        ["GOALIE", dash.mine.G, dash.mine.rG]]
                Column {
                    required property var modelData
                    spacing: 2
                    Big { text: modelData[1] === undefined ? "–" : (modelData[0] === "GOALIE" ? modelData[1] : Number(modelData[1]).toFixed(1)); font.pixelSize: 38 }
                    Small { text: modelData[0] }
                    Txt { text: modelData[2] ? "#" + modelData[2] : ""; color: App.header.accent; font.pixelSize: 18 }
                }
            }
        }
        Big {
            x: 24; y: 48; width: strRow.x - 24 - 22; height: 100; verticalAlignment: Text.AlignVCenter
            text: dash.mine.rank ? "#" + dash.mine.rank : "–"
            font.pixelSize: 84; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 40
        }
        Small { x: 28; y: 150; width: strRow.x - 28 - 16; elide: Text.ElideRight
                text: dash.mine.rank ? "OF " + (dash.d.strength || []).length + " NHL TEAMS" : "YOUR TEAM IS NOT AN NHL CLUB" }

    }

    Panel {
        id: projP
        x: 676; y: 200; width: 560; height: 290
        readonly property int rowH: 34
        readonly property int fit: Math.max(1, Math.floor((height - 72 - 8) / rowH))
        readonly property bool watch: win.dashMode === "watch"     // season-end forecast (breakout watch)
        readonly property var risers: watch ? (dash.d.watch || []).filter(x => x.d >= 0) : (dash.d.risers || [])
        readonly property var fallers: watch ? (dash.d.watch || []).filter(x => x.d < 0).reverse() : (dash.d.fallers || [])
        // as many rows as fit: the biggest risers, and up to 2 of the biggest fallers kept in view
        readonly property var rows: {
            var nf = Math.min(fallers.length, Math.max(fit - risers.length, Math.min(2, fallers.length)))
            var nr = Math.min(risers.length, fit - nf)
            return risers.slice(0, nr).concat(fallers.slice(0, nf))
        }
        readonly property int total: risers.length + fallers.length
        Row { x: 24; y: 22; spacing: 8
              Hdr { text: (projP.watch ? "SEASON END" : "PROJECTIONS")
                          + (projP.total > projP.rows.length ? " · " + projP.rows.length + " OF " + projP.total : "") }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: projP.watch ? "Forecast of each player's overall at the end of the regular season, " + (dash.d.watchTarget || "") + " (estimate): green breakout, red slide, amber stalled by ice time."
                                      : "The projected overall the game stores for each player. What the game uses it for is not verified yet." } }
        Row { anchors.right: parent.right; anchors.rightMargin: 16; y: 14; spacing: 6
              Chip { text: "GAME"; primary: !projP.watch; height: 28; fontSize: 13; onClicked: win.dashMode = "proj" }
              Chip { text: "FORECAST"; primary: projP.watch; height: 28; fontSize: 13; onClicked: win.dashMode = "watch" } }
        Txt { x: 24; y: 120; visible: projP.total === 0
              text: projP.watch ? "NO FORECAST CHANGES IN YOUR ORGANISATION" : "NO PROJECTED CHANGES ON YOUR ROSTER"; color: "#B9B9C0"; font.pixelSize: 19 }
        Column {
            x: 24; y: 72; spacing: 4
            Repeater {
                model: projP.rows
                Item {
                    required property var modelData
                    width: 512; height: 30
                    Txt { width: 176; elide: Text.ElideRight; text: modelData.name; font.pixelSize: 21
                          color: modelData.flag === "BREAKOUT" ? "#3DDC5A" : modelData.flag === "SLIDE" ? "#FF5A5A"
                               : modelData.flag === "STALLED" ? "#FFB547" : "white" }
                    Txt { x: 186; width: 130; elide: Text.ElideRight; text: modelData.pos + " · " + modelData.age; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 18 }
                    Txt { x: 330; text: modelData.cur + "  →  " + modelData.proj; font.pixelSize: 21 }
                    Delta { anchors.right: parent.right; value: modelData.d; font.pixelSize: 19 }
                }
            }
        }
    }

    Panel {
        x: 1256; y: 200; width: 630; height: 290
        Hdr { x: 24; y: 22; text: "ROSTER" }
        Row {
            x: 24; y: 56; spacing: 44
            Repeater {
                model: dash.d.roster ? [[dash.d.roster.count, "PLAYERS"], [Number(dash.d.roster.avg).toFixed(1), "AVG AGE"],
                                        [dash.d.roster.u23, "AGE 23 OR UNDER"], [dash.d.roster.o30, "AGE 30+"]] : []
                Column { required property var modelData; Big { text: modelData[0]; font.pixelSize: 40 } Small { text: modelData[1] } }
            }
        }
        Rectangle { x: 24; y: 150; width: parent.width - 48; height: 1; color: "#30FFFFFF" }
        Hdr { x: 24; y: 166; text: "SAVE" }
        Txt { x: 24; y: 188; width: parent.width - 48; elide: Text.ElideRight; text: dash.d.save ? dash.d.save.pending : ""; font.pixelSize: 20 }
        Txt { x: 24; y: 214; width: parent.width - 48; elide: Text.ElideRight; text: dash.d.save ? (dash.d.save.last || dash.d.save.backup) : ""; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 18 }
        Txt { x: 24; y: 240; width: parent.width - 48; elide: Text.ElideRight; text: dash.d.save ? dash.d.save.file : ""; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 18 }
        Small { x: 24; y: 264; width: parent.width - 48; elide: Text.ElideRight; visible: dash.d.save && dash.d.save.locked > 0; color: "#FFB547"; font.pixelSize: 13
                text: dash.d.save ? dash.d.save.locked + " PLAYERS LOCKED TO 'THIS SEASON ONLY' EDITS" : "" }
        MouseArea { x: 0; y: 160; width: parent.width; height: 130; cursorShape: Qt.PointingHandCursor; onClicked: win.go("review") }
    }

    // what comes next (the Calendar page's milestones; the full power rankings are on Teams)
    Panel {
        id: nextP
        x: 96; y: 510; width: 760; height: 450 + dash.ex
        readonly property var ms: Calendar.milestones.filter(m => m.state !== "past")
        readonly property var stateColor: ({ now: "#3DDC5A", soon: "#FFB547", later: "#C9C9D0" })
        Hdr { x: 24; y: 22; text: "NEXT UP" }
        Txt { x: 24; y: 50; width: parent.width - 48; elide: Text.ElideRight; font.pixelSize: 26
              text: (Calendar.info && Calendar.info.next) || "" }
        Rectangle { x: 16; y: 92; width: parent.width - 32; height: 1; color: "#30FFFFFF" }
        Column {
            x: 0; y: 96; width: parent.width
            Repeater {
                model: nextP.ms.slice(0, Math.max(1, Math.floor((nextP.height - 104) / 46)))
                Item {
                    required property var modelData
                    width: nextP.width; height: 46
                    Rectangle { anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; color: "#18FFFFFF"; visible: nma.containsMouse && !!modelData.page }
                    Small { x: 24; anchors.verticalCenter: parent.verticalCenter; width: 150; elide: Text.ElideRight; text: modelData.date; font.pixelSize: 15 }
                    Txt { x: 180; anchors.verticalCenter: parent.verticalCenter; width: 420; elide: Text.ElideRight; text: modelData.name; font.pixelSize: 19 }
                    Txt { anchors.right: parent.right; anchors.rightMargin: 24; anchors.verticalCenter: parent.verticalCenter; text: modelData.until; font.pixelSize: 17
                          color: nextP.stateColor[modelData.state] || "#C9C9D0" }
                    MouseArea { id: nma; anchors.fill: parent; hoverEnabled: true; enabled: !!modelData.page
                                cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: win.go(modelData.page) }
                }
            }
        }
    }

    Panel {
        id: movP
        x: 876; y: 510; width: 600; height: 450 + dash.ex
        readonly property var mv: dash.d.movers || ({})
        readonly property int fit: Math.max(1, Math.floor((height - 72 - 8) / 35))
        Row { x: 24; y: 22; spacing: 8
              Hdr { text: "MOVERS" + (movP.mv.state === "ok" ? " · SINCE " + movP.mv.since : "") }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "Overall changes since the last snapshot (taken when the app opens), your team first." } }
        Small { x: 24; y: 44; width: parent.width - 48; elide: Text.ElideRight; font.pixelSize: 12
                text: movP.mv.state === "ok" ? movP.mv.total + " PLAYERS" : "NO SNAPSHOT YET" }
        Txt {
            x: 24; y: 90; width: 552; wrapMode: Text.WordWrap; color: "#B9B9C0"; font.pixelSize: 19
            visible: movP.mv.state !== "ok" || movP.mv.rows.length === 0
            text: movP.mv.state === "loading" ? "COMPARING WITH THE LAST SNAPSHOT…"
                : movP.mv.state === "error" ? "COULD NOT COMPARE: " + movP.mv.text
                : movP.mv.state === "ok" ? "NO OVERALL CHANGED SINCE " + movP.mv.since
                : "NO EARLIER SNAPSHOT OF THIS SAVE YET. AFTER THE GAME SAVES AGAIN (A SIM, A TRADE), THE NEXT START OF THE MANAGER SHOWS WHO ROSE AND FELL HERE."
        }
        Column {
            x: 0; y: 72; width: parent.width; visible: movP.mv.state === "ok"
            Repeater {
                model: (movP.mv.rows || []).slice(0, movP.fit)
                Item {
                    required property var modelData
                    width: 600; height: 35
                    Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                    Txt { x: 24; width: 236; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: modelData.name; font.pixelSize: 20; color: modelData.mine ? App.header.accent : "white" }
                    Txt { x: 270; width: 120; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: modelData.abbr + " · " + modelData.pos; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 18 }
                    Txt { x: 400; anchors.verticalCenter: parent.verticalCenter; text: modelData.from + "  →  " + modelData.to; font.pixelSize: 20 }
                    Delta { anchors.right: parent.right; anchors.rightMargin: 24; anchors.verticalCenter: parent.verticalCenter; value: modelData.d; font.pixelSize: 19 }
                }
            }
        }
    }

    Panel {      // the roster alerts feed (full list, injuries and send-down order on the Roster page)
        id: alertP
        x: 1496; y: 510; width: 390; height: 450 + dash.ex
        readonly property var rows: Roster.alerts
        readonly property int fit: Math.max(1, Math.floor((height - 70 - 8) / 52))
        Hdr { x: 24; y: 22; text: "ROSTER ALERTS" + (alertP.rows.length ? " · " + alertP.rows.length : "") + (Roster.info.newCount ? " · " + Roster.info.newCount + " NEW" : "") }
        Txt { x: 24; y: 90; width: parent.width - 48; wrapMode: Text.WordWrap; visible: Roster.info.ready && alertP.rows.length === 0
              text: "NOTHING TO FLAG"; color: "#B9B9C0"; font.pixelSize: 19 }
        Column {
            x: 0; y: 70; width: parent.width
            Repeater {
                model: alertP.rows.slice(0, alertP.fit)
                Item {
                    required property var modelData
                    readonly property bool named: (modelData.short || "") !== ""
                    width: 390; height: 52
                    Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                    Rectangle {
                        x: 24; y: 8; width: 70; height: 20; radius: 3; color: modelData.color
                        Text { anchors.centerIn: parent; text: modelData.tag; color: "#111"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 13 }
                    }
                    Txt { x: 104; y: 4; width: parent.width - 104 - 24; elide: Text.ElideRight; visible: parent.named
                          text: modelData.short; font.pixelSize: 19; color: modelData["new"] ? App.header.accent : "white" }
                    Small { x: 104; y: parent.named ? 29 : 6; width: parent.width - 104 - 24; elide: Text.ElideRight
                            wrapMode: parent.named ? Text.NoWrap : Text.WordWrap; maximumLineCount: parent.named ? 1 : 2
                            text: modelData.text; font.pixelSize: 13; color: parent.named ? "#B9B9C0" : "white" }
                }
            }
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: win.go("roster") }
    }
}
