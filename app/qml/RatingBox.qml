import QtQuick
import Nhl27
// one editable rating on the player card: type a value, Up/Down = 1, PgUp/PgDn = 5, mouse wheel, right click = revert
Rectangle {
    id: box
    property string code
    property int value: 0
    property int delta: 0
    property bool locked: false
    property string shown: ""        // GAME VIEW: the scouts' value, shown read-only instead of the true one
    property var target: App          // the franchise backend, or the Roster Manager (Rosters)
    width: 46; height: 26; radius: 3
    opacity: locked && shown === "" ? 0.55 : 1
    color: delta > 0 ? "#2A3DDC5A" : delta < 0 ? "#2AFF5A5A" : (ma.containsMouse ? "#24FFFFFF" : "#14FFFFFF")
    border.color: input.activeFocus ? "white" : delta > 0 ? "#3DDC5A" : delta < 0 ? "#FF5A5A" : "#28FFFFFF"
    border.width: input.activeFocus ? 2 : 1
    function edit() { input.forceActiveFocus() }
    function commit() {
        if (box.shown !== "") return
        var v = parseInt(input.text)
        if (!isNaN(v) && v !== box.value) box.target.setRating(box.code, Math.max(0, Math.min(99, v)))
        input.text = Qt.binding(function() { return box.shown !== "" ? box.shown : String(box.value) })
    }
    TextInput {
        id: input
        anchors.fill: parent; horizontalAlignment: TextInput.AlignHCenter; verticalAlignment: TextInput.AlignVCenter
        text: box.shown !== "" ? box.shown : String(box.value); color: "white"; selectionColor: "#EDEDED"; selectedTextColor: "#111"
        font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 18
        validator: IntValidator { bottom: 0; top: 99 }
        maximumLength: 2
        readOnly: box.locked || box.shown !== ""
        activeFocusOnTab: !box.locked && box.shown === ""
        onActiveFocusChanged: if (activeFocus) selectAll(); else box.commit()
        onAccepted: { box.commit(); selectAll() }
        Keys.onUpPressed: if (!box.locked && box.shown === "") { box.commit(); box.target.bumpRating(box.code, 1); selectAll() }
        Keys.onDownPressed: if (!box.locked && box.shown === "") { box.commit(); box.target.bumpRating(box.code, -1); selectAll() }
        Keys.onShortcutOverride: function(ev) {      // a typed number first, then "Esc = back"
            ev.accepted = ev.key === Qt.Key_Escape && box.shown === "" && input.text !== String(box.value) }
        Keys.onPressed: function(ev) {
            if (box.shown !== "") return
            if (ev.text === "/") { box.commit(); win.openSearch(); ev.accepted = true }      // a text field keeps "/" from the window's shortcut
            else if (ev.key === Qt.Key_PageUp) { box.commit(); box.target.bumpRating(box.code, 5); ev.accepted = true }
            else if (ev.key === Qt.Key_PageDown) { box.commit(); box.target.bumpRating(box.code, -5); ev.accepted = true }
            else if (ev.key === Qt.Key_Escape && input.text !== String(box.value)) {
                input.text = Qt.binding(function() { return box.shown !== "" ? box.shown : String(box.value) }); selectAll(); ev.accepted = true }
        }
    }
    MouseArea {
        id: ma; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.LeftButton | Qt.RightButton
        cursorShape: box.locked || box.shown !== "" ? Qt.ForbiddenCursor : Qt.IBeamCursor
        onClicked: function(m) { if (box.locked || box.shown !== "") return; if (m.button === Qt.RightButton) box.target.revertRating(box.code); else input.forceActiveFocus() }
        onWheel: function(w) { if (!box.locked && box.shown === "") box.target.bumpRating(box.code, w.angleDelta.y > 0 ? 1 : -1) }
    }
}
