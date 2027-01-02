import QtQuick
import QtQuick.Controls.Basic
import Nhl27
// REPORT A PROBLEM: the debug log switch, and the whole report to read before it is saved
Rectangle {
    id: rd
    readonly property var i: Report.info || ({})
    objectName: "overlay"
    visible: !!i.shown; color: "#B8000000"
    onVisibleChanged: if (visible) closeIt.forceActiveFocus()
    MouseArea { anchors.fill: parent; hoverEnabled: true; onWheel: (w) => w.accepted = true }
    Panel {
        x: 310; width: 1300; height: 860; y: (parent.height - height) / 2; color: "#F2141216"; border.color: "#40FFFFFF"; border.width: 1
        Row { x: 40; y: 30; spacing: 12
              Big { text: "REPORT A PROBLEM"; font.pixelSize: 32 }
              Info { anchors.verticalCenter: parent.verticalCenter; tip: "The app sends nothing by itself. SAVE AND OPEN GITHUB saves the text on the right as a file and opens GitHub in your browser. You drag the file in there and press Submit.\nGitHub needs a free account, and everybody can read what you send." } }
        Column {
            x: 40; y: 104; width: 300; spacing: 14
            Row { spacing: 14; height: 32
                  Toggle { objectName: "debugLog"; on: !!rd.i.log; onClicked: Report.toggleLog() }
                  Txt { anchors.verticalCenter: parent.verticalCenter; text: "DEBUG LOG"; font.pixelSize: 22 }
                  Info { anchors.verticalCenter: parent.verticalCenter; tip: "Switch it on, do again what went wrong, then come back here.\nIt notes the pages you open, the app's messages and errors, on this PC only. It stays on until you switch it off." } }
            Rectangle { width: 300; height: 1; color: "#394153" }
            Row { spacing: 10; Hdr { text: "IN THE REPORT" }
                  Info { anchors.verticalCenter: parent.verticalCenter; tip: "MUSIC LOG is the newest match log. Switch on MATCH LOG on the MUSIC page to get one." } }
            Repeater {
                model: rd.i.parts || []
                Item {
                    required property var modelData
                    width: 300; height: 36
                    Toggle { id: pt; objectName: "part" + modelData.key; anchors.verticalCenter: parent.verticalCenter; on: modelData.on; onClicked: Report.toggle(modelData.key) }
                    Txt { x: 78; anchors.verticalCenter: parent.verticalCenter; text: modelData.key; font.pixelSize: 20 }
                    Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: modelData.size; font.pixelSize: 15; color: "#8D95A6" }
                }
            }
            Chip { objectName: "deleteLogs"; text: "DELETE THE LOGS"; fontSize: 16; height: 36; onClicked: Report.deleteLogs()
                   Hint { anchors.fill: parent; tip: "The debug logs, the saved errors and old reports. The MUSIC page's own logs stay." } }
        }
        Txt { x: 380; y: 104; text: "THIS IS ALL OF IT"; font.pixelSize: 17; color: "#8D95A6" }
        Row { anchors.right: parent.right; anchors.rightMargin: 40; y: 104; spacing: 10
              Txt { text: "NAMES AND FOLDERS ARE MASKED"; font.pixelSize: 17; color: "#3DDC7A" }
              Info { anchors.verticalCenter: parent.verticalCenter; tip: "Only words that are the app's own stay. All others are shown as <1>, <2> ...: names of people, saves, songs and folders.\nPlease read it through all the same." } }
        Rectangle {
            x: 380; y: 136; width: 880; height: 620; color: "#0A0C11"; border.color: "#232936"; radius: 3
            ScrollView {
                anchors.fill: parent; anchors.margins: 14; clip: true
                TextArea { objectName: "reportText"; readOnly: true; selectByMouse: true; textFormat: TextEdit.PlainText; text: rd.i.text || ""; wrapMode: TextEdit.Wrap; color: "#D5D9E2"
                           font.family: "Barlow Condensed"; font.pixelSize: 17; background: null }
            }
        }
        Txt { x: 40; y: parent.height - 62; width: 560; elide: Text.ElideRight; objectName: "reportSaid"; text: rd.i.said || ""; font.pixelSize: 18; color: rd.i.bad ? "#FF8A8A" : "#3DDC7A" }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 40; y: parent.height - 72; spacing: 12
            Chip { id: closeIt; objectName: "reportClose"; text: "CLOSE"; onClicked: Report.close() }
            Chip { objectName: "reportCopy"; text: "COPY"; enabled_: !!rd.i.can; onClicked: Report.copy() }
            Chip { objectName: "reportSend"; text: "SAVE AND OPEN GITHUB  ⟶"; primary: true; enabled_: !!rd.i.can; onClicked: Report.send() }
        }
    }
}
