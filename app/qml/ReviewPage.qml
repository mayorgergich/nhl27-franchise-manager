import QtQuick
import Nhl27

Item {
    id: rp
    readonly property var r: App.review
    readonly property real ex: win.extra          // extra stage height on taller windows

    Panel {
        x: 96; y: 200; width: 1100; height: 760 + rp.ex; clip: true
        Hdr { x: 24; y: 22; text: "PENDING CHANGES · " + (rp.r.ratings || 0) + " CHANGE" + (rp.r.ratings === 1 ? "" : "S") + " · " + (rp.r.players || 0) + " PLAYER" + (rp.r.players === 1 ? "" : "S") }
        Txt { id: emptyTxt; x: 24; y: 70; visible: (rp.r.ratings || 0) === 0 && (rp.r.conflicts || []).length === 0; width: 1050; wrapMode: Text.WordWrap
              text: "NOTHING PENDING"
              color: "#B9B9C0"; font.pixelSize: 21 }
        Flickable {
            id: fl
            x: 0; y: 56; width: parent.width; height: parent.height - 66; clip: true
            contentHeight: col.height + 20; boundsBehavior: Flickable.StopAtBounds
            Column {
                id: col
                x: 24; width: 1052; spacing: 14
                Item { visible: emptyTxt.visible && (rp.r.parked || []).length > 0; width: 1; height: emptyTxt.height }
                // ---- parked: pending changes made for another franchise that used this slot name
                Rectangle {
                    visible: (rp.r.parked || []).length > 0
                    width: 1052; height: pkCol.height + 28; radius: 4; color: "#14FFFFFF"; border.color: "#50FFFFFF"
                    Column {
                        id: pkCol; x: 18; y: 14; width: 1016; spacing: 6
                        Txt { width: parent.width; elide: Text.ElideRight; text: "PARKED · ANOTHER FRANCHISE'S EDITS"
                              color: App.header.accent; font.pixelSize: 21; font.weight: Font.ExtraBold }
                        Small { width: parent.width; wrapMode: Text.WordWrap; font.pixelSize: 14
                                text: "NOT APPLIED HERE · THEY RETURN WITH THAT FRANCHISE" }
                        Repeater {
                            model: (rp.r.parked || []).slice(0, 3)
                            Txt { required property var modelData; width: 1016; elide: Text.ElideRight; font.pixelSize: 18; font.weight: Font.DemiBold; color: "#D6D6DC"
                                  text: modelData.text + (modelData.when ? "  ·  PARKED " + modelData.when : "") }
                        }
                        Small { visible: (rp.r.parked || []).length > 3; text: "+" + ((rp.r.parked || []).length - 3) + " MORE"; font.pixelSize: 14 }
                    }
                }
                // ---- conflicts: the game saved since the edits
                Rectangle {
                    visible: (rp.r.conflicts || []).length > 0
                    width: 1052; height: cfCol.height + 28; radius: 4; color: "#22FFB547"; border.color: "#FFB547"
                    Column {
                        id: cfCol; x: 18; y: 14; width: 1016; spacing: 8
                        Row {
                            spacing: 14; width: parent.width
                            Txt { text: "THE GAME SAVED THIS FRANCHISE SINCE YOUR EDITS"; color: "#FFB547"; font.pixelSize: 22; font.weight: Font.ExtraBold }
                        }
                        Small { text: "CHANGED IN-GAME TOO: KEEP YOURS OR TAKE THE GAME'S"; font.pixelSize: 14 }
                        Repeater {
                            model: rp.r.conflicts || []
                            Item {
                                id: cf
                                required property var modelData
                                required property int index
                                width: 1016; height: 44
                                Txt { anchors.verticalCenter: parent.verticalCenter; width: 620; elide: Text.ElideRight; font.pixelSize: 20
                                      text: cf.modelData.kind === "missing" ? cf.modelData.name.toUpperCase() + " · NOT FOUND IN THE SAVE ANY MORE"
                                          : cf.modelData.name.toUpperCase() + " · " + cf.modelData.label.toUpperCase() + ":  WAS " + cf.modelData.from + ",  YOURS " + cf.modelData.to + ",  GAME NOW " + cf.modelData.game }
                                Row {
                                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 10
                                    Chip { visible: cf.modelData.kind !== "missing"; text: "KEEP MINE"; height: 36; fontSize: 16; onClicked: App.resolveConflict(cf.index, true) }
                                    Chip { text: cf.modelData.kind === "missing" ? "DROP IT" : "TAKE THE GAME'S"; height: 36; fontSize: 16; onClicked: App.resolveConflict(cf.index, false) }
                                }
                            }
                        }
                        Row {
                            spacing: 10
                            Chip { text: "KEEP ALL MINE"; height: 36; fontSize: 16; onClicked: App.resolveAll(true) }
                            Chip { text: "TAKE ALL THE GAME'S"; height: 36; fontSize: 16; onClicked: App.resolveAll(false) }
                        }
                    }
                }
                // ---- changes grouped by player
                Repeater {
                    model: rp.r.groups || []
                    Column {
                        id: grp
                        required property var modelData
                        width: 1052; spacing: 4
                        Item {
                            width: 1052; height: 38
                            Row {
                                spacing: 14; anchors.verticalCenter: parent.verticalCenter
                                Txt { text: grp.modelData.name; width: Math.min(implicitWidth, 380); elide: Text.ElideRight; font.pixelSize: 26; font.weight: Font.ExtraBold }
                                Txt { text: [grp.modelData.pos, grp.modelData.type, grp.modelData.abbr].filter(x => x).join(" · "); color: "#B9B9C0"; font.weight: Font.DemiBold; anchors.baseline: parent.children[0].baseline }
                                Txt { text: "OVR " + grp.modelData.ovr + " → " + grp.modelData["new"]; anchors.baseline: parent.children[0].baseline
                                      color: grp.modelData["new"] > grp.modelData.ovr ? "#3DDC5A" : grp.modelData["new"] < grp.modelData.ovr ? "#FF5A5A" : "white" }
                                Delta { value: grp.modelData["new"] - grp.modelData.ovr; anchors.baseline: parent.children[0].baseline }
                            }
                            Row {
                                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; spacing: 10
                                Chip { text: "EDIT"; height: 34; fontSize: 15; onClicked: App.editPlayer(grp.modelData.rec) }
                                Chip { text: "REVERT PLAYER"; height: 34; fontSize: 15; onClicked: App.revertPlayer(grp.modelData.rec) }
                            }
                        }
                        Flow {
                            width: 1052; spacing: 8
                            Repeater {
                                model: grp.modelData.items
                                Rectangle {
                                    id: ch
                                    required property var modelData
                                    width: ct.implicitWidth + 50; height: 32; radius: 3; color: "#14FFFFFF"; border.color: "#28FFFFFF"
                                    Row {
                                        id: ct; x: 12; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                                        Txt { text: ch.modelData.label + "  " + ch.modelData.from + " → " + ch.modelData.to; font.weight: Font.DemiBold; font.pixelSize: 18; color: "#D6D6DC" }
                                        Delta { value: ch.modelData.d; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15 }
                                    }
                                    Text {
                                        anchors.right: parent.right; anchors.rightMargin: 9; anchors.verticalCenter: parent.verticalCenter
                                        text: "✕"; color: xMa.containsMouse ? "white" : "#80FFFFFF"; font.pixelSize: 14
                                        MouseArea { id: xMa; anchors.fill: parent; anchors.margins: -6; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                    onClicked: App.revertChange(grp.modelData.rec, ch.modelData.code) }
                                    }
                                }
                            }
                        }
                        Item { width: 1; height: 6 }
                    }
                }
            }
        }
    }

    Panel {
        x: 1216; y: 200; width: 670; height: 760 + rp.ex
        Hdr { x: 24; y: 22; text: "SAFETY CHECKS" }
        Column {
            x: 24; y: 60; spacing: 12; width: 622
            Repeater {
                model: rp.r.checks || []
                Row {
                    required property var modelData
                    spacing: 12
                    Txt { text: modelData.ok ? "✓" : "!"; color: modelData.ok ? "#3DDC5A" : "#FFB547"; font.pixelSize: 22; width: 18 }
                    Column {
                        Txt { text: modelData.text; font.pixelSize: 21; width: 590; wrapMode: Text.WordWrap; color: modelData.ok ? "white" : "#FFB547"
                              maximumLineCount: 2; elide: Text.ElideRight }
                        Small { visible: modelData.detail !== ""; text: modelData.detail.toUpperCase(); width: 590; wrapMode: Text.WordWrap; font.pixelSize: 13
                                maximumLineCount: 2; elide: Text.ElideRight }
                    }
                }
            }
        }
        Rectangle { x: 24; y: 400 + rp.ex; width: parent.width - 48; height: 1; color: "#30FFFFFF" }
        Hdr { x: 24; y: 414 + rp.ex; text: "EDIT MODE"; font.pixelSize: 13 }
        Row {
            x: 24; y: 436 + rp.ex; spacing: 10
            Chip { text: "KEEP PROGRESS · EDITS LAST"; primary: rp.r.mode === "progression"; height: 36; fontSize: 16; onClicked: App.setEditMode("progression") }
            Chip { text: "THIS SEASON ONLY · FADES BACK"; primary: rp.r.mode === "current"; height: 36; fontSize: 16; onClicked: App.setEditMode("current") }
        }
        // the game recomputes live = season start + f x (projected - season start) + a small modifier as it sims
        Small {
            x: 24; y: 482 + rp.ex; width: parent.width - 48; wrapMode: Text.WordWrap; font.pixelSize: 13
            maximumLineCount: 5; elide: Text.ElideRight
            color: rp.r.mode === "progression" ? "#B9B9C0" : "#FFB547"
            text: rp.r.mode === "progression"
                ? "SETS THE LIVE RATING AND MOVES THE SEASON-START AND PROJECTED RATINGS BY THE SAME AMOUNT. THE GAME RECOMPUTES LIVE RATINGS FROM THOSE TWO, SO THE EDIT SHOULD HOLD THROUGH THE SEASON AND THE SUMMER. NOT SEEN IN-GAME YET, AND HOW THE GAME SETS NEXT SEASON'S PROJECTION IS STILL OPEN."
                : "SETS ONLY THE LIVE AND SEASON-START RATINGS; THE PROJECTION STAYS. THE GAME PULLS LIVE RATINGS TOWARD ITS PROJECTION AS IT SIMS AND CLOSES BIG GAPS IN THE SUMMER, SO THE EDIT FADES (XHEKAJ DEF. AWARENESS 91 WAS 82 AGAIN BY JULY 7). "
                  + (rp.r.lockedCount || 0) + " PLAYERS THE GAME IS PROGRESSING MID-SEASON ARE LOCKED IN THIS MODE."
        }
        Chip { x: 24; y: 590 + rp.ex; text: "APPLY " + (rp.r.ratings || 0) + " CHANGE" + (rp.r.ratings === 1 ? "" : "S") + "  ⟶"; primary: !!rp.r.canApply; enabled_: !!rp.r.canApply; height: 50; fontSize: 21; onClicked: App.prepareApply() }
        Row {
            x: 24; y: 654 + rp.ex; spacing: 12
            Chip { text: "EXPORT CSV"; height: 40; onClicked: App.exportCsv() }
            Chip { text: "IMPORT CSV"; height: 40; onClicked: win.importCsv() }
            Chip { text: "REVERT ALL"; height: 40; enabled_: (rp.r.ratings || 0) > 0; onClicked: App.revertAll() }
        }
        Small { x: 24; y: 704 + rp.ex; width: parent.width - 48; wrapMode: Text.WordWrap; font.pixelSize: 12
                text: "CSV FILES GO TO " + App.csvFolder().toUpperCase() + ". AN IMPORT ADDS CHANGED CELLS TO THESE PENDING CHANGES; NOTHING IS WRITTEN UNTIL YOU APPLY." }
    }
}
