import QtQuick
import Nhl27

// Free agents (advice only): the free-agent pool and the RFAs other clubs hold, with what each would
// add to your club (nhl27core.freeagency), your cap room and roster gaps, the game's contract ask (nhl27core.asks),
// the open bids, decision day and likely destination (nhl27core.famarket); RE-SIGN = your expiring players and RFAs.
// GAME VIEW (fog of war on): overall, potential and value as your pro scouts report them, with the game's doubt mark.
Item {
    id: fp
    readonly property var i: FreeAgents.info || ({})
    readonly property var c: FreeAgents.card || ({})
    readonly property real ex: win.extra
    readonly property bool rs: fp.i.mode === "resign"

    Row {
        x: 620; y: 146; spacing: 10       // clear of the wide page title
        Chip { text: "FREE AGENTS (" + (fp.i.ufa || 0) + ")"; primary: fp.i.mode === "ufa"; height: 36; fontSize: 16; onClicked: FreeAgents.setMode("ufa") }
        Chip { text: "RFA OFFER SHEETS (" + (fp.i.rfa || 0) + ")"; primary: fp.i.mode === "rfa"; height: 36; fontSize: 16; onClicked: FreeAgents.setMode("rfa") }
        Chip { text: "RE-SIGN (" + (fp.i.resign || 0) + ")"; primary: fp.rs; height: 36; fontSize: 16; onClicked: FreeAgents.setMode("resign") }
        Item { width: 14; height: 1 }
        Repeater {
            model: ["ALL", "F", "D", "G"]
            Chip { required property string modelData; text: modelData; primary: fp.i.group === modelData
                   height: 36; fontSize: 16; width: 52; onClicked: FreeAgents.setGroup(modelData) }
        }
        Drop { label: "FIT"; value: fp.i.fit || "ALL"; options: fp.i.fitOptions || []; height: 36
               onPicked: (v) => FreeAgents.setFit(v) }
        Item { width: 14; height: 1 }
        Tag { anchors.verticalCenter: parent.verticalCenter; visible: !fp.rs
              text: fp.i.window ? "CPU BIDDING OPEN" : "CPU BIDDING CLOSED"; tint: fp.i.window ? "#3DDC5A" : "#B9B9C0"
              tip: fp.i.windowTip || "" }
    }

    Panel {
        id: listP
        x: 96; y: 200; width: 1180; height: 760 + fp.ex
        //                        PLAYER POS  AGE  OVR  NEXT UP   FIT  POTENTIAL VALUE ASK  BIDS  DECIDES
        readonly property var cx: [24,   258, 298, 340, 422, 486, 556, 652,      808,  876, 1040, 1094]
        readonly property var heads: [["PLAYER", "name"], ["POS", ""], ["AGE", "age"], ["OVR", "ovr"], ["NEXT", "next"],
                                      ["UPGRADE", "up"], ["FIT", "fit"], ["POTENTIAL", ""], ["VALUE", "tv"],
                                      [fp.i.mode === "rfa" ? "RIGHTS · ASK" : "ASK (ABOUT)", "ask"], ["BIDS", "bids"],
                                      ["DECIDES", "decides"]]
        //                        PLAYER POS  AGE  OVR  UFA  EXT  MORALE INTEREST TACTICS ASK  LOWEST
        readonly property var rx: [24,   250, 294, 340, 392, 452, 616,   696,     790,    892, 1036]
        readonly property var rheads: [["PLAYER", "name"], ["POS", ""], ["AGE", "age"], ["OVR", "ovr"], ["UFA/RFA", ""],
                                       ["EXTENSION", "pat"], ["MORALE", "morale"], ["INTEREST", "interest"], ["TACTICS", "fit"],
                                       ["ASK", "ask"], ["LOWEST", "low"]]
        Hdr { x: 24; y: 22; width: parent.width - 48; elide: Text.ElideRight
              text: (fp.rs ? "YOUR EXPIRING CONTRACTS AND RFAS"
                     : fp.i.mode === "rfa" ? "RFAS OTHER CLUBS HOLD" : fp.i.game ? "FREE AGENTS YOUR SCOUTS RATE 70+" : "FREE AGENTS, OVERALL 70+")
                    + " · " + (fp.i.count || 0) + " PLAYERS" + (fp.i.game && fp.i.mode === "ufa" && fp.i.unscouted ? " · " + fp.i.unscouted + " NOT SCOUTED, NOT LISTED" : "") }
        Repeater {
            model: fp.rs ? listP.rheads : listP.heads
            Small {
                required property var modelData
                required property int index
                x: (fp.rs ? listP.rx : listP.cx)[index] || 0; y: 62
                text: modelData[0] + (fp.i.sort === modelData[1] && modelData[1] !== "" ? (fp.i.desc ? " ▼" : " ▲") : "")
                color: fp.i.sort === modelData[1] ? "white" : App.header.accent
                MouseArea { anchors.fill: parent; anchors.margins: -6; enabled: modelData[1] !== ""
                            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: FreeAgents.sortBy(modelData[1]) }
            }
        }
        ListView {
            id: list
            x: 0; y: 86; width: parent.width; height: Math.floor((parent.height - 86 - 40) / 36) * 36; clip: true
            visible: !fp.rs
            model: fp.rs ? [] : FreeAgents.rows
            boundsBehavior: Flickable.StopAtBounds
            focus: !fp.rs
            Component.onCompleted: forceActiveFocus()
            onVisibleChanged: if (visible) forceActiveFocus()
            onCurrentIndexChanged: if (currentIndex >= 0 && currentIndex < count) FreeAgents.select(model[currentIndex].rec)
            onModelChanged: currentIndex = -1          // a new filter / sort: no stale row index
            Keys.onReturnPressed: if (currentIndex >= 0) FreeAgents.openPlayer(model[currentIndex].rec)
            delegate: Item {
                id: row
                required property var modelData
                required property int index
                width: list.width; height: 36
                readonly property bool sel: ListView.isCurrentItem
                readonly property color fg: sel ? "#111" : "white"
                SelBar { visible: row.sel; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8 }
                Txt { x: listP.cx[0]; width: 228; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: row.modelData.name; color: row.fg; font.pixelSize: 20 }
                Txt { x: listP.cx[1]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.pos; color: row.fg; font.weight: Font.DemiBold }
                Txt { x: listP.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.age; color: row.fg; font.weight: Font.DemiBold }
                Txt { x: listP.cx[3]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.ovr; color: row.fg; font.weight: Font.ExtraBold; font.pixelSize: 22
                      Small { anchors.left: parent.right; anchors.leftMargin: 2; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.ovrMark; color: row.sel ? "#444" : "#B9B9C0"; font.letterSpacing: 0 } }
                Row {
                    x: listP.cx[4]; anchors.verticalCenter: parent.verticalCenter; spacing: 4
                    Txt { text: row.modelData.next; color: row.fg; font.weight: Font.Bold }
                    Delta { value: row.modelData.dNext; onLight: row.sel; font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
                }
                Txt { x: listP.cx[5]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.Bold
                      text: !row.modelData.upKnown ? "?" : (row.modelData.up > 0 ? "+" : "") + row.modelData.up
                      color: row.modelData.up > 0 ? (row.sel ? "#1E9E38" : "#3DDC5A") : (row.sel ? "#444" : "#B9B9C0") }
                Row {
                    x: listP.cx[6]; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                    FitIcon { anchors.verticalCenter: parent.verticalCenter; size: 14; label: row.modelData.fitLabel; tip: row.modelData.fitTip }
                    Txt { anchors.verticalCenter: parent.verticalCenter; text: row.modelData.fitText; color: row.fg; font.weight: Font.DemiBold; font.pixelSize: 17 }
                }
                Txt { x: listP.cx[7]; width: listP.cx[8] - listP.cx[7] - 10; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: row.modelData.pot; color: row.fg; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Txt { x: listP.cx[8]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.tv; color: row.fg; font.weight: Font.DemiBold }
                Txt { x: listP.cx[9]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.DemiBold; color: row.fg
                      width: listP.cx[10] - listP.cx[9] - 10; elide: Text.ElideRight; font.pixelSize: 17
                      text: fp.i.mode === "rfa" ? row.modelData.club + " · " + row.modelData.ask : row.modelData.ask }
                Txt { x: listP.cx[10]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.bids; font.weight: Font.Bold
                      color: row.modelData.bids === "–" ? (row.sel ? "#444" : "#B9B9C0") : (row.sel ? "#111" : "#FFB547") }
                Txt { x: listP.cx[11]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.decides; color: row.fg
                      font.weight: Font.DemiBold; font.pixelSize: 17 }
                MouseArea { anchors.fill: parent; onClicked: { list.currentIndex = row.index; list.forceActiveFocus() }
                            onDoubleClicked: FreeAgents.openPlayer(row.modelData.rec) }
            }
        }
        ListView {
            id: rlist
            x: 0; y: 86; width: parent.width; height: list.height; clip: true
            visible: fp.rs
            model: fp.rs ? FreeAgents.rows : []
            boundsBehavior: Flickable.StopAtBounds
            focus: fp.rs
            onVisibleChanged: if (visible) forceActiveFocus()
            onCurrentIndexChanged: if (currentIndex >= 0 && currentIndex < count) FreeAgents.select(model[currentIndex].rec)
            onModelChanged: currentIndex = -1
            Keys.onReturnPressed: if (currentIndex >= 0) FreeAgents.openPlayer(model[currentIndex].rec)
            delegate: Item {
                id: rrow
                required property var modelData
                required property int index
                width: rlist.width; height: 36
                readonly property bool sel: ListView.isCurrentItem
                readonly property color fg: sel ? "#111" : "white"
                SelBar { visible: rrow.sel; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8 }
                Txt { x: listP.rx[0]; width: listP.rx[1] - listP.rx[0] - 10; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: rrow.modelData.name; color: rrow.fg; font.pixelSize: 20 }
                Txt { x: listP.rx[1]; anchors.verticalCenter: parent.verticalCenter; text: rrow.modelData.pos; color: rrow.fg; font.weight: Font.DemiBold }
                Txt { x: listP.rx[2]; anchors.verticalCenter: parent.verticalCenter; text: rrow.modelData.age; color: rrow.fg; font.weight: Font.DemiBold }
                Txt { x: listP.rx[3]; anchors.verticalCenter: parent.verticalCenter; text: rrow.modelData.ovr; color: rrow.fg; font.weight: Font.ExtraBold; font.pixelSize: 22 }
                Txt { x: listP.rx[4]; anchors.verticalCenter: parent.verticalCenter; text: rrow.modelData.status; color: rrow.fg; font.weight: Font.Bold }
                Txt { x: listP.rx[5]; width: listP.rx[6] - listP.rx[5] - 10; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: rrow.modelData.pat; font.weight: Font.Bold; font.pixelSize: 17
                      color: rrow.sel ? "#111" : rrow.modelData.patColor }
                Txt { x: listP.rx[6]; anchors.verticalCenter: parent.verticalCenter; text: rrow.modelData.morale; font.weight: Font.Bold
                      color: rrow.sel ? "#111" : (rrow.modelData.moraleWarn ? "#FF5A5A" : "white") }
                Txt { x: listP.rx[7]; anchors.verticalCenter: parent.verticalCenter; text: rrow.modelData.fit; font.weight: Font.ExtraBold
                      color: rrow.sel ? "#111" : rrow.modelData.fitColor }
                Row {
                    x: listP.rx[8]; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                    FitIcon { anchors.verticalCenter: parent.verticalCenter; size: 14; label: rrow.modelData.fitLabel; tip: rrow.modelData.fitTip }
                    Txt { anchors.verticalCenter: parent.verticalCenter; text: rrow.modelData.fitText; color: rrow.fg; font.weight: Font.DemiBold; font.pixelSize: 17 }
                }
                Txt { x: listP.rx[9]; width: listP.rx[10] - listP.rx[9] - 10; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: rrow.modelData.ask; color: rrow.fg; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Txt { x: listP.rx[10]; width: listP.width - listP.rx[10] - 16; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: rrow.modelData.low; font.weight: Font.Bold; font.pixelSize: 17
                      color: rrow.sel ? "#111" : rrow.modelData.lowColor }
                MouseArea { anchors.fill: parent; onClicked: { rlist.currentIndex = rrow.index; rlist.forceActiveFocus() }
                            onDoubleClicked: FreeAgents.openPlayer(rrow.modelData.rec) }
            }
        }
        Small {
            x: 24; y: 100; visible: fp.rs && (fp.i.count || 0) === 0; text: "NO EXPIRING CONTRACTS"; color: "#FFB547"; font.pixelSize: 15
        }
        Row {
            x: 24; y: parent.height - 30; width: parent.width - 48; spacing: 8
            Small {
                width: parent.width - 26; elide: Text.ElideRight; font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter
                text: fp.rs ? "EXTENSION = PATIENCE (MONEY / YEARS REFUSALS LEFT) · INTEREST = IN YOUR CLUB (B') · TACTICS = FIT TO YOUR COACH, HIS LINE · LOWEST HE TAKES AT HIS YEARS"
                      : fp.i.game ? "GAME VIEW = YOUR PRO SCOUTS' REPORTS · ± FAIRLY ACCURATE, ±± SEMI-ACCURATE, ±±± NOT ACCURATE, ? UNKNOWN · BIDS = OPEN OFFERS · DECIDES = HIS NEXT DECISION DAY"
                      : "NEXT = NEXT SEASON'S RATING · UPGRADE = OVERALL MINUS YOUR WEAKEST AT HIS POSITION · VALUE = TRADE VALUE · BIDS = OPEN OFFERS · DECIDES = HIS NEXT DECISION DAY"
            }
            Info { anchors.verticalCenter: parent.verticalCenter; visible: fp.rs; tip: fp.i.estimateTip || "" }
        }
    }

    Panel {
        x: 1296; y: 200; width: 590; height: 760 + fp.ex
        visible: !!fp.i.ready
        Hdr { x: 24; y: 18; text: "YOUR ROOM" }
        Row {
            x: 24; y: 50; spacing: 34
            Column { Small { text: "CAP SPACE NOW" } Big { text: fp.i.spaceNow || ""; font.pixelSize: 32; color: fp.i.spaceNeg ? "#FF5A5A" : "#3DDC5A" } }
            Column { Small { text: "NEXT SEASON (SIGNED SO FAR)" } Big { text: fp.i.spaceNext || ""; font.pixelSize: 32 } }
        }
        Column {
            x: 24; y: 128; width: parent.width - 48; spacing: 4
            Repeater {
                model: fp.i.groups || []
                Item {
                    required property var modelData
                    width: parent.width; height: 22
                    Small { anchors.verticalCenter: parent.verticalCenter; text: modelData.label + " · " + modelData.count + " ON THE NHL ROSTER"; font.pixelSize: 14 }
                    Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: 250; horizontalAlignment: Text.AlignRight
                          elide: Text.ElideLeft; text: "WEAKEST " + modelData.weakest; font.pixelSize: 16; font.weight: Font.DemiBold }
                }
            }
        }
        Rectangle { x: 24; y: 216; width: parent.width - 48; height: 1; color: "#30FFFFFF" }
        Small { x: 24; y: 234; visible: !!fp.c.empty; text: "PICK A PLAYER IN THE LIST"; color: "#FFB547"; font.pixelSize: 15 }

        // ---- a free agent / RFA: who he is, his ask, the bids and where he is likely to sign
        Column {
            x: 24; y: 228; width: parent.width - 48; spacing: 6
            visible: !fp.c.empty && fp.c.mode !== "resign"
            Txt { width: parent.width; elide: Text.ElideRight; text: fp.c.name || ""; font.pixelSize: 28; font.weight: Font.ExtraBold }
            Row {
                spacing: 10
                Small { anchors.verticalCenter: parent.verticalCenter; text: [fp.c.pos, "AGE " + fp.c.age, fp.c.pot].join(" · "); font.pixelSize: 15 }
                FitIcon { anchors.verticalCenter: parent.verticalCenter; size: 14; label: fp.c.fit ? (fp.c.fit.label || "") : ""; tip: fp.c.fit ? (fp.c.fit.tip || "") : "" }
                Small { anchors.verticalCenter: parent.verticalCenter; visible: !!(fp.c.fit && (fp.c.fit.label || fp.c.fit.hidden)); font.pixelSize: 15
                        text: !fp.c.fit ? "" : fp.c.fit.hidden ? "FIT ?" : fp.c.fit.label ? "FIT " + fp.c.fit.short + " " + fp.c.fit.value : "" }
                Info { anchors.verticalCenter: parent.verticalCenter; visible: !!(fp.c.fit && fp.c.fit.hidden); tip: fp.c.fit ? (fp.c.fit.tip || "") : "" }
            }
            Row { spacing: 34
                Column { Small { text: "OVERALL" } Big { text: fp.c.ovr || ""; font.pixelSize: 40 } }
                Column { Small { text: "NEXT SEASON" } Big { text: fp.c.next || ""; font.pixelSize: 40 } }
                Column { Small { text: "TRADE VALUE" } Big { text: fp.c.tv || ""; font.pixelSize: 40 } } }
            Txt { width: parent.width; elide: Text.ElideRight; text: fp.c.upgrade || ""; font.pixelSize: 16; font.weight: Font.Bold; color: App.header.accent }
            Txt { width: parent.width; elide: Text.ElideRight; text: fp.c.growth || ""; font.pixelSize: 15; font.weight: Font.DemiBold }
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF" }
            Item {
                width: parent.width; height: 34
                Row {
                    anchors.verticalCenter: parent.verticalCenter; spacing: 8
                    Txt { width: Math.min(implicitWidth, 330); elide: Text.ElideRight; text: fp.c.askHead || ""; font.pixelSize: 24; font.weight: Font.ExtraBold }
                    Info { anchors.verticalCenter: parent.verticalCenter; tip: (fp.c.askTip || "") }
                }
                Chip { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; visible: !!fp.c.canSign
                       text: "SIGN → NEW SLOT"; height: 32; fontSize: 15
                       onClicked: App.txSign(fp.c.rec, fp.c.signYears || 1, fp.c.signCap || 0) }
            }
            Small { width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; text: fp.c.askDetail || ""; font.pixelSize: 14; color: "#E2E2E8" }
            Small { width: parent.width; elide: Text.ElideRight; visible: !!fp.c.askLater; text: fp.c.askLater || ""; font.pixelSize: 14; color: App.header.accent }
            Small { width: parent.width; elide: Text.ElideRight; text: fp.c.contract || ""; font.pixelSize: 14; color: "#E2E2E8" }
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF"; visible: !!fp.c.mkReady }
            Row {
                spacing: 10; visible: !!fp.c.mkReady
                Hdr { text: "BIDS"; font.pixelSize: 16; anchors.verticalCenter: parent.verticalCenter }
                Tag { anchors.verticalCenter: parent.verticalCenter; text: fp.c.decides || ""; tint: "#E2E2E8"
                      tip: "He answers every bid on this day and takes the best acceptable score." }
                Info { anchors.verticalCenter: parent.verticalCenter; tip: fp.i.estimateTip || "" }
            }
            Item {
                width: parent.width; height: 20; visible: !!fp.c.mkReady && (fp.c.bids || []).length > 0
                Repeater {
                    model: ["CLUB", "OFFER", "OF ASK", "A", "B'", "SCORE", ""]
                    Small { required property string modelData; required property int index
                            x: [0, 62, 220, 296, 344, 392, 456][index]; text: modelData; color: App.header.accent; font.pixelSize: 14 }
                }
            }
            Repeater {
                model: fp.c.mkReady ? (fp.c.bids || []) : []
                Item {
                    required property var modelData
                    width: parent.width; height: 24
                    readonly property var bx: [0, 62, 220, 296, 344, 392, 456]
                    Txt { x: parent.bx[0]; anchors.verticalCenter: parent.verticalCenter; text: modelData.club; font.pixelSize: 17; font.weight: Font.Bold }
                    Txt { x: parent.bx[1]; anchors.verticalCenter: parent.verticalCenter; text: modelData.money; font.pixelSize: 17; font.weight: Font.DemiBold }
                    Txt { x: parent.bx[2]; anchors.verticalCenter: parent.verticalCenter; text: modelData.pct; font.pixelSize: 17 }
                    Txt { x: parent.bx[3]; anchors.verticalCenter: parent.verticalCenter; text: modelData.a; font.pixelSize: 17 }
                    Txt { x: parent.bx[4]; anchors.verticalCenter: parent.verticalCenter; text: modelData.b; font.pixelSize: 17 }
                    Txt { x: parent.bx[5]; anchors.verticalCenter: parent.verticalCenter; text: modelData.score; font.pixelSize: 17; font.weight: Font.Bold }
                    Txt { x: parent.bx[6]; anchors.verticalCenter: parent.verticalCenter; text: modelData.state; font.pixelSize: 15; font.weight: Font.Bold; color: modelData.color }
                }
            }
            Small { visible: !!fp.c.mkReady && (fp.c.bids || []).length === 0; text: "NO BIDS"; font.pixelSize: 14; color: "#B9B9C0" }
            Small { visible: (fp.c.bidsMore || 0) > 0; text: "+" + (fp.c.bidsMore || 0) + " MORE"; font.pixelSize: 14 }
            Flow {
                width: parent.width; spacing: 6; visible: !!fp.c.mkReady && ((fp.c.dest || []).length > 0 || !!fp.c.noBid)
                Small { text: "LIKELY DESTINATION"; font.pixelSize: 14; color: App.header.accent; height: 22; verticalAlignment: Text.AlignVCenter }
                Repeater {
                    model: fp.c.mkReady ? (fp.c.dest || []) : []
                    Tag { required property var modelData; text: modelData.text; tint: modelData.color; tip: modelData.tip }
                }
                Tag { visible: !!fp.c.noBid; text: fp.c.noBid || ""; tint: "#B9B9C0"; tip: "The chance no club bids before his decision day (estimate)." }
            }
        }

        // ---- one of your players: patience, interest, the lowest offer he takes
        Column {
            x: 24; y: 228; width: parent.width - 48; spacing: 6
            visible: !fp.c.empty && fp.c.mode === "resign"
            Txt { width: parent.width; elide: Text.ElideRight; text: fp.c.name || ""; font.pixelSize: 28; font.weight: Font.ExtraBold }
            Small { width: parent.width; elide: Text.ElideRight; text: fp.c.line || ""; font.pixelSize: 15 }
            Row { spacing: 34
                Column { Small { text: "OVERALL" } Big { text: fp.c.ovr !== undefined ? fp.c.ovr : ""; font.pixelSize: 40 } }
                Column { Small { text: "MORALE" } Big { text: fp.c.morale !== undefined ? fp.c.morale : ""; font.pixelSize: 40 } }
                Column { Small { text: "CLUB FIT" } Big { text: fp.c.clubFit !== undefined ? fp.c.clubFit : ""; font.pixelSize: 40 } } }
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF" }
            Row {
                width: parent.width; spacing: 8
                Txt { width: Math.min(implicitWidth, parent.width - 120); elide: Text.ElideRight; text: fp.c.askHead || ""; font.pixelSize: 24; font.weight: Font.ExtraBold }
                Tag { anchors.verticalCenter: parent.verticalCenter; text: fp.c.askTag || ""; tint: "#E2E2E8"; tip: fp.c.askTip || "" }
            }
            Row {
                spacing: 8
                Tag { text: fp.c.pat || ""; tint: fp.c.patColor || "#B9B9C0"; tip: fp.c.patTip || "" }
                Small { anchors.verticalCenter: parent.verticalCenter; text: fp.c.when || ""; font.pixelSize: 14; color: "#E2E2E8" }
            }
            Small { width: parent.width; elide: Text.ElideRight; visible: !!fp.c.roll; text: fp.c.roll || ""; font.pixelSize: 14; color: "#E2E2E8" }
            Txt { width: parent.width; elide: Text.ElideRight; text: fp.c.verdict || ""; font.pixelSize: 22; font.weight: Font.ExtraBold; color: fp.c.verdictColor || "white" }
            Small { visible: !!fp.c.lowest; text: fp.c.lowest || ""; font.pixelSize: 16; color: "white" }
            Repeater {
                model: fp.c.mode === "resign" ? (fp.c.bars || []) : []
                Item {
                    required property var modelData
                    width: parent.width; height: 24
                    Small { anchors.verticalCenter: parent.verticalCenter; text: modelData.label; font.pixelSize: 14 }
                    Row {
                        anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: modelData.v; font.pixelSize: 18; font.weight: Font.Bold
                              color: modelData.ok ? "#3DDC5A" : "#FF5A5A" }
                        Small { anchors.verticalCenter: parent.verticalCenter; text: "NEEDS " + modelData.bar; font.pixelSize: 14 }
                        Info { anchors.verticalCenter: parent.verticalCenter; tip: modelData.tip }
                    }
                }
            }
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF"; visible: (fp.c.fitRows || []).length > 0 }
            Item {
                width: parent.width; height: 20; visible: (fp.c.fitRows || []).length > 0
                Repeater {
                    model: [["WHAT HE WEIGHS", 0], ["WEIGHT", 150], ["CLUB", 206], ["", 0], ["WEIGHT", 421], ["CLUB", 477]]
                    Small { required property var modelData; x: modelData[1]; text: modelData[0]; color: App.header.accent; font.pixelSize: 14 }
                }
            }
            Grid {
                columns: 2; columnSpacing: 25; rowSpacing: 2; flow: Grid.TopToBottom
                rows: Math.ceil((fp.c.fitRows || []).length / 2)
                Repeater {
                    model: fp.c.mode === "resign" ? (fp.c.fitRows || []) : []
                    Item {
                        required property var modelData
                        width: 246; height: 22
                        Txt { width: 144; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: modelData.factor; font.pixelSize: 16; font.weight: Font.DemiBold }
                        Txt { x: 150; anchors.verticalCenter: parent.verticalCenter; text: modelData.w; font.pixelSize: 16 }
                        Txt { x: 206; anchors.verticalCenter: parent.verticalCenter; text: modelData.sat; font.pixelSize: 16; font.weight: Font.Bold; color: modelData.color }
                    }
                }
            }
        }
    }
}
