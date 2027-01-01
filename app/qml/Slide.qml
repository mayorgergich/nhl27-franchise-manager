import QtQuick
import Nhl27
// A number that is set by dragging, clicking or with the arrow keys
Item {
    id: s
    property real from: 0
    property real to: 1
    property real step: 1
    property real now: 0
    property var say: v => v
    property real moved: -1                      // while it is dragged
    readonly property real value: moved >= 0 ? moved : now
    signal picked(real v)
    function at(x) { return Math.round((from + (to - from) * Math.max(0, Math.min(1, (x - 8) / 222))) / step) * step }
    onNowChanged: if (!ma.pressed) moved = -1
    width: 300; height: 35; activeFocusOnTab: enabled
    Connections { target: Music; function onLinesChanged() { if (!ma.pressed) s.moved = -1 } function onSelectedChanged() { s.moved = -1 } }
    Keys.onLeftPressed: picked(Math.max(from, now - step))
    Keys.onRightPressed: picked(Math.min(to, now + step))
    Rectangle { x: 8; anchors.verticalCenter: parent.verticalCenter; width: 222; height: 4; radius: 2; color: "#2B3240" }
    Rectangle { x: 8; anchors.verticalCenter: parent.verticalCenter; width: knob.x; height: 4; radius: 2; color: "#EDEDED" }
    Rectangle { id: knob; x: 222 * (s.value - s.from) / (s.to - s.from); anchors.verticalCenter: parent.verticalCenter; width: 16; height: 16; radius: 8; color: "white"; border.color: App.header.accent; border.width: s.activeFocus ? 3 : 0 }
    MouseArea { id: ma; width: 240; height: parent.height; cursorShape: Qt.PointingHandCursor; preventStealing: true
                onPressed: function(e) { s.moved = s.at(e.x) } onPositionChanged: function(e) { if (pressed) s.moved = s.at(e.x) } onReleased: s.picked(s.moved) }
    Txt { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: s.say(s.value); font.pixelSize: 17; color: "#C6CBD6" }
}
