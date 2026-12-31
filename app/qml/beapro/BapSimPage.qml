import QtQuick
import Nhl27
import ".."

// BE A PRO · SIM CHECK: what to settle before simulating, how far a sim can run before energy is lost, and what low Health
// costs. Each check opens the page that settles it.
Item {
    id: pg
    readonly property var d: BeAPro.sim || ({})
    readonly property bool ok: !!BeAPro.info.ready && !!d.has
    readonly property real ex: win.extra
    readonly property color acc: BeAPro.info.accent || "white"
    readonly property string mut: "#8D95A6"
    readonly property string good: "#3DDC7A"
    readonly property string warn: "#FFB547"
    readonly property string bad: "#FF5A5A"
    component Lab: Txt { font.pixelSize: 14; font.weight: Font.DemiBold; color: "#8D95A6" }
    component Line: Rectangle { height: 1; color: "#1B202B" }

    Txt { visible: !pg.ok; x: 96; y: 210; font.pixelSize: 24; color: pg.mut
          text: BeAPro.info.loading ? "READING THE SAVE…" : BeAPro.info.ready ? "NOTHING STORED YET" : (BeAPro.info.error || "NO BE A PRO SAVE") }

    Tag { visible: pg.ok && text !== ""; x: 1896 - width; y: 158; text: BeAPro.info.untried || ""; tint: "#FFB547"; tip: BeAPro.info.untriedTip || "" }

    // ------------------------------------------------------------ the five checks
    Row {
        visible: pg.ok; x: 96; y: 200; spacing: 10
        Repeater {
            model: pg.d.checks || []
            Card {
                id: ck
                required property var modelData
                readonly property color tone: modelData.ok ? pg.good : pg.warn
                width: 352; height: 150
                Rectangle { width: 4; height: parent.height; color: ck.tone }
                Lab { x: 20; y: 14; text: ck.modelData.label; font.pixelSize: 16 }
                Rectangle { anchors.right: parent.right; anchors.rightMargin: 16; y: 14; width: 26; height: 26; radius: 13; color: ck.modelData.ok ? pg.good : "transparent"; border.color: ck.tone; border.width: 2
                    Num { anchors.centerIn: parent; text: ck.modelData.ok ? "✓" : "!"; font.pixelSize: 15; color: ck.modelData.ok ? "#0F1218" : pg.warn } }
                Num { x: 20; y: 44; text: ck.modelData.value; font.pixelSize: 38 }
                Txt { x: 20; y: 106; width: parent.width - 36; elide: Text.ElideRight; text: ck.modelData.fix; font.pixelSize: 17; font.weight: Font.DemiBold; color: ck.tone }
                MouseArea { id: cma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: win.go(ck.modelData.page) }
                Rectangle { anchors.fill: parent; color: "white"; opacity: cma.containsMouse ? 0.04 : 0 }
                Tip { visible: cma.containsMouse; text: ck.modelData.tip }
            }
        }
    }

    // ------------------------------------------------------------ energy against the calendar
    Card {
        id: ec
        visible: pg.ok; x: 96; y: 360; width: 714; height: 600 + pg.ex
        title: "IF YOU SIM NOW"
        tip: "6 energy arrive every Monday and the bar holds 12. What does not fit is lost; 12 energy are worth 1 point."
        Row {
            x: 16; y: 10; spacing: 4
            Repeater { model: pg.d.cap || 0
                Rectangle { required property int index; width: 24; height: 24; radius: 2; color: index < pg.d.energy ? pg.good : "#232936" } } }
        Num { x: 362; y: 12; text: (pg.d.energy || 0) + "/" + (pg.d.cap || 12); font.pixelSize: 20 }
        Lab { x: 16; y: 54; text: "NOTHING LOST UNTIL" }
        Num { x: 16; y: 76; text: pg.d.safe || ""; font.pixelSize: 46; color: pg.good }
        Lab { x: 16; y: 132; text: "STOP THERE AND TRAIN" }
        Repeater { model: [["SIM", 16, false], ["UNTIL", 190, false], ["ENERGY LOST", 400, true], ["POINTS LOST", 580, true]]
            Lab { required property var modelData; x: modelData[1]; width: modelData[2] ? 116 : implicitWidth; horizontalAlignment: modelData[2] ? Text.AlignRight : Text.AlignLeft; y: 176; text: modelData[0] } }
        Column {
            y: 198; width: parent.width
            Repeater { model: pg.d.sims || []
                Item { id: sr; required property var modelData; width: ec.width - 2; height: 40
                    Line { x: 16; width: parent.width - 32 }
                    Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.label; font.pixelSize: 18 }
                    Txt { x: 190; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.until; font.pixelSize: 18; color: pg.mut }
                    Num { x: 400; width: 116; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.lost; font.pixelSize: 18; color: sr.modelData.lost ? pg.bad : pg.good }
                    Num { x: 580; width: 116; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: sr.modelData.points; font.pixelSize: 18; color: sr.modelData.lost ? pg.bad : pg.good } } }
        }
        Line { x: 16; y: 408; width: parent.width - 32; color: "#2D3444" }
        Row { x: 16; y: 420; spacing: 8
            Txt { text: "BREAKS SO FAR"; font.pixelSize: 20 }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "Between two saves without a game of his: the energy that came in, the points earned, and the energy that became no point (lost at the full bar, or spent on Health and likeability)." } }
        Lab { visible: !(pg.d.gaps || []).length; x: 16; y: 462; text: BeAPro.reading ? "READING OTHER SAVES…" : "NONE"; font.pixelSize: 16 }
        Repeater { model: (pg.d.gaps || []).length ? [["CAME IN", 300], ["POINTS", 430], ["UNUSED", 580]] : []
            Lab { required property var modelData; x: modelData[1]; width: 116; horizontalAlignment: Text.AlignRight; y: 426; text: modelData[0] } }
        ListView {
            id: gl
            y: 452; width: parent.width; height: parent.height - 458; clip: true; model: pg.d.gaps || []; boundsBehavior: Flickable.StopAtBounds
            delegate: Item { id: ga; required property var modelData; width: gl.width; height: 32
                Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; text: ga.modelData.span; font.pixelSize: 17 }
                Num { x: 300; width: 116; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: ga.modelData.came; font.pixelSize: 16 }
                Num { x: 430; width: 116; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: ga.modelData.points; font.pixelSize: 16 }
                Num { x: 580; width: 116; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: ga.modelData.rest; font.pixelSize: 16; color: ga.modelData.rest ? pg.bad : pg.good } }
        }
    }

    // ------------------------------------------------------------ Health and the six ratings that follow it
    Card {
        id: hc
        visible: pg.ok; x: 820; y: 360; width: 1076; height: 600 + pg.ex
        title: "HEALTH"
        tip: "Low Health takes EXP from these six ratings and gives it back at 100. Compared with his best at full Health in an earlier save."
        Num { x: 16; y: 6; text: (pg.d.health || 0) + "%"; font.pixelSize: 46; color: pg.d.health >= 90 ? pg.good : pg.d.health >= 76 ? pg.warn : pg.bad }
        Rectangle { x: 200; y: 30; width: hc.width - 220; height: 10; radius: 1; color: "#232936"
            Rectangle { width: parent.width * (pg.d.health || 0) / 100; height: parent.height; radius: 1; color: pg.d.health >= 90 ? pg.good : pg.d.health >= 76 ? pg.warn : pg.bad } }
        Repeater { model: [["NOW", 420], ["AT FULL HEALTH", 640], ["EXP HELD BACK", 936]]
            Lab { required property var modelData; x: modelData[1]; width: 116; horizontalAlignment: Text.AlignRight; y: 88; text: modelData[0] } }
        Column {
            y: 112; width: parent.width
            Repeater { model: pg.d.held || []
                Item { id: hr; required property var modelData; width: hc.width - 2; height: 46
                    readonly property bool down: (modelData.held || 0) > 0
                    Line { x: 16; width: parent.width - 32 }
                    Txt { x: 16; anchors.verticalCenter: parent.verticalCenter; text: hr.modelData.name; font.pixelSize: 19 }
                    Num { x: 420; width: 116; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: hr.modelData.live; font.pixelSize: 20 }
                    Num { x: 640; width: 116; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: hr.modelData.full != null ? hr.modelData.full : "—"; font.pixelSize: 20; color: hr.modelData.full > hr.modelData.live ? pg.good : pg.mut }
                    Num { x: 936; width: 116; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 17; color: hr.down ? pg.bad : pg.mut
                          text: hr.modelData.held == null ? "—" : hr.down ? "−" + Number(hr.modelData.held).toLocaleString(Qt.locale("en_US"), "f", 0) : "0" } } }
        }
        Line { x: 16; y: 408; width: parent.width - 32; color: "#2D3444" }
        Txt { x: 16; y: 420; text: "HEALTH IN YOUR SAVES"; font.pixelSize: 20 }
        Row {
            id: hb
            x: 16; anchors.bottom: parent.bottom; anchors.bottomMargin: 10; spacing: 6
            readonly property var rows: pg.d.history || []
            readonly property real tall: parent.height - 452 - 34
            Repeater { model: hb.rows
                Item { id: hi; required property var modelData; width: Math.min(110, (hc.width - 34 - 6 * (hb.rows.length - 1)) / Math.max(1, hb.rows.length)); height: hb.tall + 24
                    Rectangle { anchors.bottom: parent.bottom; anchors.bottomMargin: 24; width: parent.width; height: Math.max(3, (hb.tall - 22) * hi.modelData.health / 100); radius: 1
                                color: hi.modelData.health >= 90 ? pg.good : hi.modelData.health >= 76 ? pg.warn : pg.bad; opacity: 0.85
                                Num { anchors.horizontalCenter: parent.horizontalCenter; y: -21; text: hi.modelData.health; font.pixelSize: 15 } }
                    Lab { anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; text: hi.modelData.date; font.pixelSize: 13 } } }
        }
    }
}
