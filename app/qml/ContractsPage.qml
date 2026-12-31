import QtQuick
import Nhl27

// Contracts & cap (advice only): the club's contracts and its cap outlook from the save
// (nhl27core.frontoffice.cap_sheet). Payroll = the game's own figure incl. retained salary and buyouts.
Item {
    id: cp
    readonly property var i: Contracts.info
    readonly property real ex: win.extra

    Row {
        x: 560; y: 146; spacing: 10        // clear of the wide page title
        Drop { label: "CLUB"; value: cp.i.club || ""; options: cp.i.clubs || []; onPicked: (v) => Contracts.setClub(v) }
        Small { anchors.verticalCenter: parent.verticalCenter; visible: cp.i.ready && !cp.i.mine; text: "  NOT YOUR CLUB"; color: "#FFB547"; font.pixelSize: 15 }
    }

    // ------------------------------------------------------------ contracts
    Panel {
        id: listP
        x: 96; y: 200; width: 1180; height: 760 + cp.ex
        //                        PLAYER POS  AGE  LG   CAP HIT YRS  CLAUSE CHARGE % CAP
        readonly property var cx: [24,   330, 384, 440, 500,   640, 700,   860,   1010]
        readonly property var heads: [["PLAYER", "name"], ["POS", "pos"], ["AGE", "age"], ["LG", "league"], ["CAP HIT", "hit"],
                                      ["YRS", "years"], ["CLAUSE", ""], ["CAP CHARGE", "charge"], ["% OF CAP", ""]]
        Hdr { x: 24; y: 22; text: cp.i.ready ? (cp.i.club + " · " + cp.i.count + " CONTRACTS") : (cp.i.error ? "COULD NOT READ THE CONTRACTS" : "") }
        Repeater {
            model: listP.heads
            Small {
                required property var modelData
                required property int index
                x: listP.cx[index]; y: 62
                text: modelData[0] + (cp.i.sort === modelData[1] && modelData[1] !== "" ? (cp.i.desc ? " ▼" : " ▲") : "")
                color: cp.i.sort === modelData[1] ? "white" : App.header.accent
                MouseArea { anchors.fill: parent; anchors.margins: -6; enabled: modelData[1] !== ""
                            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: Contracts.sortBy(modelData[1]) }
            }
        }
        ListView {
            id: list
            x: 0; y: 86; width: parent.width; height: Math.floor((parent.height - 86 - 40) / 36) * 36; clip: true
            model: Contracts.rows
            boundsBehavior: Flickable.StopAtBounds
            focus: true
            Component.onCompleted: forceActiveFocus()
            Keys.onReturnPressed: if (currentIndex >= 0) Contracts.openPlayer(model[currentIndex].rec)
            onCurrentIndexChanged: if (currentIndex >= 0 && currentIndex < count) Contracts.select(model[currentIndex].rec)
            delegate: Item {
                id: row
                required property var modelData
                required property int index
                width: list.width; height: 36
                readonly property bool sel: ListView.isCurrentItem
                readonly property color fg: sel ? "#111" : (modelData.league === "AHL" ? "#B9B9C0" : "white")
                SelBar { visible: row.sel; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8 }
                Txt { x: listP.cx[0]; width: 296; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: row.modelData.name; color: row.fg; font.pixelSize: 20 }
                Txt { x: listP.cx[1]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.pos; color: row.fg; font.weight: Font.DemiBold }
                Txt { x: listP.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.age; color: row.fg; font.weight: Font.DemiBold }
                Txt { x: listP.cx[3]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.league; color: row.fg; font.weight: Font.DemiBold }
                Txt { x: listP.cx[4]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.hit; color: row.fg; font.weight: Font.Bold }
                Txt { x: listP.cx[5]; anchors.verticalCenter: parent.verticalCenter; font.weight: Font.Bold
                      text: row.modelData.years
                      color: row.modelData.expiring ? (row.sel ? "#A86400" : "#FFB547") : row.fg }
                Txt { x: listP.cx[6]; width: 150; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                      text: row.modelData.clause; color: row.sel ? "#C42B2B" : "#FF7A7A"; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Txt { x: listP.cx[7]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.charge; color: row.fg; font.weight: Font.Bold }
                Txt { x: listP.cx[8]; anchors.verticalCenter: parent.verticalCenter; text: row.modelData.share; color: row.fg; font.weight: Font.DemiBold }
                MouseArea { anchors.fill: parent; onClicked: { list.currentIndex = row.index; list.forceActiveFocus() }
                            onDoubleClicked: Contracts.openPlayer(row.modelData.rec) }
            }
        }
        Info {
            x: 24; y: parent.height - 30
            tip: "Cap charge = what counts on this season's cap (AHL: above the burial allowance of league minimum + $375K). Years include this season; orange = expires after it. Double-click opens the player."
        }
    }

    // ------------------------------------------------------------ cap
    Panel {
        id: capP
        x: 1296; y: 200; width: 590; height: 760 + cp.ex
        visible: cp.i.ready
        readonly property var tl: Contracts.tool
        // cap tools for the player picked in the list (NHL CBA rules until the game's are decoded)
        Row {
            x: 24; y: 14; spacing: 8
            Repeater {
                model: [["SUMMARY", "summary"], ["BUYOUT", "buyout"], ["RETAIN SALARY", "retain"]]
                Chip { required property var modelData; text: modelData[0]; primary: capP.tl.tool === modelData[1]
                       height: 32; fontSize: 15; onClicked: Contracts.setTool(modelData[1]) }
            }
        }
        Item {      // ---- summary: the club's cap this season and the years ahead
            id: sumV
            y: 50; width: parent.width; height: parent.height - 50
            visible: capP.tl.tool === "summary"
            Hdr { x: 24; y: 22; text: "SALARY CAP · THIS SEASON" }
            Row {
                x: 24; y: 56; spacing: 34
                Column { Small { text: cp.i.payLabel || "PAYROLL" } Big { text: cp.i.payroll || ""; font.pixelSize: 32 } }
                Column { Small { text: "CAP SPACE" } Big { text: cp.i.space || ""; font.pixelSize: 32; color: cp.i.spaceNeg ? "#FF5A5A" : "#3DDC5A" } }
            }
            Column {
                x: 24; y: 136; width: parent.width - 48; spacing: 4
                Repeater {
                    model: cp.i.parts || []
                    Item {
                        required property var modelData
                        width: parent.width; height: 22
                        Small { anchors.verticalCenter: parent.verticalCenter; text: modelData.label; font.pixelSize: 14 }
                        Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: modelData.v; font.pixelSize: 18; font.weight: Font.DemiBold }
                    }
                }
                Item {
                    width: parent.width; height: 22
                    Small { anchors.verticalCenter: parent.verticalCenter; text: "SALARY CAP"; font.pixelSize: 14 }
                    Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: cp.i.cap || ""; font.pixelSize: 18; font.weight: Font.DemiBold }
                }
                Item {
                    width: parent.width; height: 22
                    Small { anchors.verticalCenter: parent.verticalCenter; text: "CAP FLOOR"; font.pixelSize: 14 }
                    Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: cp.i.floor || ""; font.pixelSize: 18; font.weight: Font.DemiBold }
                }
                Item {
                    width: parent.width; height: 22
                    Small { anchors.verticalCenter: parent.verticalCenter; text: "ROSTER"; font.pixelSize: 14 }
                    Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: cp.i.roster || ""; font.pixelSize: 18; font.weight: Font.DemiBold }
                }
            }
            Rectangle { x: 24; y: 326; width: parent.width - 48; height: 1; color: "#30FFFFFF" }
            Row { x: 24; y: 342; spacing: 8
                  Hdr { text: "YEARS AHEAD"; font.pixelSize: 13 }
                  Info { anchors.verticalCenter: parent.verticalCenter; tip: "Contracts already signed." } }
            readonly property var sx: [24, 124, 244, 364, 484]
            Repeater {
                model: ["SEASON", "CAP", "COMMITTED", "SPACE", "DEALS"]
                Small { required property string modelData; required property int index
                        x: sumV.sx[index]; y: 372; text: modelData; color: App.header.accent }
            }
            Column {
                x: 0; y: 398; width: parent.width
                Repeater {
                    model: cp.i.seasons || []
                    Item {
                        required property var modelData
                        width: parent.width; height: 34
                        readonly property color c: modelData.projected ? "#E2E2E8" : "white"
                        Txt { x: sumV.sx[0]; anchors.verticalCenter: parent.verticalCenter; text: modelData.season; font.weight: Font.Bold; color: parent.c }
                        Txt { x: sumV.sx[1]; anchors.verticalCenter: parent.verticalCenter; text: modelData.cap + (modelData.projected ? "*" : ""); font.weight: Font.DemiBold; color: parent.c }
                        Txt { x: sumV.sx[2]; anchors.verticalCenter: parent.verticalCenter; text: modelData.committed; font.weight: Font.DemiBold; color: parent.c }
                        Txt { x: sumV.sx[3]; anchors.verticalCenter: parent.verticalCenter; text: modelData.space; font.weight: Font.Bold
                              color: modelData.spaceNeg ? "#FF5A5A" : "#3DDC5A" }
                        Txt { x: sumV.sx[4]; anchors.verticalCenter: parent.verticalCenter; text: modelData.contracts; font.weight: Font.DemiBold; color: parent.c }
                    }
                }
            }
            Small {
                x: 24; y: 586; width: parent.width - 48; wrapMode: Text.Wrap; font.pixelSize: 13
                text: "* PROJECTED: THE GAME'S CAP-GROWTH SCHEDULE ($104.0M → $112.5M → $122.0M, THEN +$1.5M A SEASON). COMMITTED = CONTRACTS STILL RUNNING THAT SEASON + RETAINED SALARY + BUYOUTS; RE-SIGNINGS AND FREE AGENTS ARE NOT IN IT YET. THE GAME'S 50-CONTRACT COUNT (E.G. 38/50) IS NOT REPRODUCED YET: SEE THE GAME."
            }
    
        }
        Item {      // ---- one cap tool for the selected player
            id: toolV
            y: 50; width: parent.width; height: parent.height - 50
            visible: capP.tl.tool !== "summary"
            readonly property var tx: [24, 140, 290, 430]
            Hdr { x: 24; y: 8; width: parent.width - 48; elide: Text.ElideRight
                  text: ({ buyout: "BUYOUT", retain: "TRADE WITH SALARY RETAINED" })[capP.tl.tool]
                        + (capP.tl.name ? " · " + capP.tl.name : "") }
            Small { x: 24; y: 40; width: parent.width - 48; visible: !!capP.tl.empty; text: capP.tl.empty || ""; color: "#FFB547"; font.pixelSize: 15 }
            Small { id: lineT; x: 24; y: 40; width: parent.width - 48; wrapMode: Text.Wrap; visible: !capP.tl.empty
                    text: capP.tl.line || ""; color: "white"; font.pixelSize: 15 }
            Row {
                x: 24; y: lineT.y + lineT.height + 12; spacing: 8
                visible: capP.tl.tool === "retain" && !capP.tl.empty
                Repeater {
                    model: [25, 50]
                    Chip { required property int modelData; text: modelData + " %"; primary: capP.tl.retainPct === modelData
                           height: 30; fontSize: 15; onClicked: Contracts.setRetain(modelData) }
                }
            }
            Item {
                id: tbl
                x: 0; y: lineT.y + lineT.height + (capP.tl.tool === "retain" ? 56 : 16); width: parent.width
                visible: !capP.tl.empty && (capP.tl.rows || []).length > 0
                height: visible ? 26 + (capP.tl.rows || []).length * 28 : 0
                Repeater {
                    model: ["SEASON", "CAP CHARGE NOW", capP.tl.tool === "retain" ? "WE KEEP" : "AFTER BUYOUT", capP.tl.tool === "retain" ? "OFF OUR CAP" : "SAVED"]
                    Small { required property string modelData; required property int index
                            x: toolV.tx[index]; y: 0; text: modelData; color: App.header.accent }
                }
                Column {
                    y: 26; width: parent.width
                    Repeater {
                        model: capP.tl.rows || []
                        Item {
                            required property var modelData
                            width: parent.width; height: 28
                            Txt { x: toolV.tx[0]; anchors.verticalCenter: parent.verticalCenter; text: modelData.season; font.weight: Font.Bold; font.pixelSize: 18 }
                            Txt { x: toolV.tx[1]; anchors.verticalCenter: parent.verticalCenter; text: modelData.before; font.weight: Font.DemiBold; font.pixelSize: 18 }
                            Txt { x: toolV.tx[2]; anchors.verticalCenter: parent.verticalCenter; text: modelData.after; font.weight: Font.DemiBold; font.pixelSize: 18 }
                            Txt { x: toolV.tx[3]; anchors.verticalCenter: parent.verticalCenter; text: modelData.saving; font.weight: Font.Bold; font.pixelSize: 18
                                  color: modelData.neg ? "#FF5A5A" : "#3DDC5A" }
                        }
                    }
                }
            }
            Txt { id: sumT; x: 24; y: tbl.y + tbl.height + 14; width: parent.width - 48; wrapMode: Text.Wrap; visible: !capP.tl.empty
                  text: capP.tl.sum || ""; font.pixelSize: 18; font.weight: Font.Bold
                  color: capP.tl.ok === false ? "#FF5A5A" : "white" }
            Small { x: 24; y: sumT.y + sumT.height + 10; width: parent.width - 48; wrapMode: Text.Wrap; visible: !capP.tl.empty
                    text: (capP.tl.note ? capP.tl.note + " " : "") + (capP.tl.basis || "") + ". " + (capP.tl.noLtir || ""); font.pixelSize: 13 }
        }
    }
    Small {
        visible: !cp.i.ready && !!cp.i.error; x: 120; y: 300; text: cp.i.error || ""; color: "#FF5A5A"; font.pixelSize: 16
    }
}
