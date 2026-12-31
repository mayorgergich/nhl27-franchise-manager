import QtQuick
// faint rink markings over a banner
Item {
    id: rk
    property real mid: width / 2                // the centre line
    property color ink: "#1CFFFFFF"
    clip: true
    Rectangle { x: rk.mid - 5; width: 10; height: parent.height; color: rk.ink }
    Rectangle { x: rk.mid - width / 2; y: (parent.height - height) / 2; width: Math.min(384, rk.height * 1.32); height: width; radius: width / 2
                color: "transparent"; border.color: rk.ink; border.width: 5 }
    Repeater {
        model: [-0.36, 0.36]
        Rectangle { required property real modelData; x: rk.mid + modelData * 1000 - 9; width: 18; height: rk.height; color: rk.ink }
    }
    Repeater {
        model: [[-0.68, -0.05], [-0.68, 1.05], [0.68, -0.05], [0.68, 1.05]]
        Rectangle { required property var modelData; width: rk.height * 0.9; height: width; radius: width / 2; color: "transparent"
                    border.color: rk.ink; border.width: 5; x: rk.mid + modelData[0] * 1000 - width / 2; y: modelData[1] * rk.height - height / 2 }
    }
}
