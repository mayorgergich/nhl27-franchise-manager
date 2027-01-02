// NHL 27 Manager, the "Arena" look: NHL 27's own menu style, coloured by the controlled team.
// Everything is laid out on a stage 1920 units wide that scales with the window: 1080 tall at 16:9 and wider,
// up to 1440 tall for taller windows (16:10, 4:3); pages give the extra height (win.extra) to their lists.
import QtQuick
import QtQuick.Window
import QtQuick.Dialogs
import QtQuick.Controls.Basic as QC
import Nhl27

Window {
    id: win
    width: 1920; height: 1080; minimumWidth: 1280; minimumHeight: 720; visible: true
    color: "#090B10"
    title: win.page === "jerseys" ? "NHL 27 Jerseys" : win.mode === "music" ? "NHL 27 Music" : win.mode === "mods" ? "NHL 27 Presets" : win.mode === "rosters" ? "NHL 27 Roster Manager" + (Rosters.info.title ? "  ·  " + Rosters.info.title : "")
         : win.mode === "beapro" ? "NHL 27 Be a Pro" + (BeAPro.info.ready ? "  ·  " + BeAPro.info.name + " (" + BeAPro.info.slot + ")" : "")
                                  : "NHL 27 Manager" + (App.header.ready ? "  ·  " + App.header.title + " (" + App.header.slot + ")" : "")

    property string page: "dashboard"
    property string mode: "franchise"    // franchise (BeAGM saves) | rosters (custom rosters) | beapro (BeAPro saves) | mods (gameplay presets) | music
    readonly property var rosterPages: ["rlibrary", "rplayers", "rteams", "rsave"]
    readonly property var bapPages: ["bhome", "bpro", "bedit", "bskill", "bconvo", "bline", "benergy", "bsim", "bcareer"]
    readonly property var modPages: ["presets", "tuning", "jerseys", "design", "scorebug", "files", "soundtrack", "mteams", "mplayers", "msongs"]
    property var history: []
    property string dashMode: "proj"     // Trends page's projections panel: proj = the game's projections, watch = season end
    readonly property real stageH: Math.round(Math.max(1080, Math.min(1440, 1920 * height / Math.max(1, width))))
    readonly property real extra: stageH - 1080 + 50          // the room the pages below the top menu gain over their 1080 design
    readonly property var fullPages: ["dashboard", "player", "team", "history", "bhome", "jerseys", "design", "scorebug", "files"]  // the whole stage under the menu, no title or key hints
    readonly property bool full: fullPages.indexOf(page) >= 0
    readonly property real k: Math.min(width / 1920, height / stageH)
    property int identityRec: -1               // the player whose identity editor is open
    readonly property var pageNames: ({ trends: "TRENDS", players: "PLAYERS", team: "TEAM", history: "HISTORY", teams: "TEAMS", draft: "DRAFT", contracts: "CONTRACTS", trades: "TRADES", freeagents: "FREE AGENTS", roster: "MOVES", morale: "MORALE", lines: "LINES", staff: "STAFF", owner: "OWNER", awards: "AWARDS", league: "LEAGUE", expansion: "EXPANSION", rules: "RULES", calendar: "CALENDAR", talks: "TALKS",
                                        review: "REVIEW CHANGES", saves: "SAVES & BACKUPS", picker: "CHOOSE YOUR FRANCHISE",
                                        rlibrary: "ROSTERS", rplayers: "PLAYERS", rteams: "TEAMS", rsave: "SAVE", presets: "PRESETS", tuning: "TUNING", jerseys: "JERSEYS", design: "DESIGN", scorebug: "SCOREBUG", files: "FILES", soundtrack: "SOUNDTRACK", mteams: "TEAMS", mplayers: "PLAYERS", msongs: "GAME SONGS",
                                        bhome: "HOME", bpro: "RATINGS", bedit: "EDIT PRO", bskill: "SKILL POINTS", bconvo: "TALKS", bline: "LINE & GRADES", benergy: "ENERGY & HEALTH",
                                        bsim: "SIM CHECK", bcareer: "CAREER" })
    // The top menu, per mode. A menu's `tabs` are its pages (the drop-down, and the tab row under the bar); `tab` opens
    // the Talks page on that talk, `lt` the League page on that table, `show` hides a page while it has nothing to show.
    readonly property var franchiseNav: [
        { key: "home", label: "HOME", tabs: [{ page: "dashboard", label: "HOME" }] },
        { key: "league", label: "LEAGUE",
          tabs: [{ page: "league", lt: "standings", label: "STANDINGS", hint: "CTRL+Y" }, { page: "league", lt: "leaders", label: "LEADERS" },
                 { page: "league", lt: "transactions", label: "TRANSACTIONS" }, { page: "league", lt: "injuries", label: "INJURIES" },
                 { page: "league", lt: "awards", label: "AWARDS", hint: "CTRL+W" }, { page: "calendar", label: "CALENDAR", hint: "CTRL+K" }] },
        { key: "team", label: "TEAM",
          tabs: [{ page: "team", label: "TEAM PAGE", hint: "CTRL+H" }, { page: "teams", label: "ALL ROSTERS", hint: "CTRL+3" }, { page: "roster", label: "MOVES & INJURIES", hint: "CTRL+0" },
                 { page: "lines", label: "LINES", hint: "CTRL+L" }, { page: "talks", tab: "tactics", label: "TACTICS TALKS", hint: "CTRL+T" },
                 { page: "morale", label: "MORALE", hint: "CTRL+M" }, { page: "talks", tab: "players", label: "PLAYER TALKS" },
                 { page: "talks", tab: "coach", label: "COACH TALK" }, { page: "staff", label: "STAFF", hint: "CTRL+J" },
                 { page: "owner", label: "OWNER", show: "owner", hint: "CTRL+O" }, { page: "trends", label: "TRENDS" }] },
        { key: "players", label: "PLAYERS", tabs: [{ page: "players", label: "ALL PLAYERS", hint: "CTRL+2" }, { page: "player", label: "PLAYER PAGE", hint: "CTRL+P" }] },
        { key: "office", label: "FRONT OFFICE",
          tabs: [{ page: "contracts", label: "CONTRACTS & CAP", hint: "CTRL+7" }, { page: "trades", label: "TRADES", hint: "CTRL+8" },
                 { page: "freeagents", label: "FREE AGENTS", hint: "CTRL+9" }] },
        { key: "draft", label: "DRAFT", tabs: [{ page: "draft", label: "DRAFT BOARD", hint: "CTRL+6" }, { page: "expansion", label: "EXPANSION", hint: "CTRL+E" }] },
        { key: "history", label: "HISTORY",
          tabs: [{ page: "history", ht: "book", label: "SEASON BOOK", hint: "CTRL+B" }, { page: "history", ht: "mine", label: "MY SEASONS" },
                 { page: "history", ht: "cups", label: "CUP WINNERS" }, { page: "history", ht: "awards", label: "AWARDS" },
                 { page: "history", ht: "drafts", label: "DRAFT CLASSES" }, { page: "history", ht: "trades", label: "TRADES" }] },
        { key: "tools", label: "TOOLS",
          tabs: [{ page: "review", label: "REVIEW CHANGES", hint: "CTRL+4" }, { page: "rules", label: "LEAGUE RULES", hint: "CTRL+U" },
                 { page: "saves", label: "SAVES & BACKUPS", hint: "CTRL+5" }] }]
    function single(pages) { return pages.map(p => ({ key: p, label: ({ benergy: "ENERGY", bedit: "EDIT", bconvo: "TALKS" })[p] || pageNames[p], tabs: [{ page: p, label: pageNames[p] }] })) }
    readonly property var nav: mode === "franchise" ? franchiseNav : single(mode === "beapro" ? bapPages : mode === "mods" ? ["presets", "tuning", "jerseys", "design", "scorebug", "files"] : mode === "music" ? ["soundtrack", "mteams", "mplayers", "msongs"] : rosterPages)
    property var groupLast: ({})             // menu key -> the tab index last open in it
    function tabShown(t) { return t.show !== "owner" || !!(Owner.info && Owner.info.ownerOn) || win.page === "owner" }
    function tabOn(t) { return t.page === win.page && (!t.tab || (Talks.info && Talks.info.tab === t.tab)) && (!t.lt || (League.info && League.info.tab === t.lt)) && (!t.ht || (Seasons.info && (Seasons.info.tab === t.ht || t.ht === "book" && Seasons.info.tab === "standings"))) }
    function groupOf(pg) {
        for (var i = 0; i < nav.length; i++)
            for (var j = 0; j < nav[i].tabs.length; j++) if (nav[i].tabs[j].page === pg) return nav[i].key
        return ""
    }
    readonly property var curGroup: { var k = groupOf(page); for (var i = 0; i < nav.length; i++) if (nav[i].key === k) return nav[i]; return null }
    readonly property var curTabs: curGroup ? curGroup.tabs.filter(tabShown) : []
    function openTab(t) {
        if (t.tab) Talks.setTab(t.tab)
        if (t.lt) League.setTab(t.lt)
        if (t.ht) Seasons.setTab(t.ht)
        if (t.page !== page) go(t.page)
        var g = groupOf(t.page), m = Object.assign({}, groupLast)
        for (var i = 0; i < nav.length; i++) if (nav[i].key === g) m[g] = nav[i].tabs.indexOf(t)
        groupLast = m
    }
    function openGroup(g) {
        var t = g.tabs[groupLast[g.key] !== undefined ? groupLast[g.key] : 0] || g.tabs[0]
        openTab(tabShown(t) ? t : g.tabs[0])
    }
    function stepTab(d) {
        var ts = curTabs, i = 0
        for (var j = 0; j < ts.length; j++) if (tabOn(ts[j])) i = j
        if (ts.length > 1) openTab(ts[(i + d + ts.length) % ts.length])
    }

    function setMode(m) {
        if (m === mode) return
        if (mode === "music") Music.leave()
        mode = m
        history = []
        fromTeam = false
        presetsSeen = false
        if (m === "rosters") { Rosters.refresh(); page = "rlibrary" }
        else if (m === "music") { presetsSeen = true; Presets.refresh(); Music.enter(); page = "soundtrack" }
        else if (m === "mods") page = modStart      // the presets are checked when their page opens
        else if (m === "beapro") { if (!BeAPro.info.ready) BeAPro.refresh(); page = "bhome" }
        else page = App.header.ready ? "dashboard" : "picker"
    }
    function go(p) {
        if (p === page) return
        if (!App.header.ready && p !== "picker" && p !== "saves" && rosterPages.indexOf(p) < 0 && bapPages.indexOf(p) < 0 && modPages.indexOf(p) < 0) return     // nothing open yet: pick a franchise first
        if (page !== "picker") history.push(page)                            // the picker is never a step back
        if (history.length > 20) history.shift()
        page = p
    }
    // Esc: this shortcut comes before any Keys handler, so the dialogs are closed here, the one on top first
    function back() {
        if (confirm.visible) { confirm.visible = false; return }
        if (mods && Presets.info.ask) { Presets.answer(""); return }
        if (App.txInfo.state && App.txInfo.state !== "idle") { App.txClose(); return }
        if (App.applyInfo.state && App.applyInfo.state !== "idle") { App.closeApply(); return }
        if (fr && identityRec >= 0) { identityRec = -1; return }
        if (fr && Events.info.show && page !== "picker") { Events.close(); return }
        if (page === "picker") { if (App.closePicker()) page = history.length > 0 ? history.pop() : "dashboard"; return }
        if (page === "jerseys" && fromTeam) { setMode("franchise"); page = "team"; return }
        if (history.length > 0) page = history.pop()
    }
    property bool fromTeam: false              // the JERSEYS page was opened from a team page: Esc goes back there
    function showJerseys(club, jersey) { Jerseys.show(club, jersey); modStart = "jerseys"; setMode("mods"); modStart = "presets"; fromTeam = true }
    property string modStart: "presets"
    property bool presetsSeen: false           // checked against the game since MODS was opened
    onPageChanged: if (mods && page !== "jerseys" && page !== "design" && page !== "files" && !presetsSeen) { presetsSeen = true; Presets.refresh() }

    Connections {
        target: App
        function onNavigate(p) { if (win.mods) return; if (!win.bp || win.bapPages.indexOf(p) >= 0) win.go(p) }    // Be a Pro keeps its page
        function onToast(text, kind) { toasts.add(text, kind) }
    }
    Connections {
        target: Rosters
        function onImported() { if (win.page.charAt(0) === "r") win.go("rsave") }
    }

    readonly property bool fr: mode === "franchise"
    readonly property bool bp: mode === "beapro"
    readonly property bool mus: mode === "music"
    readonly property bool ros: mode === "rosters"
    readonly property bool mods: mode === "mods" || mus        // both: no save is open
    Shortcut { sequence: "Ctrl+1"; enabled: !win.mods; onActivated: win.go(win.fr ? "dashboard" : win.bp ? "bhome" : "rlibrary") }
    Shortcut { sequence: "Ctrl+2"; enabled: !win.mods; onActivated: win.go(win.fr ? "players" : win.bp ? "bpro" : "rplayers") }
    Shortcut { sequence: "Ctrl+4"; enabled: win.bp; onActivated: win.go("bskill") }
    Shortcut { sequence: "Ctrl+5"; enabled: win.bp; onActivated: win.go("bconvo") }
    Shortcut { sequence: "Ctrl+6"; enabled: win.bp; onActivated: win.go("bline") }
    Shortcut { sequence: "Ctrl+7"; enabled: win.bp; onActivated: win.go("benergy") }
    Shortcut { sequence: "Ctrl+8"; enabled: win.bp; onActivated: win.go("bsim") }
    Shortcut { sequence: "Ctrl+9"; enabled: win.bp; onActivated: win.go("bcareer") }
    Shortcut { sequence: "Ctrl+3"; enabled: win.bp; onActivated: win.go("bedit") }
    Shortcut { sequence: "Ctrl+E"; enabled: win.bp; onActivated: win.go("bedit") }
    Shortcut { sequence: "Ctrl+Shift+B"; onActivated: win.setMode(win.bp ? "franchise" : "beapro") }
    Shortcut { sequence: "Ctrl+PgDown"; enabled: win.fr; onActivated: win.stepTab(1) }
    Shortcut { sequence: "Ctrl+PgUp"; enabled: win.fr; onActivated: win.stepTab(-1) }
    Shortcut { sequence: "Ctrl+3"; enabled: win.fr; onActivated: win.go("teams") }
    Shortcut { sequence: "Ctrl+H"; enabled: win.fr; onActivated: win.go("team") }
    Shortcut { sequence: "Ctrl+P"; enabled: win.fr; onActivated: win.go("player") }
    Shortcut { sequence: "Ctrl+4"; enabled: win.fr; onActivated: win.go("review") }
    Shortcut { sequence: "Ctrl+5"; enabled: win.fr; onActivated: win.go("saves") }
    Shortcut { sequence: "Ctrl+6"; enabled: win.fr; onActivated: win.go("draft") }
    Shortcut { sequence: "Ctrl+7"; enabled: win.fr; onActivated: win.go("contracts") }
    Shortcut { sequence: "Ctrl+8"; enabled: win.fr; onActivated: win.go("trades") }
    Shortcut { sequence: "Ctrl+9"; enabled: win.fr; onActivated: win.go("freeagents") }
    Shortcut { sequence: "Ctrl+0"; enabled: win.fr; onActivated: win.go("roster") }
    Shortcut { sequence: "Ctrl+M"; enabled: win.fr; onActivated: win.go("morale") }
    Shortcut { sequence: "Ctrl+L"; enabled: win.fr; onActivated: win.go("lines") }
    Shortcut { sequence: "Ctrl+K"; enabled: win.fr; onActivated: win.go("calendar") }
    Shortcut { sequence: "Ctrl+T"; enabled: win.fr; onActivated: { Talks.setTab("tactics"); win.go("talks") } }
    Shortcut { sequence: "Ctrl+J"; enabled: win.fr; onActivated: win.go("staff") }
    Shortcut { sequence: "Ctrl+O"; enabled: win.fr; onActivated: win.go("owner") }
    Shortcut { sequence: "Ctrl+W"; enabled: win.fr; onActivated: { League.setTab("awards"); win.go("league") } }
    Shortcut { sequence: "Ctrl+B"; enabled: win.fr; onActivated: { Seasons.setTab("book"); win.go("history") } }
    Shortcut { sequence: "Ctrl+Y"; enabled: win.fr; onActivated: win.go("league") }
    Shortcut { sequence: "Ctrl+E"; enabled: win.fr; onActivated: win.go("expansion") }
    Shortcut { sequence: "Ctrl+U"; enabled: win.fr; onActivated: win.go("rules") }
    Shortcut { sequence: "Ctrl+R"; onActivated: win.fr ? win.refreshSaves() : win.bp ? BeAPro.refresh() : win.page === "jerseys" || win.page === "design" ? Unlock.refresh() : win.mods ? Presets.refresh() : Rosters.refresh() }
    function refreshSaves() { if (win.page === "picker") App.refreshPicker(); else App.refresh() }   // REFRESH: the save folder again
    Shortcut { sequence: "Ctrl+G"; enabled: win.fr; onActivated: View.toggle() }       // GAME VIEW <-> TRUE VALUES
    Shortcut { sequence: "Ctrl+S"; enabled: !win.bp && !win.mods; onActivated: { if (!win.fr) win.go("rsave"); else if (win.page !== "review") win.go("review"); else if (App.header.canApply) App.prepareApply() } }
    Shortcut { sequence: "Ctrl+Shift+R"; onActivated: win.setMode(win.fr ? "rosters" : "franchise") }
    Shortcut { sequence: "Esc"; onActivated: if (Report.info.shown) Report.close(); else if (topBar.open !== "") topBar.close(); else win.back() }
    Shortcut { sequence: "/"; enabled: !win.bp && !win.mods; onActivated: win.openSearch() }
    Shortcut { sequence: "/"; enabled: win.mus && win.page !== "soundtrack"; onActivated: pages.item.focusSearch() }
    function openSearch() { win.go(win.fr ? "players" : win.page === "rteams" ? "rteams" : "rplayers"); Qt.callLater(function() { if (pages.item && pages.item.focusSearch) pages.item.focusSearch() }) }

    // ------------------------------------------------------------ backdrop (generated per team, fills the window; the
    // full-stage pages sit on plain dark)
    Image {
        anchors.fill: parent; source: win.bp ? (BeAPro.info.bg || "") : App.header.bg; fillMode: Image.PreserveAspectCrop; smooth: true
        visible: source != "" && !win.full && !win.bp && !win.ros && (!win.fr || win.page === "picker"); asynchronous: true
    }

    Item {
        id: stage
        width: 1920; height: win.stageH; scale: win.k; transformOrigin: Item.TopLeft
        x: (win.width - 1920 * win.k) / 2; y: (win.height - win.stageH * win.k) / 2

        // -------------------------------------------------------- the menu's pages (Ctrl+PgUp / Ctrl+PgDn)
        Rectangle {
            visible: (!win.full || win.page === "history") && win.page !== "picker" && !win.mods; y: 64; width: 1920; height: 44; color: "#0C0E13"
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#232936" }
            Row {
                x: 48; height: 43; visible: win.fr && win.curTabs.length > 1
                Repeater {
                    model: win.fr && win.curTabs.length > 1 ? win.curTabs : []
                    Item {
                        id: st
                        required property var modelData
                        readonly property bool on: win.tabOn(modelData)
                        width: stt.implicitWidth + 34; height: 43
                        Txt { id: stt; anchors.centerIn: parent; text: st.modelData.label; font.pixelSize: 17; font.weight: Font.DemiBold
                              color: st.on || stm.containsMouse ? "white" : "#8D95A6" }
                        Rectangle { visible: st.on; x: 17; width: parent.width - 34; height: 3; anchors.bottom: parent.bottom; color: App.header.accent }
                        MouseArea { id: stm; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: win.openTab(st.modelData) }
                    }
                }
            }
            Row {          // Be a Pro: the pro of the open save; ROSTERS: the open roster
                x: 65; height: 43; spacing: 14; visible: !win.fr
                Txt { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 21
                      text: win.bp ? (BeAPro.info.ready ? BeAPro.info.name : BeAPro.info.loading ? "LOADING…" : "NO BE A PRO SAVE") : (Rosters.info.title || "NO ROSTER OPEN") }
                Txt { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 16; font.weight: Font.DemiBold; color: "#8D95A6"
                      text: win.bp ? (BeAPro.info.ready ? BeAPro.info.sub + "  ·  " + BeAPro.info.date + "  ·  " + (BeAPro.info.title || "") + "  ·  " + (BeAPro.info.slot || "") + (BeAPro.info.backup ? "  ·  GAME BACKUP" : "") : (BeAPro.info.error || ""))
                                   : (Rosters.info.players || 0).toLocaleString(Qt.locale("en_US"), "f", 0) + " PLAYERS  ·  ACTIVE IN THE GAME: " + (Rosters.info.active || "") }
            }
            Chip {         // the event card's way back
                visible: win.fr && !!Events.info.has && !Events.info.show; anchors.right: parent.right; anchors.rightMargin: 65; y: 8; height: 28; fontSize: 14
                text: (Events.info.chip || "") + "  ▸"; onClicked: Events.reopen()
            }
        }

        // -------------------------------------------------------- page title + page
        Text {
            id: pageTitle
            x: 65; y: 124; text: win.full ? "" : win.pageNames[win.page] || ""; color: "white"
            font.family: (win.fr && win.page !== "picker") || win.bp || win.mus || win.ros ? "Barlow Condensed" : "Archivo W125"; font.weight: Font.Black; font.pixelSize: 50
        }
        Tag {          // this page's numbers rest on a setting value nobody has proven yet
            readonly property var lines: (App.settingsStrip.flags || {})[win.page] || []
            visible: win.fr && App.header.ready && lines.length > 0 && pageTitle.text !== ""
            x: 65 + pageTitle.implicitWidth + 6; y: 112          // superscript: pages put their own controls right of the title
            text: "UNPROVEN SETTING"; tint: "#FFB547"; tip: lines.join("\n")
        }
        Loader {
            id: pages
            x: win.full ? 0 : -31; y: 0; width: 1920; height: win.stageH      // pages of the rail days start at x 96: centred
            focus: true
            source: App.header.ready || win.page === "saves" || win.page === "picker" || win.rosterPages.indexOf(win.page) >= 0 || win.bapPages.indexOf(win.page) >= 0 || win.modPages.indexOf(win.page) >= 0 ? ({ dashboard: "HomePage.qml", player: "PlayerPage.qml", team: "TeamPage.qml", history: "HistoryPage.qml", trends: "DashboardPage.qml",
                       bhome: "beapro/BapHomePage.qml", bpro: "beapro/BapProPage.qml", bedit: "beapro/BapEditPage.qml", bskill: "beapro/BapSkillPage.qml", bconvo: "beapro/BapConvoPage.qml",
                       bline: "beapro/BapLinePage.qml", benergy: "beapro/BapEnergyPage.qml", bsim: "beapro/BapSimPage.qml", bcareer: "beapro/BapCareerPage.qml",
                       rlibrary: "RosterLibraryPage.qml", rplayers: "RosterPlayersPage.qml", rteams: "RosterTeamsPage.qml", rsave: "RosterSavePage.qml", presets: "PresetsPage.qml", soundtrack: "MusicPage.qml", mteams: "MusicTeamsPage.qml", mplayers: "MusicPlayersPage.qml", msongs: "MusicSongsPage.qml", tuning: "TuningPage.qml", jerseys: "JerseysPage.qml", design: "JerseyDesignPage.qml", scorebug: "ScorebugPage.qml", files: "FilesPage.qml",
                       players: "PlayersPage.qml", teams: "TeamsPage.qml", draft: "DraftPage.qml", contracts: "ContractsPage.qml", trades: "TradesPage.qml", freeagents: "FreeAgentsPage.qml", roster: "RosterPage.qml", morale: "MoralePage.qml", lines: "LinesPage.qml", staff: "StaffPage.qml", owner: "OwnerPage.qml", awards: "AwardsPage.qml", league: "LeaguePage.qml", expansion: "ExpansionPage.qml", rules: "RulesPage.qml", calendar: "CalendarPage.qml", talks: "TalksPage.qml", review: "ReviewPage.qml",
                       saves: "SavesPage.qml", picker: "PickerPage.qml" })[win.page] : ""
        }

        // -------------------------------------------------------- key hints
        Row {
            visible: !win.full; x: 65; y: 982 + win.extra; spacing: 30
            Repeater {
                model: win.page === "players" ? [["ENTER", "Edit"], ["↑ ↓", "Change rating"], ["ESC", "Back"], ["CTRL+S", "Apply"], ["/", "Search"], ["TAB", "Next field"]]
                     : win.page === "picker" ? [["ENTER", "Open"], ["↑ ↓", "Choose"]].concat(App.header.ready ? [["ESC", "Stay on " + App.header.slot]] : [])
                     : win.page === "tuning" ? [["TAB", "Next"], ["CTRL+S", "Save preset"], ["/", "Search"]]
                     : win.mus ? [["TAB", "Next"], ["ENTER", "Choose"]].concat(win.page === "soundtrack" ? [] : [["/", "Search"]])
                     : win.mods ? [["TAB", "Next"], ["ENTER", "Switch"], ["CTRL+R", "Refresh"]]
                     : win.bp ? [["ESC", "Back"], ["CTRL+1…9", "Screens"], ["CTRL+R", "Refresh"], ["CTRL+SHIFT+B", "Franchise"]]
                     : !win.fr ? [["ESC", "Back"], ["CTRL+S", "Save roster"], ["/", "Search"], ["CTRL+1…2", "Screens"], ["CTRL+SHIFT+R", "Franchise"]]
                     : [["ESC", "Back"], ["CTRL+S", "Apply"], ["/", "Search"], ["CTRL+0…9", "Screens"], ["TAB", "Next field"]]
                Row {
                    required property var modelData
                    spacing: 8
                    Rectangle {
                        width: kt.implicitWidth + 16; height: 26; radius: 13; color: "#E6FFFFFF"
                        Text { id: kt; anchors.centerIn: parent; text: modelData[0]; color: "#111"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 14 }
                    }
                    Text { anchors.verticalCenter: parent.verticalCenter; text: modelData[1]; color: "white"; font.family: "Noto Sans"; font.pixelSize: 16 }
                }
            }
        }
        // -------------------------------------------------------- toasts
        Column {
            id: toasts
            objectName: "overlay"
            anchors.right: parent.right; anchors.rightMargin: 34; y: win.stageH - 24 - height; spacing: 8; width: 760
            function add(text, kind) { toastModel.append({ text: text, kind: kind }); if (toastModel.count > 4) toastModel.remove(0) }
            ListModel { id: toastModel }
            Repeater {
                model: toastModel
                Rectangle {
                    required property string text
                    required property string kind
                    required property int index
                    width: 760; height: tt.implicitHeight + 22; radius: 4; color: "#F2141216"
                    border.color: kind === "error" ? "#FF5A5A" : kind === "warn" ? "#FFB547" : kind === "ok" ? "#3DDC5A" : "#40FFFFFF"
                    Rectangle { width: 5; height: parent.height; radius: 2; color: parent.border.color }
                    Txt { id: tt; x: 18; y: 11; width: 720; wrapMode: Text.Wrap; text: parent.text.toUpperCase().replace(/BEAGM(\d+)/g, "BeAGM$1").replace(/ROSTERCUSTOM(\d+)/g, "RosterCustom$1"); font.pixelSize: 17; font.weight: Font.DemiBold }
                    Timer { running: true; interval: kind === "error" ? 12000 : kind === "info" ? 3500 : 7000; onTriggered: toastModel.remove(index) }
                    MouseArea { anchors.fill: parent; onClicked: toastModel.remove(index) }
                }
            }
        }

        TopBar { id: topBar; objectName: "topBar" }

        // -------------------------------------------------------- loading
        Rectangle {
            objectName: "overlay"
            anchors.fill: parent; color: "#99000000"; visible: App.loading.on
            Column {
                anchors.centerIn: parent; spacing: 12
                Big { anchors.horizontalCenter: parent.horizontalCenter; text: "LOADING"; font.pixelSize: 44 }
                Small { anchors.horizontalCenter: parent.horizontalCenter; text: App.loading.text; font.pixelSize: 18 }
            }
            MouseArea { anchors.fill: parent }
        }

        ReportDialog { anchors.fill: parent }
        EventCard { anchors.fill: parent; visible: win.fr && !!Events.info.show && win.page !== "picker" }
        IdentityDialog { anchors.fill: parent; visible: win.fr && win.identityRec >= 0 }
        ApplyDialog { anchors.fill: parent; visible: App.applyInfo.state !== undefined && App.applyInfo.state !== "idle" }
        TxDialog { anchors.fill: parent; visible: App.txInfo.state !== undefined && App.txInfo.state !== "idle" }

        // -------------------------------------------------------- confirm (restore, save over)
        Rectangle {
            id: confirm
            objectName: "overlay"
            property string title
            property string text
            property string yes
            property var then                                 // what the button does
            anchors.fill: parent; color: "#B8000000"; visible: false
            MouseArea { anchors.fill: parent }
            Panel {
                x: 460; y: (win.stageH - 380) / 2; width: 1000; height: 380; color: "#F2141216"; border.color: "#40FFFFFF"
                Big { x: 40; y: 34; text: confirm.title; font.pixelSize: 34 }
                Txt { x: 40; y: 100; width: 920; wrapMode: Text.Wrap; text: confirm.text; font.pixelSize: 21; font.weight: Font.DemiBold; color: "#D6D6DC" }
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 40; y: 300; spacing: 12
                    Chip { text: "CANCEL"; onClicked: confirm.visible = false }
                    Chip { objectName: "confirmYes"; text: confirm.yes + "  ⟶"; primary: true; onClicked: { confirm.visible = false; confirm.then() } }
                }
            }
        }
    }

    function ask(title, text, yes, then) { confirm.title = title; confirm.text = text; confirm.yes = yes; confirm.then = then; confirm.visible = true }
    function askRestore(slot, path, text) { ask("RESTORE THIS BACKUP?", text, "RESTORE", function() { App.restoreCopy(slot, path) }) }
    function askOver(i, then) { ask("SAVE OVER " + i.over + "?", (i.overName && i.overName !== i.over ? i.overName + "\n" : "") + "A BACKUP IS MADE FIRST  ·  ROSTERS > SAVE PUTS IT BACK", "SAVE OVER", then) }

    FileDialog {
        id: csvDialog
        title: "Import edited CSV files"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["CSV files (*.csv)", "All files (*)"]
        onAccepted: App.importCsv(selectedFiles)
    }
    function importCsv() { csvDialog.currentFolder = App.csvFolderUrl(); csvDialog.open() }
}
