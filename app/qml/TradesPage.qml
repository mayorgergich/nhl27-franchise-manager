import QtQuick
import Nhl27

// Trade builder: a club's list on each side, both offers in the middle, below them the other club's answer (the game's
// decoded accept rule), both clubs' cap this season and the next two, and the rules the deal breaks (nhl27core.tradebuilder).
// MAKE THE TRADE hands it to the TxDialog, which writes it into a new slot (nhl27core.txwrite); Trade.stops says why it cannot.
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
        Chip { visible: !tp.offers; text: "CLEAR"; height: 38; fontSize: 16; onClicked: Trade.clear() }
    }

    // one club's list: the club on top, then the groups (NHL, farm, rights, picks; buy-outs on your side)
    component SideList: Panel {
        id: side
        property var rows: []
        property bool partner: false
        property string mode: "nhl"
        readonly property bool deep: mode === "picks" || mode === "buyout"
        readonly property var cx: mode === "picks" ? [60, 220, 0, 0, 376, 440, 0] : mode === "buyout" ? [60, 232, 274, 308, 352, 424, 0] : [60, 252, 296, 334, 380, 430, 500]
        y: 200; width: 530; height: 760 + tp.ex
        Logo { x: 14; y: 11; size: 50; source: (side.partner ? tp.i.partnerLogo : tp.i.mineLogo) || "" }
        Drop { x: 76; y: 17; width: 438; label: ""; value: (side.partner ? tp.i.partner : tp.i.mine) || ""; options: (side.partner ? tp.i.clubs : tp.i.leftClubs) || []
               onPicked: (v) => side.partner ? Trade.setPartner(v) : Trade.setLeft(v) }
        Row {
            x: 16; y: 72; spacing: 6
            Repeater {
                model: [["nhl", "NHL"], ["farm", "FARM"], ["rights", "RIGHTS"], ["picks", "PICKS"]].concat(side.partner ? [] : [["buyout", "BUY OUT"]])
                Chip { required property var modelData; text: modelData[1]; primary: side.mode === modelData[0]; height: 30; fontSize: 15
                       onClicked: Trade.setSideMode(side.partner ? "partner" : "mine", modelData[0]) }
            }
        }
        Info { anchors.right: parent.right; anchors.rightMargin: 16; y: 78
               tip: side.mode === "picks" ? "Click to add or remove (5 items a side). Value = the game's pick value (the original club's status or rank)."
                  : side.mode === "buyout" ? "Click to buy out in the same move (up to 3). The game's rule: 1/3 of the cap hit (1/6 under 26) for twice the years left."
                  : "Click to add or remove (5 items a side). Double-click opens the player. Value = the game's trade value." }
        Repeater {
            model: side.mode === "picks" ? ["PICK", "STATUS", "", "", "VALUE", "FROM", ""]
                 : side.mode === "buyout" ? ["PLAYER", "POS", "AGE", "OVR", "SAVES NOW", "CHARGE × YRS", ""]
                 : ["PLAYER", "POS", "AGE", "OVR", "VALUE", "CAP HIT", "YRS"]
            Small { required property string modelData; required property int index; x: side.cx[index]; y: 114; text: modelData }
        }
        ListView {
            id: lv
            x: 0; y: 136; width: parent.width; height: Math.floor((parent.height - 136 - 8) / 40) * 40; clip: true
            model: side.rows; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: row
                required property var modelData
                width: lv.width; height: 40
                readonly property color fg: modelData.sel ? "#111" : "white"
                readonly property bool fit: side.partner && side.mode !== "picks"
                readonly property string tag: modelData.block && side.mode !== "buyout" ? "BLOCK" : ""
                SelBar { visible: row.modelData.sel; anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 6 }
                Rectangle { visible: !row.modelData.sel; x: 14; width: parent.width - 28; height: 1; anchors.bottom: parent.bottom; color: "#14FFFFFF" }
                Face { visible: side.mode !== "picks"; x: 10; width: 44; anchors.bottom: parent.bottom; anchors.bottomMargin: 1; source: row.modelData.face || "" }
                Txt { visible: side.mode === "picks"; x: 18; anchors.verticalCenter: parent.verticalCenter; text: "●"; color: row.modelData.sel ? "#111" : "#5A6274"; font.pixelSize: 12 }
                FitIcon { x: 60; anchors.verticalCenter: parent.verticalCenter; size: 14; visible: row.fit && !!row.modelData.fitLabel; label: row.modelData.fitLabel || ""; tip: row.modelData.fitTip || "" }
                Txt { x: 62; anchors.verticalCenter: parent.verticalCenter; visible: row.fit && row.modelData.fitText === "?"; text: "?"; color: "#B9B9C0"; font.pixelSize: 15 }
                Txt { x: side.cx[0] + (row.fit ? 20 : 0); width: side.cx[1] - x - (row.tag && side.mode !== "picks" ? 60 : 8); elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.name; color: row.fg; font.pixelSize: 18 }
                Rectangle {     // on the club's trading block
                    visible: row.tag !== "" && side.mode !== "picks"; x: side.cx[1] - 54; anchors.verticalCenter: parent.verticalCenter; width: 46; height: 18; radius: 3; color: "#2F9E44"
                    Txt { anchors.centerIn: parent; text: "BLOCK"; font.pixelSize: 13 }
                }
                Repeater {
                    model: [row.modelData.pos, row.modelData.age, row.modelData.ovr, row.modelData.tv, row.modelData.hit, side.deep || row.modelData.rights ? "" : row.modelData.years]
                    Txt { required property var modelData; required property int index
                          x: side.cx[index + 1]; anchors.verticalCenter: parent.verticalCenter; text: modelData; color: row.fg
                          font.pixelSize: index === 2 ? 19 : 17; font.weight: index === 2 ? Font.ExtraBold : Font.DemiBold }
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Trade.click(row.modelData.rec, side.partner)
                            onDoubleClicked: if (row.modelData.rec >= 0 && side.mode !== "picks") Trade.openPlayer(row.modelData.rec) }
            }
        }
        Small { visible: side.rows.length === 0; x: 16; y: 148; text: "NOBODY"; font.pixelSize: 15 }
    }

    SideList { visible: !tp.offers; x: 96; rows: Trade.mineRows; mode: tp.i.mineMode || "nhl" }
    SideList { visible: !tp.offers; x: 1356; rows: Trade.partnerRows; partner: true; mode: tp.i.partnerMode || "nhl" }

    // ------------------------------------------------------------ the deal: both offers side by side
    component Offer: Panel {
        id: of
        property var d: ({})
        property string title
        property bool partner: false
        readonly property var cards: d.cards || []
        readonly property int rowH: 62
        y: 200; width: 335; height: 410
        Hdr { x: 16; y: 15; width: parent.width - 32; elide: Text.ElideRight; text: of.title }
        Repeater {
            model: 5
            Item {
                id: slot
                required property int index
                readonly property var c: of.cards[index] || null
                x: 10; y: 46 + index * of.rowH; width: of.width - 20; height: of.rowH - 6
                Rectangle { anchors.fill: parent; radius: 3; color: slot.c ? "#1E2430" : "transparent"; border.width: 1; border.color: slot.c ? "#2C3444" : "#1D2330" }
                Item {
                    visible: !!slot.c; anchors.fill: parent
                    Face { visible: !!slot.c && !slot.c.pick; x: 4; width: 58; anchors.bottom: parent.bottom; anchors.bottomMargin: 1; source: slot.c ? slot.c.face : "" }
                    Logo { visible: !!slot.c && slot.c.pick; x: 15; anchors.verticalCenter: parent.verticalCenter; size: 36; source: slot.c && slot.c.logo ? slot.c.logo : "" }
                    Rectangle { visible: !!slot.c && !!slot.c.tag; width: 3; height: parent.height; radius: 1; color: slot.c && slot.c.good ? "#3DDC5A" : "#FFB547" }
                    Txt { x: 68; y: 6; width: val.x - 74; elide: Text.ElideRight; text: slot.c ? slot.c.name : ""; font.pixelSize: 18 }
                    Small { x: 68; y: 31; width: slot.c && slot.c.canRetain && !of.partner ? 130 : 200; elide: Text.ElideRight; text: slot.c ? slot.c.line : ""; font.pixelSize: 14; font.letterSpacing: 0 }
                    Txt { id: ov; anchors.right: parent.right; anchors.rightMargin: 32; y: 5; text: slot.c ? slot.c.ovr : ""; font.pixelSize: 20; font.weight: Font.ExtraBold }
                    Rectangle {     // the share of his salary you keep: a click goes 0, 25, 50 %
                        visible: !!slot.c && slot.c.canRetain && !of.partner; anchors.right: parent.right; anchors.rightMargin: 30; y: 31; width: 76; height: 19; radius: 3
                        color: slot.c && slot.c.retain ? "#EDEDED" : "#1AFFFFFF"
                        Txt { anchors.centerIn: parent; text: "KEEP " + (slot.c ? slot.c.retain : 0) + " %"; font.pixelSize: 14; color: slot.c && slot.c.retain ? "#111" : "#C9CEDA" }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Trade.setRetain(slot.c.rec, slot.c.retain === 0 ? 25 : slot.c.retain === 25 ? 50 : 0) }
                    }
                    Txt { id: val; visible: !!slot.c; anchors.right: ov.left; anchors.rightMargin: slot.c && slot.c.pick ? 0 : 10; y: 8; text: slot.c ? slot.c.tv : ""; font.pixelSize: 15; color: "#B9B9C0" }
                    Txt { anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; text: "✕"; font.pixelSize: 14; color: rm.containsMouse ? "white" : "#7A8296"
                          MouseArea { id: rm; anchors.fill: parent; anchors.margins: -9; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                      onClicked: slot.c.pick ? Trade.togglePick(slot.c.rec, of.partner) : Trade.toggle(slot.c.rec) } }
                }
            }
        }
        Small { x: 16; y: of.height - 39; text: "VALUE"; font.pixelSize: 14 }
        Txt { x: 62; y: of.height - 43; text: of.d.value || 0; font.pixelSize: 19 }
        Small { anchors.right: ht.left; anchors.rightMargin: 8; y: of.height - 39; text: "CAP HIT"; font.pixelSize: 14 }
        Txt { id: ht; anchors.right: parent.right; anchors.rightMargin: 16; y: of.height - 43; text: of.d.hit || "$0"; font.pixelSize: 19 }
    }
    readonly property var t: Trade.table || ({})
    Offer { visible: !tp.offers; x: 646; d: tp.t.mine || {}; title: tp.i.leftOwn === false ? (tp.i.mineAbbr || "") + " GIVE" : "YOU GIVE" }
    Offer { visible: !tp.offers; x: 1001; d: tp.t.partner || {}; partner: true; title: tp.i.leftOwn === false ? (tp.i.partnerAbbr || "") + " GIVE" : "YOU GET" }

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
                Small { text: "YOU GET"; font.pixelSize: 14 }
                Repeater { model: tp.o.get || []
                    Txt { required property string modelData; width: parent.width; wrapMode: Text.Wrap; text: modelData; font.pixelSize: 16; font.weight: Font.DemiBold } } }
            Column { width: parent.width; spacing: 2
                Small { text: "YOU GIVE"; font.pixelSize: 14 }
                Repeater { model: tp.o.give || []
                    Txt { required property string modelData; width: parent.width; wrapMode: Text.Wrap; text: modelData; font.pixelSize: 16; font.weight: Font.DemiBold } } }
            Txt { width: parent.width; wrapMode: Text.Wrap; text: tp.o.values || ""; font.pixelSize: 17; font.weight: Font.Bold }
            Small { width: parent.width; wrapMode: Text.Wrap; visible: !!tp.o.picks; text: tp.o.picks || ""; font.pixelSize: 14; color: "#FFB547" }
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF" }
            Small { text: "SALARY CAP IF YOU ACCEPT"; font.pixelSize: 14; color: App.header.accent }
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
    Panel {
        id: ans
        visible: !tp.offers
        x: 646; y: 630; width: 690; height: 330 + tp.ex
        readonly property color tint: tp.t.accept ? "#3DDC5A" : tp.t.almost ? "#FFB547" : "#FF5A5A"
        readonly property real sent: (tp.t.mine || {}).value || 0
        readonly property real asked: (tp.t.partner || {}).value || 0
        Hdr { x: 20; y: 15; text: "THEIR ANSWER" }
        Txt { visible: !tp.t.verdict; x: 20; y: 42; text: "PICK ON BOTH SIDES"; font.pixelSize: 26; color: "#7A8296" }
        Txt { id: vd; visible: !!tp.t.verdict; x: 20; y: 38; text: tp.t.verdict || ""; font.pixelSize: 34; font.weight: Font.ExtraBold; color: ans.tint }
        Small { visible: !!tp.t.verdict && !!tp.t.near; anchors.left: vd.right; anchors.leftMargin: 14; anchors.baseline: vd.baseline; text: "CLOSE CALL"; color: "#FFB547"; font.pixelSize: 16 }
        Item {      // what you give against what you get
            x: 20; y: 88; width: 650; height: 12; visible: ans.sent + ans.asked > 0
            Rectangle { width: parent.width; height: 12; radius: 2; color: "#4A5366" }
            Rectangle { width: Math.round(parent.width * ans.sent / Math.max(1, ans.sent + ans.asked)); height: 12; radius: 2; color: ans.tint }
            Rectangle { x: parent.width / 2 - 1; y: -4; width: 2; height: 20; color: "white" }
        }
        Row { x: 20; y: 112; width: 650; spacing: 8
              Small { text: "THEY WANT"; font.pixelSize: 14; color: App.header.accent }
              Small { width: 560; elide: Text.ElideRight; font.pixelSize: 14; text: ((Trade.needs || {}).wants || []).join("  ·  ") } }
        Rectangle { x: 20; y: 140; width: 650; height: 1; color: "#232936" }
        Repeater {
            model: tp.r.capHead || []
            Small { required property string modelData; required property int index; x: 92 + index * 196; y: 150; text: modelData; font.pixelSize: 14 }
        }
        Repeater {
            model: tp.r.capRows || []
            Item {
                id: capRow
                required property var modelData
                required property int index
                y: 172 + index * 28; width: 690; height: 26
                Txt { x: 20; text: capRow.modelData.label; font.pixelSize: 18; font.weight: Font.ExtraBold }
                Repeater {
                    model: capRow.modelData.cells
                    Txt { required property var modelData; required property int index; x: 92 + index * 196; text: modelData.text; font.pixelSize: 17; font.weight: Font.DemiBold; color: modelData.over ? "#FF5A5A" : "white" }
                }
            }
        }
        readonly property var notes: {          // the rules the deal breaks, then why it cannot be written into a save
            var bad = (tp.r.problems || []).map(x => ({text: x.text, color: x.illegal ? "#FF5A5A" : "#FFB547"}))
            if (tp.r.empty === false && bad.length === 0) bad = [{text: "✓ LEGAL FOR BOTH CLUBS", color: "#3DDC5A"}]
            return bad
        }
        Column {
            x: 20; y: 234; width: 650; spacing: 1
            Repeater {
                model: ans.notes.slice(0, 2)
                Txt { required property var modelData; width: 650; elide: Text.ElideRight; text: modelData.text; font.pixelSize: 16; color: modelData.color }
            }
        }
        Column {
            id: why
            visible: Trade.stops.length > 0; x: 48; y: ans.height - 14 - height; width: go.x - 48 - 14; spacing: 1
            Small { text: "CAN'T BE WRITTEN TO THE SAVE"; font.pixelSize: 14; color: "#FFB547" }
            Repeater {
                model: Trade.stops.length > 3 ? Trade.stops.slice(0, 2).concat(["+ " + (Trade.stops.length - 2) + " MORE"]) : Trade.stops
                Small { required property string modelData; width: why.width; elide: Text.ElideRight; text: modelData; font.pixelSize: 14; color: "#E2E2E8" }
            }
        }
        Info { x: 20; y: ans.height - 36
               tip: "The game's own trade and pick values, accept rule (medium) and cap rules; the answer rule reproduces all seven answers of a test run. On the cards: green = they want him, amber = they don't, or they'd rather keep him." }
        Chip { id: go; anchors.right: parent.right; anchors.rightMargin: 16; y: ans.height - 54; text: "MAKE THE TRADE"; primary: enabled_; height: 40; fontSize: 18; enabled_: tp.r.empty === false && Trade.stops.length === 0
               onClicked: Trade.applyNewSlot() }
    }
}
