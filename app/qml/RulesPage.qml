import QtQuick
import Nhl27

// League rules: one rule (scope + SET / RAISE / CAP / FLOOR the overall), a league-wide preview
// solved with the exact overall formula, then ADD = ordinary keep-progress rating edits in the pending changes.
Item {
    id: rp
    readonly property var i: Rules.info || ({})
    readonly property real ex: win.extra

    component Stepper: Row {
        id: st
        property string label
        property int value
        property string key
        signal bump(int d)
        spacing: 6
        Small { width: 110; anchors.verticalCenter: parent.verticalCenter; text: st.label; font.pixelSize: 14 }
        Chip { text: "−"; width: 38; height: 34; fontSize: 18; onClicked: st.bump(-1) }
        Txt { width: 46; horizontalAlignment: Text.AlignHCenter; anchors.verticalCenter: parent.verticalCenter
              text: st.value; font.pixelSize: 20; font.weight: Font.ExtraBold }
        Chip { text: "+"; width: 38; height: 34; fontSize: 18; onClicked: st.bump(1) }
    }

    // ------------------------------------------------------------ the rule
    Panel {
        id: lp
        x: 96; y: 200; width: 640; height: 760 + rp.ex; clip: true
        Hdr { x: 24; y: 22; text: "RULE" }
        Column {
            x: 24; y: 70; width: 592; spacing: 14
            Drop { label: "PRESET"; value: "CHOOSE"; options: rp.i.presets || []; width: 592; onPicked: (v) => Rules.usePreset(v) }
            Row {
                spacing: 10
                Drop { label: "SCOPE"; value: rp.i.scope || ""; options: rp.i.scopes || []; width: 290; onPicked: (v) => Rules.setScope(v) }
                Drop { label: "CLUB"; value: rp.i.club || ""; options: rp.i.clubs || []; width: 292; onPicked: (v) => Rules.setClub(v) }
            }
            Row {
                spacing: 8
                Small { width: 110; anchors.verticalCenter: parent.verticalCenter; text: "POSITION"; font.pixelSize: 14 }
                Repeater {
                    model: rp.i.groups || []
                    Chip { required property string modelData; text: modelData; height: 34; fontSize: 15
                           primary: rp.i.group === modelData; onClicked: Rules.setGroup(modelData) }
                }
            }
            Row {
                spacing: 24
                Stepper { label: "AGE FROM"; value: rp.i.ageMin || 0; onBump: (d) => Rules.bumpRange("ageMin", d) }
                Stepper { label: "TO"; value: rp.i.ageMax || 0; onBump: (d) => Rules.bumpRange("ageMax", d) }
            }
            Row {
                spacing: 24
                Stepper { label: "OVERALL FROM"; value: rp.i.ovrMin || 0; onBump: (d) => Rules.bumpRange("ovrMin", d * 5) }
                Stepper { label: "TO"; value: rp.i.ovrMax || 0; onBump: (d) => Rules.bumpRange("ovrMax", d * 5) }
            }
            Rectangle { width: 592; height: 1; color: "#30FFFFFF" }
            Drop { label: "ACTION"; value: rp.i.actionText || ""; options: rp.i.actions || []; width: 592; onPicked: (v) => Rules.setAction(v) }
            Stepper { label: rp.i.action === "raise" ? "BY" : "OVERALL"; value: rp.i.value || 0; onBump: (d) => Rules.bumpValue(d) }
            Row {
                spacing: 12
                Chip { text: rp.i.state === "working" ? "SOLVING…" : "PREVIEW"; primary: true; onClicked: Rules.preview() }
                Chip { text: "ADD " + (rp.i.ratings || 0) + " CHANGES"; enabled_: rp.i.state === "ready" && (rp.i.count || 0) > 0
                       onClicked: Rules.addToPending() }
                Info { anchors.verticalCenter: parent.verticalCenter
                       tip: "Adds keep-progress rating edits to the pending changes. Review and Apply them as usual." }
            }
        }
    }

    // ------------------------------------------------------------ the preview
    Panel {
        id: pp
        x: 756; y: 200; width: 1130; height: 760 + rp.ex; clip: true
        Row {
            x: 24; y: 22; spacing: 12
            Hdr { text: "PREVIEW" + (rp.i.state === "ready" ? " · " + (rp.i.count || 0) + " PLAYERS" : "") }
            Tag { anchors.verticalCenter: parent.verticalCenter; visible: (rp.i.missed || 0) > 0; text: rp.i.missed + " NOT REACHED"
                  tint: "#FF5A5A"; tip: "The ratings can't give that overall for these players (0-99 limits)." }
            Tag { anchors.verticalCenter: parent.verticalCenter; visible: (rp.i.skipped || 0) > 0; text: rp.i.skipped + " SKIPPED"
                  tint: "#B9B9C0"; tip: "Not editable yet, or a player type whose overall formula isn't known." }
            Tag { anchors.verticalCenter: parent.verticalCenter; visible: !!rp.i.limit; text: "FIRST 2000"; tint: "#FFB547" }
        }
        Txt { x: 24; y: 76; visible: rp.i.state !== "ready" || (rp.i.count || 0) === 0; color: "#B9B9C0"; font.pixelSize: 19
              text: rp.i.state === "working" ? "SOLVING…" : rp.i.state === "error" ? rp.i.error
                  : rp.i.state === "ready" ? "NOBODY IN SCOPE NEEDS A CHANGE" : "" }
        Item {
            x: 24; y: 70; width: 1080; height: 18; visible: rp.i.state === "ready" && (rp.i.count || 0) > 0
            Small { text: "PLAYER"; font.pixelSize: 12 }
            Small { x: 300; text: "CLUB"; font.pixelSize: 12 }
            Small { x: 370; text: "POS"; font.pixelSize: 12 }
            Small { x: 420; text: "AGE"; font.pixelSize: 12 }
            Small { x: 480; text: "OVERALL"; font.pixelSize: 12 }
            Small { x: 600; text: "RATINGS"; font.pixelSize: 12 }
            Small { x: 690; text: "BIGGEST CHANGES"; font.pixelSize: 12 }
        }
        ListView {
            x: 0; y: 94; width: pp.width; height: pp.height - 104; clip: true; boundsBehavior: Flickable.StopAtBounds
            visible: rp.i.state === "ready"
            model: Rules.rows
            delegate: Item {
                id: rr
                required property var modelData
                width: pp.width; height: 32
                Txt { x: 24; anchors.verticalCenter: parent.verticalCenter; width: 290; elide: Text.ElideRight
                      text: rr.modelData.name; font.pixelSize: 17; font.weight: Font.DemiBold }
                Txt { x: 324; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.club; font.pixelSize: 16; color: "#B9B9C0" }
                Txt { x: 394; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.pos; font.pixelSize: 16; color: "#B9B9C0" }
                Txt { x: 444; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.age; font.pixelSize: 16 }
                Txt { x: 504; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 17; font.weight: Font.ExtraBold
                      text: rr.modelData.cur + " → " + rr.modelData.after + (rr.modelData.exact ? "" : " ≈")
                      color: rr.modelData.reached ? "white" : "#FF5A5A" }
                Txt { x: 624; anchors.verticalCenter: parent.verticalCenter; text: rr.modelData.n; font.pixelSize: 16 }
                Txt { x: 714; anchors.verticalCenter: parent.verticalCenter; width: 390; elide: Text.ElideRight
                      text: rr.modelData.top; font.pixelSize: 15; color: "#B9B9C0" }
            }
        }
    }
}
