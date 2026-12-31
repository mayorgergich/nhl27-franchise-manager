import QtQuick
import Nhl27
// the league's games of one day under the top bar: ‹ › step through the season's game days, the wheel scrolls a full slate
Rectangle {
    id: st
    readonly property var s: Home.scores || ({})
    width: 1920; height: 74; color: "#0C0E14"
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#232936" }
    Rectangle { width: 4; height: 73; color: App.header.accent }
    Txt { x: 22; y: 12; text: st.s.label || "SCORES"; font.pixelSize: 22; font.weight: Font.DemiBold }
    Txt { x: 22; y: 41; text: st.s.date || ""; font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
    component Step: Item {
        property string glyph; property bool can: false
        signal clicked()
        width: 24; height: 36; opacity: can ? 1 : 0.25
        Txt { anchors.centerIn: parent; text: parent.glyph; font.pixelSize: 26; color: sma.containsMouse && parent.can ? "white" : "#8D95A6" }
        MouseArea { id: sma; anchors.fill: parent; hoverEnabled: true; enabled: parent.can; cursorShape: Qt.PointingHandCursor; onClicked: parent.clicked() }
    }
    Step { x: 102; y: 18; glyph: "‹"; can: !!st.s.prev; onClicked: Home.stepDay(-1) }
    Step { x: 126; y: 18; glyph: "›"; can: !!st.s.next; onClicked: Home.stepDay(1) }
    ListView {
        id: gl
        x: 154; width: 1766; height: 73; orientation: ListView.Horizontal; clip: true; boundsBehavior: Flickable.StopAtBounds
        model: st.s.games || []
        readonly property real cell: Math.max(176, Math.min(250, width / Math.max(1, count)))
        WheelHandler { acceptedDevices: PointerDevice.Mouse; onWheel: function(e) { gl.contentX = Math.max(0, Math.min(gl.contentWidth - gl.width, gl.contentX - e.angleDelta.y)) } }
        delegate: Item {
            id: g
            required property var modelData
            width: gl.cell; height: 73
            Rectangle { anchors.fill: parent; visible: g.modelData.mine; color: Qt.alpha(App.header.accent, 0.16) }
            Rectangle { width: 1; height: parent.height; color: "#232936" }
            Repeater {
                model: [g.modelData.away, g.modelData.home]
                Item {
                    id: side
                    required property var modelData
                    required property int index
                    y: 8 + index * 29; width: g.width; height: 28
                    Logo { x: 12; size: 24; letters: false; source: side.modelData.logo; anchors.verticalCenter: parent.verticalCenter }
                    Txt { x: 42; anchors.verticalCenter: parent.verticalCenter; text: side.modelData.abbr; font.pixelSize: 19; font.weight: Font.DemiBold
                          color: side.modelData.lost ? "#8D95A6" : "white" }
                    Num { anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; text: side.modelData.score
                          font.pixelSize: 19; color: side.modelData.lost ? "#8D95A6" : "white" }
                }
            }
            Num { visible: g.modelData.tag !== ""; anchors.right: parent.right; anchors.rightMargin: 40; y: 30; text: g.modelData.tag; font.pixelSize: 11; color: "#FFB547" }
        }
    }
    Txt { x: 176; anchors.verticalCenter: parent.verticalCenter; visible: gl.count === 0; text: "NO GAMES ON THE SCHEDULE"; font.pixelSize: 17; color: "#8D95A6" }
}
