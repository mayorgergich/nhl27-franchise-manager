import QtQuick
import Nhl27

// Trade builder (advice only): players and draft picks on both sides, salary kept on players you send,
// buyouts of your own players in the same move; the CPU's likely answer (decoded rule B, MEDIUM difficulty), both clubs'
// cap this season and the next two, and every rule the deal breaks (nhl27core.tradebuilder.scenario). APPLY → NEW SLOT
// hands a CPU <-> CPU trade to the TxDialog (nhl27core.txwrite); trades with your own club stay behind one switch.
Item {
    id: tp
    readonly property var i: Trade.info
    readonly property var r: Trade.result || ({})
    readonly property var o: Trade.offer || ({})
    readonly property bool offers: tp.i.mode === "offers"
    readonly property real ex: win.extra

    Row {
        x: 420; y: 146; spacing: 10       // clear of the page title
        Chip { text: "BUILD A TRADE"; primary: !tp.offers; height: 38; fontSize: 16; onClicked: Trade.setMode("build") }
        Chip { text: "OFFERS RECEIVED (" + (tp.i.offerCount || 0) + ")"; primary: tp.offers; height: 38; fontSize: 16; onClicked: Trade.setMode("offers") }
        Item { width: 14; height: 1 }
        Drop { visible: !tp.offers; label: "FROM"; value: tp.i.mine || ""; options: tp.i.leftClubs || []; onPicked: (v) => Trade.setLeft(v) }
        Drop { visible: !tp.offers; label: "PARTNER"; value: tp.i.partner || ""; options: tp.i.clubs || []; onPicked: (v) => Trade.setPartner(v) }
        Chip { visible: !tp.offers; text: "CLEAR"; height: 38; fontSize: 16; onClicked: Trade.clear() }
    }

    component SideList: Panel {
        id: side
        property string title
        property var rows: []
        property bool partner: false
        property string mode: "players"           // players | picks | buyout (your side only)
        readonly property var cx: mode === "buyout" ? [16, 228, 268, 310, 362, 452, 504] : [16, 228, 268, 310, 362, 412, 504]
        Hdr { x: 16; y: 18; width: modeRow.x - 26; elide: Text.ElideRight; text: side.title }
        Row {
            id: modeRow
            anchors.right: parent.right; anchors.rightMargin: 14; y: 10; spacing: 6
            Repeater {
                model: side.partner ? [["players", "PLAYERS"], ["picks", "PICKS"]]
                                    : [["players", "PLAYERS"], ["picks", "PICKS"], ["buyout", "BUY OUT"]]
                Chip { required property var modelData; text: modelData[1]; primary: side.mode === modelData[0]; height: 30; fontSize: 14
                       onClicked: Trade.setSideMode(side.partner ? "partner" : "mine", modelData[0]) }
            }
        }
        Repeater {
            model: side.mode === "picks" ? ["PICK", "THEIR STATUS", "", "", "VALUE", "ORIGINAL", ""]
                 : side.mode === "buyout" ? ["PLAYER", "POS", "AGE", "OVR", "SAVES NOW", "CHARGE × YRS", ""]
                 : ["PLAYER", "POS", "AGE", "OVR", "VALUE", "CAP HIT", "YRS"]
            Small { required property string modelData; required property int index
                    x: side.cx[index]; y: 52; text: modelData; color: App.header.accent }
        }
        ListView {
            id: lv
            x: 0; y: 76; width: parent.width; height: Math.floor((parent.height - 76 - 34) / 34) * 34; clip: true
            model: side.rows
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: row
                required property var modelData
                width: lv.width; height: 34
                readonly property color fg: modelData.sel ? "#111" : (modelData.league === "AHL" ? "#B9B9C0" : "white")
                SelBar { visible: row.modelData.sel; anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 6 }
                readonly property string tag: row.modelData.block ? "BLOCK" : (row.modelData.rights ? "RIGHTS" : "")
                readonly property bool fitCol: side.partner && side.mode === "players"
                FitIcon { x: side.cx[0]; anchors.verticalCenter: parent.verticalCenter; size: 14; visible: row.fitCol && !!row.modelData.fitLabel
                          label: row.modelData.fitLabel || ""; tip: row.modelData.fitTip || "" }
                Txt { x: side.cx[0] + 2; anchors.verticalCenter: parent.verticalCenter; visible: row.fitCol && row.modelData.fitText === "?"
                      text: "?"; color: "#B9B9C0"; font.pixelSize: 15 }
                Txt { x: side.cx[0] + (row.fitCol ? 22 : 0); width: (row.tag ? 152 : 206) - (row.fitCol ? 22 : 0); elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: row.modelData.name; color: row.fg; font.pixelSize: 18 }
                Rectangle {     // BLOCK = on the club's trading block; RIGHTS = an unsigned RFA / draft pick the club holds
                    visible: row.tag !== ""; x: 172; anchors.verticalCenter: parent.verticalCenter; width: 50; height: 18; radius: 3
                    color: row.tag === "RIGHTS" ? "#7048E8" : (side.partner ? "#2F9E44" : "#5C5F66")
                    Txt { anchors.centerIn: parent; text: row.tag; font.pixelSize: 12; color: "white" }
                }
                Txt { x: side.cx[1]; width: side.mode === "picks" ? 128 : 38; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.pos; color: row.fg; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Txt { x: side.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.age; color: row.fg; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Txt { x: side.cx[3]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.ovr; color: row.fg; font.weight: Font.ExtraBold; font.pixelSize: 19 }
                Txt { x: side.cx[4]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.tv; color: row.fg; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Txt { x: side.cx[5]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.hit; color: row.fg; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Txt { x: side.cx[6]; visible: side.mode !== "buyout"; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.years; color: row.fg; font.weight: Font.DemiBold; font.pixelSize: 17 }
                MouseArea { anchors.fill: parent; onClicked: Trade.click(row.modelData.rec, side.partner)
                            onDoubleClicked: if (row.modelData.rec >= 0) Trade.openPlayer(row.modelData.rec) }
            }
        }
        Info { x: 16; y: parent.height - 30
               tip: side.mode === "picks" ? "Click to add or remove (5 items a side). Value = the game's pick value (the original club's status or rank)."
                  : side.mode === "buyout" ? "Click to buy out in the same move (up to 3). The game's rule: 1/3 of the cap hit (1/6 under 26) for twice the years left."
                  : "Click to add or remove (5 items a side). Double-click opens the player. Value = the game's trade value." }
    }

    SideList { visible: !tp.offers; x: 96; y: 200; width: 560; height: 760 + tp.ex; rows: Trade.mineRows; mode: tp.i.mineMode || "players"
               title: (tp.i.mineMode === "buyout" ? "BUY OUT · " + (tp.i.mine || "")
                       : tp.i.leftOwn === false ? (tp.i.mineAbbr || "") + " SENDS" : "YOU SEND · " + (tp.i.mine || "")) }
    SideList { visible: !tp.offers; x: 676; y: 200; width: 560; height: 760 + tp.ex; rows: Trade.partnerRows; partner: true
               title: tp.i.leftOwn === false ? (tp.i.partnerAbbr || "") + " SENDS" : "YOU GET · " + (tp.i.partner || "")
               mode: tp.i.partnerMode || "players" }

    // ------------------------------------------------------------ offers received
    Panel {
        visible: tp.offers
        x: 96; y: 200; width: 1140; height: 760 + tp.ex
        Row { x: 24; y: 18; spacing: 8
              Hdr { text: "OFFERS THE AI HAS MADE YOU" }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "Read from the save: the AI's open offers to your club (up to 10). Values are the game's trade values; answer in the game, or open one in the builder to try a counter. Refresh after the game saves." } }
        Small { x: 24; y: 56; width: parent.width - 48; visible: (tp.i.offerCount || 0) === 0; font.pixelSize: 15; text: "NO OPEN OFFERS" }
        Column {
            x: 16; y: 52; width: parent.width - 32; spacing: 8
            Repeater {
                model: Trade.offerList
                Rectangle {
                    id: ofr
                    required property var modelData
                    width: parent.width; height: ofCol.height + 20; radius: 4
                    color: modelData.sel ? "#33FFFFFF" : "#14FFFFFF"
                    border.color: modelData.sel ? "white" : "transparent"
                    Column {
                        id: ofCol
                        x: 14; y: 10; width: parent.width - 28; spacing: 4
                        Txt { width: parent.width; elide: Text.ElideRight; text: "FROM " + ofr.modelData.from + "  ·  " + ofr.modelData.status; font.pixelSize: 20; font.weight: Font.ExtraBold }
                        Txt { width: parent.width; wrapMode: Text.Wrap; text: "THEY GIVE: " + ofr.modelData.give; font.pixelSize: 16; font.weight: Font.DemiBold }
                        Txt { width: parent.width; wrapMode: Text.Wrap; text: "THEY ASK: " + ofr.modelData.ask; font.pixelSize: 16; font.weight: Font.DemiBold; color: "#E2E2E8" }
                    }
                    MouseArea { anchors.fill: parent; onClicked: Trade.selectOffer(ofr.modelData.i) }
                }
            }
        }
        Chip { visible: (tp.i.offerCount || 0) > 0; anchors.right: parent.right; anchors.rightMargin: 24; y: parent.height - 60; height: 40; fontSize: 16
               text: "OPEN IN THE BUILDER  ⟶"; onClicked: Trade.openOfferInBuilder() }
    }

    // ------------------------------------------------------------ their answer + cap
    Panel {
        visible: tp.offers
        x: 1256; y: 200; width: 630; height: 760 + tp.ex
        Hdr { x: 24; y: 18; text: "THE OFFER" + (tp.o.from ? " · " + tp.o.from : "") }
        Small { x: 24; y: 56; visible: !!tp.o.empty; text: "NO OFFER TO WEIGH"; color: "#FFB547"; font.pixelSize: 15 }
        Column {
            x: 24; y: 52; width: parent.width - 48; spacing: 10
            visible: !tp.o.empty
            Column { width: parent.width; spacing: 2
                Small { text: "YOU GET"; font.pixelSize: 13 }
                Repeater { model: tp.o.get || []
                    Txt { required property string modelData; width: parent.width; wrapMode: Text.Wrap; text: modelData; font.pixelSize: 16; font.weight: Font.DemiBold } } }
            Column { width: parent.width; spacing: 2
                Small { text: "YOU GIVE"; font.pixelSize: 13 }
                Repeater { model: tp.o.give || []
                    Txt { required property string modelData; width: parent.width; wrapMode: Text.Wrap; text: modelData; font.pixelSize: 16; font.weight: Font.DemiBold } } }
            Txt { width: parent.width; wrapMode: Text.Wrap; text: tp.o.values || ""; font.pixelSize: 17; font.weight: Font.Bold }
            Small { width: parent.width; wrapMode: Text.Wrap; visible: !!tp.o.picks; text: tp.o.picks || ""; font.pixelSize: 14; color: "#FFB547" }
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF" }
            Small { text: "SALARY CAP IF YOU ACCEPT"; font.pixelSize: 13; color: App.header.accent }
            Repeater {
                model: tp.o.empty ? [] : [tp.o.capMine, tp.o.capTheirs]
                Row {
                    required property var modelData
                    width: parent.width; spacing: 8
                    Txt { width: parent.width - 90; wrapMode: Text.Wrap; text: modelData.line; font.pixelSize: 15; font.weight: Font.DemiBold }
                    Txt { text: modelData.ok ? "OK" : "OVER"; font.pixelSize: 17; font.weight: Font.ExtraBold; color: modelData.ok ? "#3DDC5A" : "#FF5A5A" }
                }
            }
        }

    }
    // the partner's trading block as the game stores it, and the CPU-to-CPU chance each asset moves
    component NeedsBlock: Column {
        readonly property var n: Trade.needs || ({})
        spacing: 3
        visible: !!(n.wants || n.assets)
        Item { width: 1; height: 6 }
        Row { spacing: 8
              Small { text: "THEIR BLOCK"; color: App.header.accent; font.pixelSize: 13 }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "What they want, what they give and their named block assets, read from the save. Chance to move = how often such assets moved in CPU-to-CPU trades (mostly on deadline day); not a prediction." } }
        Small { width: parent.width; wrapMode: Text.Wrap; font.pixelSize: 13; text: "WANT: " + (parent.n.wants || []).join(" · ") }
        Small { width: parent.width; wrapMode: Text.Wrap; font.pixelSize: 13; text: "GIVE: " + (parent.n.gives || []).join(" · ") }
        Repeater {
            model: parent.n.assets || []
            Item {
                required property var modelData
                width: parent ? parent.width : 0; height: 22
                Txt { width: parent.width - 200; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: modelData.name + " · " + modelData.value; font.pixelSize: 15; font.weight: Font.DemiBold }
                Small { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 12
                        text: modelData.move ? "LIKELY TO MOVE " + modelData.move : "" }
            }
        }
        Small { width: parent.width; wrapMode: Text.Wrap; font.pixelSize: 12; visible: !!parent.n.core; text: "KEEPS: " + (parent.n.core || "") }

    }

    Panel {
        visible: !tp.offers
        x: 1256; y: 200; width: 630; height: 760 + tp.ex
        Hdr { x: 24; y: 18; text: "THEIR ANSWER" }
        Small { x: 24; y: 56; width: parent.width - 48; visible: !!tp.r.empty; text: "PICK PLAYERS OR DRAFT PICKS ON BOTH SIDES"; color: "#FFB547"; font.pixelSize: 15 }
        NeedsBlock { x: 24; y: 84; width: parent.width - 48; visible: !!tp.r.empty && !!((Trade.needs || {}).wants || (Trade.needs || {}).assets) }
        Flickable {
            x: 24; y: 48; width: parent.width - 48; height: parent.height - 48 - 70; clip: true
            contentHeight: resCol.height; boundsBehavior: Flickable.StopAtBounds; visible: !tp.r.empty
            Column {
                id: resCol
                width: parent.width; spacing: 8
                readonly property real cw: (width - 64 - 20) / 3          // one cap season column
                Repeater {
                    model: tp.r.answers || []
                    Row {
                        required property var modelData
                        width: resCol.width; spacing: 10
                        Small { width: 200; anchors.verticalCenter: parent.verticalCenter; text: modelData.label; font.pixelSize: 13 }
                        Txt { width: parent.width - 210; elide: Text.ElideRight; text: modelData.text; font.pixelSize: 24; font.weight: Font.ExtraBold
                              color: modelData.ok ? "#3DDC5A" : "#FF5A5A" }
                    }
                }
                Small { width: parent.width; wrapMode: Text.Wrap; visible: !!tp.r.hint; text: tp.r.hint || ""; font.pixelSize: 14 }
                // why: how they score each piece (the game's code; values estimated)
                Column {
                    width: resCol.width; spacing: 3; visible: !!(tp.r.interest && tp.r.interest.line)
                    Small { text: "WHY · HOW THEY SCORE IT"; color: App.header.accent; font.pixelSize: 13 }
                    Txt { width: parent.width; wrapMode: Text.Wrap; text: tp.r.interest ? (tp.r.interest.level || "") : ""; font.pixelSize: 18; font.weight: Font.Bold
                          color: tp.r.interest && tp.r.interest.ok ? "#3DDC5A" : "#FFB547" }
                    Small { width: parent.width; wrapMode: Text.Wrap; text: tp.r.interest ? (tp.r.interest.line || "") + " · " + (tp.r.interest.window || "") : ""; font.pixelSize: 13 }
                    Repeater {
                        model: tp.r.interest ? (tp.r.interest.rows || []) : []
                        Item {
                            required property var modelData
                            width: resCol.width; height: 22
                            Small { width: 74; anchors.verticalCenter: parent.verticalCenter; text: modelData.side; font.pixelSize: 11 }
                            Txt { x: 78; width: parent.width - 78 - 250; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: modelData.name + " · " + modelData.value; font.pixelSize: 15; font.weight: Font.DemiBold }
                            Small { anchors.right: parent.right; width: 244; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; horizontalAlignment: Text.AlignRight
                                    text: modelData.verdict; color: modelData.good ? "#3DDC5A" : "#FFB547"; font.pixelSize: 12 }
                        }
                    }
                }
                Small { text: "YOU SEND" + ((tp.r.send || []).length ? " · KEEP SALARY (≤ 50 %)" : ""); font.pixelSize: 13 }
                Repeater {
                    model: tp.r.send || []
                    Item {
                        id: sendRow
                        required property var modelData
                        width: resCol.width; height: 28
                        Txt { width: parent.width - retRow.width - 10; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                              text: modelData.text; font.pixelSize: 17; font.weight: Font.DemiBold }
                        Row {
                            id: retRow
                            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 4; visible: modelData.canRetain
                            Repeater {
                                model: [0, 25, 50]
                                Chip { required property int modelData
                                       text: modelData + " %"; primary: (sendRow.modelData.retain || 0) === modelData; height: 24; fontSize: 13
                                       onClicked: Trade.setRetain(sendRow.modelData.rec, modelData) }
                            }
                        }
                    }
                }
                Repeater {
                    model: tp.r.sendPicks || []
                    Txt { required property string modelData; width: resCol.width; elide: Text.ElideRight; text: modelData; font.pixelSize: 17; font.weight: Font.DemiBold }
                }
                Txt { visible: !(tp.r.send || []).length && !(tp.r.sendPicks || []).length; text: "NOTHING"; font.pixelSize: 17; color: "#B9B9C0" }
                Repeater {
                    model: tp.r.buyouts || []
                    Small { required property string modelData; width: resCol.width; wrapMode: Text.Wrap; text: modelData; font.pixelSize: 14; color: "#C9A0FF" }
                }
                Column { width: parent.width; spacing: 2
                    Small { text: "YOU GET"; font.pixelSize: 13 }
                    Txt { width: parent.width; wrapMode: Text.Wrap; text: tp.r.get || ""; font.pixelSize: 17; font.weight: Font.DemiBold } }
                Txt { width: parent.width; wrapMode: Text.Wrap; text: tp.r.values || ""; font.pixelSize: 16; font.weight: Font.Bold }
                Small { width: parent.width; wrapMode: Text.Wrap; visible: !!tp.r.block; text: tp.r.block || ""; font.pixelSize: 14; color: "#FFB547" }
                Rectangle { width: parent.width; height: 1; color: "#30FFFFFF" }
                Small { text: "SALARY CAP · BEFORE → AFTER"; font.pixelSize: 13; color: App.header.accent }
                Item {
                    width: resCol.width; height: 16
                    Repeater { model: tp.r.capHead || []
                        Small { required property string modelData; required property int index
                                x: 64 + index * (resCol.cw + 10); width: resCol.cw; elide: Text.ElideRight; text: modelData; font.pixelSize: 12 } }
                }
                Repeater {
                    model: tp.r.capRows || []
                    Item {
                        id: capRow
                        required property var modelData
                        width: resCol.width; height: 22
                        Txt { width: 58; elide: Text.ElideRight; text: capRow.modelData.label; font.pixelSize: 16; font.weight: Font.ExtraBold }
                        Repeater {
                            model: capRow.modelData.cells
                            Txt { required property var modelData; required property int index
                                  x: 64 + index * (resCol.cw + 10); width: resCol.cw; elide: Text.ElideRight
                                  text: modelData.text; font.pixelSize: 15; font.weight: Font.DemiBold
                                  color: modelData.over ? "#FF5A5A" : "white" }
                        }
                    }
                }
                Small { width: parent.width; wrapMode: Text.Wrap; text: tp.r.capNote || ""; font.pixelSize: 12 }
                Repeater {
                    model: tp.r.problems || []
                    Txt { required property var modelData; width: resCol.width; wrapMode: Text.Wrap; text: modelData.text
                          font.pixelSize: 15; font.weight: Font.Bold; color: modelData.illegal ? "#FF5A5A" : "#FFB547" }
                }
                Txt { visible: !tp.r.empty && (tp.r.problems || []).length === 0; width: parent.width; wrapMode: Text.Wrap
                      text: "✓ LEGAL FOR BOTH CLUBS · CAP · RETENTION · BUYOUT"; font.pixelSize: 15; font.weight: Font.Bold; color: "#3DDC5A" }
                NeedsBlock { width: resCol.width }
            }
        }
        Info { x: 24; y: parent.height - 34
               tip: "The game's own trade and pick values, accept rule (medium) and cap rules; the answer rule reproduces all seven answers of a test run. Two answers: whether your side fills their wants." }
        Row {       // write the trade into a new slot (nhl27core.txwrite: CPU <-> CPU now; own-club trades behind one switch)
            anchors.right: parent.right; anchors.rightMargin: 24; y: parent.height - 50; spacing: 12
            Small { anchors.verticalCenter: parent.verticalCenter; visible: !tp.i.applyOk; text: tp.i.applyWhy || ""; font.pixelSize: 13; color: "#B9B9C0" }
            Chip { text: "APPLY → NEW SLOT"; height: 38; fontSize: 15; enabled_: !!tp.i.applyOk && !tp.r.empty
                   onClicked: Trade.applyNewSlot() }
        }
    }
}
