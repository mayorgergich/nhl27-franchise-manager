import QtQuick
import Nhl27

Item {
    id: pg
    readonly property var f: App.filters
    readonly property var lay: App.cardLayout
    readonly property var val: App.cardValues
    property Item firstBox: null
    readonly property real ex: win.extra          // extra stage height on taller windows
    function focusSearch() { search.forceActiveFocus(); search.selectAll() }
    Component.onCompleted: list.forceActiveFocus()

    // ------------------------------------------------------------ filters
    Row {
        id: filt
        x: 96; y: 194; spacing: 8
        readonly property real rowW: 990                      // = the list card: never reaches the player card
        readonly property var drops: [dLeague, dTeam, dPos, dType, dAge, dOvr]
        // widest a drop-down may be so that all six + a search box of at least 160 fit (longest ones cut first)
        readonly property real cap: {
            var n = drops.map(d => d.natural).sort((a, b) => a - b)
            var avail = rowW - 160 - drops.length * spacing, used = 0
            for (var i = 0; i < n.length; i++) {
                if (used + n[i] * (n.length - i) <= avail) { used += n[i]; continue }
                return Math.floor((avail - used) / (n.length - i))
            }
            return 100000
        }
        readonly property real dropsW: drops.reduce((a, d) => a + Math.min(d.natural, cap), 0)
        Rectangle {
            width: Math.min(232, filt.rowW - filt.dropsW - filt.drops.length * filt.spacing); height: 38; radius: 3
            color: search.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"
            border.color: search.activeFocus ? "white" : "#30FFFFFF"; border.width: search.activeFocus ? 2 : 1
            Txt { x: 12; width: parent.width - 24; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; visible: search.text === ""; text: "⌕  SEARCH ALL PLAYERS"; color: "#99FFFFFF"; font.pixelSize: 17 }
            TextInput {
                id: search
                x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter; clip: true
                color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 18
                selectionColor: "#EDEDED"; selectedTextColor: "#111"
                text: pg.f.search || ""
                onTextEdited: App.setFilter("search", text)
                Keys.onDownPressed: list.forceActiveFocus()
                Keys.onReturnPressed: list.forceActiveFocus()
                Keys.onShortcutOverride: function(e) { e.accepted = e.key === Qt.Key_Escape && text !== "" }      // before "Esc = back"
                Keys.onEscapePressed: { text = ""; App.setFilter("search", "") }
            }
        }
        Drop { id: dLeague; width: Math.min(natural, filt.cap); label: "LEAGUE"; value: pg.f.league || ""; options: pg.f.options ? pg.f.options.league : []; onPicked: (v) => App.setFilter("league", v) }
        Drop { id: dTeam; width: Math.min(natural, filt.cap); label: "TEAM"; value: pg.f.teamLabel || "ALL"; options: pg.f.options ? pg.f.options.team : []; onPicked: (v) => App.setFilter("team", v) }
        Drop { id: dPos; width: Math.min(natural, filt.cap); label: "POS"; value: pg.f.pos || ""; options: pg.f.options ? pg.f.options.pos : []; onPicked: (v) => App.setFilter("pos", v) }
        Drop { id: dType; width: Math.min(natural, filt.cap); label: "TYPE"; value: pg.f.type || ""; options: pg.f.options ? pg.f.options.type : []; onPicked: (v) => App.setFilter("type", v) }
        Drop { id: dAge; width: Math.min(natural, filt.cap); label: "AGE"; value: pg.f.age || ""; options: pg.f.options ? pg.f.options.age : []; onPicked: (v) => App.setFilter("age", v) }
        Drop { id: dOvr; width: Math.min(natural, filt.cap); label: "OVR"; value: pg.f.ovr || ""; options: pg.f.options ? pg.f.options.ovr : []; onPicked: (v) => App.setFilter("ovr", v) }
    }
    Row {
        x: 470; y: 146; spacing: 10
        Chip { text: pg.f.edited ? "✓ EDITED ONLY" : "EDITED ONLY"; primary: !!pg.f.edited; height: 36; fontSize: 16; onClicked: App.setFilter("edited", !pg.f.edited) }
        Chip { text: "CLEAR FILTERS"; height: 36; fontSize: 16; onClicked: { search.text = ""; App.clearFilters() } }
        // smart search: one-click searches across the league (nhl27core.smart)
        Drop { label: "SMART"; value: pg.f.smartLabel || "ALL"; options: pg.f.options ? pg.f.options.smart : []; height: 36
               onPicked: (v) => App.setFilter("smart", v) }
        // tactics fit to your coach: combines with SMART (e.g. POOR + COLD = talk candidates)
        Drop { label: "FIT"; value: pg.f.fit || "ALL"; options: pg.f.options ? pg.f.options.fit : []; height: 36
               onPicked: (v) => App.setFilter("fit", v) }
        Small { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15; elide: Text.ElideRight
                width: Math.max(0, Math.min(implicitWidth, card.x - 16 - parent.x - x))
                text: (pg.f.count || 0) + " PLAYERS" + (pg.f.search ? " · SEARCHING EVERY TEAM" : "") }
    }

    // ------------------------------------------------------------ list
    // Lean columns: PLAYER, POS, AGE, OVR always; the rest by view (OVERVIEW default, RATINGS, CONTRACT,
    // DEVELOPMENT), remembered in settings. Widths are fixed per view so nothing gets squeezed.
    Panel {
        id: listP
        x: 96; y: 246; width: 990; height: 712 + pg.ex; clip: true
        readonly property int pad: 24
        readonly property int tabsH: 50
        readonly property int bannerH: pg.f.smartInfo ? 28 : 0       // room for the smart-search definition
        readonly property string preset: pg.f.preset || "overview"
        readonly property var views: [["overview", "OVERVIEW"], ["ratings", "RATINGS"], ["contract", "CONTRACT"],
                                      ["development", "DEVELOPMENT"], ["watch", "WATCH"], ["retire", "RETIRE"]]
        readonly property var extraCols: preset === "ratings"
            ? (pg.f.cats || []).map((c, i) => ({ k: "cat" + i, h: c, w: 62 }))
            : preset === "contract" ? [{ k: "cap", h: "CAP HIT", w: 120 }, { k: "yrs", h: "YRS", w: 64 },
                                       { k: "tv", h: "VALUE", w: 100 }, { k: "clause", h: "CLAUSE", w: 100 }]
            : preset === "development" ? [{ k: "proj", h: "PROJ", w: 74 }, { k: "ceil", h: "CEIL", w: 74 },
                                          { k: "tier", h: "POTENTIAL", w: 150 }, { k: "acc", h: "CONF.", w: 96 }]
            : preset === "watch" ? [{ k: "proj", h: "PROJ", w: 70 }, { k: "fc", h: "SEASON END", w: 110 },    // breakout watch
                                    { k: "watch", h: "WATCH", w: 110 }, { k: "tier", h: "POTENTIAL", w: 140 }]
            : preset === "retire" ? [{ k: "retire", h: "RETIRE (JUNE)", w: 170 }, { k: "cap", h: "CAP HIT", w: 120 },   // 23
                                     { k: "yrs", h: "YRS", w: 64 }]
            : [{ k: "fit", h: "FIT", w: 106 }, { k: "tv", h: "VALUE", w: 100 }, { k: "cap", h: "CAP HIT", w: 120 },
               { k: "yrs", h: "YRS", w: 64 }]
        readonly property int extraW: extraCols.reduce((a, c) => a + c.w, 0)
        readonly property var cols: [{ k: "name", h: "PLAYER", w: width - 2 * pad - 210 - extraW },
                                     { k: "pos", h: "POS", w: 60 }, { k: "age", h: "AGE", w: 60 },
                                     { k: "ovr", h: "OVR", w: 90 }].concat(extraCols)
        readonly property var xs: { var x = pad, out = []; for (var c of cols) { out.push(x); x += c.w } return out }
        // view tabs
        Row {
            x: listP.pad; y: 12; spacing: 8
            Repeater {
                model: listP.views
                Chip { required property var modelData; text: modelData[1]; height: 32; fontSize: 15
                       primary: listP.preset === modelData[0]; onClicked: App.setFilter("preset", modelData[0]) }
            }
        }
        Small { visible: listP.bannerH > 0; x: listP.pad; y: listP.tabsH + 4; width: parent.width - 2 * listP.pad
                elide: Text.ElideRight; font.pixelSize: 14; text: pg.f.smartInfo || ""; color: "#FFB547" }
        Repeater {
            model: listP.cols
            Hdr {
                required property var modelData
                required property int index
                x: listP.xs[index] || 0; y: listP.tabsH + listP.bannerH + 12; font.pixelSize: 13
                width: modelData.w - 8; elide: Text.ElideRight
                text: modelData.h + (pg.f.sort === modelData.k ? (pg.f.desc ? " ▾" : " ▴") : "")
                MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: App.sortBy(modelData.k) }
            }
        }
        Rectangle { x: 16; y: listP.tabsH + listP.bannerH + 38; width: parent.width - 32; height: 1; color: "#30FFFFFF" }
        ListView {
            id: list
            x: 0; y: listP.tabsH + listP.bannerH + 42; width: parent.width; height: parent.height - y - 8; clip: true
            model: App.players
            boundsBehavior: Flickable.StopAtBounds
            keyNavigationEnabled: true
            highlightMoveDuration: 0
            currentIndex: App.players.rowOf(pg.f.selected === undefined ? -1 : pg.f.selected)
            onCurrentIndexChanged: if (currentIndex >= 0) { var r = App.players.recAt(currentIndex); if (r !== pg.f.selected) App.selectPlayer(r) }
            Keys.onReturnPressed: if (pg.firstBox) pg.firstBox.edit()
            Keys.onPressed: function(ev) {
                if (ev.key === Qt.Key_PageDown) { currentIndex = Math.min(count - 1, currentIndex + 12); ev.accepted = true }
                else if (ev.key === Qt.Key_PageUp) { currentIndex = Math.max(0, currentIndex - 12); ev.accepted = true }
            }
            delegate: Item {
                id: row
                required property int index
                required property int rec
                required property string name
                required property string pos
                required property string type
                required property var age
                required property int ovr
                required property int dOvr
                required property int tv
                required property int dTv
                required property string form
                required property var cats
                required property var dCats
                required property bool pending
                required property string abbr
                required property string teamColor
                required property bool locked
                required property string rights
                required property string capText
                required property int yrs
                required property string clause
                required property int proj
                required property int ceil
                required property string tierText
                required property string accText
                required property bool gv               // GAME VIEW: the scouts' numbers for this row
                required property string ovrShown
                required property string tvShown
                required property var catsShown
                required property string tierShown
                required property string accShown
                required property int fit               // tactics fit to your coach (-1 = none)
                required property string fitLabel
                required property string fitText
                required property bool fitHidden
                required property int fc                // season-end forecast (-1 = none)
                required property int retire            // the June retirement roll's chance in % (-1 = not rolled)
                required property string retireText
                required property int fcGain
                required property string fcFlag
                width: 990; height: 44
                readonly property bool sel: ListView.isCurrentItem
                readonly property color fg: sel ? "#111111" : "white"
                readonly property color muted: sel ? "#333333" : "#B9B9C0"
                readonly property bool teamChip: pg.f.teamLabel === "ALL" || pg.f.search !== ""
                SelBar { visible: row.sel; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8 }
                Rectangle { visible: !row.sel; x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#14FFFFFF" }
                Rectangle { visible: row.pending; x: 12; y: 19; width: 6; height: 6; radius: 3; color: row.sel ? "#1E9E38" : "#3DDC5A" }
                Rectangle { visible: row.locked && !row.pending; x: 13; y: 15; width: 3; height: 15; radius: 1; color: "#FFB547"; opacity: 0.8 }
                Repeater {
                    model: listP.cols
                    Item {
                        id: cell
                        required property var modelData
                        required property int index
                        readonly property string k: modelData.k
                        x: listP.xs[index] || 0; width: modelData.w; height: row.height
                        // PLAYER: name, hot/cold, club
                        Row {
                            visible: cell.k === "name"; anchors.verticalCenter: parent.verticalCenter; spacing: 10
                            Txt { width: Math.min(implicitWidth, cell.width - 12 - (row.form ? 52 : 0) - (row.teamChip ? 58 : 0)
                                                  - (row.rights ? rightsTag.width + 10 : 0))
                                  elide: Text.ElideRight; text: row.name; color: row.fg; font.pixelSize: 22 }
                            Rectangle {     // hot / cold: the game's point streak (TDB kxPF)
                                visible: row.form !== ""; anchors.verticalCenter: parent.verticalCenter; width: 42; height: 20; radius: 3
                                color: row.form === "HOT" ? "#E8590C" : "#1C7ED6"
                                Txt { anchors.centerIn: parent; text: row.form; font.pixelSize: 13; color: "white" }
                            }
                            Rectangle {     // unsigned: the club holds his rights (RFA or draft pick)
                                id: rightsTag
                                visible: row.rights !== ""; anchors.verticalCenter: parent.verticalCenter
                                width: rightsT.implicitWidth + 14; height: 20; radius: 3; color: "transparent"
                                border.color: row.sel ? "#555" : "#FFB547"
                                Txt { id: rightsT; anchors.centerIn: parent; text: row.rights + " RIGHTS"; font.pixelSize: 12
                                      color: row.sel ? "#333" : "#FFB547" }
                            }
                            Rectangle {
                                visible: row.teamChip; anchors.verticalCenter: parent.verticalCenter; width: 48; height: 22; radius: 2
                                color: row.abbr ? row.teamColor : "#30FFFFFF"
                                Txt { anchors.centerIn: parent; text: row.abbr || "FA"; font.pixelSize: 14; color: "white" }
                            }
                        }
                        Row {           // OVR / VALUE with the change from the pending edits
                            visible: cell.k === "ovr" || cell.k === "tv"; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                            Txt { text: cell.k === "ovr" ? (row.gv ? row.ovrShown : row.ovr) : (row.gv ? row.tvShown : row.tv); color: row.fg
                                  font.weight: cell.k === "ovr" ? Font.ExtraBold : Font.DemiBold; font.pixelSize: cell.k === "ovr" ? 24 : 21 }
                            Delta { visible: !row.gv && value !== 0; value: cell.k === "ovr" ? row.dOvr : row.dTv; onLight: row.sel; anchors.verticalCenter: parent.verticalCenter
                                    font.pixelSize: cell.k === "ovr" ? 16 : 13 }
                        }
                        Row {           // FIT: icon + number
                            visible: cell.k === "fit"; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                            FitIcon { label: row.fitHidden ? "" : row.fitLabel; anchors.verticalCenter: parent.verticalCenter }
                            Txt { text: row.fitHidden ? "?" : row.fit >= 0 ? row.fitText : "–"; color: row.fit >= 0 && !row.fitHidden ? row.fg : row.muted
                                  font.weight: Font.DemiBold; font.pixelSize: 19 }
                        }
                        Txt {
                            visible: cell.k !== "name" && cell.k !== "ovr" && cell.k !== "tv" && cell.k !== "fit"
                            anchors.verticalCenter: parent.verticalCenter; width: cell.width - 10; elide: Text.ElideRight
                            readonly property int ci: cell.k.startsWith("cat") ? parseInt(cell.k.slice(3)) : -1
                            text: ci >= 0 ? (row.gv ? (row.catsShown[ci] === undefined ? "" : row.catsShown[ci])
                                             : (row.cats[ci] === undefined ? "" : row.cats[ci]))
                                : cell.k === "pos" ? row.pos
                                : cell.k === "age" ? (row.age === null || row.age === undefined ? "–" : row.age)
                                : cell.k === "cap" ? row.capText
                                : cell.k === "yrs" ? (row.yrs > 0 ? row.yrs : "–")
                                : cell.k === "clause" ? (row.clause || "–")
                                : cell.k === "proj" ? (row.gv ? "?" : row.proj)          // hidden from the game
                                : cell.k === "ceil" ? (row.gv ? "?" : row.ceil)
                                : cell.k === "tier" ? (row.gv ? row.tierShown : row.tierText)
                                : cell.k === "acc" ? (row.gv ? row.accShown : row.accText)
                                : cell.k === "fc" ? (row.gv ? "?" : row.fc < 0 ? "–" : row.fc + (row.fcGain ? "  " + (row.fcGain > 0 ? "+" : "") + row.fcGain : ""))
                                : cell.k === "watch" ? (row.gv ? "" : row.fcFlag)
                                : cell.k === "retire" ? (row.gv ? "?" : row.retireText) : ""
                            color: ci >= 0 && row.gv ? row.fg
                                 : ci >= 0 ? (row.dCats[ci] > 0 ? (row.sel ? "#1E9E38" : "#3DDC5A") : row.dCats[ci] < 0 ? (row.sel ? "#C42B2B" : "#FF5A5A") : row.fg)
                                 : cell.k === "proj" && !row.gv && row.proj > row.ovr ? (row.sel ? "#1E9E38" : "#3DDC5A")
                                 : cell.k === "proj" && !row.gv && row.proj < row.ovr ? (row.sel ? "#C42B2B" : "#FF5A5A")
                                 : cell.k === "fc" && !row.gv && row.fcGain > 0 ? (row.sel ? "#1E9E38" : "#3DDC5A")
                                 : cell.k === "fc" && !row.gv && row.fcGain < 0 ? (row.sel ? "#C42B2B" : "#FF5A5A")
                                 : cell.k === "watch" && row.fcFlag === "BREAKOUT" ? (row.sel ? "#1E9E38" : "#3DDC5A")
                                 : cell.k === "watch" && row.fcFlag === "SLIDE" ? (row.sel ? "#C42B2B" : "#FF5A5A")
                                 : cell.k === "watch" && row.fcFlag === "STALLED" ? (row.sel ? "#9A6400" : "#FFB547")
                                 : cell.k === "retire" && !row.gv && row.retire >= 50 ? (row.sel ? "#C42B2B" : "#FF5A5A")
                                 : cell.k === "retire" && !row.gv && row.retire >= 1 ? (row.sel ? "#9A6400" : "#FFB547")
                                 : (cell.k === "tier" || cell.k === "acc" || cell.k === "clause" || cell.k === "yrs") ? row.muted : row.fg
                            font.weight: Font.DemiBold; font.pixelSize: (cell.k === "tier" || cell.k === "acc") ? 18 : 20
                        }
                    }
                }
                MouseArea { anchors.fill: parent; onClicked: { list.currentIndex = row.index; list.forceActiveFocus() } }
            }
        }
        Txt { anchors.centerIn: parent; visible: list.count === 0; text: "NO PLAYER MATCHES THESE FILTERS"; color: "#B9B9C0" }
    }

    // ------------------------------------------------------------ player card
    Panel {
        id: card
        x: 1112; y: 122; width: 774; height: 836 + pg.ex
        visible: pg.lay.rec !== undefined && pg.lay.rec >= 0
        readonly property var gv: pg.val.gv || ({})            // GAME VIEW: {} = true values
        readonly property bool seen: card.gv.ovr !== undefined
        Hdr {
            x: 26; y: 22; width: ovCol.x - 26 - 16; elide: Text.ElideRight; textFormat: Text.StyledText
            text: "PLAYER CARD" + (pg.val.pending ? "  <font color='#3DDC5A'>· EDITED</font>" : "")
                  + (pg.lay.exact === false ? "  <font color='#FFB547'>· APPROXIMATE OVERALL</font>" : "")
        }
        Image {     // the game's own portrait (matched by name; none for generated / shared names)
            id: face
            x: 26; y: 50; width: 135; height: 90; source: pg.lay.face || ""; visible: status === Image.Ready
            asynchronous: true; smooth: true; mipmap: true; fillMode: Image.PreserveAspectFit; sourceSize: Qt.size(270, 180)
        }
        readonly property real faceW: face.visible ? 151 : 0
        Txt { x: 26 + card.faceW; y: 40; width: ovCol.x - 26 - card.faceW - 16; elide: Text.ElideRight; text: pg.lay.name || ""; font.weight: Font.ExtraBold; font.pixelSize: 56; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 36 }
        Txt { id: subT; x: 28 + card.faceW; y: 106; width: Math.min(implicitWidth, ovCol.x - 28 - card.faceW - 16 - (fitRow.visible ? fitRow.width + 16 : 0))
              elide: Text.ElideRight; text: pg.lay.sub || ""; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 18 }
        Row {       // tactics fit to your coach; the settings are in the icon's tooltip
            id: fitRow
            x: subT.x + subT.width + 16; y: 106; height: subT.height; spacing: 6
            visible: !!(pg.lay.fit && (pg.lay.fit.label || pg.lay.fit.hidden))
            FitIcon { anchors.verticalCenter: parent.verticalCenter; label: pg.lay.fit ? (pg.lay.fit.label || "") : ""; tip: pg.lay.fit ? (pg.lay.fit.tip || "") : "" }
            Info { anchors.verticalCenter: parent.verticalCenter; visible: !!(pg.lay.fit && pg.lay.fit.hidden); tip: pg.lay.fit ? (pg.lay.fit.tip || "") : "" }
            Txt { anchors.verticalCenter: parent.verticalCenter
                  text: !pg.lay.fit ? "" : pg.lay.fit.hidden ? "FIT ?" : pg.lay.fit.label ? "FIT " + pg.lay.fit.short + " " + pg.lay.fit.value + " " + pg.lay.fit.label : ""
                  font.pixelSize: 18; font.weight: Font.Bold
                  color: !pg.lay.fit ? "white" : pg.lay.fit.label === "GOOD" ? "#3DDC5A" : pg.lay.fit.label === "OKAY" ? "#FFB547" : "#FF5A5A" }
        }
        Column {
            id: ovCol
            anchors.right: parent.right; anchors.rightMargin: 30; y: 20
            Small { anchors.horizontalCenter: parent.horizontalCenter; text: "OVERALL"; font.letterSpacing: 2 }
            Big { anchors.horizontalCenter: parent.horizontalCenter; text: card.seen ? card.gv.ovr : pg.val.ovr === undefined ? "" : pg.val.ovr; font.pixelSize: 60 }
            Small { visible: card.seen; anchors.horizontalCenter: parent.horizontalCenter; text: "YOUR SCOUTS' REPORT"; color: "#FFB547"; font.pixelSize: 14 }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter; spacing: 8; visible: !card.seen
                Delta { value: pg.val.d || 0; font.pixelSize: 16 }
                Txt { visible: (pg.val.d || 0) !== 0; text: "WAS " + pg.val.old; color: (pg.val.d || 0) > 0 ? "#3DDC5A" : "#FF5A5A"; font.pixelSize: 16 }
                Txt { visible: (pg.val.d || 0) === 0 && pg.lay.projected !== undefined && (pg.lay.split || pg.lay.projected !== pg.val.ovr)
                      text: pg.lay.split ? "SEASON START " + pg.lay.startOvr + " · PROJ " + pg.lay.projected : "GAME PROJECTS " + pg.lay.projected
                      color: "#B9B9C0"; font.pixelSize: 15 }
            }
            Row {       // the game's trade value (the trade screen's bar), with the pending edits
                anchors.horizontalCenter: parent.horizontalCenter; spacing: 6; visible: pg.val.tv !== undefined
                Small { anchors.verticalCenter: parent.verticalCenter; text: "TRADE VALUE"; font.pixelSize: 13; font.letterSpacing: 1 }
                Txt { text: card.seen ? card.gv.tv : (pg.val.tv || 0) + " %"; font.pixelSize: 17; font.weight: Font.Bold }
                Delta { visible: !card.seen && value !== 0; value: pg.val.dTv || 0; font.pixelSize: 13; anchors.verticalCenter: parent.verticalCenter }
            }
        }
        Rectangle { x: 26; y: 146; width: parent.width - 52; height: 1; color: "#30FFFFFF" }
        Grid {
            x: 26; y: 164; columns: 3; columnSpacing: 22; rowSpacing: 18
            Repeater {
                model: pg.lay.blocks || []
                Item {
                    id: blk
                    required property var modelData
                    required property int index
                    readonly property var cv: pg.val.v ? pg.val.v[modelData.code] : undefined
                    readonly property var sv: card.seen ? card.gv.v[modelData.code] : undefined     // star grade
                    width: 226; height: 66 + modelData.items.length * 29
                    Txt { text: blk.modelData.name; font.weight: Font.ExtraBold; font.pixelSize: 23; width: 160; elide: Text.ElideRight }
                    Row {
                        anchors.right: parent.right; y: 2; spacing: 5
                        Delta { visible: !blk.sv && value !== 0; value: blk.cv ? blk.cv.d : 0; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15 }
                        Txt { text: blk.sv ? blk.sv.text + " ★" : blk.cv ? blk.cv.value : ""; font.weight: Font.ExtraBold; font.pixelSize: 23 }
                    }
                    Rectangle {
                        x: 0; y: 34; width: parent.width; height: 4; color: "#40000000"
                        Rectangle { width: parent.width * (blk.sv ? blk.sv.bar : blk.cv ? blk.cv.value : 0) / 99; height: 4
                                    color: blk.cv && blk.cv.d > 0 ? "#3DDC5A" : blk.cv && blk.cv.d < 0 ? "#FF5A5A" : "white" }
                    }
                    Hdr { x: 0; y: 46; text: "ATTRIBUTE"; sub: true; color: "#8D95A6"; font.pixelSize: 14 }
                    Hdr { anchors.right: parent.right; y: 46; text: "RATING"; sub: true; color: "#8D95A6"; font.pixelSize: 14 }
                    Column {
                        x: 0; y: 66; width: parent.width; spacing: 3
                        Repeater {
                            model: blk.modelData.items
                            Item {
                                id: it
                                required property var modelData
                                required property int index
                                readonly property var rv: pg.val.v ? pg.val.v[modelData.code] : undefined
                                readonly property var sv: card.seen ? card.gv.v[modelData.code] : undefined
                                width: 226; height: 26
                                Txt { anchors.verticalCenter: parent.verticalCenter; width: 130; elide: Text.ElideRight
                                      text: it.modelData.label; color: it.rv && it.rv.d !== 0 ? "white" : "#D6D6DC"
                                      font.weight: it.rv && it.rv.d !== 0 ? Font.Bold : Font.Medium; font.pixelSize: 18 }
                                Row {
                                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                                    Delta { visible: !it.sv && value !== 0; value: it.rv ? it.rv.d : 0; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15 }
                                    Txt { visible: !!it.sv && it.sv.mark !== ""; text: it.sv ? it.sv.mark : ""; color: "#FFB547"
                                          font.pixelSize: 15; font.weight: Font.Bold; anchors.verticalCenter: parent.verticalCenter }
                                    RatingBox {
                                        code: it.modelData.code; value: it.rv ? it.rv.value : 0; delta: it.sv ? 0 : it.rv ? it.rv.d : 0
                                        shown: it.sv ? it.sv.text : ""
                                        locked: pg.lay.consistent === false
                                        anchors.verticalCenter: parent.verticalCenter
                                        Component.onCompleted: if (blk.index === 0 && it.index === 0) pg.firstBox = this
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        Rectangle { x: 26; y: 588 + pg.ex; width: parent.width - 52; height: 1; color: "#30FFFFFF" }
        // ---- growth target: follows the rating edits, or set it; the solver spreads it
        Column {        // GAME VIEW: the scouts' potential; the growth editor is a TRUE VALUES tool
            visible: card.seen
            x: 26; y: 598 + pg.ex; width: parent.width - 52; spacing: 6
            Hdr { text: "POTENTIAL (SCOUTED)"; sub: true }
            Txt { width: parent.width; elide: Text.ElideRight; text: card.gv.pot || ""; font.pixelSize: 22; font.weight: Font.Bold }
            Small { width: parent.width; elide: Text.ElideRight; font.pixelSize: 14; color: "#FFB547"
                    text: "± FAIRLY ACCURATE · ±± SEMI-ACCURATE · ±±± NOT ACCURATE · ? UNKNOWN · ★ = GRADE / 2 · EDIT IN TRUE VALUES (CTRL+G)" }
        }
        Item {
            id: growth
            readonly property var g: pg.val.growth || ({})
            readonly property var pot: pg.val.potential || ({})
            visible: !card.seen
            x: 26; y: 598 + pg.ex; width: parent.width - 52; height: 82
            Row { id: growthHdr; spacing: 6
                  Hdr { text: "GROWTH TARGET · POTENTIAL"; sub: true }
                  Info { anchors.verticalCenter: parent.verticalCenter
                         tip: "The game moves his ratings toward this target as he plays. Rating edits move it too in keep-progress mode." } }
            Small {      // label bytes the game doesn't display for this player (age 26+, or confidence EXACT)
                anchors.right: parent.right; y: -1; width: parent.width - growthHdr.implicitWidth - 24
                horizontalAlignment: Text.AlignRight; elide: Text.ElideLeft; font.pixelSize: 12; color: "#FFB547"
                readonly property bool tierHidden: !!growth.pot.tier && !growth.pot.tier.shown
                readonly property bool accHidden: !!growth.pot.accuracy && !growth.pot.accuracy.shown
                visible: tierHidden || accHidden
                text: tierHidden && accHidden ? "IN-GAME: BY OVERALL · EXACT" : tierHidden ? "IN-GAME: BY OVERALL" : "IN-GAME: EXACT"
            }
            Row {
                id: stepRow
                y: 18; spacing: 6; visible: !!growth.g.available
                Chip { text: "−"; width: 36; height: 36; fontSize: 20; enabled_: growth.g.target > 0; onClicked: App.bumpTarget(-1) }
                Rectangle {
                    width: 64; height: 36; radius: 3
                    color: growth.g.explicit ? "#2A3DDC5A" : "#14FFFFFF"
                    border.color: growth.g.reached === false ? "#FFB547" : growth.g.explicit ? "#3DDC5A" : "#28FFFFFF"
                    Big { anchors.centerIn: parent; text: growth.g.target === undefined ? "" : growth.g.target; font.pixelSize: 24 }
                    MouseArea { anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton
                                onWheel: function(w) { App.bumpTarget(w.angleDelta.y > 0 ? 1 : -1) }
                                onClicked: function(m) { if (m.button === Qt.RightButton) App.clearTarget() } }
                }
                Chip { text: "+"; width: 36; height: 36; fontSize: 20; enabled_: growth.g.target < 99; onClicked: App.bumpTarget(1) }
                Chip { visible: !!growth.g.explicit; text: "RESET"; height: 36; fontSize: 15; onClicked: App.clearTarget() }
            }
            Txt {
                x: growth.g.available ? stepRow.width + 14 : 0; y: 18; height: 36; verticalAlignment: Text.AlignVCenter
                width: potRow.x - x - 12; elide: Text.ElideRight; font.pixelSize: 18
                color: growth.g.reached === false ? "#FFB547" : "white"
                text: !growth.g.available ? "NO GROWTH TARGET FOR THIS PLAYER TYPE YET"
                    : growth.g.reached === false ? "CAN'T REACH " + growth.g.target + " · CLOSEST " + growth.g.closest
                    : growth.g.stored + (growth.g.target !== growth.g.stored ? " → " + growth.g.target : "")
                      + " · " + (growth.g.plus >= 0 ? "+" : "") + growth.g.plus + " THIS SEASON"
            }
            Row {
                id: potRow
                anchors.right: parent.right; y: 17; spacing: 8
                Drop { width: Math.min(natural, 190); opacity: growth.pot.tier && !growth.pot.tier.shown ? 0.45 : 1; label: "POT."; value: growth.pot.tier ? growth.pot.tier.text : ""
                       options: growth.pot.tier ? growth.pot.tier.options : []; onPicked: (v) => App.setPotential("tier", v) }
                Drop { width: Math.min(natural, 160); opacity: growth.pot.accuracy && !growth.pot.accuracy.shown ? 0.45 : 1; label: "CONF."; value: growth.pot.accuracy ? growth.pot.accuracy.text : ""
                       options: growth.pot.accuracy ? growth.pot.accuracy.options : []; onPicked: (v) => App.setPotential("accuracy", v) }
            }
            Small {
                y: 64; width: parent.width; elide: Text.ElideRight; font.pixelSize: 14
                color: (growth.g.rises || []).length > 0 || ceilText !== "" ? "#D6D6DC" : "#B9B9C0"
                readonly property var ceil: growth.g.ceiling || ({})
                readonly property string ceilText: ceil.written && ceil.then !== ceil.now ? "CEILING " + ceil.now + " → " + ceil.then + "  ·  " : ""
                text: ceilText + ((growth.g.rises || []).length > 0
                      ? "PROJECTED: " + growth.g.rises.map(r => r.label + " " + r.from + " → " + r.to).join("  ·  ")
                        + (growth.g.moved > growth.g.rises.length ? "  · +" + (growth.g.moved - growth.g.rises.length) + " MORE" : "")
                      : "")
            }
        }
        Small {
            x: 26; y: 690 + pg.ex; width: parent.width - 52; elide: Text.ElideRight; font.pixelSize: 14; visible: !pg.lay.lockText && !card.seen
            text: (pg.val.levers || []).length === 0 ? "ALL OVERALL RATINGS AT THEIR CAP"
                  : "PER +1:  " + pg.val.levers.map(l => l.label + " " + l.gain).join("   ·   ")
            color: "#D6D6DC"
        }
        Rectangle {
            visible: !!pg.lay.lockText
            x: 26; y: 686 + pg.ex; width: parent.width - 52; height: lockT.implicitHeight + 16; radius: 3
            color: "#26FFB547"; border.color: "#FFB547"
            Small { id: lockT; x: 12; y: 8; width: parent.width - 24; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                    text: pg.lay.lockText || ""; color: "#FFB547"; font.pixelSize: 14 }
        }
        Small {
            x: 26; y: (pg.lay.lockText ? 744 : 716) + pg.ex; width: parent.width - 52; elide: Text.ElideRight; font.pixelSize: 14
            visible: (pg.val.history || []).length > 0 && !card.seen   // (how to edit is in the key hints below)
            text: (pg.val.history || []).length > 0
                  ? "EARLIER:  " + pg.val.history.map(h => h.when + "  " + h.ovr).join("   ·   ") : ""
        }
        Small {      // edits in the old mode don't last: say so where they are made
            x: 26; y: 744 + pg.ex; width: parent.width - 52; elide: Text.ElideRight; font.pixelSize: 14; color: "#FFB547"
            visible: App.review.mode === "current" && !pg.lay.lockText
            text: "'THIS SEASON ONLY' EDITS FADE AS THE GAME SIMS · USE 'KEEP PROGRESS' (REVIEW)"
        }
        Row {
            x: 26; y: 772 + pg.ex; spacing: 12
            Chip { text: "PLAYER PAGE  ›"; height: 44; enabled_: pg.lay.rec !== undefined && pg.lay.rec >= 0; onClicked: win.go("player") }
            Chip { text: "REVERT"; height: 44; enabled_: !!pg.val.pending; onClicked: App.revertPlayer(pg.lay.rec) }
            Chip { text: "REVIEW"; height: 44; enabled_: App.header.pendingRatings > 0; onClicked: win.go("review") }
            Chip { text: "TEAM"; height: 44; enabled_: !!pg.lay.team; onClicked: win.go("teams") }
            Chip { text: "IDENTITY…"; height: 44; enabled_: pg.lay.rec !== undefined && pg.lay.rec >= 0
                   onClicked: win.identityRec = pg.lay.rec }
        }
    }
}
