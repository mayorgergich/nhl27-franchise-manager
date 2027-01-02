import QtQuick
import QtQuick.Controls.Basic
import Nhl27

// Roster Manager players: every player of the open roster, and a card with the ratings (overall
// and categories recalculated like the game) and potential tier / confidence to edit. Edits stay pending until saved
// as a new custom roster (Ctrl+S).
Item {
    id: rp
    readonly property var i: Rosters.info || ({})
    readonly property var c: Rosters.card || ({})
    readonly property var o: Rosters.org || ({})
    readonly property bool orgView: !!rp.i.orgAvail && rp.i.view === "org" && !!rp.o.ready
    readonly property real ex: win.extra
    function n(x) { return (x || 0).toLocaleString(Qt.locale("en_US"), "f", 0) }
    function focusSearch() { search.forceActiveFocus(); search.selectAll() }

    Row {
        id: filt
        x: 560; y: 146; spacing: 10
        Rectangle {
            width: 220; height: 38; radius: 3
            color: search.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"
            border.color: search.activeFocus ? "white" : "#30FFFFFF"; border.width: search.activeFocus ? 2 : 1
            Txt { x: 12; width: parent.width - 24; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; visible: search.text === ""; text: "⌕  SEARCH NAME OR TEAM"; color: "#99FFFFFF"; font.pixelSize: 17 }
            TextInput {
                id: search
                x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter; clip: true
                color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 18
                selectionColor: "#EDEDED"; selectedTextColor: "#111"
                text: rp.i.search || ""
                onTextEdited: Rosters.setSearch(text)
                Keys.onShortcutOverride: function(e) { e.accepted = e.key === Qt.Key_Escape && text !== "" }      // before "Esc = back"
                Keys.onEscapePressed: Rosters.setSearch("")
            }
        }
        Drop { width: Math.min(natural, 300); label: "LEAGUE"; value: rp.i.league || ""; options: rp.i.leagues || []; onPicked: (v) => Rosters.setLeague(v) }
        Drop { width: Math.min(natural, 300); label: "TEAM"; value: rp.i.team || ""; options: rp.i.teams || []; onPicked: (v) => Rosters.setTeam(v) }
        Repeater {
            model: ["ALL", "F", "D", "G"]
            Chip { required property string modelData; visible: !rp.orgView; text: modelData; primary: rp.i.group === modelData; height: 38; fontSize: 16; onClicked: Rosters.setGroup(modelData) }
        }
        Chip { visible: !!rp.i.orgAvail; text: "▦ ORGANISATION"; primary: rp.i.view === "org"; height: 38; fontSize: 16; onClicked: Rosters.setView("org") }
        Chip { visible: !!rp.i.orgAvail; text: "☰ LIST"; primary: rp.i.view !== "org"; height: 38; fontSize: 16; onClicked: Rosters.setView("list") }
    }

    // ------------------------------------------------------------ the list
    Panel {
        id: listP
        visible: !rp.orgView
        x: 96; y: 200; width: 900; height: 760 + rp.ex
        //                      PLAYER TEAM POS TYPE  OVR  POTENTIAL
        readonly property var cx: [24,  244, 474, 512, 640, 688]
        Hdr { x: 24; y: 22; text: !rp.i.ready ? "NO ROSTER OPEN" : "PLAYERS  ·  " + rp.n(rp.i.matches) }
        Small { anchors.right: parent.right; anchors.rightMargin: 24; y: 24; visible: (rp.i.matches || 0) > (rp.i.shown || 0); text: "FIRST " + rp.i.shown + " SHOWN"; color: "#8D95A6" }
        Repeater {
            model: [["PLAYER", "name"], ["TEAM", "team"], ["POS", ""], ["TYPE", ""], ["OVR", "ovr"], ["POTENTIAL", "tier"]]
            Small {
                required property var modelData; required property int index
                x: listP.cx[index]; y: 54; text: modelData[0] + (rp.i.sort === modelData[1] ? " ▾" : "")
                color: hma.containsMouse || rp.i.sort === modelData[1] ? "white" : "#8D95A6"
                MouseArea { id: hma; anchors.fill: parent; anchors.margins: -5; hoverEnabled: true; enabled: parent.modelData[1] !== ""; cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: Rosters.sortBy(parent.modelData[1]) }
            }
        }
        ListView {
            id: list
            x: 0; y: 78; width: parent.width; height: Math.floor((parent.height - 78 - 10) / 34) * 34; clip: true
            model: Rosters.rows
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: pr
                required property var modelData
                width: list.width; height: 34
                Rectangle { anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; radius: 3; color: pr.modelData.sel ? "#22FFFFFF" : pma2.containsMouse ? "#14FFFFFF" : "transparent" }
                Rectangle { x: 12; y: 6; width: 4; height: 22; visible: pr.modelData.edited; color: "#3DDC5A" }
                Txt { x: listP.cx[0]; width: 216; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.name; font.pixelSize: 20 }
                Logo { visible: !!pr.modelData.logo; x: listP.cx[1]; anchors.verticalCenter: parent.verticalCenter; size: 24; letters: false; source: pr.modelData.logo || "" }
                Txt { x: listP.cx[1] + 30; width: 188; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.team || "–"
                      color: pr.modelData.league === "NHL" ? "white" : "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Txt { x: listP.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.pos; font.weight: Font.DemiBold; font.pixelSize: 18 }
                Txt { x: listP.cx[3]; width: 124; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.type; color: "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 16 }
                Txt { x: listP.cx[4]; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.ovr; font.weight: Font.ExtraBold; font.pixelSize: 20 }
                Txt { x: listP.cx[5]; width: list.width - listP.cx[5] - 30; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.pot
                      color: pr.modelData.potSeen ? "#C9C9D0" : "#8A8A92"; font.weight: Font.DemiBold; font.pixelSize: 17 }
                Rectangle { x: list.width - 24; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: "#FFB547"; visible: !!pr.modelData.potFr }
                MouseArea { id: pma2; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Rosters.select(pr.modelData.pid) }
                Hint { x: list.width - 34; width: 28; height: parent.height; tip: pr.modelData.potFr ? "IN A NEW FRANCHISE: " + pr.modelData.potFr + (pr.modelData.potFrNote ? " (" + pr.modelData.potFrNote + ")" : "") : "" }
            }
        }
    }

    // ------------------------------------------------------------ the organisation (an NHL team picked), like the
    // game's roster management: NHL club, AHL affiliate, rights holders elsewhere; contracts against the 50 limit
    Panel {
        id: orgP
        visible: rp.orgView
        x: 96; y: 200; width: 900; height: 760 + rp.ex
        Hdr { x: 24; y: 22; width: parent.width - 260; elide: Text.ElideRight; text: rp.o.name || "" }
        Txt { id: conN; anchors.right: parent.right; anchors.rightMargin: 24; y: 14; font.weight: Font.ExtraBold; font.pixelSize: 26
              text: (rp.o.contracts || 0) + "/" + (rp.o.max || 50)
              color: (rp.o.contracts || 0) > (rp.o.max || 50) ? "#FF5A5A" : "white" }
        Small { anchors.right: conI.left; anchors.rightMargin: 6; y: 24; text: "CONTRACTS"; font.pixelSize: 13 }
        Info { id: conI; anchors.right: conN.left; anchors.rightMargin: 12; y: 22
                       tip: "Players with this club's NHL rights and a contract (NHL or AHL club, or signed and playing elsewhere). Grey name = no NHL contract." }
        Repeater {
            model: rp.o.cols || []
            Item {
                id: oc
                required property var modelData
                required property int index
                x: 16 + index * 292; y: 60; width: 280; height: orgP.height - 70
                Logo { visible: !!oc.modelData.logo; x: 4; y: 0; size: 34; letters: false; source: oc.modelData.logo || "" }
                Small { x: oc.modelData.logo ? 46 : 4; y: 0; width: parent.width - x - 44; elide: Text.ElideRight; text: oc.modelData.title; color: "white"; font.pixelSize: 16 }
                Txt { anchors.right: parent.right; anchors.rightMargin: 6; y: -4; text: oc.modelData.n; font.weight: Font.ExtraBold; font.pixelSize: 20 }
                Small { x: oc.modelData.logo ? 46 : 4; y: 20; font.pixelSize: 12
                        text: "F " + oc.modelData.counts.F + "  ·  D " + oc.modelData.counts.D + "  ·  G " + oc.modelData.counts.G }
                ListView {
                    id: ol
                    x: 0; y: 42; width: parent.width; height: parent.height - 42; clip: true
                    model: oc.modelData.players
                    boundsBehavior: Flickable.StopAtBounds
                    section.property: "group"
                    section.delegate: Item {
                        required property string section
                        width: ol.width; height: 26
                        Small { x: 4; anchors.bottom: parent.bottom; anchors.bottomMargin: 3; font.pixelSize: 12; color: "#B9B9C0"
                                text: ({"F": "FORWARDS", "D": "DEFENCE", "G": "GOALIES"})[parent.section] || "" }
                        Rectangle { x: 4; y: parent.height - 1; width: parent.width - 8; height: 1; color: "#30FFFFFF" }
                    }
                    delegate: Item {
                        id: orr
                        required property var modelData
                        readonly property bool two: oc.modelData.key === "rights"
                        width: ol.width; height: two ? 44 : 32
                        Rectangle { anchors.fill: parent; anchors.leftMargin: 2; anchors.rightMargin: 2; radius: 3; color: orr.modelData.sel ? "#22FFFFFF" : orma.containsMouse ? "#14FFFFFF" : "transparent" }
                        Rectangle { x: 2; y: 6; width: 3; height: parent.height - 12; visible: orr.modelData.edited; color: "#3DDC5A" }
                        Txt { x: 10; y: orr.two ? 3 : 0; height: 30; verticalAlignment: Text.AlignVCenter; width: 32; text: orr.modelData.pos; color: "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 15 }
                        Txt { x: 44; y: orr.two ? 3 : 0; height: 30; verticalAlignment: Text.AlignVCenter; width: parent.width - 44 - 46; elide: Text.ElideRight
                              text: (orr.modelData.moved ? "→ " : "") + orr.modelData.name
                              color: orr.modelData.signed ? "white" : "#9A9AA2"; font.weight: Font.Bold; font.pixelSize: 17 }
                        Small { visible: orr.two; x: 44; y: 27; width: parent.width - 44 - 46; elide: Text.ElideRight; font.pixelSize: 11
                                text: (orr.modelData.club || "NO CLUB") + (orr.modelData.league ? " · " + orr.modelData.league : "") }
                        Txt { anchors.right: parent.right; anchors.rightMargin: 8; y: orr.two ? 3 : 0; height: 30; verticalAlignment: Text.AlignVCenter
                              text: orr.modelData.ovr; font.weight: Font.ExtraBold; font.pixelSize: 18 }
                        MouseArea { id: orma; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Rosters.select(orr.modelData.pid)
                                    hoverEnabled: true; ToolTip.visible: containsMouse; ToolTip.delay: 600
                                    ToolTip.text: orr.modelData.pot + (orr.modelData.age !== "" ? " · AGE " + orr.modelData.age : "")
                                                  + (orr.modelData.moved ? " · → " + orr.modelData.moved : "") }
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ the card
    Panel {
        id: cardP
        x: 1016; y: 200; width: 880; height: 760 + rp.ex
        visible: rp.c.pid !== undefined
        Rectangle {                              // his picture: a click changes it
            objectName: "cardPicture"; x: 20; y: 10; width: 118; height: 82; radius: 3; clip: true; color: pma.containsMouse ? "#33FFFFFF" : "#14FFFFFF"; border.color: pma.containsMouse ? "white" : "#28FFFFFF"
            Face { visible: cpic.status !== Image.Ready; x: 9; y: 1; width: 100; height: 81 }
            Image { id: cpic; x: 1; y: 4; width: 116; height: 77; source: rp.c.face || ""; sourceSize: Qt.size(256, 170); fillMode: Image.PreserveAspectFit; asynchronous: true; smooth: true; mipmap: true }
            MouseArea { id: pma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Heads.open(rp.c.pid) }
            Hint { anchors.fill: parent; tip: (Heads.info || ({})).pid >= 0 ? "" : "CHANGE THE PICTURE" }
        }
        Txt { x: 152; y: 16; width: parent.width - 348; elide: Text.ElideRight; text: rp.c.name || ""; font.weight: Font.ExtraBold; font.pixelSize: 32 }
        Small { x: 152; y: 58; width: parent.width - 348; elide: Text.ElideRight; font.pixelSize: 15
                text: (rp.c.team || "") + "  ·  " + (rp.c.pos || "") + "  ·  " + (rp.c.type || "") }
        Small { x: 152; y: 78; width: parent.width - 348; elide: Text.ElideRight; font.pixelSize: 12; color: "#B9B9C0"
                text: "TEAMS: " + (rp.c.teamsLine || "") }
        Txt { anchors.right: parent.right; anchors.rightMargin: 24; y: 8; text: rp.c.ovr !== undefined ? rp.c.ovr : ""; font.weight: Font.ExtraBold; font.pixelSize: 56
              color: rp.c.ovr > rp.c.ovr0 ? "#3DDC5A" : rp.c.ovr < rp.c.ovr0 ? "#FF5A5A" : "white" }
        Small { anchors.right: parent.right; anchors.rightMargin: 24; y: 74; font.pixelSize: 13
                text: rp.c.ovr !== rp.c.ovr0 ? "OVERALL · WAS " + rp.c.ovr0 : "OVERALL" }
        Row {
            x: 24; y: 98; spacing: 8
            Chip { text: "RATINGS"; primary: rp.i.tab === "ratings"; height: 34; fontSize: 15; onClicked: Rosters.setTab("ratings") }
            Chip { text: "TEAM" + (rp.c.moved ? " ●" : ""); primary: rp.i.tab === "team"; height: 34; fontSize: 15; onClicked: Rosters.setTab("team") }
            Chip { text: "COPY TO A NEW PLAYER"; primary: rp.i.tab === "new"; height: 34; fontSize: 15; onClicked: Rosters.setTab("new") }
            Chip { text: "ALL FIELDS"; primary: rp.i.tab === "fields"; height: 34; fontSize: 15; onClicked: Rosters.setTab("fields") }
        }
        // overall (solved into the ratings, like the franchise card's target) + potential in the game's words
        Row {
            id: ovrRow
            x: 24; y: 146; spacing: 6; visible: rp.i.tab === "ratings"
            Small { anchors.verticalCenter: parent.verticalCenter; text: "OVR"; color: "#8D95A6"; font.pixelSize: 13 }
            Chip { text: "−"; width: 36; height: 38; fontSize: 20; enabled_: !!rp.c.ovrOk && rp.c.ovr > 0; onClicked: Rosters.bumpOverall(-1) }
            Rectangle {
                width: 58; height: 38; radius: 3
                color: rp.c.ovr !== rp.c.ovr0 ? "#2A3DDC5A" : "#14FFFFFF"
                border.color: rp.c.ovrMsg ? "#FFB547" : rp.c.ovr !== rp.c.ovr0 ? "#3DDC5A" : "#28FFFFFF"
                opacity: rp.c.ovrOk ? 1 : 0.45
                Big { anchors.centerIn: parent; text: rp.c.ovr !== undefined ? rp.c.ovr : ""; font.pixelSize: 24 }
                MouseArea { anchors.fill: parent; enabled: !!rp.c.ovrOk
                            onWheel: function(w) { Rosters.bumpOverall(w.angleDelta.y > 0 ? 1 : -1) } }
            }
            Chip { text: "+"; width: 36; height: 38; fontSize: 20; enabled_: !!rp.c.ovrOk && rp.c.ovr < 99; onClicked: Rosters.bumpOverall(1) }
            Item { width: 10; height: 1 }
            Drop { visible: !!rp.c.hasPot; width: Math.min(natural, 250)
                   label: "POT."; value: rp.c.tierText || ""; options: rp.c.tiers || []; onPicked: (v) => Rosters.setTierText(v) }
            Drop { visible: !!rp.c.hasPot; width: Math.min(natural, 170)
                   label: "CONF."; value: rp.c.confText || ""; options: rp.c.confs || []; onPicked: (v) => Rosters.setConfText(v) }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "OVR (wheel or − / +): raises or lowers the ratings that move the overall most. POT. / CONF.: the game's own words; * = not yet seen on a player in the game. MED 1/3 … LOW 2/2: the game shows one word, the step sets how close to the top of the band the player can grow. Amber dot / NEW FRANCHISE: from 26 a franchise labels a player by overall, from 27 confidence reads EXACT, from 30 the label may drop a band." }
            Chip { visible: !!rp.c.edited; text: "REVERT"; height: 38; fontSize: 16; onClicked: Rosters.revertPlayer() }
        }
        Small {
            x: 24; y: 190; width: parent.width - 48; elide: Text.ElideRight; font.pixelSize: 13; visible: rp.i.tab === "ratings"
            color: rp.c.ovrMsg ? "#FFB547" : "#D6D6DC"
            text: rp.c.ovrMsg ? rp.c.ovrMsg
                  : (rp.c.age !== "" ? "AGE " + rp.c.age + "  ·  " : "")
                    + (rp.c.potFr ? "NEW FRANCHISE: " + rp.c.potFr + (rp.c.potFrNote ? " (" + rp.c.potFrNote + ")" : "") + "  ·  " : "")
                    + ((rp.c.ovr !== rp.c.ovr0 || rp.c.tierText !== rp.c.tierText0 || rp.c.confText !== rp.c.confText0)
                       ? "WAS " + rp.c.ovr0 + (rp.c.hasPot ? " · " + rp.c.tierText0 + " · " + rp.c.confText0 : "") + "  ·  " : "")
                    + ((rp.c.levers || []).length ? "PER +1: " + rp.c.levers.map(l => l.label + " " + l.gain).join("  ·  ") : "")
            id: lever
            Hint { anchors.fill: parent; tip: lever.truncated ? lever.text : "" }
        }
        // next season, rolled at franchise creation: odds now; a target -> the solver's choices
        Item {
            id: gro
            readonly property var g: rp.c.growth || ({})
            visible: rp.i.tab === "ratings" && rp.c.pid !== undefined
            x: 24; y: 212; width: parent.width - 48; height: 38
            Row {
                id: groL
                spacing: 6; anchors.verticalCenter: parent.verticalCenter
                Small { anchors.verticalCenter: parent.verticalCenter; text: "NEXT SEASON"; color: "#8D95A6"; font.pixelSize: 13 }
                Info { anchors.verticalCenter: parent.verticalCenter
                       tip: "A new franchise rolls one year of growth for every player from overall, potential, confidence and a hidden growth curve: the roster sets the odds, not the value. Set a target to see which change makes it likeliest. Shown only: it has not been tried in the game yet." }
                Chip { visible: !!gro.g.ok; text: "−"; width: 32; height: 34; fontSize: 18; enabled_: !!gro.g.ok && gro.g.target > gro.g.now.lo; onClicked: Rosters.bumpGrowth(-1) }
                Rectangle {
                    visible: !!gro.g.ok; width: 52; height: 34; radius: 3
                    color: gro.g.explicit ? "#2A3DDC5A" : "#14FFFFFF"
                    border.color: gro.g.reach === false ? "#FFB547" : gro.g.explicit ? "#3DDC5A" : "#28FFFFFF"
                    Big { anchors.centerIn: parent; text: gro.g.ok ? gro.g.target : ""; font.pixelSize: 21 }
                    MouseArea { anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton
                                onWheel: function(w) { Rosters.bumpGrowth(w.angleDelta.y > 0 ? 1 : -1) }
                                onClicked: function(m) { if (m.button === Qt.RightButton) Rosters.clearGrowth() } }
                }
                Chip { visible: !!gro.g.ok; text: "+"; width: 32; height: 34; fontSize: 18; enabled_: !!gro.g.ok && gro.g.target < 99; onClicked: Rosters.bumpGrowth(1) }
                Txt { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 17
                      color: gro.g.ok ? "white" : "#B9B9C0"
                      text: !gro.g.ok ? (gro.g.why || "")
                            : gro.g.now.likely + " · " + gro.g.now.p + " %  (" + gro.g.now.lo + "–" + gro.g.now.hi + ")  ·  CURVE " + gro.g.curve }
            }
            Row {
                anchors.left: groL.right; anchors.leftMargin: 12; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                spacing: 6; clip: true
                Tag { visible: !!gro.g.ok && gro.g.explicit && !!gro.g.locked; anchors.verticalCenter: parent.verticalCenter
                      text: "LOCKED"; tint: "#FFB547"; tip: gro.g.lockText || "" }
                Txt { visible: !!gro.g.ok && gro.g.explicit && gro.g.reach === false; anchors.verticalCenter: parent.verticalCenter
                      text: "NOT LIKELIEST WITH ANY SETTING"; color: "#FFB547"; font.pixelSize: 15 }
                Txt { id: picksT; visible: !!gro.g.ok && !!gro.g.locked && text !== ""; anchors.verticalCenter: parent.verticalCenter
                      width: Math.max(0, parent.width - x); elide: Text.ElideRight; color: "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 14
                      text: (gro.g.picks || []).map(p => p.p + " %: " + p.text).join("   OR   ")
                      HoverHandler { id: picksH }
                      ToolTip.visible: picksH.hovered && truncated; ToolTip.text: text }
                Repeater {
                    model: gro.g.ok && !gro.g.locked ? gro.g.picks : []
                    Chip { required property var modelData
                           text: modelData.p + " %: " + modelData.text; height: 30; fontSize: 13
                           enabled_: !gro.g.locked
                           onClicked: Rosters.applyGrowth(modelData.i) }
                }
            }
        }
        // ratings: two columns of category blocks
        Item {
            id: grid
            visible: rp.i.tab === "ratings"
            x: 24; y: 256; width: parent.width - 48; height: parent.height - 262
            readonly property var gs: rp.c.groups || []
            readonly property int half: Math.ceil(gs.length / 2)
            Repeater {
                model: 2
                Column {
                    id: col
                    required property int index
                    x: index * (grid.width / 2 + 10); width: grid.width / 2 - 10; spacing: 10
                    Repeater {
                        model: grid.gs.slice(col.index * grid.half, (col.index + 1) * grid.half)
                        Column {
                            id: blk
                            required property var modelData
                            width: col.width; spacing: 1
                            Item {
                                width: parent.width; height: 26
                                Small { anchors.verticalCenter: parent.verticalCenter; text: blk.modelData.label; color: "#8D95A6"; font.pixelSize: 13 }
                                Txt { anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter; text: blk.modelData.value; font.pixelSize: 18 }
                            }
                            Repeater {
                                model: blk.modelData.rows
                                Item {
                                    id: rr
                                    required property var modelData
                                    width: blk.width; height: 27
                                    Txt { width: parent.width - 120; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.label; color: "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 16 }
                                    Small { anchors.right: box.left; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; visible: rr.modelData.d !== 0
                                            text: (rr.modelData.d > 0 ? "+" : "") + rr.modelData.d; color: rr.modelData.d > 0 ? "#3DDC5A" : "#FF8A8A"; font.pixelSize: 13 }
                                    RatingBox { id: box; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                                                target: Rosters; code: rr.modelData.code; value: rr.modelData.value; delta: rr.modelData.d }
                                }
                            }
                        }
                    }
                }
            }
        }
        // ---------------------------------------------------------------- TEAM: move to another team
        Column {
            visible: rp.i.tab === "team"
            x: 24; y: 150; width: parent.width - 48; spacing: 14
            Txt { width: parent.width; elide: Text.ElideRight; text: rp.c.teamsLine === "NONE" ? "FREE AGENT" : rp.c.nowTeam || ""; font.weight: Font.ExtraBold; font.pixelSize: 22 }
            Txt { visible: !!rp.c.moved; width: parent.width; wrapMode: Text.WordWrap; text: "PENDING: " + (rp.c.moveText || ""); color: "#3DDC5A"; font.weight: Font.DemiBold; font.pixelSize: 17 }
            Tag { visible: rp.c.canMove === false; text: "CAN'T BE MOVED HERE"; tip: "Only a player on a club can be moved, not a free agent or someone on a national team only." }
            Row {
                spacing: 10; visible: !!rp.c.canMove
                Drop { width: 420; label: "MOVE TO"; value: rp.c.dst || "CHOOSE A TEAM"; options: rp.c.teamOpts || []; onPicked: (v) => Rosters.setDst(v) }
                Chip { text: "ADD MOVE"; primary: !!rp.c.dst; enabled_: !!rp.c.dst; height: 38; fontSize: 16; onClicked: Rosters.addMove() }
                Chip { visible: !!rp.c.moved; text: "UNDO MOVE"; height: 38; fontSize: 16; onClicked: Rosters.undoMove() }
                Info { anchors.verticalCenter: parent.verticalCenter
                       tip: "To any club: NHL, AHL, ECHL, PWHL, junior, Europe, alumni. National teams stay as they are. The player's line, power play and penalty kill places go to the best spare of that position on the old club (for NHL clubs also from the AHL club), or to the player in the swap. Tried in the game: swaps and moves between NHL clubs, and Europe to junior." }
            }
            Drop { visible: !!rp.c.dst; width: Math.min(natural, parent.width); label: "SWAP WITH"; value: rp.c.swap || ""; options: rp.c.swapOpts || []; onPicked: (v) => Rosters.setSwap(v) }
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF" }
            Row { spacing: 8
                  Small { anchors.verticalCenter: parent.verticalCenter; text: "NATIONAL TEAMS"; color: "#8D95A6"; font.pixelSize: 13 }
                  Info { anchors.verticalCenter: parent.verticalCenter
                         tip: "The club stays as it is: a national team is an extra place. IN PLACE OF: the new player takes over the lines and the letter of the other one. AS A SPARE: up to 28 players. REMOVE: a spare of the same position takes over." } }
            Repeater {
                model: rp.c.squads || []
                Item {
                    id: sq
                    required property var modelData
                    width: parent.width; height: 32
                    Txt { id: sqn; width: Math.min(implicitWidth, 400); elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: sq.modelData.name; font.pixelSize: 18
                          color: sq.modelData.state && sq.modelData.state !== "NEW" ? "#9A9AA2" : "white" }
                    Small { anchors.left: sqn.right; anchors.leftMargin: 12; anchors.right: sqb.left; anchors.rightMargin: 12; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                            text: sq.modelData.state; color: sq.modelData.state === "NEW" ? "#3DDC5A" : "#FFB547"; font.pixelSize: 13 }
                    Chip { id: sqb; anchors.right: parent.right; text: sq.modelData.undo ? "UNDO" : "REMOVE"; height: 30; fontSize: 14
                           onClicked: sq.modelData.undo ? Rosters.undoNation(sq.modelData.row) : Rosters.leaveNation(sq.modelData.row) }
                }
            }
            Row {
                spacing: 10
                Drop { objectName: "nation"; width: 420; label: "ADD TO"; value: rp.c.nat || "CHOOSE A NATIONAL TEAM"; options: rp.c.natOpts || []; onPicked: (v) => Rosters.setNation(v) }
                Chip { text: "ADD TO SQUAD"; primary: !!rp.c.nat; enabled_: !!rp.c.nat; height: 38; fontSize: 16; onClicked: Rosters.joinNation() }
            }
            Drop { objectName: "nationOut"; visible: !!rp.c.nat; width: Math.min(natural, parent.width); label: "IN PLACE OF"; value: rp.c.natOut || ""; options: rp.c.natOutOpts || []; onPicked: (v) => Rosters.setNationOut(v) }
            Txt { visible: !!rp.i.opMsg; width: parent.width; wrapMode: Text.WordWrap; text: rp.i.opMsg || ""; color: rp.i.opOk ? "#3DDC5A" : "#FF8A8A"; font.weight: Font.DemiBold; font.pixelSize: 16 }
        }
        // ---------------------------------------------------------------- NEW PLAYER: a copy of this one
        Column {
            visible: rp.i.tab === "new"
            x: 24; y: 150; width: parent.width - 48; spacing: 14
            Row { spacing: 8
                  Txt { width: Math.min(implicitWidth, 700); elide: Text.ElideRight; text: "COPY OF " + (rp.c.name || ""); font.weight: Font.ExtraBold; font.pixelSize: 22 }
                  Info { anchors.verticalCenter: parent.verticalCenter
                         tip: "The new player starts with the same ratings, face and voice: choose a similar player. On a club the new player starts as a spare, without a team in the game's free agent list. Tried in the game: a skater on an NHL club and a goalie as a free agent." } }
            Row {
                spacing: 10
                Repeater {
                    model: [["first", "FIRST NAME"], ["last", "LAST NAME"]]
                    Rectangle {
                        id: nf
                        required property var modelData
                        width: 260; height: 40; radius: 3
                        color: ni.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"
                        border.color: ni.activeFocus ? "white" : "#30FFFFFF"; border.width: ni.activeFocus ? 2 : 1
                        Txt { x: 12; anchors.verticalCenter: parent.verticalCenter; visible: ni.text === ""; text: nf.modelData[1]; color: "#80FFFFFF"; font.pixelSize: 18 }
                        TextInput {
                            id: ni
                            x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter; clip: true; maximumLength: 30
                            color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 19
                            selectionColor: "#EDEDED"; selectedTextColor: "#111"
                            text: nf.modelData[0] === "first" ? (rp.c.newFirst || "") : (rp.c.newLast || "")
                            onTextEdited: Rosters.setNew(nf.modelData[0], text)
                        }
                    }
                }
            }
            Row {
                spacing: 10
                Drop { width: 420; label: "TEAM"; value: rp.c.newTeam || "FREE AGENT"; options: rp.c.newTeamOpts || []; onPicked: (v) => Rosters.setNew("team", v) }
            }
            Row {
                spacing: 10
                Small { anchors.verticalCenter: parent.verticalCenter; width: 120; text: "X-FACTORS"; color: "#8D95A6"; font.pixelSize: 13 }
                Chip { text: "KEEP"; primary: !rp.c.clearXf; height: 32; fontSize: 14; onClicked: Rosters.setNew("clearXf", "0") }
                Chip { text: "CLEAR"; primary: !!rp.c.clearXf; height: 32; fontSize: 14; onClicked: Rosters.setNew("clearXf", "1") }
            }
            Txt { width: parent.width; wrapMode: Text.WordWrap; font.weight: Font.DemiBold; font.pixelSize: 16
                  text: rp.c.clearXf ? "NONE" : rp.c.newXf || "NONE"; color: "#C9C9D0" }
            Row {
                spacing: 10
                Chip { text: "ADD NEW PLAYER"; primary: true; height: 38; fontSize: 16; onClicked: Rosters.addNew() }
            }
            Txt { visible: !!rp.i.opMsg; width: parent.width; wrapMode: Text.WordWrap; text: rp.i.opMsg || ""; color: rp.i.opOk ? "#3DDC5A" : "#FF8A8A"; font.weight: Font.DemiBold; font.pixelSize: 16 }
        }
        // ---------------------------------------------------------------- ALL FIELDS: every field of the records
        Item {
            id: fieldsBox
            visible: rp.i.tab === "fields"
            x: 0; y: 146; width: parent.width; height: parent.height - 146
            //                        FIELD  WHERE VALUE RANGE STATUS
            readonly property var cx: [24,   350,  440,  530,  660]
            Row {
                x: 24; y: 0; spacing: 10
                Rectangle {
                    width: 300; height: 34; radius: 3
                    color: ff.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"
                    border.color: ff.activeFocus ? "white" : "#30FFFFFF"; border.width: ff.activeFocus ? 2 : 1
                    Txt { x: 10; anchors.verticalCenter: parent.verticalCenter; visible: ff.text === ""; text: "⌕  FIND A FIELD"; color: "#99FFFFFF"; font.pixelSize: 16 }
                    TextInput {
                        id: ff
                        x: 10; width: parent.width - 20; anchors.verticalCenter: parent.verticalCenter; clip: true
                        color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 17
                        text: rp.i.fieldFilter || ""
                        onTextEdited: Rosters.setFieldFilter(text)
                    }
                }
                Small { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 12
                        text: (rp.c.fields || []).length + " FIELDS" }
                Info { anchors.verticalCenter: parent.verticalCenter
                       tip: "Green: what the field does was checked. Grey: its meaning comes from its name only. Amber: not changed here (numbers other records point to, or values the app works out itself)." }
            }
            Txt { x: 24; y: 40; width: parent.width - 48; visible: !!rp.i.opMsg && rp.i.tab === "fields"; elide: Text.ElideRight
                  text: rp.i.opMsg || ""; color: rp.i.opOk ? "#3DDC5A" : "#FF8A8A"; font.weight: Font.DemiBold; font.pixelSize: 15 }
            Repeater {
                model: ["FIELD", "WHERE", "VALUE", "RANGE", "STATUS"]
                Small { required property string modelData; required property int index; x: fieldsBox.cx[index]; y: 66; text: modelData; color: "#8D95A6" }
            }
            ListView {
                id: fl
                x: 0; y: 88; width: parent.width; height: Math.floor((parent.height - 88 - 8) / 30) * 30; clip: true
                model: rp.c.fields || []
                boundsBehavior: Flickable.StopAtBounds
                delegate: Item {
                    id: fr
                    required property var modelData
                    width: fl.width; height: 30
                    Rectangle { x: 12; y: 5; width: 4; height: 20; visible: fr.modelData.edited; color: "#3DDC5A" }
                    Txt { x: fieldsBox.cx[0]; width: 316; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: fr.modelData.name
                          color: fr.modelData.locked ? "#80FFFFFF" : "white"; font.weight: Font.DemiBold; font.pixelSize: 16 }
                    Small { x: fieldsBox.cx[1]; anchors.verticalCenter: parent.verticalCenter; text: fr.modelData.table; font.pixelSize: 12 }
                    Rectangle {
                        x: fieldsBox.cx[2]; anchors.verticalCenter: parent.verticalCenter; width: 80; height: 24; radius: 3
                        color: fv.activeFocus ? "#33FFFFFF" : "#14FFFFFF"; border.color: fv.activeFocus ? "white" : "#28FFFFFF"
                        opacity: fr.modelData.locked ? 0.5 : 1
                        TextInput {
                            id: fv
                            anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 6; verticalAlignment: TextInput.AlignVCenter; clip: true
                            readOnly: !!fr.modelData.locked
                            color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 16
                            text: fr.modelData.value
                            onAccepted: Rosters.setField(fr.modelData.key, text)
                            onActiveFocusChanged: if (!activeFocus && text !== fr.modelData.value) Rosters.setField(fr.modelData.key, text)
                        }
                    }
                    Small { x: fieldsBox.cx[3]; width: 122; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: fr.modelData.range; font.pixelSize: 12 }
                    Small { x: fieldsBox.cx[4]; width: fl.width - fieldsBox.cx[4] - 20; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 12
                            text: fr.modelData.locked ? fr.modelData.locked : fr.modelData.status + (fr.modelData.constant ? " · SAME FOR EVERYONE" : "")
                            color: fr.modelData.locked ? "#FFB547" : fr.modelData.status === "VERIFIED" ? "#3DDC5A" : "#B9B9C0" }
                }
            }
        }
    }
    HeadshotDialog { anchors.fill: parent; anchors.leftMargin: 31; anchors.rightMargin: -31 }        // over the whole window: the page itself stands 31 to the left
}
