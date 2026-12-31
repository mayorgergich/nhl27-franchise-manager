import QtQuick
import Nhl27

// Event card: opens over the page once per event when the save's date is near the trade deadline,
// the entry draft or free agency (the game's own task dates), with the numbers that matter for it and a link to the
// event's page. Esc closes, Enter opens the page; the header chip opens it again.
Rectangle {
    id: ec
    objectName: "overlay"                         // the layout check treats it as a modal layer
    readonly property var e: Events.info || ({})
    color: "#B8000000"
    focus: visible
    onVisibleChanged: if (visible) forceActiveFocus()
    MouseArea { anchors.fill: parent; onClicked: Events.close() }
    Keys.onEscapePressed: Events.close()
    Keys.onReturnPressed: Events.openPage()
    Keys.onEnterPressed: Events.openPage()

    Panel {
        x: 410; y: 220 + win.extra / 2; width: 1100; height: 640; color: "#F2141216"; border.color: "#40FFFFFF"
        MouseArea { anchors.fill: parent }           // clicks on the card don't close it
        Text {
            x: 40; y: 30; color: "white"; text: ec.e.title || ""
            font.family: "Archivo"; font.variableAxes: ({ "wdth": 125, "wght": 900 }); font.pixelSize: 40
        }
        Row {
            x: 40; y: 86; spacing: 12
            Txt { anchors.verticalCenter: parent.verticalCenter; text: (ec.e.date || "") + "  ·  " + (ec.e.when || "")
                  color: App.header.accent; font.pixelSize: 22; font.weight: Font.ExtraBold }
            Tag { anchors.verticalCenter: parent.verticalCenter; text: "GAME DATE"; tint: "#3DDC5A"
                  tip: "The date of the game's own task in the save." }
        }
        // ---- the numbers
        Row {
            x: 40; y: 136; spacing: 16
            Repeater {
                model: ec.e.tiles || []
                Rectangle {
                    required property var modelData
                    width: 242; height: 82; radius: 4; color: "#14FFFFFF"
                    Small { x: 16; y: 12; text: modelData.label; font.pixelSize: 13 }
                    Txt { x: 16; y: 36; width: 214; elide: Text.ElideRight; text: modelData.value; font.pixelSize: 24
                          font.weight: Font.ExtraBold; color: modelData.neg ? "#FF5A5A" : "white" }
                }
            }
        }
        // ---- players / picks
        Hdr { x: 40; y: 244; text: ec.e.rowsTitle || ""; visible: (ec.e.rows || []).length > 0 }
        Txt { x: 40; y: 244; visible: (ec.e.rows || []).length === 0 && !!ec.e.rowsTitle; text: "NONE"; color: "#B9B9C0"; font.pixelSize: 19 }
        Column {
            x: 40; y: 290; width: 1020; spacing: 2
            Repeater {
                model: ec.e.rows || []
                Item {
                    id: er
                    required property var modelData
                    width: 1020; height: 30
                    Txt { anchors.verticalCenter: parent.verticalCenter; width: 380; elide: Text.ElideRight
                          text: er.modelData.name; font.pixelSize: 18; font.weight: Font.DemiBold }
                    Txt { x: 400; anchors.verticalCenter: parent.verticalCenter; text: er.modelData.pos; font.pixelSize: 16; color: "#B9B9C0" }
                    Txt { x: 460; anchors.verticalCenter: parent.verticalCenter; text: er.modelData.age; font.pixelSize: 16 }
                    Txt { x: 520; anchors.verticalCenter: parent.verticalCenter; text: er.modelData.ovr; font.pixelSize: 16; font.weight: Font.ExtraBold }
                    Tag { x: 580; anchors.verticalCenter: parent.verticalCenter; text: er.modelData.tag
                          tint: er.modelData.tag === "UFA" ? "#FFB547" : "#B9B9C0" }
                    Txt { x: 700; anchors.verticalCenter: parent.verticalCenter; width: 320; elide: Text.ElideRight
                          text: er.modelData.right; font.pixelSize: 16; color: "#B9B9C0" }
                }
            }
        }
        // ---- actions
        Row {
            anchors.right: parent.right; anchors.rightMargin: 40; anchors.bottom: parent.bottom; anchors.bottomMargin: 30; spacing: 12
            Chip { text: "CLOSE"; onClicked: Events.close() }
            Chip { text: "OPEN " + (ec.e.pageName || ""); primary: true; onClicked: Events.openPage() }
        }
    }
}
