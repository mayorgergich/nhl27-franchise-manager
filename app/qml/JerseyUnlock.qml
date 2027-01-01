import QtQuick
import Nhl27
// UNLOCK: the picked hidden jersey into a team's jersey menu, what is unlocked so far, and SAVE as a new custom roster or over the chosen one
Card {
    id: ju
    readonly property var i: Unlock.info || ({})
    readonly property bool sorting: i.view === "order"
    title: "ROSTER"; tabs: i.tabs || []; onPicked: function(k) { Unlock.setView(k) }
    tip: "UNLOCK puts hidden jerseys into a team's jersey menu, in Play Now and in franchises.\nSAVE NEW ROSTER leaves every other roster as it is; SAVE OVER replaces this one after a backup. Your franchises stay as they are.\nThe game calls an added jersey ALTERNATE; helmet and gloves keep the team's colours.\nMENU ORDER: the first jersey is the home jersey, the second the away jersey.\nOffline only."
    note: i.ready ? i.count + " UNLOCKED  ·  ROOM FOR " + i.room : ""
    Drop { id: ro; x: 14; y: 8; width: parent.width - 28; label: "ROSTER"; value: ju.i.roster || ""; options: ju.i.rosters || []; onPicked: function(v) { Unlock.setRoster(v) } }
    Drop { x: 14; y: 54; width: parent.width - 28 - 124; visible: !!ju.i.can && !ju.sorting; label: "TEAM"; value: ju.i.team || "CHOOSE"; options: ju.i.teams || []; onPicked: function(v) { Unlock.setTeam(v) } }
    Chip { objectName: "unlockBtn"; x: parent.width - 14 - width; y: 54; width: 116; height: 38; fontSize: 17; visible: !!ju.i.can && !ju.sorting; enabled_: !!ju.i.team; primary: !ju.i.has && !!ju.i.team; text: ju.i.has ? "TAKE OUT" : "UNLOCK"; onClicked: Unlock.toggle() }
    Txt { x: 16; y: 62; visible: !ju.i.can && !ju.sorting; text: ju.i.why || ""; font.pixelSize: 17; font.weight: Font.DemiBold; color: "#8D95A6" }
    Chip { id: ev; objectName: "unlockAll"; x: 14; y: 100; height: 34; fontSize: 16; visible: !!ju.i.every && !ju.sorting; enabled_: !!ju.i.team; text: ju.i.every || ""; onClicked: Unlock.toggleAll() }
    Txt { visible: ev.visible && !ju.sorting; x: ev.x + ev.width + 12; y: 108; width: parent.width - x - 14; elide: Text.ElideRight; text: ju.i.everyOf || ""; font.pixelSize: 15; font.weight: Font.DemiBold; color: "#8D95A6" }
    Drop { objectName: "orderTeam"; x: 14; y: 54; width: parent.width - 28; visible: ju.sorting; label: "TEAM"; value: ju.i.orderTeam || ""; options: ju.i.teams || []; onPicked: function(v) { Unlock.setOrderTeam(v) } }
    Txt { visible: ju.sorting && !!ju.i.ready && !ju.i.orderCan; x: 16; y: 102; text: "THIS MENU CAN'T BE SORTED"; font.pixelSize: 16; font.weight: Font.DemiBold; color: "#8D95A6" }
    ListView {
        id: ol; objectName: "orderList"
        visible: ju.sorting && !!ju.i.orderCan; x: 14; y: 102; width: parent.width - 28; height: ju.bodyHeight - y - (st.visible ? 88 : 62); clip: true; boundsBehavior: Flickable.StopAtBounds
        readonly property var lines: ju.i.order || []
        onLinesChanged: { var y = contentY; model = lines; forceLayout(); contentY = Math.max(0, Math.min(y, contentHeight - height)) }
        delegate: Item {
            id: ol1
            required property var modelData
            required property int index
            width: ol.width; height: 52
            Rectangle { anchors.fill: parent; anchors.bottomMargin: 2; radius: 3; color: "#171B24" }
            JerseyPicture { x: 8; y: 2; width: 46; height: 46; source: ol1.modelData.pic; pixels: 128 }
            Txt { id: on1; x: 64; width: parent.width - 64 - 156; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight; text: ol1.modelData.name; font.pixelSize: 16 }
            Txt { anchors.right: parent.right; anchors.rightMargin: 84; anchors.verticalCenter: parent.verticalCenter; text: ol1.modelData.mark; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#3DDC5A" }
            Hint { anchors.fill: parent; tip: on1.truncated ? on1.text : "" }
            Repeater {
                model: [["▲", -1, ol1.modelData.first], ["▼", 1, ol1.modelData.last]]
                Txt { required property var modelData; required property int index; x: ol1.width - 76 + index * 38; width: 36; height: 50; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                      text: modelData[0]; font.pixelSize: 15; color: modelData[2] ? "#394153" : oma.containsMouse ? "white" : "#C6CBD6"
                      MouseArea { id: oma; anchors.fill: parent; hoverEnabled: true; enabled: !parent.modelData[2]; cursorShape: Qt.PointingHandCursor; onClicked: Unlock.place(ol1.modelData.key, ol1.index + parent.modelData[1]) } }
            }
        }
    }
    ListView {
        id: ul; visible: !ju.sorting
        x: 14; y: ev.visible ? 142 : 102; width: parent.width - 28; height: ju.bodyHeight - y - (st.visible ? 88 : 62); clip: true; boundsBehavior: Flickable.StopAtBounds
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
    Txt { id: st; objectName: "unlockStep"; visible: text !== ""; x: 16; y: ju.bodyHeight - 80; width: parent.width - 30; elide: Text.ElideRight; text: ju.i.step || ""; font.pixelSize: 16; color: "#3DDC5A" }
    Chip { id: sv; objectName: "unlockSave"; x: 14; y: ju.bodyHeight - 54; height: 42; text: "SAVE NEW ROSTER  ⟶"; primary: !!ju.i.canSave; enabled_: !!ju.i.canSave; onClicked: Unlock.save() }
    Chip { id: so; objectName: "unlockOver"; visible: !!ju.i.over; x: sv.x + sv.width + 10; y: sv.y; height: 42; text: "SAVE OVER"; enabled_: !!ju.i.canOver; onClicked: win.askOver(ju.i, function() { Unlock.saveOver() }) }
    Txt { id: sm; x: (so.visible ? so.x + so.width : sv.x + sv.width) + 12; width: parent.width - x - 12; y: sv.y; height: 42; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; font.pixelSize: 15; font.weight: Font.DemiBold
          readonly property bool warn: !ju.i.msg && ju.i.pending > 0
          text: ju.i.msg || (!warn ? "" : ju.i.locked ? "QUIT THE GAME TO SAVE" : ju.i.target ? ju.i.target : "ALL 11 CUSTOM ROSTERS ARE USED")
          color: ju.i.msg ? (ju.i.ok ? "#3DDC5A" : "#FF8A8A") : ju.i.locked || !ju.i.target ? "#FFB547" : "#8D95A6" }
}
