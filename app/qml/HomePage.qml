import QtQuick
import QtQuick.Shapes
import Nhl27
// Home: the league's games, your next game, what needs you, and the league around you.
Item {
    id: hp
    readonly property real ht: height - 158            // under the score strip, with a 10 px frame
    readonly property var h: Home.hero || ({})
    function team(row) { if (row !== undefined && row >= 0) { Team.select(row); win.go("team") } }
    ScoreStrip { y: 64 }

    // ------------------------------------------------------------ rows
    component Sep: Rectangle { x: 0; width: parent.width; height: 1; color: "#1B202B"; anchors.bottom: parent.bottom }
    component Hover: Rectangle { anchors.fill: parent; color: "#14FFFFFF"; visible: false }
    component Leaders: Card {
        id: lc
        property var d: ({})
        property string which
        readonly property var rows: d.rows || []
        readonly property int fit: Math.max(1, Math.min(rows.length, Math.floor(bodyHeight / 72)))
        title: d.title || ""; note: d.sub ? d.sub : "VIEW ALL"; link: !d.sub; tabs: d.tabs || []
        onPicked: function(k) { Home.setTab(which, k) }
        onLinked: { League.setTab("leaders"); win.go("league") }
        Txt { anchors.centerIn: parent; visible: lc.rows.length === 0; text: Home.info.loading ? "READING THE LEAGUE…" : "NO GAMES PLAYED YET"; font.pixelSize: 18; color: "#8D95A6" }
        Repeater {
            model: lc.rows.slice(0, lc.fit)
            Item {
                id: lr
                required property var modelData
                required property int index
                y: index * height; width: lc.width - 2; height: lc.bodyHeight / Math.max(5 - (lc.which === "goalies" ? 1 : 0), lc.fit)
                Hover { visible: lma.containsMouse }
                Num { x: 16; width: 22; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.rank; font.pixelSize: 16; color: "#8D95A6" }
                Face { x: 44; anchors.bottom: parent.bottom; anchors.bottomMargin: Math.max(4, (lr.height - height) / 2); source: lr.modelData.face }
                Txt { x: 118; y: lr.height / 2 - 23; width: lc.width - 118 - 90; elide: Text.ElideRight; text: lr.modelData.name; font.pixelSize: 19
                      color: lr.modelData.mine ? App.header.accent : "white" }
                Txt { x: 118; y: lr.height / 2 + 3; text: lr.modelData.pos + " · " + lr.modelData.club; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#8D95A6" }
                Num { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: lr.modelData.value }
                Sep { visible: lr.index < lc.fit - 1 }
                MouseArea { id: lma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: App.showPlayer(lr.modelData.rec) }
            }
        }
    }

    // ------------------------------------------------------------ left: leaders
    Leaders { id: sk; x: 10; y: 148; width: 372; height: Math.round((hp.ht - 10) * 0.53); which: "skaters"; d: Home.skaters }
    Leaders { x: 10; y: sk.y + sk.height + 10; width: 372; height: hp.ht - sk.height - 10; which: "goalies"; d: Home.goalies }

    // ------------------------------------------------------------ middle: the next game
    Rectangle {
        id: hero
        x: 392; y: 148; width: 1136; height: 372; radius: 4; clip: true; color: "#0E1118"; border.color: "#232936"
        readonly property bool game: hp.h.kind === "game"
        readonly property var us: hp.h.us || ({})
        readonly property var them: hp.h.them || ({})
        readonly property var champ: hp.h.champ || ({})
        readonly property var usC: us.colors || ({ main: "#2B3140", dark: "#171B24", side: "#1C2029" })
        readonly property var themC: game ? them.colors || usC : ({ main: usC.side, dark: Qt.darker(usC.side, 1.6), side: usC.main })
        Shape {
            anchors.fill: parent; preferredRendererType: Shape.CurveRenderer
            ShapePath { strokeWidth: -1
                fillGradient: LinearGradient { x1: 0; y1: 0; x2: 460; y2: 200
                    GradientStop { position: 0; color: hero.usC.dark } GradientStop { position: 1; color: hero.usC.main } }
                startX: 0; startY: 0
                PathLine { x: 490; y: 0 } PathLine { x: 341; y: 372 } PathLine { x: 0; y: 372 } PathLine { x: 0; y: 0 } }
            ShapePath { strokeWidth: -1
                fillGradient: LinearGradient { x1: 1136; y1: 372; x2: 680; y2: 120
                    GradientStop { position: 0; color: hero.themC.dark } GradientStop { position: 1; color: hero.themC.main } }
                startX: 795; startY: 0
                PathLine { x: 1136; y: 0 } PathLine { x: 1136; y: 372 } PathLine { x: 646; y: 372 } PathLine { x: 795; y: 0 } }
        }
        Rink { anchors.fill: parent }
        Logo { x: 52; y: 32; size: 300; source: hero.us.logo || "" }
        Logo { x: 822; y: hero.game ? 24 : 74; size: hero.game ? 286 : 230; source: (hero.game ? hero.them.logo : hero.champ.logo) || "" }
        MouseArea { x: 0; width: 380; height: parent.height; cursorShape: Qt.PointingHandCursor; onClicked: hp.team(hero.us.row) }
        MouseArea { x: 800; width: 336; height: parent.height; cursorShape: Qt.PointingHandCursor; enabled: hero.game || hero.champ.row !== undefined
                    onClicked: hp.team(hero.game ? hero.them.row : hero.champ.row) }
        component Plate: Rectangle { color: "#E60B0D12" }
        Plate { x: 16; y: 14; width: ng.implicitWidth + 32; height: 38
            Rectangle { width: 5; height: parent.height; color: App.header.accent }
            Txt { id: ng; x: 18; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 19; font.weight: Font.DemiBold
                  text: !hero.game ? "NEXT UP" : hp.h.today ? "TODAY'S GAME" : "NEXT GAME" } }
        Plate { visible: !hero.game && hero.champ.row !== undefined; anchors.right: parent.right; anchors.rightMargin: 16; y: 14; width: sc.implicitWidth + 32; height: 38
            Rectangle { anchors.right: parent.right; width: 5; height: parent.height; color: "#D8B25A" }
            Txt { id: sc; x: 14; anchors.verticalCenter: parent.verticalCenter; text: "STANLEY CUP"; font.pixelSize: 19; font.weight: Font.DemiBold; color: "#D8B25A" } }
        Chip {                                       // the open event card's way back
            visible: !!Events.info.has && !Events.info.show; anchors.horizontalCenter: parent.horizontalCenter; y: hero.height - 40; height: 28; fontSize: 15
            text: (Events.info.chip || "") + "  ▸"; onClicked: Events.reopen() }

        Column {                                     // the matchup
            visible: hero.game; anchors.horizontalCenter: parent.horizontalCenter; y: 26; width: 330
            component Big1: Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; font.weight: Font.ExtraBold; font.pixelSize: 46
                                  fontSizeMode: Text.HorizontalFit; minimumPixelSize: 26; height: 52; verticalAlignment: Text.AlignVCenter }
            Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#B4BAC7"
                  text: (hp.h.when || "") + (hp.h.stage ? "  ·  " + hp.h.stage : "") }
            Item { width: 1; height: 6 }
            Big1 { text: hero.us.city || "" }
            Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: "VS"; font.pixelSize: 17; font.weight: Font.DemiBold; color: "#8D95A6" }
            Big1 { text: hero.them.city || "" }
            Item { width: 1; height: 14 }
            Repeater {
                model: hp.h.bars || []
                Item {
                    id: br
                    required property var modelData
                    width: 330; height: 33
                    Num { width: 54; anchors.verticalCenter: parent.verticalCenter; horizontalAlignment: Text.AlignRight; text: br.modelData.a; font.pixelSize: 20 }
                    Txt { x: 66; width: 198; horizontalAlignment: Text.AlignHCenter; y: 0; text: br.modelData.label; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#B4BAC7" }
                    Rectangle { x: 66; y: 20; width: 198; height: 6; radius: 3; color: Qt.lighter(hero.themC.main, 1.5) }
                    Rectangle { x: 66; y: 20; width: 198 * br.modelData.share; height: 6; radius: 3; color: Qt.lighter(hero.usC.main, 1.15)
                                Rectangle { anchors.right: parent.right; anchors.rightMargin: -2; width: 3; height: 6; color: "#0E1118" } }
                    Num { x: 276; width: 54; anchors.verticalCenter: parent.verticalCenter; text: br.modelData.b; font.pixelSize: 20 }
                }
            }
        }
        Column {                                     // no game left: the season's next date
            visible: !hero.game; anchors.horizontalCenter: parent.horizontalCenter; y: 92; width: 330; spacing: 12
            Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: hp.h.when || ""; font.pixelSize: 17; font.weight: Font.DemiBold; color: "#B4BAC7" }
            Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight
                  text: hp.h.name || ""; font.pixelSize: 34; lineHeight: 0.95 }
            Num { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: hp.h.until || ""; font.pixelSize: 24; color: App.header.accent }
            Chip { visible: !!hp.h.page; anchors.horizontalCenter: parent.horizontalCenter; text: "OPEN  ›"; height: 36; onClicked: win.go(hp.h.page) }
        }
        Plate {                                      // your record and the last five
            visible: !!hero.us.record; x: 16; anchors.bottom: parent.bottom; anchors.bottomMargin: 14
            width: Math.max(ur.width, 160) + 32; height: (hero.us.form || []).length ? 78 : 50
            Rectangle { width: 4; height: parent.height; color: "white" }
            Row { id: ur; x: 18; y: 8; spacing: 8
                Txt { id: urt; text: hero.us.record || ""; font.pixelSize: 26; font.weight: Font.DemiBold }
                Txt { anchors.baseline: urt.baseline; text: (hero.us.points || "") + "  ·  " + (hero.us.rank || ""); font.pixelSize: 17; font.weight: Font.DemiBold; color: "#A9B0BF" } }
            Row { x: 18; y: 46; spacing: 4
                Repeater { model: hero.us.form || []
                    Rectangle { required property string modelData; width: 26; height: 22; radius: 2; color: modelData === "W" ? "#1F7A45" : "#7A2430"
                                Num { anchors.centerIn: parent; text: parent.modelData; font.pixelSize: 12 } } } }
        }
        Plate {
            visible: hero.game && !!hero.them.record; anchors.right: parent.right; anchors.rightMargin: 16; anchors.bottom: parent.bottom; anchors.bottomMargin: 14
            width: tr.width + 32; height: 50
            Rectangle { anchors.right: parent.right; width: 4; height: parent.height; color: Qt.lighter(hero.themC.main, 1.5) }
            Row { id: tr; x: 14; y: 8; spacing: 8
                Txt { id: trt; text: hero.them.record || ""; font.pixelSize: 26; font.weight: Font.DemiBold }
                Txt { anchors.baseline: trt.baseline; text: (hero.them.points || "") + "  ·  " + (hero.them.rank || ""); font.pixelSize: 17; font.weight: Font.DemiBold; color: "#A9B0BF" } }
        }
    }

    // ------------------------------------------------------------ what needs you
    Card {
        id: al
        x: 392; y: 530; width: 610; height: hp.height - 540
        readonly property var rows: Home.alerts
        readonly property int fit: Math.max(1, Math.min(rows.length, Math.floor(bodyHeight / 70)))
        title: "NEEDS YOU"; note: rows.length + " ALERT" + (rows.length === 1 ? "" : "S"); link: true
        onLinked: win.go("roster")
        Txt { anchors.centerIn: parent; visible: al.rows.length === 0; text: "ALL CLEAR"; font.pixelSize: 20; color: "#3DDC7A" }
        Repeater {
            model: al.rows.slice(0, al.fit)
            Item {
                id: ar
                required property var modelData
                required property int index
                y: index * height; width: al.width - 2; height: Math.min(92, al.bodyHeight / al.fit)
                Hover { visible: ama.containsMouse }
                Rectangle { x: 16; anchors.verticalCenter: parent.verticalCenter; width: 78; height: 20; radius: 2; color: ar.modelData.color
                            Num { anchors.centerIn: parent; text: ar.modelData.tag; font.pixelSize: 11; color: "#111"; width: 74; horizontalAlignment: Text.AlignHCenter
                                  fontSizeMode: Text.HorizontalFit; minimumPixelSize: 8 } }
                Face { visible: ar.modelData.rec >= 0; x: 106; width: 56; anchors.verticalCenter: parent.verticalCenter; source: ar.modelData.face }
                Logo { visible: ar.modelData.rec < 0; x: 116; size: 36; anchors.verticalCenter: parent.verticalCenter; source: App.header.logo || "" }
                Txt { x: 174; y: ar.height / 2 - 23; width: go.x - 174 - 12; elide: Text.ElideRight; text: ar.modelData.name; font.pixelSize: 19
                      color: ar.modelData["new"] ? App.header.accent : "white" }
                Txt { x: 174; y: ar.height / 2 + 3; width: go.x - 174 - 12; elide: Text.ElideRight; text: ar.modelData.sub; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#8D95A6" }
                Txt { id: go; anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: ar.modelData.go + "  ›"; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#8D95A6" }
                Sep { visible: ar.index < al.fit - 1 }
                MouseArea { id: ama; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: if (ar.modelData.page !== "") win.go(ar.modelData.page); else if (ar.modelData.rec >= 0) App.showPlayer(ar.modelData.rec) }
                MouseArea { x: 106; width: 62; height: parent.height; enabled: ar.modelData.rec >= 0; cursorShape: Qt.PointingHandCursor; onClicked: App.showPlayer(ar.modelData.rec) }
            }
        }
    }

    // ------------------------------------------------------------ around the league
    Card {
        id: nw
        x: 1012; y: 530; width: 516; height: hp.height - 540
        readonly property var rows: (Home.news || {}).rows || []
        readonly property int fit: Math.max(1, Math.min(rows.length, Math.floor(bodyHeight / 66)))
        readonly property var page: ({ injuries: "injuries", trades: "transactions", signings: "transactions", moves: "transactions" })
        title: "AROUND THE LEAGUE"; note: "VIEW ALL"; link: true; tabs: (Home.news || {}).tabs || []
        onPicked: function(k) { Home.setTab("news", k) }
        onLinked: { League.setTab(page[Home.info.news]); if (Home.info.news !== "injuries") League.setTx(Home.info.news); win.go("league") }
        Txt { anchors.centerIn: parent; visible: nw.rows.length === 0; text: Home.info.loading ? "READING THE LEAGUE…" : "NOTHING YET THIS SEASON"; font.pixelSize: 18; color: "#8D95A6" }
        Repeater {
            model: nw.rows.slice(0, nw.fit)
            Item {
                id: nr
                required property var modelData
                required property int index
                y: index * height; width: nw.width - 2; height: Math.min(86, nw.bodyHeight / nw.fit)
                Hover { visible: nma.containsMouse }
                Logo { x: 16; size: 38; anchors.verticalCenter: parent.verticalCenter; source: nr.modelData.logo }
                Face { x: 66; width: 56; anchors.verticalCenter: parent.verticalCenter; source: nr.modelData.face }
                Txt { x: 134; y: nr.height / 2 - 23; width: nd.x - 134 - 12; elide: Text.ElideRight; text: nr.modelData.name; font.pixelSize: 19
                      color: nr.modelData.mine ? App.header.accent : "white" }
                Txt { x: 134; y: nr.height / 2 + 3; width: nd.x - 134 - 12; elide: Text.ElideRight; text: nr.modelData.sub; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#8D95A6" }
                Txt { id: nd; anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: nr.modelData.date; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#8D95A6" }
                Sep { visible: nr.index < nw.fit - 1 }
                MouseArea { id: nma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: App.showPlayer(nr.modelData.rec) }
            }
        }
    }

    // ------------------------------------------------------------ right: your division
    Card {
        id: dv
        x: 1538; y: 148; width: 372; height: 456
        readonly property var rows: (Home.standings || {}).rows || []
        title: (Home.standings || {}).name || ""; note: "STANDINGS"; link: true
        onLinked: { League.setTab("standings"); win.go("league") }
        Txt { anchors.centerIn: parent; visible: dv.rows.length === 0; text: Home.info.loading ? "READING THE LEAGUE…" : "NO NHL CLUB"; font.pixelSize: 18; color: "#8D95A6" }
        Repeater { model: dv.rows.length ? [["GP", 152], ["REC", 70], ["PTS", 16]] : []
            Txt { required property var modelData; anchors.right: parent.right; anchors.rightMargin: modelData[1]; y: 4; text: modelData[0]; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" } }
        Repeater {
            model: dv.rows
            Item {
                id: dr
                required property var modelData
                required property int index
                y: 28 + index * height; width: dv.width - 2; height: (dv.bodyHeight - 28) / Math.max(8, dv.rows.length)
                Rectangle { anchors.fill: parent; visible: dr.modelData.mine
                            gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: Qt.alpha(App.header.accent, 0.5) } GradientStop { position: 1; color: Qt.alpha(App.header.accent, 0.08) } } }
                Hover { visible: dma.containsMouse }
                Num { x: 16; anchors.verticalCenter: parent.verticalCenter; text: dr.modelData.rank; font.pixelSize: 16; color: "#8D95A6" }
                Logo { x: 44; size: 30; letters: false; anchors.verticalCenter: parent.verticalCenter; source: dr.modelData.logo }
                Txt { x: 86; width: 118; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: dr.modelData.nick; font.pixelSize: 19 }
                Txt { anchors.right: parent.right; anchors.rightMargin: 152; anchors.verticalCenter: parent.verticalCenter; text: dr.modelData.gp; font.pixelSize: 18; font.weight: Font.DemiBold; color: "#8D95A6" }
                Txt { anchors.right: parent.right; anchors.rightMargin: 70; anchors.verticalCenter: parent.verticalCenter; text: dr.modelData.rec; font.pixelSize: 18; font.weight: Font.DemiBold; color: "#8D95A6" }
                Num { anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: dr.modelData.pts; font.pixelSize: 19 }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: dr.modelData.cut ? App.header.accent : "#1B202B" }   // the playoff line
                MouseArea { id: dma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: hp.team(dr.modelData.row) }
            }
        }
    }

    // ------------------------------------------------------------ right: award races (before the season: the next dates)
    Card {
        id: aw
        x: 1538; y: 614; width: 372; height: hp.height - 624
        readonly property bool races: Home.races.length > 0
        readonly property var rows: races ? Home.races : Home.dates
        readonly property int fit: Math.max(1, Math.min(rows.length, Math.floor(bodyHeight / (races ? 62 : 48))))
        title: races ? "AWARD RACES" : "KEY DATES"; note: races ? "LEADERS TODAY" : "CALENDAR"; link: true
        onLinked: if (races) { League.setTab("awards"); win.go("league") } else win.go("calendar")
        Repeater {
            model: aw.rows.slice(0, aw.fit)
            Item {
                id: wr
                required property var modelData
                required property int index
                y: index * height; width: aw.width - 2; height: aw.bodyHeight / aw.fit
                Hover { visible: wma.containsMouse && (aw.races || !!wr.modelData.page) }
                Face { visible: aw.races; x: 16; width: 58; anchors.verticalCenter: parent.verticalCenter; source: wr.modelData.face || "" }
                Txt { visible: aw.races; x: 86; y: wr.height / 2 - 22; text: wr.modelData.title || ""; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#D8B25A" }
                Txt { visible: aw.races; x: 86; y: wr.height / 2 - 3; width: 220; elide: Text.ElideRight; text: wr.modelData.name; font.pixelSize: 19 }
                Logo { visible: aw.races; anchors.right: parent.right; anchors.rightMargin: 16; size: 32; anchors.verticalCenter: parent.verticalCenter; source: wr.modelData.logo || "" }
                Txt { visible: !aw.races; x: 16; width: 56; anchors.verticalCenter: parent.verticalCenter; text: wr.modelData.date || ""; font.pixelSize: 16; font.weight: Font.DemiBold; color: "#8D95A6" }
                Txt { visible: !aw.races; x: 78; width: un.x - 78 - 10; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: wr.modelData.name; font.pixelSize: 18 }
                Txt { id: un; visible: !aw.races; anchors.right: parent.right; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: wr.modelData.until || ""; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#8D95A6" }
                Sep { visible: wr.index < aw.fit - 1 }
                MouseArea { id: wma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: if (aw.races) App.showPlayer(wr.modelData.rec); else if (wr.modelData.page) win.go(wr.modelData.page) }
            }
        }
    }
}
