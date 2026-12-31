import QtQuick
import Nhl27

// A trade or a free-agent signing written into a NEW slot (nhl27core.txwrite, recipes proven in-game).
// confirm: what is written, the target slot and how the game lists it, warnings, caveats; refused: every reason;
// working / done / failed. Signing terms (years, cap hit) can be changed here; each change re-runs the checks.
Rectangle {
    id: dlg
    objectName: "overlay"               // a modal layer: the layout check looks at it on its own
    readonly property var t: App.txInfo
    readonly property bool sign: dlg.t.kind === "sign"
    color: "#B8000000"
    focus: visible
    onVisibleChanged: if (visible) forceActiveFocus()
    MouseArea { anchors.fill: parent }
    Keys.onEscapePressed: App.txClose()
    Keys.onReturnPressed: if (dlg.t.state === "confirm") App.txConfirm(); else if (dlg.t.state !== "working") App.txClose()

    function money(v) { return v >= 1000000 ? "$" + (v / 1000000).toFixed(3) + "M" : "$" + Math.round(v / 1000) + "K" }

    Panel {
        x: 410; y: 200 + win.extra / 2; width: 1100; height: 660; color: "#F2141216"; border.color: "#40FFFFFF"
        Text {
            x: 40; y: 34; width: 1020; elide: Text.ElideRight; color: "white"; font.family: "Archivo"
            font.variableAxes: ({ "wdth": 125, "wght": 900 }); font.pixelSize: 34
            text: dlg.t.state === "working" ? "WRITING…" : dlg.t.state === "done" ? "WRITTEN"
                : dlg.t.state === "failed" ? "NOT WRITTEN" : dlg.t.state === "refused" ? "NOT POSSIBLE"
                : (dlg.sign ? "SIGN " + (dlg.t.name || "") : dlg.t.kind === "identity" ? "IDENTITY · " + (dlg.t.name || "") : "TRADE")
                  + " → NEW SLOT"
        }
        // ---- signing terms
        Row {
            x: 40; y: 92; spacing: 14; visible: dlg.sign && (dlg.t.state === "confirm" || dlg.t.state === "refused")
            Small { anchors.verticalCenter: parent.verticalCenter; text: "YEARS"; font.pixelSize: 14 }
            Repeater {
                model: [1, 2, 3, 4, 5, 6, 7, 8]
                Chip { required property int modelData; text: modelData; width: 40; height: 34; fontSize: 16
                       primary: dlg.t.years === modelData; onClicked: App.txTerms(modelData, dlg.t.cap) }
            }
            Item { width: 18; height: 1 }
            Small { anchors.verticalCenter: parent.verticalCenter; text: "CAP HIT"; font.pixelSize: 14 }
            Chip { text: "−"; width: 40; height: 34; fontSize: 18; onClicked: App.txTerms(dlg.t.years, Math.max(dlg.t.minimum || 0, dlg.t.cap - 25000)) }
            Txt { anchors.verticalCenter: parent.verticalCenter; width: 120; horizontalAlignment: Text.AlignHCenter
                  text: dlg.money(dlg.t.cap || 0); font.pixelSize: 24; font.weight: Font.ExtraBold }
            Chip { text: "+"; width: 40; height: 34; fontSize: 18; onClicked: App.txTerms(dlg.t.years, dlg.t.cap + 25000) }
        }
        Column {
            x: 40; y: dlg.sign && (dlg.t.state === "confirm" || dlg.t.state === "refused") ? 144 : 100; width: 1020; spacing: 10
            // confirm: what will be written
            Repeater {
                model: dlg.t.state === "confirm" ? (dlg.t.lines || []) : []
                Row { required property string modelData; spacing: 12
                      Txt { text: "•"; font.pixelSize: 22; width: 14 }
                      Txt { text: modelData; width: 990; wrapMode: Text.WordWrap; font.pixelSize: 21; font.weight: Font.DemiBold } }
            }
            Txt { visible: dlg.t.state === "confirm"; width: 1020; elide: Text.ElideRight; font.pixelSize: 19; color: App.header.accent
                  text: "WRITES " + (dlg.t.target || "") + " · IN-GAME: " + (dlg.t.listed || "") + " · " + (dlg.t.source || "") + " STAYS AS IT IS" }
            Txt { visible: dlg.t.state === "confirm" && (dlg.t.pending || 0) > 0; width: 1020; elide: Text.ElideRight; font.pixelSize: 17; color: "#FFB547"
                  text: (dlg.t.pending || 0) + " PENDING RATING CHANGE" + (dlg.t.pending === 1 ? " IS" : "S ARE") + " NOT PART OF IT" }
            Repeater {
                model: dlg.t.state === "confirm" ? (dlg.t.warnings || []) : []
                Row { required property string modelData; spacing: 12
                      Txt { text: "!"; color: "#FFB547"; font.pixelSize: 22; width: 14 }
                      Txt { text: modelData; width: 990; wrapMode: Text.WordWrap; color: "#FFB547"; font.pixelSize: 19; font.weight: Font.DemiBold } }
            }
            Repeater {
                model: dlg.t.state === "confirm" ? (dlg.t.caveats || []) : []
                Row { required property string modelData; spacing: 12
                      Txt { text: "–"; color: "#B9B9C0"; font.pixelSize: 18; width: 14 }
                      Small { text: modelData; width: 990; wrapMode: Text.WordWrap; font.pixelSize: 15; color: "#C9C9D0" } }
            }
            // refused
            Repeater {
                model: dlg.t.state === "refused" ? (dlg.t.reasons || []) : []
                Row { required property string modelData; spacing: 12
                      Txt { text: "✕"; color: "#FF5A5A"; font.pixelSize: 20; width: 14 }
                      Txt { text: modelData.toUpperCase(); width: 990; wrapMode: Text.WordWrap; font.pixelSize: 20; font.weight: Font.DemiBold } }
            }
            // working / done / failed
            Txt { visible: dlg.t.state === "working"; text: "COPYING · WRITING · READING BACK · VERIFYING"; color: "#B9B9C0"; font.pixelSize: 22 }
            Repeater {
                model: dlg.t.state === "done" || dlg.t.state === "failed" ? (dlg.t.lines || []) : []
                Row { required property string modelData; spacing: 12
                      Txt { text: dlg.t.state === "failed" ? "!" : "✓"; color: dlg.t.state === "failed" ? "#FF5A5A" : "#3DDC5A"; font.pixelSize: 22; width: 18 }
                      Txt { text: modelData.replace(/BEAGM(\d+)/g, "BeAGM$1"); width: 980; wrapMode: Text.WordWrap; font.pixelSize: 21 } }
            }
            Small { visible: dlg.t.state === "failed"; font.pixelSize: 14; text: "NOTHING IN THE SAVE FOLDER WAS CHANGED." }
        }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 40; anchors.bottom: parent.bottom; anchors.bottomMargin: 34; spacing: 12
            Chip { visible: dlg.t.state === "confirm" || dlg.t.state === "refused"; text: "CANCEL"; onClicked: App.txClose() }
            Chip { visible: dlg.t.state === "confirm"; text: "WRITE NEW SLOT  ⟶"; primary: true; onClicked: App.txConfirm() }
            Chip { visible: dlg.t.state === "done"; text: "OPEN IT"; onClicked: App.txOpen() }
            Chip { visible: dlg.t.state === "done" || dlg.t.state === "failed"; text: "DONE"; primary: true; onClicked: App.txClose() }
        }
    }
}
