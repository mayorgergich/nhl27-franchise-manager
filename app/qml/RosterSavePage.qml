import QtQuick
import QtQuick.Dialogs
import Nhl27

// Roster Manager save: the pending edits of the open roster, and saving them under a name: as a new custom roster (the next
// free RosterCustom<n>) or over the open one (asked, backed up, can be put back). Refused while the game runs.
Item {
    id: rs
    readonly property var i: Rosters.info || ({})
    readonly property real ex: win.extra

    Panel {
        id: chP
        x: 96; y: 200; width: 1100; height: 760 + rs.ex
        Hdr { x: 24; y: 22; text: "PENDING EDITS · " + (rs.i.editedPlayers || 0) + " PLAYER" + (rs.i.editedPlayers === 1 ? "" : "S") + " · " + (rs.i.editedFields || 0) + " FIELD" + (rs.i.editedFields === 1 ? "" : "S") + (rs.i.editedTeams ? " · " + rs.i.editedTeams + " TEAM" + (rs.i.editedTeams === 1 ? "" : "S") : "") }
        Chip { anchors.right: parent.right; anchors.rightMargin: 20; y: 12; visible: !!rs.i.pending; text: "DISCARD ALL"; height: 32; fontSize: 15; onClicked: Rosters.discard() }
        Small { x: 24; y: 48; width: parent.width - 48; elide: Text.ElideRight; font.pixelSize: 12; text: rs.i.ready ? "ON TOP OF " + rs.i.title : "NO ROSTER OPEN" }
        Txt { x: 24; y: 92; visible: !rs.i.pending; text: "NOTHING EDITED YET"; color: "#B9B9C0"; font.pixelSize: 19 }
        ListView {
            id: chL
            x: 0; y: 74; width: parent.width; height: parent.height - 84; clip: true
            model: Rosters.changes
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: cr
                required property var modelData
                width: chL.width; height: ct.implicitHeight + 46
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#18FFFFFF" }
                Txt { x: 24; y: 8; width: 520; elide: Text.ElideRight; text: cr.modelData.name; font.pixelSize: 21 }
                Logo { visible: !!cr.modelData.logo; x: 556; y: 8; size: 26; letters: false; source: cr.modelData.logo || "" }
                Small { x: 590; y: 13; width: 350; elide: Text.ElideRight; text: cr.modelData.team; font.pixelSize: 14 }
                Txt { anchors.right: parent.right; anchors.rightMargin: 24; y: 8; text: cr.modelData.ovr ? "OVR " + cr.modelData.ovr : ""; font.pixelSize: 19 }
                Txt { id: ct; x: 24; y: 38; width: parent.width - 48; wrapMode: Text.WordWrap; text: cr.modelData.text; color: "#C9C9D0"; font.weight: Font.DemiBold; font.pixelSize: 15 }
                Rectangle { z: -1; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; radius: 3; color: crma.containsMouse ? "#14FFFFFF" : "transparent" }
                MouseArea { id: crma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (cr.modelData.row !== undefined) { TeamEdit.select(cr.modelData.row); win.go("rteams") } else { Rosters.select(cr.modelData.pid); win.go("rplayers") } }
                Chip { anchors.right: parent.right; anchors.rightMargin: 120; y: 6; visible: cr.modelData.op !== undefined; text: "REMOVE"; height: 28; fontSize: 13
                       onClicked: Rosters.removeOp(cr.modelData.op) }
            }
        }
    }

    Panel {
        id: svP
        x: 1216; y: 200; width: 680; height: 760 + rs.ex
        Hdr { x: 24; y: 22; text: "SAVE THE ROSTER" }
        Column {
            x: 24; y: 56; width: parent.width - 48; spacing: 14
            Row { spacing: 8
                  Small { anchors.verticalCenter: parent.verticalCenter; text: "NAME" + (rs.i.targetGame ? "  ·  A NEW ONE IS: " + rs.i.targetGame : ""); color: "#8D95A6"; font.pixelSize: 13 }
                  Info { anchors.verticalCenter: parent.verticalCenter
                         tip: "SAVE NEW ROSTER" + (rs.i.target ? " (" + rs.i.target + ")" : "") + ": the one you opened and every other save stay as they are.\nSAVE OVER: the one you opened is backed up, then replaced; you can put it back here.\nThe game shows only \"Custom Roster N\"; your name shows here. To play with it, load it in the game." } }
            Rectangle {
                width: parent.width; height: 44; radius: 3
                color: nameIn.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"
                border.color: nameIn.activeFocus ? "white" : "#30FFFFFF"; border.width: nameIn.activeFocus ? 2 : 1
                Txt { x: 12; width: parent.width - 24; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; visible: nameIn.text === ""
                      text: rs.i.defaultName || "Custom Roster"; color: "#80FFFFFF"; font.pixelSize: 20 }
                TextInput {
                    id: nameIn
                    x: 12; width: parent.width - 24; anchors.verticalCenter: parent.verticalCenter; clip: true; maximumLength: 60
                    color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 20
                    selectionColor: "#EDEDED"; selectedTextColor: "#111"
                    text: rs.i.name || ""
                    onTextEdited: Rosters.setName(text)
                }
            }
            Txt { width: parent.width; wrapMode: Text.WordWrap; visible: !rs.i.target; text: "ALL 11 CUSTOM ROSTERS ARE USED" + (rs.i.over ? "" : ": DELETE ONE IN THE GAME"); color: "#FFB547"; font.weight: Font.DemiBold; font.pixelSize: 16 }
            Txt { width: parent.width; wrapMode: Text.WordWrap; visible: !!rs.i.locked; text: "QUIT THE GAME TO SAVE"; color: "#FFB547"; font.weight: Font.DemiBold; font.pixelSize: 16 }
            Row { spacing: 12
                  Chip { objectName: "saveNew"; text: "SAVE NEW ROSTER  ⟶"; primary: !!rs.i.canSave; enabled_: !!rs.i.canSave; width: 230; height: 46; onClicked: Rosters.save() }
                  Chip { objectName: "saveOver"; visible: !!rs.i.over; text: "SAVE OVER " + rs.i.over; enabled_: !!rs.i.canOver; height: 46; onClicked: win.askOver(rs.i, function() { Rosters.saveOver() }) } }
            Chip { objectName: "undoOver"; visible: !!rs.i.canUndo; text: "PUT BACK THE ROSTER FROM BEFORE"; height: 38; fontSize: 16; onClicked: Rosters.undoOver() }
            Txt { width: parent.width; wrapMode: Text.WordWrap; visible: !!rs.i.msg; text: rs.i.msg || ""; color: rs.i.msgOk ? "#3DDC5A" : "#FF8A8A"; font.weight: Font.DemiBold; font.pixelSize: 16 }
        }
        Column {                                 // the headshots: into the game after saving
            readonly property var h: Heads.info || ({})
            readonly property var m: h["import"] || ({})
            id: hs; visible: !!h.any || !!rs.i.ready; x: 24; y: Math.min(420, csv.y - height - 18); width: parent.width - 48; spacing: 10
            Row { spacing: 8
                  Small { anchors.verticalCenter: parent.verticalCenter; text: "PICTURES"; color: "#8D95A6"; font.pixelSize: 13 }
                  Info { anchors.verticalCenter: parent.verticalCenter
                         tip: "IMPORT PHOTOS takes every picture of a folder (PNG, JPG, WebP) and gives it to the player it is called after: First Last.png. Two players with the same name? Put the player's ID behind it: First Last 12345.png.\n\nThey are pending edits: save the roster to keep them. Change one by clicking the picture on the player's card." } }
            Txt { objectName: "headsText"; visible: !!hs.h.any; width: parent.width; wrapMode: Text.WordWrap; font.weight: Font.DemiBold; font.pixelSize: 16
                  text: hs.h.working || (hs.h.inGame ? (hs.h.choose ? "CHOOSE THIS GAME IN FACEOFF:  " + hs.h.choose : "IN THE GAME · START IT FROM NHL 27 MANAGER") : hs.h.error || "NOT IN THE GAME YET")
                  color: hs.h.working ? "#C6CCD8" : hs.h.inGame && !hs.h.choose ? "#3DDC5A" : "#FFB547" }
            Row { spacing: 10
                  Chip { objectName: "headsToGame"; visible: !!hs.h.wait; text: "PUT THEM IN THE GAME"; height: 38; fontSize: 16; enabled_: !rs.i.locked; onClicked: Heads.toGame() }
                  Chip { objectName: "headsImport"; text: "IMPORT PHOTOS"; height: 38; fontSize: 16; enabled_: !!hs.h.can && !!rs.i.ready; onClicked: photoFolder.open() }
                  Chip { visible: !!hs.h.any; text: "SHOW FILES"; height: 38; fontSize: 16; onClicked: App.openFolder(hs.h.all) } }
            Row { spacing: 8; visible: !!hs.m.busy || !!hs.m.msg
                  Txt { objectName: "headsImported"; text: hs.m.busy || hs.m.msg || ""; color: hs.m.busy ? "#C6CCD8" : hs.m.ok ? "#3DDC5A" : "#FF8A8A"; font.weight: Font.DemiBold; font.pixelSize: 16 }
                  Info { anchors.verticalCenter: parent.verticalCenter; visible: !!hs.m.left; tip: "Left out:\n" + (hs.m.left || "") } }
            FolderDialog { id: photoFolder; title: "Choose the folder with the photos"; onAccepted: Heads.importFolder(selectedFolder.toString()) }
        }
        RosterCsv { id: csv; x: 24; y: parent.height - height - 24; width: parent.width - 48; most: hs.visible ? Math.max(80, 275 - hs.height) : 200 }
    }
}
