import QtQuick
import Nhl27

// Identity editor (every field proven in-game): jersey, position, type, birth date, names and
// hometown of the selected player. REVIEW & WRITE opens the new-slot dialog (App.txIdentity: checks, what is written,
// warnings); nothing is written from here.
Rectangle {
    id: idd
    objectName: "overlay"                       // a modal layer: the layout check looks at it on its own
    property var cur: ({})
    property int jersey: 0
    property string position: ""
    property int ptype: 0
    property int by: 2000
    property int bm: 1
    property int bd: 1
    property string first: ""
    property string last: ""
    property string town: ""
    readonly property string group: cur.group === "G" ? "G" : (position === "LD" || position === "RD" ? "D" : "F")
    readonly property var types: (cur.types || {})[group] || []
    color: "#B8000000"
    focus: visible
    onVisibleChanged: if (visible) load()
    MouseArea { anchors.fill: parent }
    Keys.onEscapePressed: win.identityRec = -1

    function pad(n) { return (n < 10 ? "0" : "") + n }
    function load() {
        cur = App.identityOf(win.identityRec)
        jersey = cur.jersey || 0; position = cur.position || ""; ptype = cur.type || 0
        var b = (cur.born || "2000-01-01").split("-"); by = +b[0]; bm = +b[1]; bd = +b[2]
        first = cur.first || ""; last = cur.last || ""; town = cur.hometown || ""
        fFirst.text = first; fLast.text = last; fTown.text = town          // typing breaks the bindings
        forceActiveFocus()
    }
    function setPosition(v) {
        position = v
        if (!types.some(t => t[0] === ptype) && types.length) ptype = types[0][0]     // a type of the new group
    }
    function edit() {
        var e = {}
        if (jersey !== cur.jersey) e.jersey = jersey
        if (cur.group !== "G" && position !== cur.position) e.position = position
        if (ptype !== cur.type) e.type = ptype
        var born = by + "-" + pad(bm) + "-" + pad(bd)
        if (born !== cur.born) e.born = born
        if (first !== cur.first) e.first = first
        if (last !== cur.last) e.last = last
        if (town.toUpperCase() !== (cur.hometown || "")) e.hometown = town
        return e
    }
    readonly property int changes: Object.keys(edit()).length

    component Stepper: Row {
        id: st
        property string label
        property int value
        property int lo: 0
        property int hi: 99
        property int w: 60
        signal picked(int v)
        spacing: 6
        Small { anchors.verticalCenter: parent.verticalCenter; text: st.label; font.pixelSize: 14; width: implicitWidth + 6 }
        Chip { text: "−"; width: 38; height: 34; fontSize: 18; onClicked: st.picked(Math.max(st.lo, st.value - 1)) }
        Txt { width: st.w; horizontalAlignment: Text.AlignHCenter; anchors.verticalCenter: parent.verticalCenter
              text: st.value; font.pixelSize: 22; font.weight: Font.ExtraBold }
        Chip { text: "+"; width: 38; height: 34; fontSize: 18; onClicked: st.picked(Math.min(st.hi, st.value + 1)) }
    }
    component Field: Rectangle {
        id: fl
        property alias text: ti.text
        property int w: 300
        width: w; height: 38; radius: 3; color: "#1AFFFFFF"; border.color: ti.activeFocus ? "white" : "#30FFFFFF"
        TextInput {
            id: ti
            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12; verticalAlignment: TextInput.AlignVCenter
            color: "white"; font.family: "Barlow Condensed"; font.weight: Font.Bold; font.pixelSize: 20; clip: true
            selectByMouse: true; maximumLength: 40
        }
    }

    Panel {
        x: 410; y: 170 + win.extra / 2; width: 1100; height: 720; color: "#F2141216"; border.color: "#40FFFFFF"
        MouseArea { anchors.fill: parent }
        Text {
            x: 40; y: 30; width: 1020; elide: Text.ElideRight; color: "white"; font.family: "Archivo"
            font.variableAxes: ({ "wdth": 125, "wght": 900 }); font.pixelSize: 34
            text: "IDENTITY · " + (idd.cur.name || "")
        }
        Column {
            x: 40; y: 96; width: 1020; spacing: 18
            Stepper { label: "JERSEY"; value: idd.jersey; lo: 1; hi: 98; onPicked: (v) => idd.jersey = v }
            Row {
                spacing: 8; visible: idd.cur.group !== "G"
                Small { anchors.verticalCenter: parent.verticalCenter; text: "POSITION"; font.pixelSize: 14; width: 90 }
                Repeater {
                    model: idd.cur.positions || []
                    Chip { required property string modelData; text: modelData; height: 36; fontSize: 16
                           primary: idd.position === modelData; onClicked: idd.setPosition(modelData) }
                }
            }
            Flow {
                width: 1020; spacing: 8
                Small { height: 36; verticalAlignment: Text.AlignVCenter; text: "TYPE"; font.pixelSize: 14; width: 90 }
                Repeater {
                    model: idd.types
                    Chip { required property var modelData; text: modelData[1]; height: 36; fontSize: 16
                           primary: idd.ptype === modelData[0]; onClicked: idd.ptype = modelData[0] }
                }
            }
            Row {
                spacing: 26
                Stepper { label: "BORN"; value: idd.by; lo: 1950; hi: 2015; w: 70; onPicked: (v) => idd.by = v }
                Stepper { label: "MONTH"; value: idd.bm; lo: 1; hi: 12; w: 44; onPicked: (v) => idd.bm = v }
                Stepper { label: "DAY"; value: idd.bd; lo: 1; hi: 31; w: 44; onPicked: (v) => idd.bd = v }
            }
            Row {
                spacing: 12
                Small { anchors.verticalCenter: parent.verticalCenter; text: "NAME"; font.pixelSize: 14; width: 90 }
                Field { id: fFirst; w: 300; text: idd.first; onTextChanged: idd.first = text }
                Field { id: fLast; w: 360; text: idd.last; onTextChanged: idd.last = text }
            }
            Row {
                spacing: 12
                Small { anchors.verticalCenter: parent.verticalCenter; text: "HOMETOWN"; font.pixelSize: 14; width: 90 }
                Field { id: fTown; w: 400; text: idd.town; onTextChanged: idd.town = text }
                Info { anchors.verticalCenter: parent.verticalCenter; tip: "Written to the save; the game's screens don't show it." }
            }
        }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 40; anchors.bottom: parent.bottom; anchors.bottomMargin: 34; spacing: 12
            Small { anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15
                    text: idd.changes ? idd.changes + " CHANGE" + (idd.changes === 1 ? "" : "S") : "NO CHANGES" }
            Chip { text: "CANCEL"; onClicked: win.identityRec = -1 }
            Chip { text: "REVIEW & WRITE  ⟶"; primary: true; enabled_: idd.changes > 0
                   onClicked: { App.txIdentity({ rec: win.identityRec, edit: idd.edit() }); win.identityRec = -1 } }
        }
    }
}
