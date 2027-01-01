import QtQuick
// one jersey large: its name, its place in the list, the cut and its labels
Card {
    id: jc
    property var d: ({})
    property var unlocked: ({})
    title: d.name || ""; note: d.count || ""
    JerseyPicture { x: 14; y: 6; width: parent.width - 28; height: Math.min(512, parent.height - (jc.d.club ? 92 : 62)); source: jc.d.big || ""; pixels: 512; visible: !!jc.d.id }
    Txt { x: 16; anchors.bottom: parent.bottom; anchors.bottomMargin: 42; width: parent.width - 32; visible: !!jc.d.club; text: jc.d.club || ""; font.pixelSize: 22; elide: Text.ElideRight }
    Txt { x: 16; anchors.bottom: parent.bottom; anchors.bottomMargin: 16; width: parent.width - 120; elide: Text.ElideRight
          text: [jc.d.league, jc.d.cut].filter(t => !!t).join("  ·  "); font.pixelSize: 18; font.weight: Font.DemiBold; color: "#8D95A6" }
    JerseyMarks { anchors.right: parent.right; anchors.rightMargin: 16; anchors.bottom: parent.bottom; anchors.bottomMargin: 16; marks: jc.unlocked[jc.d.key] ? ["UNLOCKED"] : jc.d.marks }
}
