import QtQuick
import ".."
// label + value on one row (data-first)
Item {
    id: kv
    property string label: ""
    property string value: ""
    property color tint: "white"
    property int lw: 130
    width: parent ? parent.width : 400; height: 28
    Small { x: 0; anchors.verticalCenter: parent.verticalCenter; text: kv.label; font.pixelSize: 14; width: kv.lw - 8; elide: Text.ElideRight }
    Txt { x: kv.lw; width: kv.width - kv.lw; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
          text: kv.value; color: kv.tint; font.pixelSize: 19 }
}
