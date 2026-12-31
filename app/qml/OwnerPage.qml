import QtQuick
import Nhl27

// Owner mode & finances (advice only): owner goals with the actual now and the grade today, the job score
// and the season-books preview, finances (cash = profit so far), fans, prices against the defaults, amenities
// (nhl27core.owner). "≈" = ESTIMATE; the rest is from the save or the game's code.
Item {
    id: op
    readonly property var i: Owner.info || ({})
    readonly property real ex: win.extra

    Row {
        x: 420; y: 152; spacing: 10
        Txt { anchors.verticalCenter: parent.verticalCenter; color: "#B9B9C0"; font.weight: Font.DemiBold; font.pixelSize: 20
              text: op.i.ready ? op.i.club + "  ·  " + op.i.date : (op.i.error ? "COULD NOT READ THE OWNER SIDE: " + op.i.error : "") }
        Repeater {
            model: op.i.settings || []
            Tag { required property var modelData; anchors.verticalCenter: parent.verticalCenter; text: modelData.text
                  tint: modelData.on ? "#B9B9C0" : "#80FFFFFF" }
        }
        Info { anchors.verticalCenter: parent.verticalCenter; visible: !!op.i.ready
               tip: "≈ = estimate. Other numbers are read from the save or follow the game's code." }
    }

    // ------------------------------------------------------------ owner goals + job score
    Panel {
        x: 96; y: 200; width: 820; height: 760 + op.ex; clip: true
        Hdr { x: 24; y: 22; text: "OWNER GOALS" + (op.i.nGoals ? " · " + op.i.nGoals : "") }
        Txt { x: 24; y: 70; visible: (op.i.nGoals || 0) === 0; text: op.i.ownerOn ? "NO OWNER GOALS IN THIS SAVE" : "OWNER MODE IS OFF"
              color: "#B9B9C0"; font.pixelSize: 19 }
        Column {
            x: 24; y: 58; width: 772; spacing: 6
            Repeater {
                model: op.i.goals || []
                Item {
                    id: gr
                    required property var modelData
                    width: 772; height: 64
                    Column {
                        width: 420; anchors.verticalCenter: parent.verticalCenter
                        Txt { width: 420; elide: Text.ElideRight; text: gr.modelData.name; font.pixelSize: 21; font.weight: Font.ExtraBold }
                        Small { width: 420; elide: Text.ElideRight; font.pixelSize: 14
                                text: "TARGET " + gr.modelData.target + "  ·  BY " + gr.modelData.deadline
                                      + (gr.modelData.range.length === 2 ? "  ·  JOB " + gr.modelData.range[0] + " TO +" + gr.modelData.range[1] : "") }
                    }
                    Column {
                        x: 440; width: 150; anchors.verticalCenter: parent.verticalCenter
                        Small { text: "ACTUAL"; font.pixelSize: 11 }
                        Txt { width: 150; elide: Text.ElideRight; text: (gr.modelData.actualEst ? "≈" : "") + gr.modelData.actual; font.pixelSize: 19 }
                    }
                    Txt { x: 600; anchors.verticalCenter: parent.verticalCenter; text: gr.modelData.state; color: gr.modelData.color
                          font.pixelSize: 18; font.weight: Font.ExtraBold }
                    Column {
                        anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                        Small { anchors.right: parent.right; text: "JOB TODAY"; font.pixelSize: 11 }
                        Txt { anchors.right: parent.right; text: (gr.modelData.gradeEst ? "≈" : "") + gr.modelData.grade; font.pixelSize: 24
                              font.weight: Font.ExtraBold
                              color: gr.modelData.grade.charAt(0) === "+" ? "#3DDC5A" : gr.modelData.grade.charAt(0) === "-" ? "#FF5A5A" : "white" }
                    }
                }
            }
        }
        // job score + the season books
        Item {
            x: 24; y: 300 + op.ex / 2; width: 772; height: 440
            Rectangle { width: parent.width; height: 1; color: "#30FFFFFF" }
            Hdr { y: 16; text: "JOB SCORE"; font.pixelSize: 13 }
            Txt { id: jobBig; y: 36; text: op.i.job || "–"; font.pixelSize: 64; font.weight: Font.ExtraBold }
            Small { x: jobBig.width + 16; y: 62; text: "TRUST " + (op.i.trust || "–"); font.pixelSize: 15 }
            Hdr { y: 128; text: "SEASON BOOKS (SUMMER)"; font.pixelSize: 13 }
            Column {
                y: 152; spacing: 6
                Repeater {
                    model: op.i.books || []
                    Row { required property var modelData; spacing: 0
                          Small { width: 210; text: modelData.label; font.pixelSize: 14 }
                          Txt { text: modelData.value; font.pixelSize: 18 } }
                }
            }
            Hdr { x: 400; y: 128; text: "CASH FOR A BOOKS TERM OF"; font.pixelSize: 13 }
            Column {
                x: 400; y: 152; spacing: 6
                Repeater {
                    model: op.i.need || []
                    Row { required property var modelData; spacing: 0
                          Txt { width: 60; text: modelData.n; font.pixelSize: 18; color: "#3DDC5A" }
                          Txt { width: 110; text: modelData.cash; font.pixelSize: 18 }
                          Small { width: 70; text: modelData.pct; font.pixelSize: 14 }
                          Small { text: "→ " + modelData.score; font.pixelSize: 14 } }
                }
            }
        }
    }

    // ------------------------------------------------------------ finances + fans
    Panel {
        x: 936; y: 200; width: 470; height: 760 + op.ex; clip: true
        Hdr { x: 24; y: 22; text: "FINANCES" }
        Column {
            x: 24; y: 56; spacing: 5
            Repeater {
                model: op.i.finances || []
                Row { required property var modelData; spacing: 0
                      Small { width: 240; text: modelData.label; font.pixelSize: 14 }
                      Txt { text: modelData.value; font.pixelSize: 18 } }
            }
        }
        Item {
            x: 24; y: 340; width: 422; height: 120
            Small { x: 0; text: "BUDGET"; font.pixelSize: 12 }
            Small { x: 200; text: "LEFT"; font.pixelSize: 12 }
            Small { x: 310; text: "SPENT"; font.pixelSize: 12 }
            Column {
                y: 20; spacing: 4
                Repeater {
                    model: op.i.budgets || []
                    Row { required property var modelData; spacing: 0
                          Small { width: 200; text: modelData.label; font.pixelSize: 14 }
                          Txt { width: 110; text: modelData.left; font.pixelSize: 17 }
                          Txt { text: modelData.spent; font.pixelSize: 17; color: "#B9B9C0" } }
                }
            }
        }
        Rectangle { x: 24; y: 470; width: 422; height: 1; color: "#30FFFFFF" }
        Hdr { x: 24; y: 486; text: "FANS"; font.pixelSize: 13 }
        Column {
            x: 24; y: 512; spacing: 5
            Repeater {
                model: op.i.fans || []
                Row { required property var modelData; spacing: 0
                      Small { width: 200; text: modelData.label; font.pixelSize: 14 }
                      Txt { width: 222; elide: Text.ElideRight; text: modelData.value; font.pixelSize: 18 } }
            }
        }
    }

    // ------------------------------------------------------------ prices + amenities
    Panel {
        x: 1426; y: 200; width: 460; height: 760 + op.ex; clip: true
        Hdr { x: 24; y: 22; text: "PRICES · " + (op.i.nPrices || 0) }
        Tag { visible: !!op.i.autoFinances; anchors.right: parent.right; anchors.rightMargin: 20; y: 18
              text: "AUTO FINANCES ON"; tint: "#B9B9C0"; tip: op.i.pricesNote || "" }
        Item {
            x: 24; y: 52; width: 412; height: 18
            Small { text: "ITEM"; font.pixelSize: 11 }
            Small { x: 200; text: "PRICE"; font.pixelSize: 11 }
            Small { x: 270; text: "DEFAULT"; font.pixelSize: 11 }
            Small { x: 350; text: "INDEX"; font.pixelSize: 11 }
        }
        ListView {
            x: 24; y: 72; width: 412; height: 380 + op.ex / 2; clip: true; boundsBehavior: Flickable.StopAtBounds
            model: op.i.prices || []
            delegate: Item {
                required property var modelData
                width: 412; height: 26
                Txt { width: 192; elide: Text.ElideRight; text: modelData.item; font.pixelSize: 15; color: modelData.inBand ? "white" : "#FFB547" }
                Txt { x: 200; text: modelData.saved; font.pixelSize: 15 }
                Small { x: 270; text: modelData.default; font.pixelSize: 14 }
                Small { x: 350; text: modelData.index === null || modelData.index === undefined ? "–" : modelData.index; font.pixelSize: 14 }
            }
        }
        Rectangle { x: 24; y: 470 + op.ex / 2; width: 412; height: 1; color: "#30FFFFFF" }
        Row {
            x: 24; y: 486 + op.ex / 2; spacing: 8
            Hdr { text: "AMENITIES"; font.pixelSize: 13 }
            Info { anchors.verticalCenter: parent.verticalCenter; tip: (op.i.amenitiesNote || "").toLowerCase() }
        }
        Item {
            x: 24; y: 512 + op.ex / 2; width: 412; height: 18
            Small { text: "FACILITY"; font.pixelSize: 11 }
            Small { x: 200; text: "LEVEL"; font.pixelSize: 11 }
            Small { x: 260; text: "COND."; font.pixelSize: 11 }
            Small { x: 320; text: "NEXT · COST"; font.pixelSize: 11 }
        }
        Column {
            x: 24; y: 532 + op.ex / 2; spacing: 2
            Repeater {
                model: op.i.facilities || []
                Item {
                    required property var modelData
                    width: 412; height: 24
                    Txt { width: 192; elide: Text.ElideRight; text: modelData.name; font.pixelSize: 15 }
                    Txt { x: 200; text: modelData.level === null || modelData.level === undefined ? "–" : modelData.level; font.pixelSize: 15 }
                    Txt { x: 260; text: modelData.condition === null || modelData.condition === undefined ? "–" : modelData.condition; font.pixelSize: 15
                          color: modelData.condition !== undefined && modelData.condition < 50 ? "#FFB547" : "white" }
                    Small { x: 320; width: 92; elide: Text.ElideRight; text: modelData.next; font.pixelSize: 13 }
                }
            }
        }
    }
}
