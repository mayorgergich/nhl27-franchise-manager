import QtQuick
// a jersey's labels, by name; a name without a look here is not shown
Row {
    id: jm
    property var marks: []
    readonly property var looks: ({ HIDDEN: { tint: "#FF9A3C", tip: "In the game, but in no jersey menu" },
                             UNLOCKED: { tint: "#3DDC5A", tip: "In a team's jersey menu with the roster chosen here" } })
    spacing: 4
    Repeater {
        model: (jm.marks || []).filter(m => !!jm.looks[m])
        Rectangle {
            required property string modelData
            width: mt.implicitWidth + 14; height: 20; radius: 3; color: jm.looks[modelData].tint
            Txt { id: mt; anchors.centerIn: parent; text: parent.modelData; font.pixelSize: 14; font.weight: Font.Bold; color: "#111" }
            Hint { anchors.fill: parent; tip: jm.looks[parent.modelData].tip }
        }
    }
}
