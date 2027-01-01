import QtQuick
import Nhl27

// Calendar (advice only): the club's schedule and results with back-to-backs, the season's
// milestones with countdowns from the league date (each opens the page it matters for), and one game day of the league.
Item {
    id: cp
    readonly property var i: Calendar.info || ({})
    readonly property real ex: win.extra
    readonly property var stateColor: ({ past: "#80FFFFFF", now: "#3DDC5A", soon: "#FFB547", later: "#C9C9D0" })

    Row {
        x: 560; y: 146; spacing: 10        // clear of the wide page title
        Drop { label: "CLUB"; value: cp.i.club || ""; options: cp.i.clubs || []; onPicked: (v) => Calendar.setClub(v) }
        Chip { visible: cp.i.ready && !cp.i.mine; text: "MY CLUB"; height: 38; fontSize: 16; onClicked: Calendar.mine() }
        Small { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15
                text: cp.i.ready ? "SEASON " + cp.i.season + "  ·  TODAY " + cp.i.today : (cp.i.error ? "COULD NOT READ THE SCHEDULE: " + cp.i.error : "") }
    }

    // ------------------------------------------------------------ the club's schedule
    Panel {
        id: schP
        x: 96; y: 200; width: 780; height: 760 + cp.ex
        //                      DATE STAGE GAME OPPONENT RESULT REST
        readonly property var cx: [24,  196,  330, 400,     596,   676]
        Hdr { x: 24; y: 22; text: "SCHEDULE · " + (cp.i.stage ? cp.i.stage + " " : "") + (cp.i.record || "") }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 8
            Chip { text: "REMAINING (" + (cp.i.left || 0) + ")"; primary: cp.i.scope === "remaining"; height: 32; fontSize: 15; onClicked: Calendar.setScope("remaining") }
            Chip { text: "ALL GAMES"; primary: cp.i.scope === "all"; height: 32; fontSize: 15; onClicked: Calendar.setScope("all") }
        }
        Small { x: 24; y: 44; width: parent.width - 48; elide: Text.ElideRight; font.pixelSize: 15
                text: (cp.i.goals ? cp.i.goals + " · " : "") + (cp.i.check || "") }
        Txt { x: 24; y: 66; width: parent.width - 48; elide: Text.ElideRight; text: cp.i.left ? cp.i.next || "" : "SEASON PLAYED"; font.weight: Font.DemiBold; font.pixelSize: 19 }
        Repeater {
            model: ["DATE", "STAGE", "GAME", "OPPONENT", "RESULT", "REST"]
            Small { required property string modelData; required property int index; x: schP.cx[index]; y: 100; text: modelData; color: App.header.accent }
        }
        Txt { x: 24; y: 132; visible: cp.i.ready && Calendar.games.length === 0; text: "NO GAMES LEFT ON THIS SEASON'S SCHEDULE"; color: "#B9B9C0"; font.pixelSize: 19 }
        ListView {
            id: gl
            x: 0; y: 124; width: parent.width; height: Math.floor((parent.height - 124 - 10) / 32) * 32; clip: true
            model: Calendar.games
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: gr
                required property var modelData
                width: gl.width; height: 32
                Rectangle { anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; radius: 3; visible: gr.modelData.today; color: "#22FFFFFF" }
                Rectangle { x: 12; y: 6; width: 4; height: 20; visible: gr.modelData.b2b; color: "#FFB547" }
                Txt { x: schP.cx[0]; anchors.verticalCenter: parent.verticalCenter; text: gr.modelData.date; font.weight: Font.DemiBold; font.pixelSize: 17
                      color: gr.modelData.played ? "#B9B9C0" : "white" }
                Small { x: schP.cx[1]; width: 128; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: gr.modelData.stage; font.pixelSize: 15 }
                Txt { x: schP.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: gr.modelData.where + " " + gr.modelData.opp; font.pixelSize: 18 }
                Small { x: schP.cx[3]; width: 186; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: gr.modelData.oppName; font.pixelSize: 15 }
                Txt { x: schP.cx[4]; width: schP.cx[5] - schP.cx[4] - 8; anchors.verticalCenter: parent.verticalCenter
                      text: gr.modelData.result; font.pixelSize: 17; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 11
                      color: !gr.modelData.played ? "#B9B9C0" : gr.modelData.win ? "#3DDC5A" : "#FF8A8A" }
                Small { x: schP.cx[5]; width: schP.width - schP.cx[5] - 20; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                        text: gr.modelData.rest; font.pixelSize: 15; color: gr.modelData.rest === "BACK-TO-BACK" ? "#FFB547" : "#B9B9C0" }
            }
        }
    }

    // ------------------------------------------------------------ milestones
    Panel {
        id: msP
        x: 896; y: 200; width: 560; height: 760 + cp.ex
        Row {
            x: 24; y: 22; spacing: 10
            Hdr { text: "MILESTONES" }
            Info { anchors.verticalCenter: parent.verticalCenter; tip: "From the save's task calendar, the schedule, or the decoded rules (marked RULE). Click one to open its page." }
        }
        ListView {
            id: ml
            x: 0; y: 70; width: parent.width; height: parent.height - 80; clip: true
            model: Calendar.milestones
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: mr
                required property var modelData
                width: ml.width; height: 60
                opacity: mr.modelData.state === "past" ? 0.55 : 1
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                Small { x: 24; y: 8; text: mr.modelData.date; font.pixelSize: 15 }
                Txt { anchors.right: parent.right; anchors.rightMargin: 24; y: 6; text: mr.modelData.until; color: cp.stateColor[mr.modelData.state] || "white"; font.pixelSize: 16 }
                Txt { x: 24; y: 28; width: parent.width - 48 - 150; elide: Text.ElideRight; text: mr.modelData.name; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Small { anchors.right: parent.right; anchors.rightMargin: 24; y: 32; font.pixelSize: 15
                        text: mr.modelData.source + (mr.modelData.page ? "  ·  OPEN ⟶" : ""); color: mr.modelData.page ? App.header.accent : "#B9B9C0" }
                MouseArea { anchors.fill: parent; enabled: mr.modelData.page !== ""; cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: Calendar.openPage(mr.modelData.page) }
            }
        }
    }

    // ------------------------------------------------------------ one game day of the league
    Panel {
        id: dayP
        x: 1476; y: 200; width: 410; height: 760 + cp.ex
        Hdr { x: 24; y: 22; text: "LEAGUE DAY" }
        Row {
            x: 24; y: 50; spacing: 8
            Chip { text: "‹"; height: 34; width: 44; fontSize: 18; onClicked: Calendar.stepDay(-1) }
            Chip { text: "NEXT GAME DAY"; height: 34; fontSize: 14; onClicked: Calendar.stepDay(0) }
            Chip { text: "›"; height: 34; width: 44; fontSize: 18; onClicked: Calendar.stepDay(1) }
        }
        Txt { x: 24; y: 96; text: cp.i.day || ""; font.weight: Font.ExtraBold; font.pixelSize: 22 }
        ListView {
            id: dl
            x: 0; y: 132; width: parent.width; height: parent.height - 142; clip: true
            model: Calendar.day
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: dr
                required property var modelData
                width: dl.width; height: 34
                Rectangle { anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; radius: 3; visible: dr.modelData.mine; color: "#22FFFFFF" }
                Txt { x: 24; anchors.verticalCenter: parent.verticalCenter; text: dr.modelData.away + "  @  " + dr.modelData.home; font.pixelSize: 18 }
                Txt { x: 170; anchors.verticalCenter: parent.verticalCenter; text: dr.modelData.score; color: "#C9C9D0"; font.pixelSize: 17 }
                Small { anchors.right: parent.right; anchors.rightMargin: 24; anchors.verticalCenter: parent.verticalCenter; text: dr.modelData.stage; font.pixelSize: 15 }
            }
        }
    }
}
