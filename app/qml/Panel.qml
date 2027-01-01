import QtQuick
// translucent dark panel: radius 6, no border; clips, so nothing can draw into the next card. In FRANCHISE, BE A PRO, ROSTERS and MUSIC the look of Card.qml
Rectangle {
    id: pn
    readonly property bool card: typeof win !== "undefined" && (win.fr || win.bp || win.mus || win.ros) === true
    radius: card ? 4 : 6; color: "#B0141216"; clip: true
    border.color: "#232936"; border.width: card ? 1 : 0
    gradient: card ? dark : null
    Gradient { id: dark; GradientStop { position: 0; color: "#141821" } GradientStop { position: 1; color: "#0F1218" } }
}
