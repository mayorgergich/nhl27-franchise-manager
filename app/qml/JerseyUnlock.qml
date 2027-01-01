import QtQuick
import Nhl27
// UNLOCK: the picked hidden jersey into a team's jersey menu, what is unlocked so far, and SAVE as a new custom roster
Card {
    id: ju
    readonly property var i: Unlock.info || ({})
    title: "UNLOCK"; tip: "Puts hidden jerseys into a team's jersey menu, in Play Now and in franchises.\nSaved as a new roster; your other rosters and your franchises stay as they are.\nLoad the new roster in the game to use it. Not tested online."
    note: i.count ? String(i.count) : ""
    Drop { id: ro; x: 14; y: 8; width: parent.width - 28; label: "ROSTER"; value: ju.i.roster || ""; options: ju.i.rosters || []; onPicked: function(v) { Unlock.setRoster(v) } }
    Drop { x: 14; y: 54; width: parent.width - 28 - 124; visible: !!ju.i.can; label: "TEAM"; value: ju.i.team || ""; options: ju.i.teams || []; onPicked: function(v) { Unlock.setTeam(v) } }
    Chip { objectName: "unlockBtn"; x: parent.width - 14 - width; y: 54; width: 116; height: 38; fontSize: 17; visible: !!ju.i.can; primary: !ju.i.has; text: ju.i.has ? "TAKE OUT" : "UNLOCK"; onClicked: Unlock.toggle() }
    Txt { x: 16; y: 62; visible: !ju.i.can; text: ju.i.why || ""; font.pixelSize: 17; font.weight: Font.DemiBold; color: "#8D95A6" }
    ListView {
        id: ul
        x: 8; y: 102; width: parent.width - 16; height: ju.bodyHeight - y - 62; clip: true; boundsBehavior: Flickable.StopAtBounds
        readonly property var lines: ju.i.rows || []
        property int had: 0
        onLinesChanged: { var y = contentY, more = lines.length > had; had = lines.length; model = lines; forceLayout()      // a new one is at the end
                          contentY = Math.max(0, more ? contentHeight - height : Math.min(y, contentHeight - height)) }
        delegate: Item {
            id: ur
            required property var modelData
            width: ul.width; height: 42; opacity: modelData.state === "out" ? 0.5 : 1
            Rectangle { anchors.fill: parent; anchors.bottomMargin: 2; radius: 3; color: "#171B24" }
            Rectangle { visible: ur.modelData.state === "new"; width: 4; height: 40; color: "#3DDC5A" }
            Txt { id: un; x: 12; y: 2; width: parent.width - 56; elide: Text.ElideRight; text: ur.modelData.name + "  ·  " + ur.modelData.club; font.pixelSize: 16; font.strikeout: ur.modelData.state === "out" }
            Txt { id: ut; x: 12; y: 21; width: parent.width - 56; elide: Text.ElideRight; text: "⟶  " + ur.modelData.to; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
            Hint { anchors.fill: parent; tip: un.truncated ? un.text : "" }
            Txt { anchors.right: parent.right; width: 42; height: 40; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; text: ur.modelData.state === "out" ? "+" : "×"; font.pixelSize: 22
                  MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Unlock.flip(ur.modelData.team, ur.modelData.key) } }
        }
    }
    Chip { id: sv; objectName: "unlockSave"; x: 14; y: ju.bodyHeight - 54; height: 42; text: "SAVE NEW ROSTER  ⟶"; primary: !!ju.i.canSave; enabled_: !!ju.i.canSave; onClicked: Unlock.save() }
    Txt { x: sv.x + sv.width + 14; width: parent.width - x - 12; y: sv.y; height: 42; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; font.pixelSize: 15; font.weight: Font.DemiBold
          readonly property bool warn: !ju.i.msg && ju.i.pending > 0
          text: ju.i.msg || (!warn ? "" : ju.i.locked ? "QUIT THE GAME TO SAVE" : ju.i.target ? ju.i.target : "ALL 11 CUSTOM ROSTERS ARE USED")
          color: ju.i.msg ? (ju.i.ok ? "#3DDC5A" : "#FF8A8A") : ju.i.locked || !ju.i.target ? "#FFB547" : "#8D95A6" }
}
