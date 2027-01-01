import QtQuick
import Nhl27

// Talks (Conversations): TACTICS = tactics-talk odds for the whole club; PLAYERS = one player's talks today;
// COACH = the head coach's talks. Data from the game's conversation tables (advice only).
Item {
    id: tp
    readonly property var i: Talks.info || ({})
    readonly property real ex: win.extra
    readonly property string tab: tp.i.tab || "tactics"

    // a titled table: heads/keys/xs = column headers, row fields and x positions; an "odds" cell with a tip shows (i)
    component OddsTable: Column {
        id: ot
        property string title: ""
        property string tip: ""
        property string note: ""
        property var rows: []
        property var heads: []
        property var keys: []
        property var xs: []
        property int w: 560
        width: w; spacing: 0
        Row {
            height: 30; spacing: 8
            Small { text: ot.title; color: App.header.accent; font.pixelSize: 15; anchors.verticalCenter: parent.verticalCenter }
            Info { visible: ot.tip !== ""; tip: ot.tip; anchors.verticalCenter: parent.verticalCenter }
        }
        Item {
            width: ot.w; height: 22
            Repeater {
                model: ot.heads
                Small { required property string modelData; required property int index
                        x: ot.xs[index]; text: modelData; color: "#90FFFFFF"; font.pixelSize: 14 }
            }
        }
        Repeater {
            model: ot.rows
            Item {
                id: orow
                required property var modelData
                width: ot.w; height: 30
                Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: "#12FFFFFF" }
                Row {
                    x: 0; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                    Txt { text: orow.modelData.label; font.pixelSize: 17; font.weight: Font.DemiBold
                          width: Math.min(implicitWidth, ot.xs[1] - 14 - (cur.visible ? cur.width + 8 : 0)); elide: Text.ElideRight }
                    Tag { id: cur; visible: !!orow.modelData.current; anchors.verticalCenter: parent.verticalCenter
                          text: orow.modelData.currentSure === false ? "CURRENT?" : "CURRENT"
                          tint: orow.modelData.currentSure === false ? "#FFB547" : "#3DDC5A"; tip: orow.modelData.currentTip || "" }
                }
                Repeater {
                    model: ot.keys.length - 1
                    Row {
                        required property int index
                        readonly property string key: ot.keys[index + 1]
                        x: ot.xs[index + 1]; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                        Txt { text: orow.modelData[parent.key] || ""; font.pixelSize: parent.key === "effect" ? 15 : 17
                              font.weight: parent.key === "odds" ? Font.Bold : Font.Normal
                              color: parent.key === "odds" && orow.modelData.tip ? "#FFB547"
                                   : parent.key === "effect" ? "#C9C9D0" : "#EDEDED"
                              width: parent.key === "effect" ? Math.min(implicitWidth, ot.w - ot.xs[index + 1]) : implicitWidth
                              elide: Text.ElideRight }
                        Info { visible: parent.key === "odds" && !!orow.modelData.tip; tint: "#FFB547"; tip: orow.modelData.tip || ""
                               anchors.verticalCenter: parent.verticalCenter }
                    }
                }
            }
        }
        Small { visible: ot.note !== ""; text: ot.note; color: "#B9B9C0"; font.pixelSize: 14; height: 24; verticalAlignment: Text.AlignVCenter }
    }

    // topic chips: green = offered today, grey = not offered, amber = depends on an input not read
    component TopicRow: Row {
        id: trw
        property var topics: []
        spacing: 8
        Repeater {
            model: trw.topics
            Tag { required property var modelData; text: modelData.label; tint: modelData.color; tip: modelData.tip }
        }
    }

    // which talk shows is picked by the rail group's tabs (Lines: tactics; Morale: players, coach)

    // ------------------------------------------------------------ TACTICS
    Panel {
        id: tlP
        visible: tp.tab === "tactics"
        x: 96; y: 200; width: 1790; height: 760 + tp.ex
        //                      PLAYER POS  AGE  LINE OWN  FIT  BOUGHT OPENER L1   L2    L3    L4    PP·PK HINT
        readonly property var cx: [24,  250, 310, 370, 450, 570, 740,   870,   990, 1100, 1210, 1320, 1440, 1560]
        Row {
            x: 24; y: 22; spacing: 10
            Hdr { text: "TACTICS TALKS · " + (tp.i.club || "") }
            Info { anchors.verticalCenter: parent.verticalCenter; tip: tp.i.tip || "" }
        }
        Small { anchors.right: parent.right; anchors.rightMargin: 24; y: 24; font.pixelSize: 14
                text: (tp.i.now || 0) + " TALK NOW · " + (tp.i.bought || 0) + " BOUGHT IN" }
        Txt { x: 24; y: 92; visible: !tp.i.ready; text: tp.i.error || "NO PLAYERS"; color: "#B9B9C0"; font.pixelSize: 19 }
        Repeater {
            model: [{t: "PLAYER"}, {t: "POS"}, {t: "AGE"}, {t: "LINE"}, {t: "OWN PLAY", tip: "moraleTip"},
                    {t: "FIT", tip: "fitTip"}, {t: "BOUGHT IN"}, {t: "OPENER"}, {t: "LINE 1"}, {t: "LINE 2"},
                    {t: "LINE 3"}, {t: "LINE 4"}, {t: "PP · PK", tip: "ppTip"}, {t: ""}]
            Row {
                required property var modelData; required property int index
                x: tlP.cx[index]; y: 64; spacing: 6
                Small { text: modelData.t; color: App.header.accent; anchors.verticalCenter: parent.verticalCenter }
                Info { visible: !!modelData.tip; anchors.verticalCenter: parent.verticalCenter; tip: modelData.tip ? (tp.i[modelData.tip] || "") : "" }
            }
        }
        ListView {
            id: tl
            x: 0; y: 90; width: parent.width; height: Math.floor((parent.height - 90 - 10) / 36) * 36; clip: true
            model: tp.tab === "tactics" ? Talks.rows : []
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: tr
                required property var modelData
                width: tl.width; height: 36
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#12FFFFFF" }
                Txt { x: tlP.cx[0]; width: 210; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: tr.modelData.short; font.pixelSize: 20 }
                Txt { x: tlP.cx[1]; anchors.verticalCenter: parent.verticalCenter; text: tr.modelData.pos; font.weight: Font.DemiBold; font.pixelSize: 18 }
                Txt { x: tlP.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: tr.modelData.age; color: "#C9C9D0"; font.pixelSize: 18 }
                Txt { x: tlP.cx[3]; anchors.verticalCenter: parent.verticalCenter; text: tr.modelData.line; color: "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 18 }
                Txt { x: tlP.cx[4]; anchors.verticalCenter: parent.verticalCenter; text: tr.modelData.morale; font.weight: Font.Bold; font.pixelSize: 19
                      color: tr.modelData.moraleLow ? "#3DDC5A" : "#FFB547" }
                Row {
                    x: tlP.cx[5]; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                    Txt { width: 38; text: tr.modelData.fit; font.weight: Font.ExtraBold; font.pixelSize: 20 }
                    Rectangle { width: lt.implicitWidth + 12; height: 22; radius: 3; color: tr.modelData.labelColor; anchors.verticalCenter: parent.verticalCenter
                        Text { id: lt; anchors.centerIn: parent; text: tr.modelData.label; color: "#111"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 14 } }
                }
                Txt { x: tlP.cx[6]; anchors.verticalCenter: parent.verticalCenter; text: tr.modelData.bought || "–"; color: tr.modelData.bought ? "#3DDC5A" : "#80FFFFFF"; font.pixelSize: 18 }
                Txt { x: tlP.cx[7]; anchors.verticalCenter: parent.verticalCenter; text: tr.modelData.opener; font.weight: Font.Bold; font.pixelSize: 19 }
                Repeater {
                    model: tr.modelData.lines
                    Txt { required property var modelData; required property int index
                          x: tlP.cx[8 + index]; anchors.verticalCenter: parent.verticalCenter; text: modelData.text; font.pixelSize: 18
                          color: modelData.on ? "#EDEDED" : "#80FFFFFF" }
                }
                Row {
                    x: tlP.cx[12]; anchors.verticalCenter: parent.verticalCenter; spacing: 10
                    Txt { text: "PP"; font.weight: Font.Bold; font.pixelSize: 17; color: tr.modelData.pp ? "#3DDC5A" : "#40FFFFFF" }
                    Txt { text: "PK"; font.weight: Font.Bold; font.pixelSize: 17; color: tr.modelData.pk ? "#3DDC5A" : "#40FFFFFF" }
                }
                Tag { x: tlP.cx[13]; anchors.verticalCenter: parent.verticalCenter; text: tr.modelData.hint; tint: tr.modelData.hintColor; tip: tr.modelData.hintTip }
                MouseArea { anchors.fill: parent; z: -1; cursorShape: Qt.PointingHandCursor; onDoubleClicked: Talks.openPlayer(tr.modelData.rec) }
            }
        }
    }

    // ------------------------------------------------------------ PLAYERS
    Panel {
        id: plP
        visible: tp.tab === "players"
        x: 96; y: 200; width: 520; height: 760 + tp.ex
        //                     PLAYER POS AGE TYPE ADP OWN
        readonly property var cx: [24, 214, 262, 312, 420, 466]
        Hdr { x: 24; y: 22; text: tp.i.club || "" }
        Repeater {
            model: ["PLAYER", "POS", "AGE", "TYPE", "ADP", "OWN"]
            Small { required property string modelData; required property int index; x: plP.cx[index]; y: 64; text: modelData; color: App.header.accent }
        }
        ListView {
            id: pl
            x: 0; y: 90; width: parent.width; height: Math.floor((parent.height - 90 - 10) / 32) * 32; clip: true
            model: tp.tab === "players" ? Talks.players : []
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: prow
                required property var modelData
                width: pl.width; height: 32
                Rectangle { x: 8; width: parent.width - 16; height: parent.height - 2; radius: 3; visible: prow.modelData.sel; color: "#EDEDED" }
                readonly property color fg: prow.modelData.sel ? "#111" : "#EDEDED"
                Txt { x: plP.cx[0]; width: 184; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: prow.modelData.short; color: prow.fg; font.pixelSize: 18 }
                Txt { x: plP.cx[1]; anchors.verticalCenter: parent.verticalCenter; text: prow.modelData.pos; color: prow.fg; font.weight: Font.DemiBold; font.pixelSize: 16 }
                Txt { x: plP.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: prow.modelData.age; color: prow.fg; font.pixelSize: 16 }
                Txt { x: plP.cx[3]; width: 104; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: prow.modelData.type; color: prow.fg; font.pixelSize: 15 }
                Txt { x: plP.cx[4]; anchors.verticalCenter: parent.verticalCenter; text: prow.modelData.adapt; color: prow.fg; font.pixelSize: 16 }
                Txt { x: plP.cx[5]; anchors.verticalCenter: parent.verticalCenter; text: prow.modelData.morale; color: prow.fg; font.weight: Font.Bold; font.pixelSize: 16 }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Talks.select(prow.modelData.rec)
                            onDoubleClicked: Talks.openPlayer(prow.modelData.rec) }
            }
        }
    }
    Panel {
        id: pdP
        visible: tp.tab === "players"
        readonly property var p: tp.tab === "players" ? (Talks.player || ({})) : ({})
        x: 636; y: 200; width: 1250; height: 760 + tp.ex
        Row {
            x: 24; y: 22; spacing: 10
            Hdr { text: pdP.p.name || "" }
            Info { anchors.verticalCenter: parent.verticalCenter; tip: tp.i.playersTip || "" }
        }
        Small { anchors.right: parent.right; anchors.rightMargin: 24; y: 24; font.pixelSize: 14
                text: (pdP.p.line || "") + "  ·  ADAPTABILITY " + (pdP.p.adapt ?? "") + "  ·  OWN PLAY " + (pdP.p.morale ?? "") }
        Txt { x: 24; y: 92; visible: !!pdP.p.error; text: pdP.p.error || ""; color: "#FF5A5A"; font.pixelSize: 17 }
        TopicRow { x: 24; y: 60; topics: pdP.p.topics || [] }
        Column {
            x: 24; y: 104; spacing: 16
            OddsTable { title: "ON-ICE PLAY"; w: 580; opacity: pdP.p.onIceOpen === false ? 0.5 : 1; rows: pdP.p.onice || []; visible: rows.length > 0
                        heads: ["TALK", "ACCEPT"]; keys: ["label", "odds"]; xs: [0, 250] }
            OddsTable { title: "POSITION"; w: 580; opacity: pdP.p.onIceOpen === false ? 0.5 : 1; rows: pdP.p.positions || []; visible: rows.length > 0
                        heads: ["CHANGE", "ACCEPT", "1 MONTH", "2 MONTHS"]; keys: ["label", "odds", "m1", "m2"]; xs: [0, 250, 380, 480]
                        note: "ON SUCCESS: " + (pdP.p.posDone || "") }
            OddsTable { title: "CLAUSE"; w: 580; rows: pdP.p.clause || []; visible: rows.length > 0
                        heads: ["TALK", "ACCEPT", "EFFECT"]; keys: ["label", "odds", "effect"]; xs: [0, 250, 380] }
        }
        Column {
            x: 640; y: 104; spacing: 16
            OddsTable { title: "PLAY STYLE"; w: 596; opacity: pdP.p.onIceOpen === false ? 0.5 : 1; rows: pdP.p.styles || []; visible: rows.length > 0
                        heads: ["STYLE", "ACCEPT", "1 MONTH", "2 MONTHS"]; keys: ["label", "odds", "m1", "m2"]; xs: [0, 250, 380, 480]
                        note: "ON SUCCESS: " + (pdP.p.styleDone || "") }
            OddsTable { title: "INJURY"; w: 596; rows: pdP.p.injury || []; visible: rows.length > 0
                        heads: ["ANSWER", "ACCEPT", "EFFECT"]; keys: ["label", "odds", "effect"]; xs: [0, 250, 380] }
            Column {
                visible: (pdP.p.offseason || []).length > 0; spacing: 0
                Row {
                    height: 30; spacing: 8
                    Small { text: "OFFSEASON DEVELOPMENT"; color: App.header.accent; font.pixelSize: 15; anchors.verticalCenter: parent.verticalCenter }
                    Info { tip: tp.i.offTip || ""; anchors.verticalCenter: parent.verticalCenter }
                }
                Grid {
                    columns: 2; columnSpacing: 24; rowSpacing: 0
                    Repeater {
                        model: pdP.p.offseason || []
                        Item {
                            required property var modelData
                            width: 286; height: 26
                            Txt { text: modelData.label; font.pixelSize: 15; font.weight: Font.DemiBold; width: 120; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter }
                            Txt { x: 126; text: modelData.effect; font.pixelSize: 14; color: "#C9C9D0"; width: 160; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ COACH
    Panel {
        id: chP
        visible: tp.tab === "coach"
        readonly property var c: tp.tab === "coach" ? (Talks.coach || ({})) : ({})
        x: 96; y: 200; width: 1790; height: 760 + tp.ex
        Row {
            x: 24; y: 22; spacing: 10
            Hdr { text: "HEAD COACH · " + (tp.i.club || "") }
            Info { anchors.verticalCenter: parent.verticalCenter; tip: tp.i.coachTip || "" }
        }
        Small { anchors.right: parent.right; anchors.rightMargin: 24; y: 24; font.pixelSize: 14; text: "COACHING STYLE " + (chP.c.style || "?") }
        TopicRow { x: 24; y: 60; topics: chP.c.topics || [] }
        Column {
            x: 24; y: 104; spacing: 16
            OddsTable { title: "SEASON GOAL"; w: 560; rows: chP.c.goals || []
                        heads: ["ANSWER", "COACH", "EFFECT"]; keys: ["label", "odds", "effect"]; xs: [0, 210, 320] }
            OddsTable { title: "PRESEASON FOCUS"; tip: tp.i.focusTip || ""; w: 560; rows: chP.c.focus || []
                        heads: ["FOCUS", "COACH", "ALL PLAYERS"]; keys: ["label", "odds", "effect"]; xs: [0, 210, 320] }
        }
        Column {
            x: 624; y: 104; spacing: 16
            OddsTable { title: "COACHING STYLE"; w: 560; rows: chP.c.styles || []
                        heads: ["STYLE", "COACH", "EFFECT"]; keys: ["label", "odds", "effect"]; xs: [0, 210, 320] }
            OddsTable { title: "PLAYOFF MATCHUP"; w: 560; rows: chP.c.playoff || []
                        heads: ["PREP", "COACH", "SERIES EFFECT"]; keys: ["label", "odds", "effect"]; xs: [0, 210, 320] }
        }
        Column {
            x: 1224; y: 104; spacing: 16
            OddsTable { title: "ICE TIME · FORWARDS"; w: 552; rows: chP.c.fwd || []
                        heads: ["SHAPE", "COACH", "EFFECT"]; keys: ["label", "odds", "effect"]; xs: [0, 210, 320] }
            OddsTable { title: "ICE TIME · DEFENSE"; w: 552; rows: chP.c.def || []
                        heads: ["SHAPE", "COACH", "EFFECT"]; keys: ["label", "odds", "effect"]; xs: [0, 210, 320] }
        }
    }
}
