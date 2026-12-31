import QtQuick
import Nhl27
// a card: title, a small note or link at the right, optional tabs, then the body
Rectangle {
    id: card
    property string title: ""
    property string note: ""
    property bool link: false                 // the note is a link (a chevron, clickable)
    property string tip: ""                   // an (i) beside the title
    property var tabs: []                     // [{key, label, on}]
    default property alias body: bodyItem.data
    readonly property alias bodyHeight: bodyItem.height
    signal linked()
    signal picked(string key)
    radius: 4; clip: true; border.color: "#232936"; border.width: 1
    gradient: Gradient { GradientStop { position: 0; color: "#141821" } GradientStop { position: 1; color: "#0F1218" } }
    Row {
        x: 16; y: 11; spacing: 8; visible: card.title !== ""
        Txt { id: tt; text: card.title; font.pixelSize: 24; width: Math.min(implicitWidth, card.width - 40 - nt.implicitWidth); elide: Text.ElideRight }
        Info { visible: card.tip !== ""; tip: card.tip; anchors.verticalCenter: parent.verticalCenter }
    }
    Txt {
        id: nt
        anchors.right: parent.right; anchors.rightMargin: 16; y: 19; visible: text !== ""
        text: card.note + (card.link ? "  ›" : ""); font.pixelSize: 15; font.weight: Font.DemiBold
        color: nma.containsMouse && card.link ? "white" : "#8D95A6"
        MouseArea { id: nma; anchors.fill: parent; anchors.margins: -8; enabled: card.link; hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor; onClicked: card.linked() }
    }
    Row {
        id: tabRow
        y: 48; x: 1; width: parent.width - 2; height: card.tabs.length > 0 ? 37 : 0; visible: card.tabs.length > 0
        Repeater {
            model: card.tabs
            Item {
                id: tb
                required property var modelData
                required property int index
                width: tabRow.width / Math.max(1, card.tabs.length); height: 37
                Rectangle { anchors.fill: parent; visible: tb.modelData.on
                            gradient: Gradient { GradientStop { position: 0; color: "transparent" }
                                                 GradientStop { position: 1; color: Qt.alpha(App.header.accent, 0.42) } } }
                Rectangle { visible: tb.index > 0; width: 1; height: parent.height; color: "#232936" }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: tb.modelData.on ? 3 : 1
                            color: tb.modelData.on ? App.header.accent : "#232936" }
                Txt { anchors.centerIn: parent; text: tb.modelData.label; font.pixelSize: 16; font.weight: Font.DemiBold
                      color: tb.modelData.on || tma.containsMouse ? "white" : "#8D95A6" }
                MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: card.picked(tb.modelData.key) }
            }
        }
    }
    Item { id: bodyItem; x: 1; width: parent.width - 2; y: card.title === "" ? 1 : 48 + tabRow.height; height: parent.height - y - 1 }
}
