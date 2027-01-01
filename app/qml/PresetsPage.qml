import QtQuick
import QtQuick.Dialogs
import Nhl27

// MODS mode: gameplay presets on / off, and NHL 27 started with them in Faceoff. Data only; the
// explanations are in the tooltips.
Item {
    id: pp
    readonly property var i: Presets.info || ({})
    readonly property real ex: win.extra
    readonly property var im: Presets.importInfo || ({})
    component Switch: Rectangle {
        id: sw
        property bool on: false
        property bool can: true
        signal clicked()
        width: 64; height: 32; radius: 16; opacity: can ? 1 : 0.35
        color: on ? "#3DDC7A" : "#2A303D"; border.color: activeFocus ? "white" : on ? "#3DDC7A" : "#4A5366"; border.width: activeFocus ? 2 : 1
        activeFocusOnTab: can
        Keys.onReturnPressed: if (can) clicked()
        Keys.onSpacePressed: if (can) clicked()
        Rectangle { x: sw.on ? 35 : 4; anchors.verticalCenter: parent.verticalCenter; width: 24; height: 24; radius: 12; color: sw.on ? "#0A2014" : "#A9B0BF" }
        MouseArea { anchors.fill: parent; enabled: sw.can; cursorShape: Qt.PointingHandCursor; onClicked: sw.clicked() }
    }

    Panel {
        x: 96; y: 200; width: 1080; height: 760 + pp.ex
        Row { x: 24; y: 22; spacing: 8
              Hdr { text: "GAMEPLAY PRESETS · " + Presets.rows.length }
              Info { anchors.verticalCenter: parent.verticalCenter
                     tip: "Changes count from the next start with the button on the right. Your game files are never changed. Your presets are kept in " + (pp.i.folder || "") } }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 20; y: 12; spacing: 10
            Chip { objectName: "newPreset"; height: 36; fontSize: 16; text: "NEW PRESET"; onClicked: { Tuning.new(); win.go("tuning") } }
            Chip { objectName: "importFile"; height: 36; fontSize: 16; text: "IMPORT PRESET"; enabled_: pp.im.state !== "reading"; onClicked: fileDialog.open() }
            Chip { objectName: "importTuned"; height: 36; fontSize: 16
                   text: pp.im.state === "reading" ? "READING…" : "IMPORT TUNED GAME"; enabled_: pp.im.state !== "reading"; onClicked: tunedDialog.open() }
        }
        ListView {
            id: list
            y: 64; width: parent.width; height: parent.height - 76; clip: true; model: Presets.rows; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: row
                required property var modelData
                readonly property string note: modelData.error || modelData.conflict
                width: list.width; height: vals.y + vals.height + (note ? 34 : 0) + 22
                Rectangle { anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12; anchors.topMargin: 4; anchors.bottomMargin: 4; radius: 4
                            color: row.modelData.on ? "#1EFFFFFF" : "#0CFFFFFF"; border.color: row.note ? "#FF5A5A" : row.modelData.on ? "#603DDC7A" : "transparent" }
                Switch { objectName: "switch-" + row.modelData.key; x: 32; y: 24; on: row.modelData.on; can: row.modelData.on || !row.modelData.error; onClicked: Presets.toggle(row.modelData.key) }
                Row { x: 120; y: 18; spacing: 10
                      Txt { text: row.modelData.name; font.pixelSize: 28; width: Math.min(implicitWidth, 470); elide: Text.ElideRight; color: row.modelData.error ? "#8D95A6" : "white" }
                      Info { visible: row.modelData.tip !== ""; anchors.verticalCenter: parent.verticalCenter; tip: row.modelData.tip }
                      Tag { visible: row.modelData.mine; anchors.verticalCenter: parent.verticalCenter; text: "MINE"; tint: "#8D95A6"; tip: "From your presets folder" }
                      Tag { visible: row.modelData.tested; anchors.verticalCenter: parent.verticalCenter; text: "TESTED"; tint: "#3DDC7A"; tip: "Its author says it was tried in the game" } }
                Small { visible: row.modelData.about !== ""; x: 120; y: 54; width: 560; elide: Text.ElideRight; text: row.modelData.about; font.pixelSize: 15 }
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 30; y: 20; spacing: 8
                    Chip { visible: row.modelData.readable; objectName: "edit-" + row.modelData.key; height: 30; fontSize: 14; text: row.modelData.mine ? "EDIT" : "COPY"
                           onClicked: { Tuning.edit(row.modelData.key); win.go("tuning") } }
                    Chip { visible: row.modelData.readable; objectName: "export-" + row.modelData.key; height: 30; fontSize: 14; text: "EXPORT"
                           onClicked: { exportDialog.key = row.modelData.key; exportDialog.selectedFile = Presets.exportUrl(row.modelData.key); exportDialog.open() } }
                    Chip { visible: row.modelData.mine; objectName: "remove-" + row.modelData.key; height: 30; fontSize: 14; text: "REMOVE"; onClicked: Presets.remove(row.modelData.key) }
                }
                Flow {
                    id: vals
                    x: 120; y: row.modelData.about !== "" ? 82 : 60; width: parent.width - 160; spacing: 10
                    Repeater {
                        model: row.modelData.values.slice(0, 12)
                        Rectangle {
                            id: v
                            required property var modelData
                            width: vr.width + 24; height: 34; radius: 3; color: "#171B24"; border.color: "#2B3240"
                            Row { id: vr; x: 12; anchors.verticalCenter: parent.verticalCenter; spacing: 8
                                  Txt { text: v.modelData.label; font.pixelSize: 16; color: "#A9B0BF"; font.weight: Font.DemiBold }
                                  Txt { visible: v.modelData.was !== ""; text: v.modelData.was + "  →"; font.pixelSize: 17; color: "#8D95A6" }
                                  Txt { text: v.modelData.to; font.pixelSize: 17; color: "white" } }
                            MouseArea { id: vma; anchors.fill: parent; hoverEnabled: true }
                            Tip { visible: vma.containsMouse; text: v.modelData.tip }
                        }
                    }
                }
                Small { visible: row.modelData.values.length > 12; anchors.right: parent.right; anchors.rightMargin: 30; y: 60; text: "+ " + (row.modelData.values.length - 12) + " MORE VALUES"; font.pixelSize: 15 }
                Txt { visible: row.note !== ""; x: 120; y: vals.y + vals.height + 8; width: parent.width - 160; elide: Text.ElideRight; text: row.note; font.pixelSize: 16; color: "#FF8A8A" }
            }
        }
    }

    Panel {
        x: 1196; y: 200; width: 700; height: 760 + pp.ex
        Hdr { x: 24; y: 22; text: "START" }
        Column {
            x: 24; y: 62; width: parent.width - 48; spacing: 20
            Rectangle {
                id: go
                objectName: "startGame"
                width: parent.width; height: 92; radius: 4; opacity: pp.i.canStart ? 1 : 0.45
                color: pp.i.canStart ? (gma.containsMouse ? "white" : "#EDEDED") : "#2A303D"; border.color: activeFocus ? App.header.accent : "transparent"; border.width: 3
                activeFocusOnTab: !!pp.i.canStart
                Keys.onReturnPressed: Presets.start()
                Keys.onSpacePressed: Presets.start()
                Big { anchors.centerIn: parent; text: "START NHL 27"; font.pixelSize: 34; color: pp.i.canStart ? "#111" : "white" }
                MouseArea { id: gma; anchors.fill: parent; hoverEnabled: true; enabled: !!pp.i.canStart; cursorShape: Qt.PointingHandCursor; onClicked: Presets.start() }
            }
            Row { spacing: 10
                Rectangle { width: 10; height: 10; radius: 5; anchors.verticalCenter: parent.verticalCenter; color: pp.i.bad ? "#FF5A5A" : pp.i.canStart ? "#3DDC7A" : "#FFB547" }
                Txt { text: pp.i.text || ""; width: Math.min(implicitWidth, 480); elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; color: pp.i.bad ? "#FF8A8A" : pp.i.canStart ? "#3DDC7A" : "#FFB547" }
                Chip { objectName: "cancelPlay"; visible: !!pp.i.waiting; height: 30; fontSize: 14; text: "CANCEL"; onClicked: Presets.cancel() } }
            Txt { visible: !!pp.i.error; width: parent.width; wrapMode: Text.Wrap; text: pp.i.error || ""; font.pixelSize: 18; color: "#FF8A8A" }
            Rectangle { width: parent.width; height: 1; color: "#2B3240" }
            Item { width: parent.width; height: 34
                   Row { spacing: 10; anchors.verticalCenter: parent.verticalCenter
                         Txt { text: "MUSIC MANAGER"; font.pixelSize: 22 }
                         Info { anchors.verticalCenter: parent.verticalCenter; tip: "For the NHL 27 Music Manager: when it is open, its music is loaded together with the presets. Faceoff takes only one patch file, so this app makes one out of both." } }
                   Switch { objectName: "switch-music"; anchors.right: parent.right; on: !!pp.i.music; onClicked: Presets.toggleMusic() } }
            Item { width: parent.width; height: 34
                   Row { spacing: 10; anchors.verticalCenter: parent.verticalCenter
                         Txt { text: "PLAY"; font.pixelSize: 22 }
                         Info { anchors.verticalCenter: parent.verticalCenter; tip: (pp.i.windows ? "Opens Faceoff. Press PLAY there and keep this window open until the game runs. " : "Starts the game with Faceoff's own settings. ") + "Presets are for offline play only. For online play start the game in Faceoff without this button." } }
                   Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: "OFFLINE"; color: "#A9B0BF" } }
            Item { width: parent.width; height: 34
                   Row { spacing: 10; anchors.verticalCenter: parent.verticalCenter
                         Txt { text: "FACEOFF"; font.pixelSize: 22 }
                         Info { visible: !!pp.i.faceoff; anchors.verticalCenter: parent.verticalCenter; tip: pp.i.faceoff || "" } }
                   Chip { objectName: "findFaceoff"; anchors.right: parent.right; height: 34; fontSize: 15; text: pp.i.faceoff ? "CHANGE" : "CHOOSE FOLDER"; primary: !pp.i.faceoff; onClicked: faceoffDialog.open() } }
            Item { width: parent.width; height: Math.max(34, onl.implicitHeight)
                   Txt { y: 5; text: "PRESETS ON"; font.pixelSize: 22 }
                   Txt { id: onl; y: 6; anchors.right: parent.right; width: 460; horizontalAlignment: Text.AlignRight; wrapMode: Text.Wrap; maximumLineCount: 4; elide: Text.ElideRight
                         text: (pp.i.on || []).length ? pp.i.on.join(", ") : "NONE"; color: (pp.i.on || []).length ? "#3DDC7A" : "#A9B0BF" } }
            Rectangle { visible: act.visible; width: parent.width; height: 1; color: "#2B3240" }
            Column {
                id: act
                visible: !!pp.i.last; width: parent.width; spacing: 10
                Row { spacing: 8
                      Hdr { text: pp.i.running ? "IN THE GAME NOW" : "IN THE LAST GAME" }
                      Info { anchors.verticalCenter: parent.verticalCenter; tip: "What Faceoff's own log says it loaded" } }
                Txt { visible: !pp.i.known; text: "WAITING FOR FACEOFF…"; color: "#FFB547" }
                Txt { visible: !!pp.i.known && (pp.i.active || []).length === 0; text: "NOTHING LOADED"; color: "#FF8A8A" }
                Repeater { model: pp.i.active || []
                           Txt { required property string modelData; width: act.width; elide: Text.ElideRight; text: "✓  " + modelData; color: "#3DDC7A" } }
            }
        }
    }

    // ------------------------------------------------------------ presets are on and Faceoff can go online
    Rectangle {
        objectName: "overlay"
        visible: !!pp.i.ask
        x: 31; width: 1920; height: win.stageH; color: "#B8000000"; z: 5
        onVisibleChanged: if (visible) askCancel.forceActiveFocus()
        MouseArea { anchors.fill: parent; hoverEnabled: true }
        Panel {
            x: 510; width: 900; height: 250; y: (win.stageH - height) / 2; color: "#F2141216"; border.color: "#40FFFFFF"
            Row { x: 40; y: 32; spacing: 12
                  Big { text: "PLAY OFFLINE?"; font.pixelSize: 32 }
                  Info { anchors.verticalCenter: parent.verticalCenter; tip: "There is an online ID in this Faceoff, so it can go online by itself. Presets change how the game plays and must stay out of online play. If the game doesn't start, Faceoff tried to go online with them." } }
            Txt { x: 40; y: 92; width: parent.width - 80; elide: Text.ElideRight; color: "#FFB547"; text: "FACEOFF HAS AN ONLINE ID" }
            Txt { x: 40; y: 122; width: parent.width - 80; elide: Text.ElideRight; color: "#3DDC7A"; text: "PRESETS ON: " + (pp.i.on || []).join(", ") }
            Row {
                anchors.right: parent.right; anchors.rightMargin: 40; y: parent.height - 68; spacing: 12
                Chip { id: askCancel; objectName: "askCancel"; text: "CANCEL"; onClicked: Presets.answer("") }
                Chip { objectName: "askOnline"; text: "OPEN FACEOFF WITHOUT PRESETS"; onClicked: Presets.answer("online") }
                Chip { objectName: "askOffline"; text: "PLAY OFFLINE"; primary: true; onClicked: Presets.answer("offline") }
            }
        }
    }

    FileDialog {
        id: tunedDialog
        title: "Choose the eboot.bin of your tuned copy"
        nameFilters: ["Game program (eboot.bin)", "All files (*)"]
        onAccepted: Presets.importFrom(selectedFile.toString())
    }

    FolderDialog {
        id: faceoffDialog
        title: pp.i.windows ? "Choose the folder with Faceoff.exe" : "Choose the Faceoff folder (with kyty_emulator and nhl27.env)"
        onAccepted: Presets.chooseFaceoff(selectedFolder.toString())
    }
    FileDialog {
        id: fileDialog
        title: "Choose a preset file"
        nameFilters: ["NHL 27 presets (*.nhl27preset)", "All files (*)"]
        onAccepted: Presets.openFile(selectedFile.toString())
    }
    FileDialog {
        id: exportDialog
        property string key: ""
        title: "Save the preset file to share"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "nhl27preset"
        nameFilters: ["NHL 27 presets (*.nhl27preset)"]
        onAccepted: Presets.exportFile(key, selectedFile.toString())
    }

    // ------------------------------------------------------------ what the tuned copy changes
    Rectangle {
        objectName: "overlay"
        visible: pp.im.state === "found" || pp.im.state === "file" || pp.im.state === "error"
        x: 31; width: 1920; height: win.stageH; color: "#B8000000"
        onVisibleChanged: if (visible) { nameIn.text = ""; nameIn.forceActiveFocus() }
        MouseArea { anchors.fill: parent }
        Panel {
            id: dlg
            readonly property bool bad: pp.im.state === "error"
            readonly property bool file: pp.im.state === "file"      // a preset somebody made, not a tuned copy
            x: 410; width: 1100; height: bad ? 250 : 720; y: (win.stageH - height) / 2; color: "#F2141216"; border.color: "#40FFFFFF"
            Big { x: 40; y: 32; width: parent.width - 80; elide: Text.ElideRight; font.pixelSize: 32; text: dlg.bad ? "NOTHING IMPORTED" : dlg.file ? pp.im.name : "NEW PRESET" }
            Row { visible: dlg.file; x: 40; y: 96; spacing: 12
                  Txt { visible: text !== ""; text: pp.im.about || ""; color: "#A9B0BF"; anchors.verticalCenter: parent.verticalCenter }
                  Tag { anchors.verticalCenter: parent.verticalCenter; text: pp.im.tested ? "TESTED" : "NOT TESTED"; tint: pp.im.tested ? "#3DDC7A" : "#FFB547"; tip: pp.im.tested ? "Its author says it was tried in the game" : "Its author has not marked it as tried in the game" }
                  Info { visible: !!pp.im.tip; anchors.verticalCenter: parent.verticalCenter; tip: pp.im.tip || "" } }
            Txt { visible: dlg.bad; x: 40; y: 92; width: parent.width - 80; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; text: pp.im.error || ""; color: "#FF8A8A" }
            Rectangle {
                visible: !dlg.bad && !dlg.file; x: 40; y: 92; width: parent.width - 80; height: 48; radius: 3; color: nameIn.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"
                border.color: nameIn.activeFocus ? "white" : "#30FFFFFF"
                Txt { x: 14; anchors.verticalCenter: parent.verticalCenter; visible: nameIn.text === ""; text: "PRESET NAME"; color: "#80FFFFFF" }
                TextInput { id: nameIn; objectName: "presetName"; x: 14; width: parent.width - 28; anchors.verticalCenter: parent.verticalCenter; clip: true; maximumLength: 60
                            color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 22; selectionColor: "#EDEDED"; selectedTextColor: "#111"
                            onAccepted: if (text.trim() !== "") Presets.saveImport(text) }
            }
            Hdr { visible: !dlg.bad; x: 40; y: 164; text: "CHANGED VALUES · " + (pp.im.rows || []).length }
            ListView {
                id: found
                visible: !dlg.bad; x: 40; y: 194; width: parent.width - 80; height: 380; clip: true; model: pp.im.rows || []; boundsBehavior: Flickable.StopAtBounds
                delegate: Item {
                    id: fr
                    required property var modelData
                    width: found.width; height: 42
                    Rectangle { y: 41; width: parent.width; height: 1; color: "#2B3240" }
                    Txt { y: 9; width: 660; elide: Text.ElideRight; text: fr.modelData.label; color: "#C6CBD6" }
                    Txt { anchors.right: to.left; anchors.rightMargin: 10; y: 9; visible: fr.modelData.was !== ""; text: fr.modelData.was + "  →"; color: "#8D95A6" }
                    Txt { id: to; anchors.right: parent.right; anchors.rightMargin: 12; y: 9; width: 110; horizontalAlignment: Text.AlignRight; text: fr.modelData.to }
                    MouseArea { id: fma; anchors.fill: parent; hoverEnabled: true }
                    Tip { visible: fma.containsMouse; text: fr.modelData.tip }
                }
            }
            Row {
                visible: !dlg.bad && ((pp.im.refused || []).length > 0 || pp.im.other > 0); x: 40; y: 590; spacing: 8
                Txt { color: "#FFB547"; font.pixelSize: 18
                      text: "NOT IMPORTED: " + [(pp.im.refused || []).length ? pp.im.refused.length + " VALUES" : "", pp.im.other ? pp.im.other + " OTHER CHANGES" : ""].filter(x => x !== "").join(", ") }
                Info { anchors.verticalCenter: parent.verticalCenter; tint: "#FFB547"
                       tip: (pp.im.refused || []).slice(0, 12).join("\n") + ((pp.im.refused || []).length && pp.im.other ? "\n" : "") + (pp.im.other ? "Other changes are not default gameplay values (or a minimum or maximum) and are left out." : "") }
            }
            Txt { visible: !dlg.bad && !!pp.im.note; x: 40; y: 626; width: parent.width - 80; elide: Text.ElideRight; text: pp.im.note || ""; color: "#FF8A8A"; font.pixelSize: 18 }
            Row {
                anchors.right: parent.right; anchors.rightMargin: 40; y: dlg.height - 68; spacing: 12
                Chip { objectName: "importCancel"; text: dlg.bad ? "CLOSE" : "CANCEL"; onClicked: Presets.closeImport() }
                Chip { objectName: "fileAdd"; visible: dlg.file; text: "ADD PRESET"; primary: true; enabled_: !pp.im.there; onClicked: Presets.addFile() }
                Chip { objectName: "importSave"; visible: !dlg.bad && !dlg.file; text: "SAVE PRESET"; primary: true; enabled_: nameIn.text.trim() !== ""; onClicked: Presets.saveImport(nameIn.text) }
            }
        }
    }
}
