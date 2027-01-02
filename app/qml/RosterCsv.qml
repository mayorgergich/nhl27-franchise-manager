import QtQuick
import QtQuick.Dialogs
import Nhl27

// Roster Manager: the open roster to spreadsheet files and back. An import becomes pending edits (the SAVE page lists them).
Column {
    id: rc
    property var i: Rosters.csv || ({})
    property real most: 200                  // the notes' height; longer ones scroll
    spacing: 12
    Row { spacing: 8
          Hdr { text: "SPREADSHEET (CSV)" }
          Info { anchors.verticalCenter: parent.verticalCenter
                 tip: "Export writes every field of every player, skaters and goalies in a file each, with your pending edits. A third file, \"columns\", says what each column takes.\n\nChange cells and import the files again. A changed Team moves the player. For a new player add a row without an ID: First, Last and Pos are enough, or copy a whole row and empty its ID. Empty cells change nothing.\n\nNothing is saved until you save a new roster.\nFolder: " + (rc.i.folder || "") } }
    Row {
        spacing: 10
        Drop { objectName: "csvLeague"; width: Math.min(natural, 330); label: "PLAYERS"; value: rc.i.league || ""; options: rc.i.leagues || []; onPicked: (v) => Rosters.setCsv("league", v) }
        Drop { objectName: "csvOrder"; label: "SORTED BY"; value: rc.i.order || ""; options: rc.i.orders || []; onPicked: (v) => Rosters.setCsv("order", v) }
    }
    Row {
        spacing: 10
        Chip { objectName: "csvExport"; text: "EXPORT CSV"; enabled_: !!rc.i.can; onClicked: Rosters.exportCsv() }
        Chip { objectName: "csvImport"; text: "IMPORT CSV"; enabled_: !!rc.i.can; onClicked: { dlg.currentFolder = rc.i.folderUrl; dlg.open() } }
        Chip { objectName: "csvFolder"; text: "OPEN FOLDER"; visible: !!rc.i.exported; onClicked: App.openFolder(rc.i.folder) }
    }
    Txt { width: parent.width; wrapMode: Text.Wrap; visible: !!rc.i.msg; text: rc.i.msg || ""; color: rc.i.ok ? "#3DDC5A" : "#FF8A8A"; font.weight: Font.DemiBold; font.pixelSize: 16 }
    ListView {
        id: nl
        objectName: "csvNotes"
        width: parent.width; height: Math.min(contentHeight, rc.most); visible: count > 0; clip: true; boundsBehavior: Flickable.StopAtBounds
        model: rc.i.notes || []
        delegate: Txt { required property string modelData; width: nl.width; height: implicitHeight + 6; wrapMode: Text.Wrap; text: modelData; color: "#FFB547"; font.weight: Font.DemiBold; font.pixelSize: 15 }
    }
    FileDialog {
        id: dlg
        title: "Import roster CSV files"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["CSV files (*.csv)", "All files (*)"]
        onAccepted: Rosters.importCsv(selectedFiles)
    }
}
