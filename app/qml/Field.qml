import QtQuick
// a search field: `typed` on every change, Esc empties it
Rectangle {
    id: f
    property alias input: t
    property alias text: t.text
    property string hint: ""
    signal typed(string text)
    signal entered()
    height: 42; radius: 3
    color: t.activeFocus ? "#33FFFFFF" : "#1AFFFFFF"; border.color: t.activeFocus ? "white" : "#30FFFFFF"; border.width: t.activeFocus ? 2 : 1
    Txt { x: 14; width: parent.width - 28; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; visible: t.text === ""; text: f.hint; color: "#99FFFFFF"; font.pixelSize: 18 }
    TextInput {
        id: t
        x: 14; width: parent.width - 28; anchors.verticalCenter: parent.verticalCenter; clip: true; activeFocusOnTab: true; selectByMouse: true
        color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 19; selectionColor: "#EDEDED"; selectedTextColor: "#111"
        onTextEdited: f.typed(text)
        Keys.onReturnPressed: f.entered()
        Keys.onShortcutOverride: function(e) { e.accepted = e.key === Qt.Key_Slash || e.key === Qt.Key_Escape && text !== "" }      // before "Esc = back"
        Keys.onEscapePressed: { text = ""; f.typed("") }
    }
}
