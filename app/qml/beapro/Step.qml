import QtQuick
import ".."
// − n + stepper (planner inputs)
Row {
    id: st
    property int value: 0
    property string suffix: ""
    property color tint: "white"
    property real mid: 64
    signal step(int d)
    spacing: 6
    Chip { text: "−"; width: 34; height: 30; fontSize: 18; onClicked: st.step(-1) }
    Txt { width: st.mid; height: 30; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
          text: st.value + st.suffix; font.pixelSize: 20; font.weight: Font.ExtraBold; color: st.tint }
    Chip { text: "+"; width: 34; height: 30; fontSize: 18; onClicked: st.step(1) }
}
