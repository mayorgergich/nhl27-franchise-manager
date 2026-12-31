import QtQuick
import Nhl27

// Lines (advice only): a club's lines and PP / PK units as the game has them set, their
// chemistry (a fit hint for your own club: no in-game effect found), the weakest link, players off their position,
// what the CPU coach's auto builder would set instead, and the best single changes for chemistry.
Item {
    id: lp
    readonly property var i: Lines.info || ({})
    readonly property real ex: win.extra

    Row {
        x: 420; y: 146; spacing: 10
        Chip { text: "LINES"; primary: lp.i.tab !== "scheme" && lp.i.tab !== "strategy"; height: 38; fontSize: 16; onClicked: Lines.setTab("lines") }
        Chip { text: "SCHEME FIT"; primary: lp.i.tab === "scheme"; height: 38; fontSize: 16; onClicked: Lines.setTab("scheme") }
        Chip { text: "STRATEGY"; primary: lp.i.tab === "strategy"; height: 38; fontSize: 16; onClicked: Lines.setTab("strategy") }
        Item { width: 10; height: 1 }
        Drop { label: "CLUB"; value: lp.i.club || ""; options: lp.i.clubs || []; onPicked: (v) => Lines.setClub(v) }
        Chip { visible: lp.i.ready && !lp.i.mine; text: "MY CLUB"; height: 38; fontSize: 16; onClicked: Lines.mine() }
        Item { width: 10; height: 1 }
        Chip { visible: lp.i.tab === "lines"; text: "AS SET"; primary: lp.i.view !== "best"; height: 38; fontSize: 16; onClicked: Lines.setView("set") }
        Chip { visible: lp.i.tab === "lines"; text: "BEST LINES"; primary: lp.i.view === "best"; height: 38; fontSize: 16; onClicked: Lines.setView("best") }
        Small { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15
                text: lp.i.ready ? (lp.i.mine ? "" : "NOT YOUR CLUB  ·  ") + "LEAGUE DATE " + lp.i.date
                                 : (lp.i.error ? "COULD NOT READ THE LINES: " + lp.i.error : "")
                color: lp.i.ready && !lp.i.mine ? "#FFB547" : "#B9B9C0" }
    }

    readonly property bool best: lp.i.view === "best"
    readonly property bool bestReady: lp.best && lp.i.optState === "ready"
    function tierTint(t) { return t >= 3 ? "#FF7A3D" : t === 2 ? "#6FA8FF" : "#B9B9C0" }
    function signed(v) { return v > 0 ? "+" + v : "" + v }

    // a player box in the game's lineup style: name, position | overall, type, X-Factors, his chemistry share
    component Box: Rectangle {
        id: bx
        property var c: ({})
        readonly property bool moved: (bx.c.auto || "") !== ""
        readonly property bool changed: lp.best && bx.moved
        radius: 3
        color: bma.containsMouse && bx.c.rec >= 0 ? "#30FFFFFF" : "#1CFFFFFF"
        border.color: bx.changed ? "#3DDC5A" : bx.c.weak ? "#80FF5A5A" : "#22FFFFFF"
        border.width: bx.changed ? 2 : 1
        Rectangle { x: 0; y: 0; width: 4; height: parent.height; radius: 2; visible: !!bx.c.weak; color: "#FF5A5A" }
        Rectangle { visible: bx.changed; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 6
                    width: newT.implicitWidth + 12; height: 20; radius: 3; color: "#3DDC5A"
                    Text { id: newT; anchors.centerIn: parent; text: "NEW"; color: "#111"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 13 } }
        Txt { x: 12; y: 8; width: parent.width - 24; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
              text: bx.c.short || ""; font.pixelSize: 26; color: bx.c.rec >= 0 ? "white" : "#80FFFFFF" }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter; y: 42; spacing: 0
            Txt { text: bx.c.pos || ""; font.pixelSize: 18; color: bx.c.offPos ? "#FFB547" : "#C9C9D0" }
            Txt { text: bx.c.ovr !== undefined && bx.c.ovr !== "" ? "  |  " + bx.c.ovr + " OVR" : ""; font.pixelSize: 18; color: "#C9C9D0" }
        }
        Small { x: 12; y: 68; width: parent.width - 24; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                text: bx.c.type || ""; font.pixelSize: 14 }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter; y: 92; spacing: 5
            Repeater {
                model: bx.c.xf || []
                Tag { required property var modelData; text: modelData.name; tint: lp.tierTint(modelData.tier); tip: "TIER " + modelData.tier }
            }
        }
        Small { x: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 8; width: (parent.width - 24) * (bx.moved ? 0.55 : 1); elide: Text.ElideRight
                visible: bx.c.rec >= 0
                text: bx.c.weak ? "WEAKEST · " + bx.c.weakWhy : "CHEM +" + (bx.c.share || 0)
                color: bx.c.weak ? "#FF8A8A" : "#B9B9C0"; font.pixelSize: 13 }
        Small { anchors.right: parent.right; anchors.rightMargin: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 8
                width: (parent.width - 24) * 0.43; horizontalAlignment: Text.AlignRight; elide: Text.ElideRight; visible: bx.moved
                text: (lp.i.altLabel || "AUTO") + ": " + (bx.c.auto || ""); color: App.header.accent; font.pixelSize: 13 }
        MouseArea { id: bma; anchors.fill: parent; hoverEnabled: true; enabled: bx.c.rec >= 0
                    cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: Lines.openPlayer(bx.c.rec) }
    }

    // ------------------------------------------------------------ lineup (the game's layout)
    Panel {
        id: luP
        visible: lp.i.tab === "lines" || lp.i.tab === undefined
        x: 96; y: 200; width: 1180; height: 760 + lp.ex
        readonly property var rows: Lines.rows
        readonly property int nBox: rows.reduce((a, r) => a + r.boxRows, 0)
        readonly property real avail: height - 76 - 16
        readonly property real boxH: rows.length ? Math.min(168, Math.floor((avail - (rows.length - 1) * 14 - (nBox - rows.length) * 8) / nBox)) : 150
        readonly property real gridX: 92
        readonly property real gridW: width - gridX - 196
        readonly property real colW: (gridW + 12) / 6
        Row {
            x: 20; y: 18; spacing: 8
            Repeater {
                model: Lines.groups
                Chip { required property var modelData; height: 38; fontSize: 16; primary: modelData.on
                       text: modelData.label + (lp.bestReady && modelData.gain ? "  " + lp.signed(modelData.gain) : "")
                       onClicked: Lines.setGroup(modelData.key) }
            }
        }
        Small { anchors.right: parent.right; anchors.rightMargin: 20; y: 32; text: "LINE CHEMISTRY"; color: App.header.accent; font.pixelSize: 14 }
        Column {
            x: 0; y: 76; width: parent.width; spacing: 14
            Repeater {
                model: luP.rows
                Item {
                    id: ur
                    required property var modelData
                    width: luP.width
                    height: ur.modelData.boxRows * luP.boxH + (ur.modelData.boxRows - 1) * 8
                    Rectangle { x: 24; anchors.verticalCenter: parent.verticalCenter; width: 52; height: 52; radius: 26
                                color: "transparent"; border.color: "#60FFFFFF"; border.width: 2
                                Txt { anchors.centerIn: parent; text: ur.modelData.line; font.pixelSize: 22 } }
                    Repeater {
                        model: ur.modelData.cells
                        Box { required property var modelData; c: modelData
                              x: luP.gridX + modelData.gx * luP.colW; width: modelData.gw * luP.colW - 12
                              y: modelData.gy * (luP.boxH + 8); height: luP.boxH }
                    }
                    // the game's chemistry column: the boost it shows, a fill bar, the 0-99 number
                    Item {
                        x: luP.width - 184; width: 164; height: parent.height
                        Column {
                            anchors.verticalCenter: parent.verticalCenter; width: 112; spacing: 2
                            Big { width: parent.width; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 40
                                  text: ur.modelData.boost !== "" ? ur.modelData.boost : "–"
                                  color: ur.modelData.boostNum > 0 ? "#3DDC5A" : ur.modelData.boostNum < 0 ? "#FF5A5A" : "white" }
                            Small { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: "OVR"; font.pixelSize: 15 }
                            Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 18; color: "#C9C9D0"
                                  text: !ur.modelData.full ? "SLOT EMPTY"
                                        : lp.bestReady && ur.modelData.before >= 0 && ur.modelData.gain !== 0
                                          ? ur.modelData.before + " → " + ur.modelData.chem : "CHEM " + ur.modelData.chem }
                            Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 18; color: "#3DDC5A"
                                  visible: lp.bestReady && ur.modelData.gain > 0; text: lp.signed(ur.modelData.gain) }
                            Small { width: parent.width; horizontalAlignment: Text.AlignHCenter; visible: !!ur.modelData.capped
                                    text: "CAPPED 99"; color: "#FFB547"; font.pixelSize: 13 }
                        }
                        Rectangle {
                            x: 124; anchors.verticalCenter: parent.verticalCenter; width: 28; height: Math.min(parent.height, luP.boxH) - 20
                            color: "#30FFFFFF"
                            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: parent.height * Math.max(0, ur.modelData.chem) / 99
                                        color: ur.modelData.color }
                        }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ chemistry: one-click best lines + changes
    Panel {
        id: mvP
        visible: lp.i.tab === "lines" || lp.i.tab === undefined
        x: 1296; y: 200; width: 600; height: 760 + lp.ex
        Row { x: 24; y: 22; spacing: 10
              Hdr { text: lp.best ? "BEST LINES" : "BEST SINGLE CHANGES" }
              Tag { anchors.verticalCenter: parent.verticalCenter; text: lp.i.mine ? "FIT HINT" : "CPU CLUB: SIM BOOST"; tint: "#B9B9C0"
                    tip: (lp.i.effect || "") + (lp.i.mine ? " Build lines on ratings and roles (the auto picks); these changes only raise the fit number." : " One change at a time; a swap re-scores both units.") } }
        // set view: the one click
        Chip { id: bestBtn; visible: !lp.best; x: 24; y: 60; width: parent.width - 48; height: 64; fontSize: 24; primary: true
               text: "SHOW BEST LINES"; onClicked: Lines.setView("best") }
        // best view: the result, how many moves, the search mode
        Item {
            id: sumI
            visible: lp.best; x: 24; y: 56; width: parent.width - 48; height: 124
            Row {
                spacing: 8
                Repeater {
                    model: lp.i.optModes || []
                    Chip { required property var modelData; text: modelData.label; primary: lp.i.optMode === modelData.key
                           height: 34; fontSize: 15; onClicked: Lines.setOptMode(modelData.key) }
                }
                Info { anchors.verticalCenter: parent.verticalCenter; tip: lp.i.optTip || "" }
            }
            Row {
                y: 46; spacing: 28; visible: lp.bestReady
                Column { Big { text: lp.i.gain || "0"; font.pixelSize: 48; color: lp.i.gain && lp.i.gain !== "0" ? "#3DDC5A" : "white" }
                         Small { text: "CHEMISTRY" } }
                Column { y: 8; Txt { text: (lp.i.chemBefore || 0) + " → " + (lp.i.chemAfter || 0); font.pixelSize: 28 }
                         Small { text: "ALL UNITS" } }
                Column { y: 8; Txt { text: lp.i.moved || 0; font.pixelSize: 28 }
                         Small { text: "MOVES" } }
            }
            Txt { y: 56; visible: !lp.bestReady; font.pixelSize: 22; color: lp.i.optState === "error" ? "#FF5A5A" : "#B9B9C0"
                  text: lp.i.optState === "error" ? "COULD NOT SEARCH: " + (lp.i.optError || "") : "SEARCHING…" }
        }
        Rectangle { x: 16; y: lp.best ? 192 : 140; width: parent.width - 32; height: 1; color: "#30FFFFFF" }
        Txt { x: 24; y: (lp.best ? 192 : 140) + 18; visible: lp.i.ready && Lines.moves.length === 0 && (!lp.best || lp.bestReady); color: "#B9B9C0"; font.pixelSize: 18
              text: lp.best ? "ALREADY THE BEST" : "NO CHANGE RAISES CHEMISTRY" }
        ListView {
            id: mvL
            x: 0; y: (lp.best ? 192 : 140) + 4; width: parent.width; height: footC.y - y - 10; clip: true
            model: Lines.moves
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: mr
                required property var modelData
                width: mvL.width; height: lp.best ? 40 : mt.implicitHeight + 44
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                Txt { x: 24; y: 8; width: lp.best ? 110 : 300; elide: Text.ElideRight; text: mr.modelData.unit; color: mr.modelData.color; font.pixelSize: 20 }
                Txt { anchors.right: parent.right; anchors.rightMargin: 24; y: 8; text: mr.modelData.net; color: "#3DDC5A"; font.pixelSize: 20 }
                Txt { id: mt; x: lp.best ? 140 : 24; y: lp.best ? 9 : 36; width: parent.width - x - 24; wrapMode: lp.best ? Text.NoWrap : Text.WordWrap
                      elide: Text.ElideRight; text: mr.modelData.text; color: "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: lp.best ? 17 : 15 }
            }
        }
        Column {
            id: footC
            x: 24; anchors.bottom: parent.bottom; anchors.bottomMargin: 18; width: parent.width - 48; spacing: 4
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF" }
            Item { width: 1; height: 6 }
            Txt { width: parent.width; elide: Text.ElideRight; text: "GOALIES  " + (lp.i.goalies || ""); font.weight: Font.DemiBold; font.pixelSize: 17 }
            Txt { width: parent.width; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; text: lp.i.out || ""; color: "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 15 }
        }
    }

    // ------------------------------------------------------------ scheme fit (nhl27core.tacsuggest)
    Panel {
        id: scP
        readonly property var sc: Lines.scheme || ({})
        visible: lp.i.tab === "scheme"
        x: 96; y: 200; width: 900; height: 760 + lp.ex
        Row { x: 24; y: 22; spacing: 10
              Hdr { text: "SCHEME FIT · " + (scP.sc.coach || "") }
              Tag { anchors.verticalCenter: parent.verticalCenter; text: "HINT"; tint: "#B9B9C0"
                    tip: "Fit to the coach's system has no effect on your own games (results, lines, ice time, morale, growth, trades). Strategy sliders don't change it." } }
        Small { x: 24; y: 56; visible: !!scP.sc.error; text: scP.sc.error || ""; color: "#FF5A5A"; font.pixelSize: 15 }
        Row {
            x: 24; y: 60; spacing: 40; visible: !scP.sc.error
            Column { Small { text: "NOW" } Txt { text: scP.sc.style || ""; font.pixelSize: 20 } }
            Column { Small { text: "ROSTER MEAN FIT" } Big { text: scP.sc.mean !== undefined ? scP.sc.mean : ""; font.pixelSize: 32 } }
            Column { Small { text: (scP.sc.skaters || 0) + " SKATERS ON LINES" } Txt { text: scP.sc.counts || ""; font.pixelSize: 20 } }
        }
        Row { x: 24; y: 140; spacing: 10
              Hdr { text: "COACHING-STYLE TALK · A LOTTERY"; font.pixelSize: 15 }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "The talk lands on a random style id inside the group's range. Expected = the roster mean over that lottery. NHL coach cards (201-232) can't be re-reached; players who bought in lose that fit. Which menu button is which range isn't confirmed yet." } }
        readonly property var gx: [24, 190, 290, 410, 530, 650]
        Repeater { model: ["GROUP", "IDS", "EXPECTED", "BEST ID", "WORST ID", "GOOD"]
                   Small { required property string modelData; required property int index; x: scP.gx[index]; y: 172; text: modelData; color: App.header.accent } }
        Column {
            x: 0; y: 196; width: parent.width
            Repeater {
                model: scP.sc.groups || []
                Item {
                    required property var modelData
                    width: scP.width; height: 32
                    Txt { x: scP.gx[0]; anchors.verticalCenter: parent.verticalCenter; text: modelData.group; font.pixelSize: 19 }
                    Txt { x: scP.gx[1]; anchors.verticalCenter: parent.verticalCenter; text: modelData.ids; font.pixelSize: 18; color: "#C9C9D0" }
                    Txt { x: scP.gx[2]; anchors.verticalCenter: parent.verticalCenter; text: modelData.expected; font.pixelSize: 20
                          color: modelData.up ? "#3DDC5A" : "white" }
                    Txt { x: scP.gx[3]; anchors.verticalCenter: parent.verticalCenter; text: modelData.best; font.pixelSize: 18 }
                    Txt { x: scP.gx[4]; anchors.verticalCenter: parent.verticalCenter; text: modelData.worst; font.pixelSize: 18; color: "#C9C9D0" }
                    Txt { x: scP.gx[5]; anchors.verticalCenter: parent.verticalCenter; text: modelData.good; font.pixelSize: 18; color: "#C9C9D0" }
                }
            }
        }
        Hdr { x: 24; y: 372; text: "BEST SINGLE STYLE IDS"; font.pixelSize: 15 }
        readonly property var tx: [24, 120, 290, 410]
        Repeater { model: ["ID", "GROUP", "MEAN", "GOOD / OKAY / POOR"]
                   Small { required property string modelData; required property int index; x: scP.tx[index]; y: 402; text: modelData; color: App.header.accent } }
        Column {
            x: 0; y: 426; width: parent.width
            Repeater {
                model: scP.sc.top || []
                Item {
                    required property var modelData
                    width: scP.width; height: 30
                    Txt { x: scP.tx[0]; anchors.verticalCenter: parent.verticalCenter; text: modelData.style; font.pixelSize: 19 }
                    Txt { x: scP.tx[1]; anchors.verticalCenter: parent.verticalCenter; text: modelData.group; font.pixelSize: 18; color: "#C9C9D0" }
                    Txt { x: scP.tx[2]; anchors.verticalCenter: parent.verticalCenter; text: modelData.mean; font.pixelSize: 20 }
                    Txt { x: scP.tx[3]; anchors.verticalCenter: parent.verticalCenter; text: modelData.counts; font.pixelSize: 18; color: "#C9C9D0" }
                }
            }
        }
    }
    Panel {
        id: idP
        readonly property var sc: Lines.scheme || ({})
        visible: lp.i.tab === "scheme"
        x: 1016; y: 200; width: 870; height: 760 + lp.ex
        Row { x: 24; y: 22; spacing: 10
              Hdr { text: "IDEAL OPTION PER LINE" }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "For each line, the coach option per setting that fits its players best (mean of the line). Hover a value for every option's score." } }
        Column {
            x: 24; y: 62; width: parent.width - 48; spacing: 4
            Repeater {
                model: idP.sc.ideal || []
                Item {
                    required property var modelData
                    width: parent.width; height: 40
                    Txt { x: 0; anchors.verticalCenter: parent.verticalCenter; text: modelData.line; color: App.header.accent; font.pixelSize: 20 }
                    Txt { x: 40; anchors.verticalCenter: parent.verticalCenter; text: modelData.mean; font.pixelSize: 18; color: "#C9C9D0" }
                    Row {
                        x: 100; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                        Repeater {
                            model: modelData.dims
                            Tag { required property var modelData; text: modelData.best + " " + Math.round(modelData.v); tint: modelData.v >= 91 ? "#3DDC5A" : modelData.v >= 51 ? "#FFB547" : "#FF5A5A"
                                  tip: modelData.dim + ": " + modelData.tip }
                        }
                    }
                }
            }
        }
        Hdr { x: 24; y: 400; text: "HEAD COACHES BY FIT TO YOUR ROSTER"; font.pixelSize: 15 }
        readonly property var hx: [24, 300, 380, 560]
        Repeater { model: ["COACH", "CLUB", "STYLE", "MEAN"]
                   Small { required property string modelData; required property int index; x: idP.hx[index]; y: 430; text: modelData; color: App.header.accent } }
        Column {
            x: 0; y: 454; width: parent.width
            Repeater {
                model: idP.sc.heads || []
                Item {
                    required property var modelData
                    width: idP.width; height: 28
                    Txt { x: idP.hx[0]; width: 270; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: modelData.name; font.pixelSize: 18 }
                    Txt { x: idP.hx[1]; anchors.verticalCenter: parent.verticalCenter; text: modelData.team; font.pixelSize: 18; color: "#C9C9D0" }
                    Txt { x: idP.hx[2]; anchors.verticalCenter: parent.verticalCenter; text: modelData.style; font.pixelSize: 17; color: "#C9C9D0" }
                    Txt { x: idP.hx[3]; anchors.verticalCenter: parent.verticalCenter; text: modelData.mean; font.pixelSize: 19 }
                }
            }
        }
    }

    // ------------------------------------------------------------ strategy (nhl27core.strategy, the stored QfUJ row)
    Panel {
        id: sgP
        readonly property var sg: Lines.strategy || ({})
        visible: lp.i.tab === "strategy"
        x: 96; y: 200; width: 1100; height: 760 + lp.ex
        Row { x: 24; y: 22; spacing: 10
              Hdr { text: "LINES & PAIRS · " + (sgP.sg.playbook || "") + (sgP.sg.style ? " · " + sgP.sg.style : "") }
              Tag { anchors.verticalCenter: parent.verticalCenter; text: "WHAT THE AI DOES"; tint: "#B9B9C0"
                    tip: "The AI skaters of that line follow these settings; your own player ignores them. No setting changes fit or win chance. Not yet tested in a played game." } }
        Small { x: 24; y: 56; visible: !!sgP.sg.error; text: sgP.sg.error || ""; color: "#FF5A5A"; font.pixelSize: 15 }
        readonly property var cx: [24, 90, 290, 490, 690, 890]
        Repeater { model: ["", "STRATEGY", "CARRY / DUMP · HOLD / PINCH", "CYCLE / SHOOT", "EFFICIENCY / ENERGY", "BLOCK"]
                   Small { required property string modelData; required property int index; x: sgP.cx[index]; y: 70; width: 190; elide: Text.ElideRight
                           text: modelData; color: App.header.accent } }
        Column {
            x: 0; y: 96; width: parent.width
            Repeater {
                model: sgP.sg.lines || []
                Item {
                    id: sr2
                    required property var modelData
                    width: sgP.width; height: 70
                    Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                    Txt { x: sgP.cx[0]; y: 10; text: sr2.modelData.line; color: App.header.accent; font.pixelSize: 22 }
                    Tag { x: sgP.cx[1]; y: 12; visible: !!sr2.modelData.strategy; text: sr2.modelData.strategy || ""
                          tint: sr2.modelData.outside ? "#FFB547" : "#E2E2E8"
                          tip: (sr2.modelData.outside ? "Outside the playbook's menu. " : "") + (sr2.modelData.strategyTip || "") }
                    Repeater {
                        model: sr2.modelData.sliders
                        Item {
                            required property var modelData
                            required property int index
                            x: sgP.cx[2 + index]; y: 6; width: 190; height: 58
                            Txt { x: 0; y: 0; text: modelData.v; font.pixelSize: 20; color: modelData.v === 5 ? "#B9B9C0" : "white" }
                            Rectangle { x: 26; y: 10; width: 150; height: 4; color: "#30FFFFFF"
                                        Rectangle { width: parent.width * modelData.v / 10; height: 4; color: App.header.accent } }
                            Small { x: 0; y: 30; width: 186; elide: Text.ElideRight; text: modelData.effect; font.pixelSize: 12
                                    color: modelData.v === 5 ? "#B9B9C0" : "#E2E2E8" }
                        }
                    }
                }
            }
        }
    }
    Panel {
        id: tmP
        readonly property var sg: Lines.strategy || ({})
        visible: lp.i.tab === "strategy"
        x: 1216; y: 200; width: 670; height: 760 + lp.ex
        Row { x: 24; y: 22; spacing: 10
              Hdr { text: "TEAM" }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "The stored option is highlighted. Dimmed = not in this club's playbook menu; an amber tag = the stored option is outside it." } }
        Flickable {
            x: 24; y: 56; width: parent.width - 48; height: parent.height - 56 - 230; clip: true
            contentHeight: tcol.height; boundsBehavior: Flickable.StopAtBounds
            Column {
                id: tcol
                width: parent.width; spacing: 10
                Repeater {
                    model: tmP.sg.team || []
                    Column {
                        required property var modelData
                        width: tcol.width; spacing: 4
                        Row { spacing: 8
                              Small { text: modelData.label; color: App.header.accent; font.pixelSize: 13 }
                              Tag { visible: !!modelData.outside; text: "OUTSIDE PLAYBOOK"; tint: "#FFB547"; tip: "The club's stored option isn't in its playbook's menu." } }
                        Flow {
                            width: tcol.width; spacing: 6
                            Repeater {
                                model: modelData.options
                                Tag { required property var modelData; text: modelData.label; tip: modelData.tip
                                      tint: modelData.on ? "#3DDC5A" : "#E2E2E8"; opacity: modelData.menu ? 1 : 0.4 }
                            }
                        }
                    }
                }
            }
        }
        Row {
            x: 24; anchors.bottom: parent.bottom; anchors.bottomMargin: 20; spacing: 14
            Repeater {
                model: (tmP.sg.team || []).filter(t => !!t.svg).slice(0, 3)
                Column {
                    required property var modelData
                    spacing: 4
                    Image { width: 190; height: 160; fillMode: Image.PreserveAspectFit; source: modelData.svg ? "strategy/" + modelData.svg : ""; smooth: true }
                    Small { width: 190; elide: Text.ElideRight; text: modelData.label; font.pixelSize: 11 }
                }
            }
        }
    }
}
