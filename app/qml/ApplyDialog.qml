import QtQuick
import Nhl27

// "Apply N changes to…": a NEW slot by default (the path proven in-game), or the current save when picked (a verified
// backup is made first). Save in-game, go to the main menu, apply, load the franchise again.
Rectangle {
    id: dlg
    readonly property var a: App.applyInfo
    property int choice: a.newSlot ? 0 : 1
    color: "#B8000000"
    focus: visible
    onVisibleChanged: if (visible) { choice = a.newSlot ? 0 : 1; forceActiveFocus() }
    MouseArea { anchors.fill: parent }
    Keys.onLeftPressed: if (a.state === "choose" && a.newSlot) choice = 0
    Keys.onRightPressed: if (a.state === "choose" && a.inPlaceOk) choice = 1
    Keys.onReturnPressed: go()
    Keys.onEnterPressed: go()
    Keys.onEscapePressed: App.closeApply()
    readonly property bool ready: !a.running || (a.confirmed && a.quiet)
    function go() {
        if (a.state === "choose" && ready) {
            if (choice === 0 && a.newSlot) App.applyChanges("newslot")
            else if (choice === 1 && a.inPlaceOk) App.applyChanges("inplace")
        } else if (a.state === "done" || a.state === "failed") App.closeApply()
    }

    Panel {
        x: 410; y: 250 + win.extra / 2; width: 1100; height: 560; color: "#F2141216"; border.color: "#40FFFFFF"
        Text {
            x: 40; y: 34; color: "white"; font.family: "Archivo"; font.variableAxes: ({ "wdth": 125, "wght": 900 }); font.pixelSize: 36
            text: dlg.a.state === "working" ? "APPLYING…" : dlg.a.state === "done" ? "APPLIED" : dlg.a.state === "failed" ? "NOT APPLIED"
                : "APPLY " + dlg.a.ratings + " CHANGE" + (dlg.a.ratings === 1 ? "" : "S") + " TO…"
        }
        Small {
            x: 40; y: 80; visible: dlg.a.state === "choose"; font.pixelSize: 14
            width: 1020; elide: Text.ElideRight
            color: dlg.a.mode === "progression" ? "#B9B9C0" : "#FFB547"
            text: dlg.a.mode === "progression" ? "EDIT MODE: KEEP PROGRESS · SEASON-START AND PROJECTED RATINGS MOVE WITH YOUR EDITS, SO THEY LAST"
                                               : "EDIT MODE: THIS SEASON ONLY · THE GAME PULLS THESE EDITS BACK TO ITS PROJECTION AS IT SIMS"
        }
        // ---------------------------------------------------- choose
        Row {
            x: 40; y: 110; spacing: 24; visible: dlg.a.state === "choose"
            Repeater {
                model: [
                    { title: "SAVE AS A NEW SLOT", sub: dlg.a.newSlot ? dlg.a.newTitle + "  ·  " + dlg.a.newSlot : "NO FREE SLOT", ok: !!dlg.a.newSlot,
                      lines: dlg.a.newSlot ? ["IN THE GAME'S LIST: " + dlg.a.listNew,
                                              "SAME DATE AND TIME AS " + dlg.a.listCur, dlg.a.listCur + " STAYS UNTOUCHED",
                                              "USES 1 OF YOUR " + dlg.a.free + " FREE SLOTS (BeAGM0-11)"]
                                           : ["ALL 12 FRANCHISE SLOTS ARE IN USE"] },
                    { title: "UPDATE THE CURRENT SAVE", sub: (dlg.a.title || "") + "  ·  " + (dlg.a.slot || ""), ok: !!dlg.a.inPlaceOk,
                      lines: dlg.a.inPlaceOk ? ["A FULL BACKUP OF " + dlg.a.slot + " IS MADE AND VERIFIED FIRST",
                                                "THE NEW FILE IS BUILT, READ BACK, THEN SWAPPED IN",
                                                "THEN LOAD " + dlg.a.listCur + " IN-GAME",
                                                "UNDO ANY TIME: SAVES & BACKUPS → RESTORE"]
                                             : [dlg.a.inPlaceWhy || ""] }]
                Rectangle {
                    id: card
                    required property var modelData
                    required property int index
                    readonly property bool sel: dlg.choice === index
                    width: 498; height: 330; radius: 4
                    opacity: modelData.ok ? 1 : 0.45
                    color: sel ? "#EDEDED" : (cma.containsMouse ? "#24FFFFFF" : "#14FFFFFF"); border.color: sel ? "white" : "#30FFFFFF"
                    Rectangle { visible: card.sel; anchors.bottom: parent.bottom; width: parent.width; height: 4; color: "white" }
                    Txt { x: 26; y: 24; text: card.modelData.title; color: card.sel ? "#111" : "white"; font.pixelSize: 30; font.weight: Font.ExtraBold }
                    Txt { x: 26; y: 64; text: card.modelData.sub; color: card.sel ? App.header.badge : App.header.accent; font.pixelSize: 19 }
                    Column {
                        x: 26; y: 116; spacing: 12
                        Repeater {
                            model: card.modelData.lines
                            Row {
                                required property string modelData
                                spacing: 10
                                Txt { text: "•"; color: card.sel ? "#111" : "white" }
                                Txt { text: modelData; width: 420; wrapMode: Text.WordWrap; color: card.sel ? "#222" : "#D6D6DC"; font.weight: Font.DemiBold; font.pixelSize: 19 }
                            }
                        }
                    }
                    MouseArea { id: cma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: if (card.modelData.ok) dlg.choice = card.index
                                onDoubleClicked: if (card.modelData.ok) { dlg.choice = card.index; dlg.go() } }
                }
            }
        }
        Small { x: 40; y: 470; visible: dlg.a.state === "choose" && !dlg.a.running; font.pixelSize: 13
                text: "← → TO PICK · ENTER TO APPLY" }
        Row {          // NHL 27 runs: the player confirms it sits at its main menu
            x: 40; y: 458; spacing: 12; visible: dlg.a.state === "choose" && !!dlg.a.running
            Chip { text: "AT THE MAIN MENU"; primary: !!dlg.a.confirmed; height: 44
                   onClicked: App.confirmMainMenu(!dlg.a.confirmed) }
            Small { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 14; text: "EXIT WITHOUT SAVING FIRST" }
            Tag { visible: !!dlg.a.confirmed && !dlg.a.quiet; anchors.verticalCenter: parent.verticalCenter
                  text: "SAVE FOLDER BUSY"; tint: "#FFB547"; tip: "THE GAME WROTE ITS SAVE FOLDER IN THE LAST 5 S" }
        }
        // ---------------------------------------------------- working / done / failed
        Column {
            x: 40; y: 120; spacing: 16; visible: dlg.a.state !== "choose"
            Txt { visible: dlg.a.state === "working"; text: dlg.a.step || ""; color: "#B9B9C0"; font.pixelSize: 22 }
            Repeater {
                model: dlg.a.lines || []
                Row {
                    required property string modelData
                    spacing: 12
                    Txt { text: dlg.a.state === "failed" ? "!" : "✓"; color: dlg.a.state === "failed" ? "#FF5A5A" : "#3DDC5A"; font.pixelSize: 24; width: 18 }
                    Txt { text: modelData.toUpperCase().replace(/BEAGM(\d+)/g, "BeAGM$1"); font.pixelSize: 23; width: 980; wrapMode: Text.WordWrap }
                }
            }
            Small { visible: dlg.a.state === "failed"; font.pixelSize: 14; width: 1000; wrapMode: Text.WordWrap
                    text: dlg.a.changed ? "THE GAME SAVED MEANWHILE: THE SAVE WAS RELOADED; CHECK THE CHANGES AND APPLY AGAIN."
                                        : "NOTHING IN THE SAVE FOLDER WAS CHANGED. YOUR CHANGES ARE STILL PENDING." }
        }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 40; y: 470; spacing: 12
            Chip { visible: dlg.a.state === "choose"; text: "CANCEL"; onClicked: App.closeApply() }
            Chip { visible: dlg.a.state === "choose"; text: "APPLY  ⟶"; primary: dlg.ready; enabled_: dlg.ready; onClicked: dlg.go() }
            Chip { visible: dlg.a.state === "done" || dlg.a.state === "failed"; text: "DONE"; primary: true; onClicked: App.closeApply() }
        }
    }
}
