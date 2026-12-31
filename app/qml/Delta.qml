import QtQuick
// a change: green with ▲ for increases, red with ▼ for decreases (arrows always shown: red teams make red ambiguous)
Text {
    property int value: 0
    property bool onLight: false
    property bool plus: false
    visible: value !== 0
    text: (value > 0 ? "▲" : "▼") + Math.abs(value)
    color: value > 0 ? (onLight ? "#1E9E38" : "#3DDC5A") : (onLight ? "#C42B2B" : "#FF5A5A")
    font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 16
}
