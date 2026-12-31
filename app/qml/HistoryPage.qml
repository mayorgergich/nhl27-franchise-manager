import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Shapes
import Nhl27
// The franchise's past seasons: the season book, its final standings, every season of
// your club, the Cup winners, a season's awards, the draft classes and the trades. The menu's tab row picks the view.
Item {
    id: hp
    readonly property var i: Seasons.info || ({})
    readonly property string tab: i.tab || "book"
    readonly property string mut: "#8D95A6"
    readonly property string gold: "#D8B25A"
    readonly property real y0: 118
    readonly property real ht: height - y0 - 10
    readonly property bool none: !!i.ready && !i.count && ["book", "standings", "mine", "cups", "awards"].indexOf(tab) >= 0
    component Sep: Rectangle { x: 0; width: parent.width; height: 1; color: "#1B202B"; anchors.bottom: parent.bottom }
    component Lab: Txt { font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
    component Hover: Rectangle { anchors.fill: parent; color: "#14FFFFFF"; visible: false }
    component Pan: Rectangle {
        radius: 4; clip: true; border.color: "#232936"; border.width: 1
        gradient: Gradient { GradientStop { position: 0; color: "#141821" } GradientStop { position: 1; color: "#0F1218" } }
    }
    component Go: MouseArea { anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor }
    component Arrow: Rectangle {
        id: ar
        property bool on: false
        property string sign
        signal hit()
        width: 44; height: 34; radius: 3; anchors.verticalCenter: parent.verticalCenter; opacity: on ? 1 : 0.3
        color: am.containsMouse && on ? "#33FFFFFF" : "#1A1F2A"; border.color: "#2B3140"
        Txt { anchors.centerIn: parent; anchors.verticalCenterOffset: -2; text: ar.sign; font.pixelSize: 26 }
        Go { id: am; enabled: ar.on; onClicked: ar.hit() }
    }
    // ‹ what is shown ›
    component Step: Pan {
        id: sp
        property string label
        property bool back: false
        property bool fore: false
        property string note: ""
        signal go(int d)
        height: 56
        Arrow { x: 16; sign: "‹"; on: sp.back; onHit: sp.go(-1) }
        Arrow { anchors.right: parent.right; anchors.rightMargin: 16; sign: "›"; on: sp.fore; onHit: sp.go(1) }
        Txt { anchors.centerIn: parent; text: sp.label; font.pixelSize: 34; font.weight: Font.ExtraBold }
        Lab { anchors.right: parent.right; anchors.rightMargin: 80; anchors.verticalCenter: parent.verticalCenter; text: sp.note; font.pixelSize: 16 }
    }
    // a player: his face, a small line over his name, his numbers under it
    component Man: Item {
        id: mn
        property var d: ({})
        property string over: d.pos || ""
        property int faceW: 104
        Face { id: mf; width: mn.faceW; anchors.bottom: parent.bottom; source: mn.d.face || "" }
        Column {
            x: mf.width + 8; anchors.verticalCenter: parent.verticalCenter; width: mn.width - x - 4
            Lab { text: mn.over; font.pixelSize: 13 }
            Txt { width: parent.width; text: mn.d.short || ""; font.pixelSize: 19; elide: Text.ElideRight; color: mma.containsMouse && mma.enabled ? App.header.accent : "white" }
            Num { text: mn.d.stat || ""; font.pixelSize: 18 }
        }
        Hint { anchors.fill: parent; tip: mn.d.tip || "" }
        Go { id: mma; enabled: (mn.d.rec ?? -1) >= 0; onClicked: App.showPlayer(mn.d.rec) }
    }
    component Silver: LinearGradient {
        x1: 10; x2: 110; y1: 0; y2: 0
        GradientStop { position: 0; color: "#6D7480" } GradientStop { position: 0.28; color: "#F4F6FA" } GradientStop { position: 0.55; color: "#A9B0BC" }
        GradientStop { position: 0.8; color: "#EEF1F6" } GradientStop { position: 1; color: "#5D6470" }
    }
    component Part: ShapePath { strokeWidth: 1; strokeColor: "#4A505C"; fillGradient: Silver {} }
    component Cup: Shape {
        id: cp
        width: 120; height: 260; preferredRendererType: Shape.CurveRenderer
        Part { PathSvg { path: "M34 6H86C86 34 76 46 66 50H54C44 46 34 34 34 6Z" } }
        Part { PathSvg { path: "M52 50H68V62H52Z M42 62H78V80H42Z M37 82H83V99H37Z M32 101H88V118H32Z" } }
        Part { PathSvg { path: "M20 120H100V142H20Z M18 144H102V165H18Z M18 167H102V188H18Z M18 190H102V211H18Z M18 213H102V234H18Z M12 236H108V248H12Z" } }
    }

    Txt { visible: hp.none; anchors.horizontalCenter: parent.horizontalCenter; y: hp.height / 2 - 20; text: "NO GAMES PLAYED YET"; font.pixelSize: 26; color: hp.mut }

    // ============================================================ season book
    Item {
        id: bk
        readonly property var d: Seasons.book || ({})
        readonly property var bn: d.banner || ({})
        readonly property var c: bn.colors || ({ main: "#2B3140", dark: "#171B24", side: "#1C2029" })
        visible: hp.tab === "book" && !hp.none; x: 10; y: hp.y0; width: 1900; height: hp.ht
        readonly property real room: ht0 - 56 - 104 - 116 - 40          // what the banner and the division cards share
        readonly property real ht0: height
        readonly property real banH: Math.round(room * 0.57)

        Step { width: 1370; label: (hp.i.label || "") + " SEASON"; back: !!hp.i.prev; fore: !!hp.i.next; note: hp.i.done ? "" : "IN PROGRESS"; onGo: d => Seasons.step(d) }
        Rectangle {
            id: ban
            y: 66; width: 1370; height: bk.banH; clip: true; color: bk.c.dark
            Shape {
                anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
                ShapePath { strokeWidth: -1
                    fillGradient: LinearGradient { x1: 0; y1: 0; x2: 1370; y2: ban.height
                        GradientStop { position: 0; color: bk.c.dark } GradientStop { position: 0.5; color: bk.c.main } GradientStop { position: 0.8; color: "#17100A" } GradientStop { position: 1; color: "#120D09" } }
                    startX: 0; startY: 0
                    PathLine { x: 1370; y: 0 } PathLine { x: 1370; y: ban.height } PathLine { x: 0; y: ban.height } PathLine { x: 0; y: 0 } }
                ShapePath { strokeWidth: -1
                    fillGradient: RadialGradient { centerX: 1190; centerY: ban.height * 0.55; focalX: centerX; focalY: centerY; centerRadius: 400
                        GradientStop { position: 0; color: bk.d.done ? "#8CC9871F" : "#22FFFFFF" } GradientStop { position: 1; color: "#00C9871F" } }
                    startX: 700; startY: 0
                    PathLine { x: 1370; y: 0 } PathLine { x: 1370; y: ban.height } PathLine { x: 700; y: ban.height } PathLine { x: 700; y: 0 } }
            }
            Rink { anchors.fill: parent }
            Logo { x: 36; anchors.verticalCenter: parent.verticalCenter; size: Math.min(320, ban.height - 40); source: bk.bn.logo || "" }
            Column {
                x: 370; width: bk.d.done ? 690 : 900; anchors.verticalCenter: parent.verticalCenter
                Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: bk.bn.title || ""; font.pixelSize: 25; font.weight: Font.DemiBold; font.letterSpacing: 8; color: "#C9D3E6"; elide: Text.ElideRight }
                Txt { width: parent.width; height: 126; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; text: bk.bn.city || ""
                      font.pixelSize: 112; font.weight: Font.ExtraBold; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 50 }
                Num { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: bk.bn.record || ""; font.pixelSize: 48 }
                Txt { width: parent.width; topPadding: 6; horizontalAlignment: Text.AlignHCenter; text: bk.bn.sub || ""; font.pixelSize: 20; font.weight: Font.DemiBold; color: "#DDE3EF"; elide: Text.ElideRight }
            }
            Cup { visible: !!bk.d.done; anchors.verticalCenter: parent.verticalCenter; x: 1130; scale: Math.min(1.35, (ban.height - 36) / 260) }
            Go { onClicked: { Team.select(bk.bn.row); win.go("team") } }
        }
        Rectangle {
            id: fin
            readonly property var f: bk.d.final || null
            readonly property var a: f ? f.a : ({ colors: {} })
            readonly property var b: f ? f.b : ({ colors: {} })
            y: ban.y + ban.height + 10; width: 1370; height: 104; clip: true; color: "#10131A"; visible: f != null
            Shape {
                anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
                ShapePath { strokeWidth: -1; fillColor: fin.a.colors.main || "#2B3140"; startX: 0; startY: 0
                            PathLine { x: 520; y: 0 } PathLine { x: 480; y: 104 } PathLine { x: 0; y: 104 } PathLine { x: 0; y: 0 } }
                ShapePath { strokeWidth: -1; fillColor: fin.b.colors.main || "#1C2029"; startX: 890; startY: 0
                            PathLine { x: 1370; y: 0 } PathLine { x: 1370; y: 104 } PathLine { x: 850; y: 104 } PathLine { x: 890; y: 0 } }
            }
            Logo { x: 22; anchors.verticalCenter: parent.verticalCenter; size: 86; source: fin.a.logo || "" }
            Column { x: 124; anchors.verticalCenter: parent.verticalCenter
                     Txt { width: 350; text: fin.a.nick || ""; font.pixelSize: 31; elide: Text.ElideRight } Num { text: fin.a.record || ""; font.pixelSize: 17; color: "#DDE3EF" } }
            Column { anchors.centerIn: parent; width: 330
                     Lab { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: fin.f ? fin.f.label : ""; font.letterSpacing: 3; font.pixelSize: 15 }
                     Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; textFormat: Text.StyledText; font.pixelSize: 30; font.weight: Font.ExtraBold
                           text: fin.f ? fin.a.abbr + " <font color='#8D95A6'>" + fin.f.mid + "</font> " + fin.b.abbr : "" }
                     Num { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: fin.f ? fin.f.score : ""; font.pixelSize: 17; color: hp.gold } }
            Logo { x: 1262; anchors.verticalCenter: parent.verticalCenter; size: 86; source: fin.b.logo || "" }
            Column { x: 896; width: 350; anchors.verticalCenter: parent.verticalCenter
                     Txt { width: 350; horizontalAlignment: Text.AlignRight; text: fin.b.nick || ""; font.pixelSize: 31; elide: Text.ElideRight }
                     Num { width: 350; horizontalAlignment: Text.AlignRight; text: fin.b.record || ""; font.pixelSize: 17; color: "#DDE3EF" } }
        }
        Card {
            id: dvc
            y: fin.y + 114; width: 1370; height: me.y - 10 - y
            title: bk.d.divisionTitle || ""; note: "STANDINGS"; link: true; onLinked: Seasons.setTab("standings")
            Row {
                x: 9; y: 4; spacing: 10
                Repeater {
                    model: bk.d.divisions || []
                    Rectangle {
                        id: dv
                        required property var modelData
                        width: 330; height: dvc.bodyHeight - 14; radius: 3; color: dvm.containsMouse ? "#1B202B" : "#141821"
                        border.color: dv.modelData.cup ? hp.gold : dv.modelData.mine ? App.header.accent : "#232936"
                        readonly property real lg: Math.min(110, height - 92)
                        Column {
                            anchors.centerIn: parent; width: parent.width; spacing: 4
                            Lab { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: dv.modelData.division }
                            Logo { anchors.horizontalCenter: parent.horizontalCenter; size: Math.max(40, dv.lg); source: dv.modelData.logo }
                            Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: dv.modelData.nick; font.pixelSize: 20 }
                            Num { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: dv.modelData.record + "  ·  " + dv.modelData.pts + " PTS"; font.pixelSize: 15; color: "#C5CEE0" }
                        }
                        Go { id: dvm; onClicked: { Team.select(dv.modelData.row); win.go("team") } }
                    }
                }
            }
        }
        Rectangle {
            id: me
            readonly property var m: bk.d.mine || null
            y: bk.height - 116; width: 1370; height: 116; radius: 4; clip: true; border.color: "#232936"; visible: m != null
            gradient: Gradient { orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Qt.alpha(App.header.accent, 0.3) } GradientStop { position: 0.46; color: "#11141B" } GradientStop { position: 1; color: "#11141B" } }
            Rectangle { width: 5; height: parent.height; color: App.header.accent }
            Logo { x: 20; anchors.verticalCenter: parent.verticalCenter; size: 84; source: me.m ? me.m.logo : "" }
            Column {
                x: 120; width: 380; anchors.verticalCenter: parent.verticalCenter
                Lab { text: "YOUR SEASON" }
                Num { text: me.m ? me.m.record : ""; font.pixelSize: 31 }
                Txt { width: parent.width; elide: Text.ElideRight; font.pixelSize: 17; font.weight: Font.DemiBold; color: "#C5CEE0"
                      text: me.m ? [me.m.pts + " PTS", me.m.rank, me.m.run].filter(x => x).join("  ·  ") : "" }
            }
            Go { width: 500; onClicked: { Seasons.setTab("mine") } }
            Repeater { model: me.m ? me.m.scorers : []
                Man { required property var modelData; required property int index; d: modelData; x: 510 + index * 286; width: 280; height: 115; faceW: 118 } }
        }
        Card {
            x: 1380; width: 520; height: bk.height
            title: bk.d.awardTitle || "SEASON AWARDS"; note: "ALL AWARDS"; link: true; onLinked: Seasons.setTab("awards")
            Column {
                id: awc
                x: 11; y: 2; spacing: 7
                Repeater {
                    id: awr
                    model: bk.d.awards || []
                    Rectangle {
                        id: aw
                        required property var modelData
                        width: 496; height: Math.min(130, (bk.height - 60 - 7 * awr.count) / Math.max(1, awr.count)); radius: 3; color: awm.containsMouse ? "#1B202B" : "#141821"
                        border.color: aw.modelData.club.mine ? App.header.accent : "#232936"
                        Face { x: 2; width: Math.min(112, aw.height * 1.2); anchors.bottom: parent.bottom; anchors.bottomMargin: 1; source: aw.modelData.face; visible: aw.modelData.rec >= 0 }
                        Logo { x: 34; anchors.verticalCenter: parent.verticalCenter; size: 48; source: aw.modelData.club.logo; visible: aw.modelData.rec < 0 }
                        Column {
                            x: 124; width: 306; anchors.verticalCenter: parent.verticalCenter
                            Lab { text: aw.modelData.title; color: hp.gold; font.pixelSize: 15 }
                            Txt { width: parent.width; text: aw.modelData.name; font.pixelSize: 21; elide: Text.ElideRight }
                            Num { width: parent.width; text: aw.modelData.stat; font.pixelSize: 13; color: "#B4BCCB"; elide: Text.ElideRight }
                        }
                        Logo { x: 440; anchors.verticalCenter: parent.verticalCenter; size: 44; source: aw.modelData.club.logo }
                        Hint { anchors.fill: parent; tip: aw.modelData.race ? "Leads the race now" : "" }
                        Go { id: awm; enabled: aw.modelData.rec >= 0; onClicked: App.showPlayer(aw.modelData.rec) }
                    }
                }
            }
            Lab { anchors.centerIn: parent; visible: awr.count === 0; text: "NO AWARDS YET"; font.pixelSize: 18 }
        }
    }

    // ============================================================ final standings of the season
    Item {
        id: sd
        readonly property var divs: Seasons.standings || []
        visible: hp.tab === "standings" && !hp.none; x: 10; y: hp.y0; width: 1900; height: hp.ht
        Step { width: 1900; label: (hp.i.label || "") + " STANDINGS"; back: !!hp.i.prev; fore: !!hp.i.next; onGo: d => Seasons.step(d) }
        Repeater {
            model: sd.divs
            Card {
                id: dc
                required property var modelData
                required property int index
                readonly property real rh: Math.min(56, (bodyHeight - 32) / Math.max(1, modelData.rows.length))
                x: (index % 2) * 955; y: 66 + Math.floor(index / 2) * (height + 10); width: 945; height: (sd.height - 76) / 2
                title: modelData.name
                Repeater { model: ["GP", "W", "L", "OTL", "PTS", "GF", "GA", "+/-"]
                    Lab { required property string modelData; required property int index; x: 412 + index * 60; y: 6; width: 50; horizontalAlignment: Text.AlignRight; text: modelData } }
                Column {
                    y: 28; width: parent.width
                    Repeater {
                        model: dc.modelData.rows
                        Item {
                            id: sr
                            required property var modelData
                            width: dc.width - 2; height: dc.rh
                            Rectangle { anchors.fill: parent; visible: sr.modelData.mine; color: Qt.alpha(App.header.accent, 0.22) }
                            Hover { visible: srm.containsMouse } Sep {}
                            Num { x: 14; width: 24; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.pos; font.pixelSize: 16; color: hp.mut }
                            Logo { x: 52; anchors.verticalCenter: parent.verticalCenter; size: Math.min(36, sr.height - 6); source: sr.modelData.logo }
                            Txt { x: 98; anchors.verticalCenter: parent.verticalCenter; width: 300; text: sr.modelData.name; elide: Text.ElideRight
                                  color: sr.modelData.state === "missed" ? hp.mut : "white" }
                            Repeater { model: sr.modelData.cells
                                Num { required property string modelData; required property int index; x: 412 + index * 60; width: 50; horizontalAlignment: Text.AlignRight
                                      anchors.verticalCenter: parent.verticalCenter; text: modelData; font.pixelSize: index === 4 ? 19 : 16; color: index === 4 ? "white" : "#C5CEE0" } }
                            Rectangle { x: 896; anchors.verticalCenter: parent.verticalCenter; width: 38; height: 22; radius: 3; visible: sr.modelData.mark !== ""
                                        color: sr.modelData.state === "champion" ? hp.gold : "#232936"
                                        Txt { anchors.centerIn: parent; text: sr.modelData.mark; font.pixelSize: 14; color: sr.modelData.state === "champion" ? "#17100A" : "#C5CEE0" } }
                            Hint { anchors.fill: parent; tip: sr.modelData.tip }
                            Go { id: srm; onClicked: { Team.select(sr.modelData.row); win.go("team") } }
                        }
                    }
                }
            }
        }
    }

    // ============================================================ every season of your club
    Item {
        id: ms
        readonly property var d: Seasons.mine || ({})
        visible: hp.tab === "mine" && !hp.none; x: 10; y: hp.y0; width: 1900; height: hp.ht
        Pan {
            width: 1900; height: 96
            Rectangle { width: 5; height: parent.height; color: App.header.accent }
            Logo { x: 22; anchors.verticalCenter: parent.verticalCenter; size: 78; source: ms.d.club ? ms.d.club.logo : "" }
            Txt { x: 118; anchors.verticalCenter: parent.verticalCenter; width: 560; text: ms.d.club ? ms.d.club.name : ""; font.pixelSize: 36; font.weight: Font.ExtraBold; elide: Text.ElideRight }
            Row { anchors.right: parent.right; anchors.rightMargin: 24; anchors.verticalCenter: parent.verticalCenter; spacing: 44
                Repeater { model: ms.d.facts || []
                    Column { required property var modelData
                             Lab { text: parent.modelData.k }
                             Num { text: parent.modelData.v; font.pixelSize: 28 } } } }
        }
        ListView {
            y: 106; width: 1900; height: parent.height - 106; clip: true; spacing: 10; boundsBehavior: Flickable.StopAtBounds; model: ms.d.rows || []
            ScrollBar.vertical: ScrollBar {}
            delegate: Pan {
                id: sn
                required property var modelData
                readonly property var m: modelData
                width: 1900; height: 150
                Rectangle { width: 5; height: parent.height; color: sn.m.state === "champion" ? hp.gold : "#2B3140" }
                Rectangle { width: 640; height: parent.height; color: "#0DFFFFFF"; visible: snm.containsMouse }
                Txt { x: 26; y: 18; text: sn.m.label; font.pixelSize: 40; font.weight: Font.ExtraBold }
                Txt { x: 26; y: 72; width: 300; height: 52; text: sn.m.run || "IN PROGRESS"; wrapMode: Text.WordWrap; font.pixelSize: 19; maximumLineCount: 2; elide: Text.ElideRight
                      color: sn.m.state === "champion" ? hp.gold : sn.m.state === "missed" ? hp.mut : "#DDE3EF" }
                Num { x: 340; y: 24; text: sn.m.record; font.pixelSize: 38 }
                Txt { x: 340; y: 78; width: 290; text: sn.m.pts + " PTS  ·  " + sn.m.rank; font.pixelSize: 19; font.weight: Font.DemiBold; color: "#C5CEE0"; elide: Text.ElideRight }
                Txt { x: 340; y: 104; text: sn.m.league + " IN THE LEAGUE"; font.pixelSize: 17; font.weight: Font.DemiBold; color: hp.mut }
                Go { id: snm; width: 640; onClicked: Seasons.open(sn.m.year, "book") }
                Grid {
                    x: 660; y: 24; columns: 3; rowSpacing: 14
                    Repeater { model: [["GOALS FOR", sn.m.gf], ["AGAINST", sn.m.ga], ["WIN STREAK", sn.m.streak], ["PP %", sn.m.pp], ["PK %", sn.m.pk]]
                        Column { required property var modelData; width: 104
                                 Lab { text: parent.modelData[0] }
                                 Num { text: parent.modelData[1]; font.pixelSize: 22 } } }
                }
                Repeater { model: sn.m.scorers
                    Man { required property var modelData; required property int index; d: modelData; x: 990 + index * 226; width: 222; height: 149; faceW: 96 } }
                Man { visible: !!sn.m.goalie; d: sn.m.goalie || ({}); x: 1668; width: 222; height: 149; faceW: 96 }
            }
        }
    }

    // ============================================================ cup winners
    ListView {
        visible: hp.tab === "cups" && !hp.none; x: 10; y: hp.y0; width: 1900; height: hp.ht; clip: true; spacing: 10; boundsBehavior: Flickable.StopAtBounds
        id: cl
        model: Seasons.cups || []
        ScrollBar.vertical: ScrollBar {}
        Lab { anchors.centerIn: parent; visible: cl.count === 0; text: "NO CUP WON YET"; font.pixelSize: 26 }
        delegate: Pan {
            id: cu
            required property var modelData
            readonly property var m: modelData
            width: 1900; height: 172
            Rectangle {
                x: 1; y: 1; width: 760; height: parent.height - 2
                gradient: Gradient { orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: cu.m.a.colors.main || "#2B3140" } GradientStop { position: 1; color: "#00141821" } }
            }
            Logo { x: 20; anchors.verticalCenter: parent.verticalCenter; size: 140; source: cu.m.a.logo }
            Lab { x: 182; y: 22; text: cu.m.label; font.pixelSize: 18; color: "white" }
            Txt { x: 182; y: 42; width: 430; text: cu.m.a.name; font.pixelSize: 40; font.weight: Font.ExtraBold; height: 52; verticalAlignment: Text.AlignVCenter; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 22 }
            Num { x: 182; y: 102; text: cu.m.a.record; font.pixelSize: 24 }
            Txt { x: 182; y: 134; text: cu.m.a.pts + " PTS" + (cu.m.a.run ? "  ·  PLAYOFFS " + cu.m.a.run : ""); font.pixelSize: 16; font.weight: Font.DemiBold; color: "#DDE3EF" }
            Cup { x: 610; anchors.verticalCenter: parent.verticalCenter; scale: 0.56 }
            Go { width: 760; onClicked: Seasons.open(cu.m.year, "book") }
            component Cell: Item {
                id: ce
                property string head
                property var c: null
                property string big: ""
                property string sub: ""
                width: 270; height: cu.height
                Lab { x: 0; y: 20; text: ce.head }
                Logo { x: 0; y: 48; size: 84; source: ce.c ? ce.c.logo : ""; visible: ce.c != null }
                Column { x: 96; y: 58; width: 168
                         Txt { width: parent.width; height: 30; text: ce.big; font.pixelSize: 22; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 13; verticalAlignment: Text.AlignVCenter }
                         Num { width: parent.width; text: ce.sub; font.pixelSize: 16; color: "#C5CEE0" } }
            }
            Cell { x: 790; head: "FINAL" + (cu.m.score ? "  ·  " + cu.m.score : ""); c: cu.m.b; big: cu.m.b ? cu.m.b.nick : "–"; sub: cu.m.b ? cu.m.b.record : "" }
            Item {
                x: 1070; width: 270; height: cu.height
                readonly property var s: cu.m.smythe || ({})
                Lab { y: 20; text: "CONN SMYTHE" }
                Man { y: 40; width: 266; height: 131; d: parent.s; faceW: 104 }
            }
            Cell { x: 1350; head: "PRESIDENTS' TROPHY"; c: cu.m.presidents; big: cu.m.presidents ? cu.m.presidents.nick : "–"; sub: cu.m.presidents ? cu.m.presidents.pts + " PTS" : "" }
            Cell { x: 1628; head: "CALDER CUP (AHL)"; c: cu.m.ahl || null; big: cu.m.ahl ? cu.m.ahl.nick : "–" }
        }
    }

    // ============================================================ a season's awards
    Item {
        id: av
        readonly property var d: Seasons.awards || ({})
        visible: hp.tab === "awards" && !hp.none; x: 10; y: hp.y0; width: 1900; height: hp.ht
        Step { width: 1900; label: (hp.i.label || "") + " AWARDS"; back: !!hp.i.prev; fore: !!hp.i.next; onGo: d => Seasons.step(d) }
        Card {
            id: nc
            y: 66; width: 1370; height: av.height - 66; title: av.d.title || "NHL AWARDS"
            note: av.d.title === "AWARD RACES" ? "TOP 10" : ""; link: note !== ""; onLinked: { League.setTab("awards"); win.go("league") }
            readonly property int rowsN: Math.max(1, Math.ceil(nr.count / 3))
            Grid {
                x: 11; y: 2; columns: 3; spacing: 10
                Repeater {
                    id: nr
                    model: av.d.nhl || []
                    Rectangle {
                        id: nh
                        required property var modelData
                        width: 442; height: Math.min(190, (nc.bodyHeight - 12 - 10 * nc.rowsN) / nc.rowsN); radius: 3; color: nhm.containsMouse ? "#1B202B" : "#141821"
                        border.color: nh.modelData.club.mine ? App.header.accent : "#232936"
                        Face { x: 2; width: Math.min(152, nh.height); anchors.bottom: parent.bottom; anchors.bottomMargin: 1; source: nh.modelData.face; visible: nh.modelData.rec >= 0 }
                        Logo { x: 34; anchors.verticalCenter: parent.verticalCenter; size: 86; source: nh.modelData.club.logo; visible: nh.modelData.rec < 0 }
                        Column {
                            x: 162; width: 270; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                            Lab { text: nh.modelData.title; color: hp.gold; font.pixelSize: 16 }
                            Txt { width: parent.width; text: nh.modelData.name; font.pixelSize: 23; elide: Text.ElideRight }
                            Num { width: parent.width; text: nh.modelData.stat; font.pixelSize: 14; color: "#C5CEE0"; elide: Text.ElideRight }
                            Row { spacing: 8; topPadding: 2
                                  Logo { size: 26; source: nh.modelData.club.logo } Lab { anchors.verticalCenter: parent.verticalCenter; text: nh.modelData.club.nick || ""; font.pixelSize: 15 } }
                        }
                        Go { id: nhm; enabled: nh.modelData.rec >= 0; onClicked: App.showPlayer(nh.modelData.rec) }
                    }
                }
            }
            Lab { anchors.centerIn: parent; visible: nr.count === 0; text: "NO AWARDS YET"; font.pixelSize: 18 }
        }
        Card {
            id: ac
            x: 1380; y: 66; width: 520; height: av.height - 66; title: "AHL AWARDS"
            ListView {
                id: alv
                y: 2; width: parent.width; height: ac.bodyHeight - 4; clip: true; boundsBehavior: Flickable.StopAtBounds; model: av.d.ahl || []
                ScrollBar.vertical: ScrollBar {}
                delegate: Item {
                    id: ah
                    required property var modelData
                    width: ListView.view.width; height: Math.max(66, Math.min(92, (ac.bodyHeight - 4) / Math.max(1, alv.count)))
                    Hover { visible: ahm.containsMouse } Sep {}
                    Face { x: 12; width: 78; anchors.bottom: parent.bottom; anchors.bottomMargin: 1; source: ah.modelData.face }
                    Column { x: 104; width: 330; anchors.verticalCenter: parent.verticalCenter
                             Lab { text: ah.modelData.title; color: hp.gold }
                             Txt { width: parent.width; text: ah.modelData.name; font.pixelSize: 19; elide: Text.ElideRight }
                             Num { width: parent.width; text: ah.modelData.stat; font.pixelSize: 13; color: "#B4BCCB"; elide: Text.ElideRight } }
                    Logo { x: 456; anchors.verticalCenter: parent.verticalCenter; size: 42; source: ah.modelData.club.logo }
                    Go { id: ahm; enabled: ah.modelData.rec >= 0; onClicked: App.showPlayer(ah.modelData.rec) }
                }
            }
            Lab { anchors.centerIn: parent; visible: alv.count === 0; text: "NO AWARDS YET"; font.pixelSize: 18 }
        }
    }

    // ============================================================ draft classes
    Item {
        id: dr
        readonly property var d: Seasons.drafts || ({})
        visible: hp.tab === "drafts"; x: 10; y: hp.y0; width: 1900; height: hp.ht
        Step { width: 1900; label: (dr.d.label || "") + " DRAFT"; back: !!dr.d.prev; fore: !!dr.d.next; note: (dr.d.count || 0) + " STILL IN THE GAME"; onGo: d => Seasons.stepDraft(d) }
        component Pick: Item {
            id: pk
            property var m: ({})
            property bool plain: false
            Rectangle { anchors.fill: parent; visible: !!pk.m.mine && !pk.plain; color: Qt.alpha(App.header.accent, 0.2) }
            Hover { visible: pkm.containsMouse } Sep {}
            Num { x: 6; width: 40; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: pk.m.pick ?? ""; font.pixelSize: 17; color: hp.mut }
            Logo { x: 56; anchors.verticalCenter: parent.verticalCenter; size: Math.min(34, pk.height - 4); source: pk.m.by ? pk.m.by.logo : "" }
            Face { x: 96; width: Math.min(60, pk.height * 1.2); anchors.bottom: parent.bottom; anchors.bottomMargin: 1; source: pk.m.face || "" }
            Txt { x: 164; anchors.verticalCenter: parent.verticalCenter; width: pk.width - 164 - 176; text: pk.m.name || ""; font.pixelSize: 18; elide: Text.ElideRight }
            Lab { x: pk.width - 170; anchors.verticalCenter: parent.verticalCenter; text: pk.m.pos || ""; font.pixelSize: 15 }
            Logo { x: pk.width - 126; anchors.verticalCenter: parent.verticalCenter; size: Math.min(34, pk.height - 4); source: pk.m.now ? pk.m.now.logo : "" }
            Num { x: pk.width - 78; width: 64; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: pk.m.ovr || ""; font.pixelSize: 18 }
            Hint { anchors.fill: parent; tip: (pk.m.by ? "Drafted by " + pk.m.by.abbr : "") + (pk.m.now ? ", now " + pk.m.now.abbr : ", without a club now") + (pk.m.age !== "" ? ", age " + pk.m.age : "") }
            Go { id: pkm; enabled: (pk.m.rec ?? -1) >= 0; onClicked: App.showPlayer(pk.m.rec) }
        }
        component Heads: Item {
            height: 24
            Lab { x: 6; width: 40; horizontalAlignment: Text.AlignRight; text: "PICK" } Lab { x: 60; text: "BY" }
            Lab { x: parent.width - 170; text: "POS" } Lab { x: parent.width - 124; text: "NOW" } Lab { x: parent.width - 78; width: 64; horizontalAlignment: Text.AlignRight; text: "OVR" }
        }
        Card {
            id: fr
            y: 66; width: 1210; height: dr.height - 66; title: "FIRST ROUND"
            readonly property int half: Math.ceil((dr.d.first || []).length / 2)
            Repeater { model: 2
                Item {
                    id: hf
                    required property int index
                    x: index * 604; width: 603; height: fr.bodyHeight
                    Heads { width: parent.width }
                    Column { y: 24; width: parent.width
                        Repeater { model: (dr.d.first || []).slice(hf.index * fr.half, (hf.index + 1) * fr.half)
                            Pick { required property var modelData; m: modelData; width: 603; height: Math.min(66, (fr.bodyHeight - 28) / Math.max(1, fr.half)) } } }
                    Rectangle { visible: hf.index === 1; width: 1; height: parent.height; color: "#232936" }
                }
            }
            Lab { anchors.centerIn: parent; visible: (dr.d.first || []).length === 0; text: "NO FIRST ROUND PICK LEFT"; font.pixelSize: 18 }
        }
        Card {
            id: bnc
            x: 1220; y: 66; width: 680; height: (dr.height - 76) * 0.62; title: "BEST NOW"
            Heads { width: parent.width }
            Column { y: 24; width: parent.width
                Repeater { model: dr.d.best || []
                    Pick { required property var modelData; m: modelData; width: 678; height: (bnc.bodyHeight - 28) / Math.max(1, (dr.d.best || []).length) } } }
        }
        Card {
            id: yp
            x: 1220; y: bnc.y + bnc.height + 10; width: 680; height: dr.height - y; title: "YOUR PICKS"
            ListView {
                id: ypl
                width: parent.width; height: yp.bodyHeight - 2; clip: true; boundsBehavior: Flickable.StopAtBounds; model: dr.d.mine || []
                ScrollBar.vertical: ScrollBar {}
                delegate: Pick { required property var modelData; m: modelData; plain: true; width: 678; height: 44 }
            }
            Lab { anchors.centerIn: parent; visible: ypl.count === 0; text: "NONE"; font.pixelSize: 18 }
        }
    }

    // ============================================================ trades
    Card {
        id: tr
        readonly property var d: Seasons.trades || ({})
        visible: hp.tab === "trades"; x: 10; y: hp.y0; width: 1900; height: hp.ht; title: "TRADES"
        Row {
            x: 1880 - width; y: -36; spacing: 8
            Chip { text: "YOUR CLUB  ·  " + (tr.d.own || 0); primary: !!tr.d.mine; height: 28; fontSize: 15; onClicked: Seasons.setMineOnly(true) }
            Chip { text: "ALL CLUBS  ·  " + (tr.d.all || 0); primary: !tr.d.mine; height: 28; fontSize: 15; onClicked: Seasons.setMineOnly(false) }
        }
        ListView {
            id: tl
            x: 11; y: 14; width: 1876; height: tr.bodyHeight - 20; clip: true; spacing: 8; boundsBehavior: Flickable.StopAtBounds; model: tr.d.rows || []
            ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                id: td
                required property var modelData
                width: 1864; height: Math.max(76, 14 + 52 * td.modelData.n); radius: 3; color: "#141821"; border.color: td.modelData.mine ? App.header.accent : "#232936"
                Lab { x: 18; anchors.verticalCenter: parent.verticalCenter; text: td.modelData.date; font.pixelSize: 17 }
                component Side: Item {
                    id: sd2
                    property var s: ({ club: {}, got: [] })
                    width: 850; height: td.height
                    Logo { anchors.verticalCenter: parent.verticalCenter; size: 58; source: sd2.s.club.logo || "" }
                    Column { x: 72; anchors.verticalCenter: parent.verticalCenter; width: 130
                             Txt { width: 128; text: sd2.s.club.nick || ""; font.pixelSize: 19; elide: Text.ElideRight } Lab { text: "GET" } }
                    Column {
                        x: 210; anchors.verticalCenter: parent.verticalCenter
                        Repeater { model: sd2.s.got
                            Item {
                                id: gt
                                required property var modelData
                                width: 620; height: 52
                                Face { width: 60; anchors.bottom: parent.bottom; source: gt.modelData.face; visible: !gt.modelData.pick }
                                Logo { x: 14; anchors.verticalCenter: parent.verticalCenter; size: 32; source: gt.modelData.logo || ""; visible: gt.modelData.pick }
                                Txt { x: 74; anchors.verticalCenter: parent.verticalCenter; width: 380; text: gt.modelData.name; font.pixelSize: 20; elide: Text.ElideRight; color: gtm.containsMouse && gtm.enabled ? App.header.accent : "white" }
                                Lab { x: 470; anchors.verticalCenter: parent.verticalCenter; text: gt.modelData.pos; font.pixelSize: 16 }
                                Num { x: 530; width: 60; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: gt.modelData.ovr; font.pixelSize: 20 }
                                Go { id: gtm; enabled: gt.modelData.rec >= 0; onClicked: App.showPlayer(gt.modelData.rec) }
                            } }
                    }
                }
                Side { x: 150; s: td.modelData.a }
                Rectangle { x: 1000; y: 12; width: 1; height: parent.height - 24; color: "#232936" }
                Side { x: 1014; s: td.modelData.b }
            }
        }
        Lab { anchors.centerIn: parent; visible: tl.count === 0; text: tr.d.loading ? "LOADING…" : "NO TRADES YET"; font.pixelSize: 18 }
    }
}
