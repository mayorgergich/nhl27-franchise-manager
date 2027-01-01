import QtQuick
import QtQuick.Dialogs
import Nhl27
// MODS mode: finished score clocks. Left the imported ones, right the picked one and START.
Item {
    id: sp
    readonly property var i: Scorebug.info || ({})
    readonly property real y0: 76
    readonly property real ht: height - y0 - 10
    Component.onCompleted: Presets.refresh()

    Card {
        id: list
        x: 10; y: sp.y0; width: 620; height: sp.ht; title: "SCOREBUGS"
        tip: "Score clocks made with another tool: a .swf file or an HMS mod pack (.nhl27mod).\nThe installed game is not changed. Offline only."
        ListView {
            id: lv; objectName: "scorebugList"
            readonly property var lines: sp.i.rows || []
            onLinesChanged: { var y = contentY; model = lines; forceLayout(); contentY = Math.max(0, Math.min(y, contentHeight - height)) }
            x: 10; y: 10; width: parent.width - 20; height: list.bodyHeight - 86; clip: true; boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: ln
                required property var modelData
                width: lv.width; height: 54
                Rectangle { anchors.fill: parent; anchors.bottomMargin: 4; radius: 3; color: ln.modelData.picked ? Qt.alpha(App.header.accent, 0.3) : lma.containsMouse ? "#1F2531" : "#171B24" }
                Rectangle { visible: ln.modelData.picked; width: 4; height: parent.height - 4; color: App.header.accent }
                Txt { id: nm; x: 16; width: parent.width - 32 - (sb.visible ? sb.width + 12 : 0) - (us.visible ? us.width + 12 : 0); y: 14; text: ln.modelData.name; elide: Text.ElideRight; font.pixelSize: 19 }
                Txt { id: sb; visible: text !== ""; anchors.right: us.visible ? us.left : parent.right; anchors.rightMargin: 14; y: 17; text: ln.modelData.sub; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
                Txt { id: us; visible: ln.modelData.on; anchors.right: parent.right; anchors.rightMargin: 14; y: 16; text: "IN USE"; font.pixelSize: 15; color: "#3DDC7A" }
                MouseArea { id: lma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: Scorebug.pick(ln.modelData.key) }
                Hint { anchors.fill: parent; tip: nm.truncated ? ln.modelData.name : "" }
            }
        }
        Chip { objectName: "scorebugImport"; x: 14; y: list.bodyHeight - 58; text: "IMPORT"; primary: (sp.i.rows || []).length < 2; enabled_: !sp.i.busy; onClicked: dialog.open() }
    }
    Card {
        id: one
        x: 640; y: sp.y0; width: 1270; height: sp.ht; title: sp.i.name || " "; note: sp.i.inUse ? "IN USE" : ""
        Column {
            x: 20; y: 18; spacing: 14
            Repeater {
                model: sp.i.facts || []
                Row { required property var modelData; spacing: 12
                      Txt { width: 190; text: modelData.label; font.pixelSize: 17; font.weight: Font.DemiBold; color: "#8D95A6" }
                      Txt { width: 1010; text: modelData.value; elide: Text.ElideMiddle; font.pixelSize: 19 } }
            }
        }
        Row {
            x: 20; y: 210; spacing: 10
            Chip { objectName: "scorebugUse"; text: sp.i.old && sp.i.pick ? "MAKE AGAIN" : "USE"; primary: !sp.i.inUse && !sp.i.busy && !sp.i.running; enabled_: !sp.i.inUse && !sp.i.busy && !sp.i.running; onClicked: Scorebug.use() }
            Chip { objectName: "scorebugRemove"; visible: !!sp.i.pick; text: "REMOVE"; enabled_: !sp.i.inUse && !sp.i.busy; onClicked: Scorebug.remove() }
            Chip { visible: !!sp.i.folder; text: "FOLDER"; onClicked: App.openFolder(sp.i.folder) }
        }
        Txt { x: 22; y: 272; width: parent.width - 44; elide: Text.ElideRight; font.pixelSize: 17; font.weight: Font.DemiBold
              text: sp.i.busy || sp.i.msg || (sp.i.old ? "THE GAME WAS UPDATED: MAKE IT AGAIN" : ""); color: sp.i.busy ? "#C6CCD8" : sp.i.msg && sp.i.ok ? "#3DDC5A" : "#FF8A8A" }
        Txt { visible: !!sp.i.folder && !sp.i.told; x: 22; y: 312; width: parent.width - 44; elide: Text.ElideMiddle; font.pixelSize: 17; font.weight: Font.DemiBold; color: "#FFB547"; text: "CHOOSE THIS GAME IN FACEOFF:  " + sp.i.folder }
        Rectangle {
            id: go; objectName: "scorebugStart"
            x: 20; y: one.bodyHeight - 142; width: 520; height: 78; radius: 4; opacity: sp.i.canStart ? 1 : 0.45; activeFocusOnTab: !!sp.i.canStart
            color: sp.i.canStart ? (gma.containsMouse ? "white" : "#EDEDED") : "#2A303D"; border.color: activeFocus ? App.header.accent : "transparent"; border.width: 3
            Keys.onReturnPressed: Presets.start()
            Keys.onSpacePressed: Presets.start()
            Big { anchors.centerIn: parent; text: "START NHL 27"; font.pixelSize: 32; color: sp.i.canStart ? "#111" : "white" }
            MouseArea { id: gma; anchors.fill: parent; hoverEnabled: true; enabled: !!sp.i.canStart; cursorShape: Qt.PointingHandCursor; onClicked: Presets.start() }
        }
        Txt { x: 22; y: one.bodyHeight - 50; width: parent.width - 44; elide: Text.ElideRight; font.pixelSize: 17; font.weight: Font.DemiBold; text: sp.i.startText || ""; color: sp.i.startBad ? "#FF8A8A" : sp.i.canStart ? "#3DDC7A" : "#FFB547" }
    }
    OfflineAsk {}
    FileDialog { id: dialog; title: "Choose a scorebug"; nameFilters: ["Scorebugs (*.swf *.nhl27mod)", "All files (*)"]; onAccepted: Scorebug.importFile(selectedFile.toString()) }
}
