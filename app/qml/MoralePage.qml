import QtQuick
import Nhl27

// Morale & chemistry (advice only): team morale and every player's four morale parts, what morale
// does to his ratings, his trade-demand state, what one game does to his mood and the game's morale log for him
// (nhl27core.morale); the club's current lines with their chemistry as a fit hint (nhl27core.chemistry: no in-game
// effect found for your own club).
Item {
    id: mp
    readonly property var i: Morale.info || ({})
    readonly property var s: Morale.sel || ({})
    readonly property real ex: win.extra

    Txt {
        x: 420; y: 156; width: 1460; elide: Text.ElideRight; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 20
        text: mp.i.ready ? mp.i.club + (mp.i.aff ? "  ·  AHL " + mp.i.aff : "") + "  ·  LEAGUE DATE " + mp.i.date
                         : (mp.i.error ? "COULD NOT READ MORALE: " + mp.i.error : "")
    }

    // ------------------------------------------------------------ team morale + players
    Panel {
        id: clP
        x: 96; y: 200; width: 640; height: 760 + mp.ex
        //                      PLAYER POS  OVR  MORALE TEAM OWN MATES GM  EFFECT
        readonly property var cx: [24,  172, 216, 264,   340, 400, 458, 520, 562]
        Hdr { x: 24; y: 22; text: "TEAM MORALE" }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 8
            Chip { text: mp.i.abbr || "CLUB"; primary: mp.i.scope === "club"; height: 32; fontSize: 15; onClicked: Morale.setScope("club") }
            Chip { visible: !!mp.i.affAbbr; text: "AHL " + (mp.i.affAbbr || ""); primary: mp.i.scope === "aff"; height: 32; fontSize: 15; onClicked: Morale.setScope("aff") }
        }
        Txt { id: tmBig; x: 24; y: 44; text: mp.i.ready ? mp.i.teamMorale : ""; color: mp.i.bandColor || "white"; font.weight: Font.ExtraBold; font.pixelSize: 64 }
        Column {
            x: tmBig.x + tmBig.width + 16; y: 56; spacing: 0
            Txt { text: mp.i.band || ""; color: mp.i.bandColor || "white"; font.pixelSize: 24 }
            Small { text: mp.i.rank ? "RANK " + mp.i.rank : "AVERAGE OF " + (mp.i.n || 0) + " PLAYERS"; font.pixelSize: 14 }
        }
        Row {
            x: 260; y: 54; spacing: 18
            Repeater {
                model: mp.i.parts || []
                Column {
                    required property var modelData
                    Small { text: (({ "TEAM RESULTS": "TEAM", "HIS OWN PLAY": "OWN", "TEAMMATES": "MATES", "MANAGEMENT": "GM" })[modelData.name.toUpperCase()] || modelData.name) + " " + modelData.weight + " %"; font.pixelSize: 14 }
                    Txt { text: modelData.mean; font.pixelSize: 24 }
                }
            }
        }
        Row {
            x: 24; y: 128; spacing: 16
            Repeater {
                model: mp.i.bands || []
                Row {
                    required property var modelData
                    spacing: 5
                    Rectangle { width: 10; height: 10; radius: 5; y: 5; color: modelData.color }
                    Small { text: modelData.word + " " + modelData.n; font.pixelSize: 14; color: "#C9C9D0" }
                }
            }
            Small { text: "·  WANTS OUT " + (mp.i.wantsOut || 0) + "  ·  NEAR A DEMAND " + (mp.i.atRisk || 0) + "  ·  LOSING RATINGS " + (mp.i.losing || 0)
                    font.pixelSize: 14; color: (mp.i.wantsOut || 0) > 0 ? "#FF5A5A" : "#C9C9D0" }
        }
        Repeater {
            model: ["PLAYER", "POS", "OVR", "MORALE", "TEAM", "OWN", "MATES", "GM", "EFFECT"]
            Small { required property string modelData; required property int index; x: clP.cx[index]; y: 160; text: modelData; color: App.header.accent }
        }
        ListView {
            id: plL
            x: 0; y: 184; width: parent.width; height: Math.floor((parent.height - 184 - 44) / 34) * 34; clip: true
            model: Morale.players
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: pr
                required property var modelData
                width: plL.width; height: 34
                Rectangle { anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; radius: 3; visible: pr.modelData.sel; color: "#22FFFFFF" }
                Rectangle { x: 12; y: 6; width: 4; height: 22; visible: pr.modelData.flag !== ""; color: pr.modelData.flagColor }
                Txt { x: clP.cx[0]; width: 144; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.short; font.pixelSize: 20 }
                Txt { x: clP.cx[1]; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.pos; font.weight: Font.DemiBold; font.pixelSize: 18 }
                Txt { x: clP.cx[2]; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.ovr; font.pixelSize: 19 }
                Txt { x: clP.cx[3]; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.morale; color: pr.modelData.color; font.weight: Font.ExtraBold; font.pixelSize: 21 }
                Repeater {
                    model: pr.modelData.parts
                    Txt { required property var modelData; required property int index
                          x: clP.cx[4 + index]; anchors.verticalCenter: parent.verticalCenter; text: modelData
                          color: modelData < 36 ? "#FF8A8A" : "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 18 }
                }
                Txt { x: clP.cx[8]; anchors.verticalCenter: parent.verticalCenter; text: pr.modelData.effect; color: "#FF8A8A"; font.pixelSize: 19 }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Morale.select(pr.modelData.rec)
                            onDoubleClicked: Morale.openPlayer(pr.modelData.rec) }
            }
        }
        Info { x: 24; y: parent.height - 30
               tip: "Unhappiest first. Red bar = wants out or at his demand line; amber = close. Effect = overall change. Double-click opens the player card." }
    }

    // ------------------------------------------------------------ the selected player
    Panel {
        id: plP
        x: 756; y: 200; width: 580; height: 760 + mp.ex
        visible: mp.s.rec !== undefined
        Hdr { x: 24; y: 22; text: "PLAYER MORALE" }
        Txt { x: 24; y: 42; width: parent.width - 170; elide: Text.ElideRight; text: mp.s.name || ""; font.weight: Font.ExtraBold; font.pixelSize: 30 }
        Small { x: 24; y: 82; width: parent.width - 170; elide: Text.ElideRight; text: mp.s.line || ""; font.pixelSize: 14 }
        Txt { anchors.right: parent.right; anchors.rightMargin: 24; y: 24; text: mp.s.morale !== undefined ? mp.s.morale : ""; color: mp.s.color || "white"; font.weight: Font.ExtraBold; font.pixelSize: 58 }
        Small { anchors.right: parent.right; anchors.rightMargin: 24; y: 92; text: mp.s.band || ""; color: mp.s.color || "white"; font.pixelSize: 14 }
        Column {
            x: 24; y: 118; spacing: 6
            Repeater {
                model: mp.s.parts || []
                Item {
                    required property var modelData
                    width: plP.width - 48; height: 26
                    Txt { width: 150; anchors.verticalCenter: parent.verticalCenter; text: modelData.name; font.weight: Font.DemiBold; font.pixelSize: 17 }
                    Rectangle { x: 156; y: 8; width: 220; height: 10; radius: 2; color: "#26FFFFFF"
                        Rectangle { width: parent.width * Math.max(0, modelData.value) / 99; height: parent.height; radius: 2
                                    color: modelData.value < 36 ? "#FF5A5A" : modelData.value < 50 ? "#FFB547" : "#EDEDED" } }
                    Txt { x: 388; anchors.verticalCenter: parent.verticalCenter; text: modelData.value; font.pixelSize: 19 }
                    Small { x: 428; anchors.verticalCenter: parent.verticalCenter; text: "× " + modelData.weight + " % = " + modelData.points; font.pixelSize: 14 }
                }
            }
        }
        Column {
            id: infoCol
            x: 24; y: 252; width: parent.width - 48; spacing: 10
            Column {
                width: parent.width
                Row { spacing: 6
                      Small { text: "RATING EFFECT"; color: App.header.accent; font.pixelSize: 14 }
                      Info { anchors.verticalCenter: parent.verticalCenter
                             tip: "Below 50 morale costs overall (about -3 at 45, -6 at 25); 50-85 changes nothing; only very happy players gain. Sizes from the game's code." } }
                Txt { width: parent.width; wrapMode: Text.WordWrap; text: mp.s.effectText || ""; color: (mp.s.effect || 0) < 0 ? "#FF8A8A" : "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 16 }
            }
            Column {
                width: parent.width
                Small { text: "TRADE DEMAND"; color: App.header.accent; font.pixelSize: 14 }
                Txt { width: parent.width; wrapMode: Text.WordWrap; text: mp.s.demand || ""; color: mp.s.demandColor || "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 16 }
            }
            Column {
                width: parent.width
                Small { text: "ONE GAME · " + (mp.s.drive || ""); color: App.header.accent; font.pixelSize: 14 }
                Txt { width: parent.width; wrapMode: Text.WordWrap; text: mp.s.games || ""; color: "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 16 }
            }
            Column {
                width: parent.width
                Row { spacing: 6
                      Small { text: "FRIENDS"; color: App.header.accent; font.pixelSize: 14 }
                      Info { anchors.verticalCenter: parent.verticalCenter; tip: "Friends the game's morale log names (both ways). The game's own friend list is not decoded." } }
                Txt { width: parent.width; wrapMode: Text.WordWrap; font.weight: Font.DemiBold; font.pixelSize: 16; color: "#C9C9D0"
                      text: (mp.s.friends || []).length ? mp.s.friends.join("  ·  ") : "NONE LOGGED" }
            }
        }
        Item {
            id: logBox
            x: 0; y: infoCol.y + infoCol.height + 26; width: parent.width; height: parent.height - y
            Row { x: 24; y: 0; spacing: 6
                  Small { text: "MORALE LOG"; color: App.header.accent; font.pixelSize: 14 }
                  Info { anchors.verticalCenter: parent.verticalCenter; tip: "Newest first. The game logs only your organization (500 rows at most); game results and teammates are never logged." } }
            Txt { x: 24; y: 24; width: parent.width - 48; wrapMode: Text.WordWrap; visible: (mp.s.log || []).length === 0
                  text: mp.s.logNote || ""; color: "#B9B9C0"; font.pixelSize: 15 }
            ListView {
                id: lgL
                x: 0; y: 20; width: parent.width; height: Math.floor((parent.height - 20 - 12) / 28) * 28; clip: true
                model: mp.s.log || []
                boundsBehavior: Flickable.StopAtBounds
                delegate: Item {
                    id: lr
                    required property var modelData
                    width: lgL.width; height: 28
                    Small { x: 24; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.date; font.pixelSize: 14 }
                    Txt { x: 90; width: 320; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.text; font.weight: Font.DemiBold; font.pixelSize: 16 }
                    Small { x: 420; width: 104; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.part; font.pixelSize: 14 }
                    Txt { anchors.right: parent.right; anchors.rightMargin: 24; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.delta
                          color: lr.modelData.down ? "#FF8A8A" : "#3DDC5A"; font.pixelSize: 18 }
                }
            }
        }
    }

    // ------------------------------------------------------------ what moves morale
    Panel {
        id: chP
        x: 1356; y: 200; width: 530; height: 760 + mp.ex
        Hdr { x: 24; y: 22; text: "WHAT MOVES MORALE" }   // line chemistry lives on the Lines page
        ListView {
            id: lvL
            x: 0; y: 56; width: parent.width; height: parent.height - 56 - 10; clip: true
            model: Morale.levers
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: lv
                required property var modelData
                width: lvL.width; height: lvt.implicitHeight + 40
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                Txt { x: 24; y: 8; text: lv.modelData.what; color: App.header.accent; font.pixelSize: 18 }
                Txt { id: lvt; x: 24; y: 32; width: parent.width - 48; wrapMode: Text.WordWrap; text: lv.modelData.text; color: "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 15 }
            }
        }
    }
}
