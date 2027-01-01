import QtQuick
import Nhl27

// Draft board (advice only). Ranked by PEAK (what the potential label becomes in this league),
// then CURVE (how far ahead of that label's age curve he is); AI pick + availability from the 2027 draft model.
Item {
    id: dp
    readonly property var i: Draft.info
    readonly property bool ready: i.state === "ready"
    readonly property bool done: ready && i.done
    readonly property real ex: win.extra
    readonly property bool unlocked: dp.ready && dp.i.view === "unlocked"
    readonly property bool dday: dp.ready && !!dp.i.dday          // the draft-day table (nhl27core.draftday)
    readonly property bool tv: dp.unlocked || dp.dday             // the card shows true values
    readonly property color good: "#3DDC5A"
    readonly property color warn: "#FFB547"

    // ------------------------------------------------------------ controls
    Row {
        x: 330; y: 146; spacing: 10
        Repeater {
            model: dp.ready ? dp.i.years : []
            Chip { required property var modelData; text: modelData.label; primary: modelData.year === dp.i.year
                   height: 36; fontSize: 16; onClicked: Draft.setYear(modelData.year) }
        }
        Item { width: 14; height: 1 }
        Repeater {
            model: ["ALL", "F", "D", "G"]
            Chip { required property string modelData; text: modelData; primary: dp.i.group === modelData
                   height: 36; fontSize: 16; width: 52; onClicked: Draft.setGroup(modelData) }
        }
        Item { width: 14; height: 1 }
        Chip { visible: !dp.dday; text: "FIRST-YEAR ONLY"; primary: !!dp.i.firstOnly; height: 36; fontSize: 16; onClicked: Draft.toggleFirstYear() }
        Repeater {
            model: dp.dday ? [["all", "ALL"], ["steals", "STEALS"], ["next", "AT MY NEXT PICK"]] : []
            Chip { required property var modelData; text: modelData[1]; primary: dp.i.focus === modelData[0]
                   height: 36; fontSize: 16; onClicked: Draft.setFocus(modelData[0]) }
        }
        Item { width: 14; height: 1 }
        // GAME VIEW (the club's scouting reports) / TRUE VALUES: the manager-wide switch in the header (Ctrl+G)
        // the draft lottery (fixed at franchise creation) and the projected first round
        Chip { visible: dp.dday; text: "YOUR PICKS"; primary: dp.i.side === "plan"; height: 36; fontSize: 16
               onClicked: Draft.setSide(dp.i.side === "plan" ? "card" : "plan") }
        Chip { text: "LOTTERY"; primary: dp.i.side === "lottery"; height: 36; fontSize: 16
               onClicked: Draft.setSide(dp.i.side === "lottery" ? "card" : "lottery") }
    }
    Row {
        anchors.right: parent.right; anchors.rightMargin: 34; y: 146; spacing: 10
        visible: dp.ready && !dp.done && !dp.dday
        Small { anchors.verticalCenter: parent.verticalCenter; text: "MY PICK"; font.pixelSize: 15 }
        Chip { text: "−"; height: 36; width: 40; fontSize: 20; onClicked: Draft.bumpPick(-1) }
        Txt { anchors.verticalCenter: parent.verticalCenter; text: "#" + (dp.i.myPick || ""); font.weight: Font.ExtraBold; font.pixelSize: 26; width: 54; horizontalAlignment: Text.AlignHCenter }
        Chip { text: "+"; height: 36; width: 40; fontSize: 20; onClicked: Draft.bumpPick(1) }
    }

    // ------------------------------------------------------------ board
    Panel {
        id: boardP
        x: 96; y: 200; width: 1180; height: 760 + dp.ex
        readonly property bool banner: dp.ready && !dp.i.complete
        readonly property int listTop: banner ? 108 : 64
        // HT lives on the card (room for central scouting). CSR = central scouting rank + its last move; TRUE = the
        // game's hidden rank by base value; GAP = CSR - TRUE (+ = underrated, the Gem direction).
        //                        #   PLAYER POS  AGE  OVR  CEIL FCST POT  PEAK CURVE CSR  TRUE GAP  AI    AT
        readonly property var cxU: [24, 100, 262, 308, 356, 408, 460, 512, 706, 760, 820, 908, 962, 1020, 1086, 66]
        // game view:               #   PLAYER POS  AGE  HT   CSR  SCOUT POT  ETA  GEM  STYLE LAST
        readonly property var cxG: [24, 100, 262, 308, 360, 424, 508, 596, 792, 866, 950, 1100, 66]
        // draft day:               #   PLAYER POS  AGE  NOW  CAN BECOME POTENTIAL GOES STEAL YOUR PICK
        readonly property var cxD: [24, 100, 312, 360, 424, 500,       660,      870, 960,  1060, 66]
        readonly property var cx: dp.dday ? cxD : dp.unlocked ? cxU : cxG
        readonly property var heads: dp.dday
            ? [["#", ""], ["PLAYER", "name"], ["POS", ""], ["AGE", "age"], ["NOW", "ovr"], ["CAN BECOME", "become"], ["POTENTIAL", "pot"], ["GOES", "goes"], ["STEAL", "steal"], ["YOUR PICK", "mine"]]
            : !dp.unlocked
            ? [[dp.done ? "PICK" : "#", dp.done ? "pick" : ""], ["PLAYER", "name"], ["POS", ""], ["AGE", "age"], ["HT", "ht"], ["CSR", "csr"], ["SCOUT RK", "scout"], ["POTENTIAL (SCOUTED)", "spot"], ["NHL ETA", "eta"], ["GEM/BUST", "gem"], ["STYLE", "style"], ["LAST", "last"], ["FIT", "fit"]]
            : dp.done
            ? [["PICK", "pick"], ["PLAYER", "name"], ["POS", ""], ["AGE", "age"], ["OVR", "ovr"], ["CEIL", "ceil"], ["FCST", "fcst"], ["POTENTIAL", "pot"], ["PEAK", "peak"], ["CURVE", "curve"], ["CSR", "csr"], ["TRUE", "true"], ["GAP", "gap"], ["TEAM", ""], ["BOARD", "board"], ["FIT", "fit"]]
            : [["#", "board"], ["PLAYER", "name"], ["POS", ""], ["AGE", "age"], ["OVR", "ovr"], ["CEIL", "ceil"], ["FCST", "fcst"], ["POTENTIAL", "pot"], ["PEAK", "peak"], ["CURVE", "curve"], ["CSR", "csr"], ["TRUE", "true"], ["GAP", "gap"], ["AI PICK", "ai"], ["AT #" + (dp.i.myPick || ""), "avail"], ["FIT", "fit"]]

        Hdr {
            x: 24; y: 22; width: picksT.x - 44; elide: Text.ElideRight
            text: !dp.ready ? (dp.i.state === "error" ? "COULD NOT BUILD THE BOARD" : "BUILDING THE BOARD…")
                  : dp.dday ? dp.i.year + " DRAFT · " + dp.i.count + " PLAYERS"
                  : dp.i.year + " DRAFT · " + dp.i.count + (dp.i.count === dp.i.total ? "" : " OF " + dp.i.total) + " PLAYERS · "
                    + (!dp.unlocked ? "GAME VIEW · " + dp.i.scouted + " SCOUTED"
                       : dp.done ? "TODAY'S VALUES" : "PEAK, THEN CURVE")
        }
        Small {
            id: picksT
            anchors.right: parent.right; anchors.rightMargin: 24; y: 24; font.pixelSize: 14
            visible: dp.ready && (dp.i.picks || []).length > 0
            text: "YOUR PICKS  " + (dp.i.picks || []).slice(0, 7).map(p => p.text).join("  ") + (dp.i.picksFinal ? "" : "  · ORDER SET AT THE DRAFT")
        }
        Rectangle {
            visible: boardP.banner
            x: 24; y: 52; width: parent.width - 48; height: 44; radius: 3; color: "#26FF9A00"
            Rectangle { width: 4; height: parent.height; color: "#FFB547" }
            Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 32; elide: Text.ElideRight
                  text: (dp.i.note || "").toUpperCase(); color: "#FFB547"; font.pixelSize: 16; font.weight: Font.DemiBold }
        }
        Repeater {
            model: boardP.heads
            Small {
                required property var modelData
                required property int index
                x: boardP.cx[index] || 0; y: boardP.listTop - 2
                text: modelData[0] + (dp.i.sort === modelData[1] && modelData[1] !== "" ? (dp.i.desc ? " ▼" : " ▲") : "")
                color: dp.i.sort === modelData[1] ? "white" : App.header.accent
                MouseArea { anchors.fill: parent; anchors.margins: -6; enabled: modelData[1] !== ""
                            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: Draft.sortBy(modelData[1]) }
            }
        }
        ListView {
            id: list
            x: 0; y: boardP.listTop + 22; width: parent.width; height: Math.floor((parent.height - boardP.listTop - 22 - 40) / 36) * 36; clip: true
            model: Draft.rows
            boundsBehavior: Flickable.StopAtBounds
            // The selection lives in Draft (it survives re-sorting and filtering); keys and clicks ask Draft to move it
            // and the highlight follows Draft.card. A model reset only re-syncs the highlight.
            keyNavigationEnabled: false
            focus: true
            Component.onCompleted: forceActiveFocus()
            function move(d) {
                if (count === 0) return
                const k = Math.max(0, Math.min(count - 1, currentIndex + d))
                Draft.select(model[k].rec)
            }
            function sync() {
                const k = (model || []).findIndex(x => x.rec === Draft.card.rec)
                if (k >= 0) { currentIndex = k; positionViewAtIndex(k, ListView.Contain) }
            }
            Keys.onUpPressed: move(-1)
            Keys.onDownPressed: move(1)
            Keys.onPressed: (e) => { if (e.key === Qt.Key_PageDown) { move(15); e.accepted = true }
                                     else if (e.key === Qt.Key_PageUp) { move(-15); e.accepted = true } }
            Keys.onReturnPressed: if (currentIndex >= 0) Draft.openPlayer(model[currentIndex].rec)
            onModelChanged: Qt.callLater(sync)
            Connections { target: Draft; function onCardChanged() { list.sync() } }
            delegate: Item {
                id: row
                required property var modelData
                required property int index
                width: list.width; height: 36
                readonly property bool sel: ListView.isCurrentItem
                readonly property color fg: sel ? "#111" : "white"
                readonly property color dim: sel ? "#444" : "#B9B9C0"
                SelBar { visible: row.sel; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8 }
                Txt { x: boardP.cx[0]; anchors.verticalCenter: parent.verticalCenter; color: row.fg; font.weight: Font.DemiBold
                      text: dp.done ? row.modelData.pick : dp.unlocked && !dp.dday ? row.modelData.rank : row.index + 1 }
                FitIcon { x: 74; anchors.verticalCenter: parent.verticalCenter; size: 14; label: row.modelData.fitLabel; tip: row.modelData.fitTip }
                Txt { x: 76; anchors.verticalCenter: parent.verticalCenter; visible: !row.modelData.fitLabel; text: row.modelData.fitTip ? "?" : ""
                      color: row.dim; font.pixelSize: 16 }
                Txt { x: boardP.cx[1]; width: boardP.cx[2] - boardP.cx[1] - 10; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: row.modelData.name.toUpperCase(); color: row.fg; font.pixelSize: 20 }
                Txt { x: boardP.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.pos; color: row.fg; font.weight: Font.DemiBold }
                Txt { x: boardP.cx[3]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.age; color: row.modelData.first ? row.fg : row.dim; font.weight: Font.DemiBold }
                Item {      // ---- draft day: what he can become, where the CPU takes him, your first pick he's at
                    anchors.fill: parent; visible: dp.dday
                    Txt { x: boardP.cxD[4]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.ovr; color: row.dim; font.weight: Font.DemiBold }
                    Row {
                        x: boardP.cxD[5]; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: row.modelData.become >= 0 ? row.modelData.become : "–"
                              color: row.fg; font.weight: Font.ExtraBold; font.pixelSize: 24 }
                        Small { anchors.verticalCenter: parent.verticalCenter; text: row.modelData.becomeRange; color: row.dim; font.pixelSize: 14 }
                    }
                    Txt { x: boardP.cxD[6]; width: boardP.cxD[7] - boardP.cxD[6] - 12; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                          text: row.modelData.pot.toUpperCase(); color: row.fg; font.weight: Font.DemiBold; font.pixelSize: 18 }
                    Txt { x: boardP.cxD[7]; anchors.verticalCenter: parent.verticalCenter; text: "#" + row.modelData.goes; color: row.fg; font.weight: Font.DemiBold }
                    Rectangle {
                        x: boardP.cxD[8] - 6; anchors.verticalCenter: parent.verticalCenter; width: stT.implicitWidth + 12; height: 24; radius: 3
                        color: row.modelData.isSteal ? (row.sel ? "#1E9E38" : "#2E3DDC5A") : "transparent"
                        Txt { id: stT; anchors.centerIn: parent; font.weight: Font.Bold
                              text: row.modelData.steal > 0 ? "+" + row.modelData.steal : row.modelData.steal
                              color: row.modelData.isSteal ? (row.sel ? "white" : dp.good) : row.dim }
                    }
                    Txt { x: boardP.cxD[9]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.Bold
                          text: row.modelData.mine + (row.modelData.mineState === "maybe" ? "?" : "")
                          color: row.modelData.mineState === "there" ? (row.sel ? "#1E9E38" : dp.good)
                               : row.modelData.mineState === "maybe" ? (row.sel ? "#A86400" : dp.warn) : (row.sel ? "#C42B2B" : "#FF5A5A") }
                }
                Item {      // ---- as in game: the club's scouting reports, with the game's doubt marks
                    anchors.fill: parent; visible: !dp.unlocked && !dp.dday
                    Txt { x: boardP.cxG[4]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.ht; color: row.fg; font.weight: Font.DemiBold }
                    Row {
                        x: boardP.cxG[5]; anchors.verticalCenter: parent.verticalCenter; spacing: 5
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: row.modelData.hasCsr ? row.modelData.csr : "–"
                              color: row.modelData.hasCsr ? row.fg : row.dim; font.weight: Font.DemiBold }
                        Delta { anchors.verticalCenter: parent.verticalCenter; value: row.modelData.csrMove; onLight: row.sel; font.pixelSize: 14 }
                    }
                    Txt { x: boardP.cxG[6]; width: 86; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.DemiBold
                          text: row.modelData.scoutRank ? row.modelData.scoutRank + " " + row.modelData.rankMark : "–"
                          color: row.modelData.scoutRank ? row.fg : row.dim }
                    Txt { x: boardP.cxG[7]; width: 188; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.DemiBold
                          text: row.modelData.spot + (row.modelData.spotMark ? " " + row.modelData.spotMark : "")
                          color: row.modelData.spotScouted ? row.fg : row.dim }
                    Txt { x: boardP.cxG[8]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.DemiBold
                          text: row.modelData.eta >= 0 ? row.modelData.etaShort + " " + row.modelData.etaMark : "–"
                          color: row.modelData.eta >= 0 ? row.fg : row.dim }
                    Txt { x: boardP.cxG[9]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.Bold
                          text: row.modelData.gem ? row.modelData.gem + " " + row.modelData.gemMark : "–"
                          color: row.modelData.gem === "GEM" ? (row.sel ? "#1E9E38" : "#3DDC5A") : row.modelData.gem === "BUST" ? (row.sel ? "#C42B2B" : "#FF5A5A") : row.dim }
                    Txt { x: boardP.cxG[10]; width: 142; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.DemiBold
                          font.pixelSize: 18; text: row.modelData.style ? row.modelData.style + (row.modelData.styleMark ? " " + row.modelData.styleMark : "") : "–"
                          color: row.modelData.style ? row.fg : row.dim }
                    Txt { x: boardP.cxG[11]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.DemiBold
                          text: row.modelData.last || "–"; color: row.modelData.last ? row.fg : row.dim }
                }
                Item {      // ---- unlocked: the true values
                anchors.fill: parent; visible: dp.unlocked && !dp.dday
                Txt { x: boardP.cxU[4]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.ovr; color: row.fg; font.weight: Font.ExtraBold; font.pixelSize: 22 }
                Txt { x: boardP.cxU[5]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.ceil === undefined ? "–" : row.modelData.ceil; color: row.fg; font.weight: Font.ExtraBold; font.pixelSize: 22 }
                Txt { x: boardP.cxU[6]; anchors.verticalCenter: parent.verticalCenter; visible: row.modelData.fcst === 0; text: "–"; color: row.dim }
                Delta { x: boardP.cxU[6]; anchors.verticalCenter: parent.verticalCenter; value: row.modelData.fcst; onLight: row.sel; font.pixelSize: 18 }
                Txt { x: boardP.cxU[7]; width: 186; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: row.modelData.pot.toUpperCase(); color: row.modelData.potOk ? row.fg : row.dim; font.weight: Font.DemiBold }
                Txt { x: boardP.cxU[8]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.peak; color: row.fg; font.weight: Font.ExtraBold }
                Txt { x: boardP.cxU[9]; anchors.verticalCenter: parent.verticalCenter; visible: !row.modelData.hasCurve || row.modelData.curve === 0
                      text: row.modelData.hasCurve ? "0" : "–"; color: row.dim; font.weight: Font.DemiBold }
                Delta { x: boardP.cxU[9]; anchors.verticalCenter: parent.verticalCenter; value: row.modelData.curve; onLight: row.sel; font.pixelSize: 18 }
                Row {
                    x: boardP.cxU[10]; anchors.verticalCenter: parent.verticalCenter; spacing: 5
                    Txt { anchors.verticalCenter: parent.verticalCenter; text: row.modelData.hasCsr ? row.modelData.csr : "–"
                          color: row.modelData.hasCsr ? row.fg : row.dim; font.weight: Font.DemiBold }
                    Delta { anchors.verticalCenter: parent.verticalCenter; value: row.modelData.csrMove; onLight: row.sel; font.pixelSize: 14 }
                }
                Txt { x: boardP.cxU[11]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.hasCsr ? row.modelData.trueRank : "–"
                      color: row.modelData.hasCsr ? row.fg : row.dim; font.weight: Font.DemiBold }
                Txt { x: boardP.cxU[12]; anchors.verticalCenter: parent.verticalCenter; visible: !row.modelData.hasCsr || row.modelData.gap === 0
                      text: row.modelData.hasCsr ? "0" : "–"; color: row.dim; font.weight: Font.DemiBold }
                Delta { x: boardP.cxU[12]; anchors.verticalCenter: parent.verticalCenter; value: row.modelData.gap; onLight: row.sel; font.pixelSize: 18 }
                Txt { x: boardP.cxU[13]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.DemiBold; color: row.fg
                      text: dp.done ? row.modelData.team : (row.modelData.ai ? "~" + row.modelData.ai : "UNDR.") }
                Txt {
                    x: boardP.cxU[14]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.Bold
                    text: dp.done ? row.modelData.rank
                        : ({"likely there": "LIKELY", "coin flip": "50/50", "gone": "GONE"}[row.modelData.avail] || row.modelData.avail.toUpperCase())
                    color: dp.done ? row.fg : row.modelData.avail === "likely there" ? (row.sel ? "#1E9E38" : "#3DDC5A")
                         : row.modelData.avail === "gone" ? (row.sel ? "#C42B2B" : "#FF5A5A") : (row.sel ? "#A86400" : "#FFB547")
                }
                }
                MouseArea { anchors.fill: parent; onClicked: { Draft.select(row.modelData.rec); list.forceActiveFocus() }
                            onDoubleClicked: Draft.openPlayer(row.modelData.rec) }
            }
        }
        Small {
            x: 24; y: parent.height - 30; width: parent.width - 48; elide: Text.ElideRight; font.pixelSize: 14
            visible: !dp.dday
            text: !dp.unlocked
                  ? "GAME VIEW = YOUR SCOUTS' REPORTS · ± FAIRLY ACCURATE, ±± SEMI-ACCURATE, ±±± NOT ACCURATE, ? UNKNOWN, NO MARK = ACCURATE · CSR = CENTRAL SCOUTING RANK (▲ CLIMBED) · NHL ETA = YEARS TO THE NHL"
                  : "CSR = CENTRAL SCOUTING RANK (▲ CLIMBED) · TRUE = THE GAME'S HIDDEN RANK · GAP ▲ = UNDERRATED · CEIL = STORED CEILING · PEAK = LABEL'S MEDIAN AT 25-31 · CURVE = OVR VS LABEL AT HIS AGE · AI = 2027 MODEL (ρ "
                  + (dp.i.aiRho || "") + ") · GREY = LABEL NOT SEEN IN-GAME"
        }
    }

    // ------------------------------------------------------------ prospect card
    Panel {
        id: cardP
        x: 1296; y: 200; width: 590; height: 760 + dp.ex
        readonly property var c: Draft.card
        visible: dp.ready && c.rec !== undefined && (dp.i.side === "card" || (dp.i.side === "plan" && !dp.dday))
        Txt { x: 24; y: 16; width: parent.width - 48; elide: Text.ElideRight; text: cardP.c.name || ""; font.weight: Font.ExtraBold; font.pixelSize: 34 }
        Row {       // tactics fit to your coach, at his best line
            id: dFit
            anchors.right: parent.right; anchors.rightMargin: 24; y: 58; spacing: 6
            visible: !!(cardP.c.fitLabel || cardP.c.fitText)
            FitIcon { anchors.verticalCenter: parent.verticalCenter; size: 14; label: cardP.c.fitLabel || ""; tip: cardP.c.fitTip || "" }
            Small { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15; text: "FIT " + (cardP.c.fitText || "") }
            Info { anchors.verticalCenter: parent.verticalCenter; visible: !cardP.c.fitLabel; tip: cardP.c.fitTip || "" }
        }
        Small { x: 26; y: 60; width: parent.width - 52 - (dFit.visible ? dFit.width + 12 : 0); elide: Text.ElideRight; font.pixelSize: 15
                text: [cardP.c.pos, (cardP.c.type || "").toUpperCase(), "BORN " + cardP.c.born, cardP.c.height, "DRAFT AGE " + cardP.c.draftAge,
                       cardP.c.firstYear ? "FIRST-YEAR" : "RE-ENTRY"].join(" · ") }
        Row {       // as in game: what the club's scouting shows
            x: 24; y: 94; spacing: 40; visible: !dp.tv
            Column { Small { text: "SCOUT RANK" } Row { spacing: 8
                Big { text: cardP.c.scoutRank ? cardP.c.scoutRank : "–"; font.pixelSize: 54 }
                Small { anchors.bottom: parent.bottom; anchors.bottomMargin: 10; text: cardP.c.rankMark || ""; font.pixelSize: 18 } } }
            Column { Small { text: "CENTRAL SCOUTING" } Row { spacing: 8
                Big { text: cardP.c.hasCsr ? cardP.c.csr : "–"; font.pixelSize: 54 }
                Delta { anchors.bottom: parent.bottom; anchors.bottomMargin: 10; value: cardP.c.csrMove || 0; font.pixelSize: 18 }
                Small { anchors.bottom: parent.bottom; anchors.bottomMargin: 10; visible: !cardP.c.hasCsr; text: cardP.c.trueSub || ""; font.pixelSize: 16 } } }
            Column { Small { text: "TIMES SCOUTED" } Big { text: cardP.c.times || 0; font.pixelSize: 54
                     color: cardP.c.times ? "white" : "#B9B9C0" } }
        }
        Row {       // draft day: now, what he can become, where the CPU takes him
            x: 24; y: 94; spacing: wide ? 20 : 26; visible: dp.dday
            readonly property bool wide: String(cardP.c.goes || "").length + String(cardP.c.mine || "").length > 7          // "#1199" beside "#125"
            Column { Small { text: "NOW" } Big { text: cardP.c.ovr === undefined ? "" : cardP.c.ovr; font.pixelSize: 44; color: "#B9B9C0" } }
            Column { Small { text: "CAN BECOME" } Row { spacing: 8
                Big { text: cardP.c.become >= 0 ? cardP.c.become : "–"; font.pixelSize: 54 }
                Small { anchors.bottom: parent.bottom; anchors.bottomMargin: 10; text: cardP.c.becomeRange || ""; font.pixelSize: 16 } } }
            Column { Small { text: "GOES" } Big { height: 53; verticalAlignment: Text.AlignVCenter; text: cardP.c.goes ? "#" + cardP.c.goes : "–"; font.pixelSize: cardP.c.goes >= 1000 ? 32 : 44 } }
            Column { Small { text: "YOUR PICK" } Big { height: 53; verticalAlignment: Text.AlignVCenter; text: (cardP.c.mine || "") + (cardP.c.mineState === "maybe" ? "?" : ""); font.pixelSize: text.length > 3 && cardP.c.goes >= 1000 ? 32 : 44
                     color: cardP.c.mineState === "there" ? dp.good : cardP.c.mineState === "maybe" ? dp.warn : "#FF5A5A" } }
        }
        Row {
            x: 24; y: 94; spacing: 34; visible: dp.unlocked && !dp.dday
            Column { Small { text: "OVERALL" } Big { text: cardP.c.ovr === undefined ? "" : cardP.c.ovr; font.pixelSize: 54 } }
            Column { Small { text: "PEAK" } Row { spacing: 8
                Big { text: cardP.c.peak || ""; font.pixelSize: 54 }
                Small { anchors.bottom: parent.bottom; anchors.bottomMargin: 10; text: cardP.c.peakRange || ""; font.pixelSize: 16 } } }
            Column { Small { text: "CURVE" }
                Big { text: cardP.c.curve === null || cardP.c.curve === undefined ? "–" : (cardP.c.curve > 0 ? "+" : "") + cardP.c.curve; font.pixelSize: 54
                      color: cardP.c.curve > 0 ? "#3DDC5A" : cardP.c.curve < 0 ? "#FF5A5A" : "white" } }
        }
        Column {    // as in game
            x: 24; y: 196; width: parent.width - 48; spacing: 6; visible: !dp.tv
            Row { spacing: 10
                Small { anchors.verticalCenter: parent.verticalCenter; text: "POTENTIAL"; font.pixelSize: 14 }
                Txt { text: cardP.c.spot || ""; font.pixelSize: 22; font.weight: Font.ExtraBold
                      color: cardP.c.spotScouted ? "white" : "#B9B9C0" }
                Small { anchors.verticalCenter: parent.verticalCenter; text: cardP.c.spotWord || ""; font.pixelSize: 14 } }
            Row { spacing: 10
                Small { anchors.verticalCenter: parent.verticalCenter; text: "NHL ETA"; font.pixelSize: 14 }
                Txt { text: cardP.c.eta >= 0 ? cardP.c.etaText : "–"
                      font.pixelSize: 20; font.weight: Font.DemiBold; color: cardP.c.eta >= 0 ? "white" : "#B9B9C0" }
                Small { anchors.verticalCenter: parent.verticalCenter; text: cardP.c.etaWord || ""; font.pixelSize: 14 } }
            Row { spacing: 10
                Small { anchors.verticalCenter: parent.verticalCenter; text: "GEM / BUST"; font.pixelSize: 14 }
                Txt { text: cardP.c.gem ? cardP.c.gem : (cardP.c.scouted ? "NEITHER" : "–")
                      font.pixelSize: 20; font.weight: Font.Bold
                      color: cardP.c.gem === "GEM" ? "#3DDC5A" : cardP.c.gem === "BUST" ? "#FF5A5A" : "#B9B9C0" }
                Small { anchors.verticalCenter: parent.verticalCenter; text: cardP.c.gemWord || ""; font.pixelSize: 14 } }
            Row { spacing: 10; visible: !!cardP.c.drafted
                Small { anchors.verticalCenter: parent.verticalCenter; text: "DRAFTED"; font.pixelSize: 14 }
                Txt { text: cardP.c.drafted || ""; font.pixelSize: 20; font.weight: Font.DemiBold } }
        }
        Column {
            x: 24; y: 196; width: parent.width - 48; spacing: 6; visible: dp.tv
            Row { spacing: 10
                Small { anchors.verticalCenter: parent.verticalCenter; text: "POTENTIAL"; font.pixelSize: 14 }
                Txt { text: (cardP.c.pot || "").toUpperCase(); font.pixelSize: 22; font.weight: Font.ExtraBold }
                Small { anchors.verticalCenter: parent.verticalCenter; visible: !cardP.c.potOk; text: "LABEL NOT CONFIRMED IN-GAME"; color: "#FFB547"; font.pixelSize: 14 } }
            Row { spacing: 10
                Small { anchors.verticalCenter: parent.verticalCenter; text: "CEILING"; font.pixelSize: 14 }
                Txt { text: cardP.c.ceil === undefined ? "" : cardP.c.ceil + (cardP.c.ceilGap > 0 ? " (+" + cardP.c.ceilGap + ")" : ""); font.pixelSize: 20; font.weight: Font.DemiBold }
                Small { anchors.verticalCenter: parent.verticalCenter; width: 330; elide: Text.ElideRight
                        text: (cardP.c.ceilNote || "").toUpperCase(); font.pixelSize: 14 } }
            Row { spacing: 10
                Small { anchors.verticalCenter: parent.verticalCenter; text: "ONE-SEASON FORECAST"; font.pixelSize: 14 }
                Txt { text: cardP.c.fcst ? cardP.c.ovr + " → " + cardP.c.proj : "NONE IN THE SAVE YET"; font.pixelSize: 20; font.weight: Font.DemiBold
                      color: cardP.c.fcst ? "white" : "#B9B9C0" } }
            Row { spacing: 10; visible: !!cardP.c.drafted
                Small { anchors.verticalCenter: parent.verticalCenter; text: "DRAFTED"; font.pixelSize: 14 }
                Txt { text: cardP.c.drafted || ""; font.pixelSize: 20; font.weight: Font.DemiBold } }
        }
        Rectangle { x: 24; y: 300; width: parent.width - 48; height: 1; color: "#30FFFFFF" }
        Hdr { x: 24; y: 316; text: dp.tv ? "WHY HE RANKS HERE" : "YOUR SCOUTS' REPORT"; sub: true }
        Column {
            id: why
            x: 24; y: 342; width: parent.width - 48; spacing: 6
            Repeater {
                model: dp.tv ? [["PEAK", cardP.c.peakText], ["CURVE", cardP.c.curveText], ["RANK", cardP.c.csrText], ["GROWTH", cardP.c.growText], ["AI", cardP.c.aiText]]
                                   : (cardP.c.reportLines || [])
                Row {
                    required property var modelData
                    visible: !!modelData[1]; spacing: 12; width: parent.width
                    Small { width: 70; text: modelData[0]; color: App.header.accent; font.pixelSize: 14; topPadding: 2 }
                    Txt { width: parent.width - 82; wrapMode: Text.Wrap; text: modelData[1] || ""; font.pixelSize: 17; font.weight: Font.Medium; color: "#E2E2E8"; maximumLineCount: 2; elide: Text.ElideRight }
                }
            }
        }
        Hdr { id: catH; x: 24; y: why.y + why.height + 14; text: dp.tv ? "CATEGORIES" : "SKILL GRADES"; sub: true }
        Small { x: 24; y: catH.y + 24; visible: !dp.tv && !(cardP.c.skills || []).length; font.pixelSize: 14
                width: parent.width - 48; wrapMode: Text.Wrap
                text: cardP.c.scouted ? (cardP.c.group === "G" ? "GOALIE GRADES ARE NOT DECODED YET" : "SKILL REPORT NOT FILED YET") : "NOT SCOUTED YET" }
        Grid {      // game view: the scouted skill grades 1-10 with the game's doubt marks
            id: skG
            visible: !dp.tv
            x: 24; y: catH.y + 24; width: parent.width - 48; columns: 2; columnSpacing: 24; rowSpacing: 3
            Repeater {
                model: cardP.c.skills || []
                Item {
                    required property var modelData
                    width: (skG.width - skG.columnSpacing) / 2; height: 19
                    Small { width: 96; text: modelData.name.toUpperCase(); font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
                    Rectangle { x: 100; width: parent.width - 100 - 58; height: 6; radius: 3; color: "#26FFFFFF"; anchors.verticalCenter: parent.verticalCenter
                        Rectangle { width: parent.width * modelData.v / 10; height: parent.height; radius: 3; color: App.header.accent } }
                    Txt { anchors.right: parent.right; text: modelData.v + (modelData.mark ? " " + modelData.mark : ""); font.pixelSize: 17; anchors.verticalCenter: parent.verticalCenter }
                }
            }
        }
        Grid {      // two columns: room for the RANK and GROWTH lines above
            id: catG
            visible: dp.tv
            x: 24; y: catH.y + 24; width: parent.width - 48; columns: 2; columnSpacing: 24; rowSpacing: 3
            Repeater {
                model: cardP.c.cats || []
                Item {
                    required property var modelData
                    width: (catG.width - catG.columnSpacing) / 2; height: 19
                    Small { width: 96; text: modelData.name.toUpperCase(); font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
                    Rectangle { x: 100; width: parent.width - 100 - 34; height: 6; radius: 3; color: "#26FFFFFF"; anchors.verticalCenter: parent.verticalCenter
                        Rectangle { width: parent.width * modelData.v / 99; height: parent.height; radius: 3; color: App.header.accent } }
                    Txt { anchors.right: parent.right; text: modelData.v; font.pixelSize: 17; anchors.verticalCenter: parent.verticalCenter }
                }
            }
        }
        Chip { anchors.right: parent.right; anchors.rightMargin: 24; y: parent.height - 60; height: 40; fontSize: 16
               text: "OPEN IN PLAYERS  ⟶"; onClicked: Draft.openPlayer(cardP.c.rec) }
    }
    // ------------------------------------------------------------ YOUR PICKS (nhl27core.draftday.pick_plan)
    Panel {
        id: planP
        x: 1296; y: 200; width: 590; height: 760 + dp.ex
        visible: dp.dday && dp.i.side === "plan"
        Hdr { x: 24; y: 22; text: "YOUR PICKS" }
        ListView {
            id: planL
            x: 0; y: 56; width: parent.width; height: parent.height - 66; clip: true
            model: dp.i.plan || []
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: pr
                required property var modelData
                readonly property var t: pr.modelData.target
                width: planL.width; height: 118
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                Txt { x: 24; y: 10; text: pr.modelData.label; color: App.header.accent; font.pixelSize: 20 }
                Tag { anchors.right: parent.right; anchors.rightMargin: 24; y: 12; visible: !!pr.t
                      text: pr.modelData.why; tint: pr.modelData.why === "WON'T LAST" ? dp.warn : "#B9B9C0"
                      tip: pr.modelData.why === "WON'T LAST" ? (pr.modelData.next ? "Gone before your #" + pr.modelData.next : "")
                                                              : "The best one likely there" }
                Item {
                    x: 16; y: 38; width: parent.width - 32; height: 46; visible: !!pr.t
                    Rectangle { anchors.fill: parent; radius: 3; color: tma.containsMouse ? "#30FFFFFF" : "#1CFFFFFF" }
                    Big { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 58; horizontalAlignment: Text.AlignHCenter
                          text: pr.t ? pr.t.become : ""; font.pixelSize: 30 }
                    Txt { x: 78; y: 3; width: parent.width - 200; elide: Text.ElideRight; text: pr.t ? pr.t.name : ""; font.pixelSize: 20 }
                    Small { x: 78; y: 25; width: parent.width - 200; elide: Text.ElideRight; font.pixelSize: 14
                            text: pr.t ? pr.t.pos + " · " + pr.t.pot + " · " + pr.t.range : "" }
                    Column {
                        anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                        Txt { anchors.right: parent.right; text: pr.t ? "GOES #" + pr.t.goes + (pr.t.maybe ? "?" : "") : ""; font.pixelSize: 17
                              color: pr.t && pr.t.maybe ? dp.warn : "white" }
                    }
                    MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: if (pr.t) Draft.select(pr.t.rec) }
                }
                Small { x: 24; y: 92; width: parent.width - 48; elide: Text.ElideRight; font.pixelSize: 14; visible: (pr.modelData.alts || []).length > 0
                        text: "ALSO  " + (pr.modelData.alts || []).map(a => a.name + " " + a.become + " (#" + a.goes + ")").join("  ·  ") }
                Txt { x: 24; y: 44; visible: !pr.t; text: "NOBODY LEFT"; color: "#B9B9C0"; font.pixelSize: 18 }
            }
        }
    }

    // ------------------------------------------------------------ lottery
    Panel {
        id: lotP
        x: 1296; y: 200; width: 590; height: 760 + dp.ex
        readonly property var lot: dp.i.lottery || ({})
        visible: dp.ready && dp.i.side === "lottery"
        Row { x: 24; y: 18; spacing: 8
              Hdr { text: "DRAFT LOTTERY" }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "The game rolled every lottery when the franchise was created, so reloading never changes it. These pre-lottery places (1 = worst club) win, unless a club is barred for winning twice in the last four drafts." } }
        Column {
            id: lotOut
            x: 24; y: 104; width: parent.width - 48; spacing: 4
            Repeater {
                model: lotP.lot.outlook || []
                Row {
                    required property var modelData
                    spacing: 14
                    Txt { text: modelData.year; font.pixelSize: 20; font.weight: Font.ExtraBold; width: 60 }
                    Txt { text: modelData.text; font.pixelSize: 18; font.weight: Font.DemiBold }
                }
            }
        }
        Rectangle { x: 24; y: lotOut.y + lotOut.height + 12; width: parent.width - 48; height: 1; color: "#30FFFFFF"; visible: !!lotP.lot.rows }
        Column {
            x: 24; y: lotOut.y + lotOut.height + 24; width: parent.width - 48; spacing: 3
            visible: !!lotP.lot.rows
            Hdr { text: (dp.i.year || "") + " FIRST ROUND, LOTTERY PICKS"; sub: true }
            Small { text: lotP.lot.basis || ""; font.pixelSize: 14; width: parent.width; elide: Text.ElideRight }
            Txt { text: lotP.lot.mine || ""; visible: !!lotP.lot.mine; font.pixelSize: 20; font.weight: Font.ExtraBold; color: App.header.accent }
            Repeater {
                model: lotP.lot.rows || []
                Item {
                    required property var modelData
                    width: parent.width; height: 26
                    Txt { x: 0; anchors.verticalCenter: parent.verticalCenter; text: "#" + modelData.pick; font.pixelSize: 17; font.weight: Font.Bold
                          color: modelData.mine ? App.header.accent : "white" }
                    Txt { x: 56; anchors.verticalCenter: parent.verticalCenter; text: modelData.club; font.pixelSize: 17; font.weight: Font.Bold
                          color: modelData.mine ? App.header.accent : "white" }
                    Small { x: 120; anchors.verticalCenter: parent.verticalCenter; text: modelData.note; font.pixelSize: 14
                            color: modelData.note.indexOf("WON") === 0 ? "#3DDC5A" : "#B9B9C0" }
                }
            }
        }
    }
    Small {
        visible: dp.i.state === "error"; x: 120; y: 300; text: dp.i.error || ""; color: "#FF5A5A"; font.pixelSize: 16
    }
}
