import QtQuick
import Nhl27
import ".."

// BE A PRO · ENERGY & HEALTH: weekly planner (where the energy goes -> TP / XFP / Health / meters), the rules, and the
// X-Factor price ladder. The pro's own Energy and Health are in the save after his first game.
Item {
    id: pg
    readonly property var d: BeAPro.energyPlan || ({})
    readonly property var r: pg.d.res || ({})
    readonly property var ru: pg.d.rules || ({})
    readonly property real ex: win.extra
    readonly property color acc: BeAPro.info.accent || "white"

    // ------------------------------------------------------------ planner
    Panel {
        id: plP
        visible: !!BeAPro.info.ready
        x: 96; y: 200; width: 880; height: 480
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "WEEKLY PLAN · USES PER WEEK" }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "Same plan every week from the Energy and Health in the save. A training use costs 3 energy: 12 energy gave exactly one point in a played career. The weekly energy is added, not a reset (at most 12). What games cost in Health is not counted." }
            Unv { anchors.verticalCenter: parent.verticalCenter }
        }
        Column {
            x: 24; y: 62; spacing: 0
            Repeater {
                model: pg.d.alloc || []
                Item {
                    required property var modelData
                    width: 470; height: 46
                    Column { anchors.verticalCenter: parent.verticalCenter
                        Txt { text: modelData.label; font.pixelSize: 18 }
                        Small { text: modelData.effect; font.pixelSize: 12 } }
                    Step { x: 300; anchors.verticalCenter: parent.verticalCenter; value: modelData.n
                           onStep: function(dd) { BeAPro.stepAlloc(modelData.key, dd) } }
                }
            }
            Rectangle { width: 470; height: 1; color: "#22FFFFFF" }
            Item { width: 470; height: 46
                Column { anchors.verticalCenter: parent.verticalCenter
                    Txt { text: "HEALTH → ENERGY"; font.pixelSize: 18 }
                    Small { text: "−" + ((pg.ru.trade || [25, 1])[0]) + " HEALTH · +" + ((pg.ru.trade || [25, 1])[1]) + " ENERGY"; font.pixelSize: 12 } }
                Step { x: 300; anchors.verticalCenter: parent.verticalCenter; value: pg.d.trades || 0; onStep: function(dd) { BeAPro.stepTrades(dd) } } }
            Item { width: 470; height: 46
                Txt { anchors.verticalCenter: parent.verticalCenter; text: "WEEKS"; font.pixelSize: 18 }
                Step { x: 300; anchors.verticalCenter: parent.verticalCenter; value: pg.d.weeks || 1
                       onStep: function(dd) { BeAPro.setWeeks((pg.d.weeks || 1) + dd * ((pg.d.weeks || 1) >= 10 ? 5 : 1)) } } }
        }
        Rectangle { x: 520; y: 62; width: 1; height: 390; color: "#22FFFFFF" }
        Column {
            x: 548; y: 58; spacing: 2; width: 310
            Small { text: "AFTER " + (pg.d.weeks || 1) + " WEEK" + ((pg.d.weeks || 1) === 1 ? "" : "S"); color: pg.acc; font.pixelSize: 14 }
            Row { spacing: 30
                Column { Small { text: "TRAIT POINTS"; font.pixelSize: 13 }
                         Big { text: "+" + (pg.r.tp || 0); font.pixelSize: 40; color: "#3DDC5A" } }
                Column { Small { text: "X-FACTOR POINTS"; font.pixelSize: 13 }
                         Big { text: "+" + (pg.r.xfp || 0); font.pixelSize: 40; color: "#3DDC5A" } } }
            Item { width: 1; height: 6 }
            Kv { width: 310; lw: 150; label: "HEALTH"; value: (pg.r.health !== undefined ? pg.r.health : "") + " %  ·  TIER " + ((pg.r.healthTier || 0) + 1) }
            Kv { width: 310; lw: 150; label: "LOW-HEALTH PENALTY"; value: (pg.r.penalty || 0) > 0 ? "−" + pg.r.penalty : "0"
                 tint: (pg.r.penalty || 0) > 0 ? "#FFB547" : "white" }
            Kv { width: 310; lw: 150; label: "ENERGY LEFT"; value: (pg.r.energyLeft !== undefined ? pg.r.energyLeft : "") + " / " + (pg.ru.cap || 12) }
            Kv { width: 310; lw: 150; label: "BRAND"; value: "+" + ((pg.r.meters || {}).brand || 0) }
            Kv { width: 310; lw: 150; label: "MANAGEMENT"; value: "+" + ((pg.r.meters || {}).management || 0) }
            Kv { width: 310; lw: 150; label: "TEAMMATE"; value: "+" + ((pg.r.meters || {}).teammate || 0) }
            Kv { width: 310; lw: 150; label: "SKILL BAR"; value: ((pg.r.skill || {}).progress || 0) + " / " + ((pg.r.skill || {}).threshold || 97) + "  ·  LVL " + ((pg.r.skill || {}).level || 1) }
            Kv { width: 310; lw: 150; label: "X-FACTOR BAR"; value: ((pg.r.xfactor || {}).progress || 0) + " / " + ((pg.r.xfactor || {}).threshold || 97) + "  ·  LVL " + ((pg.r.xfactor || {}).level || 1) }
            Kv { width: 310; lw: 150; label: "USES SKIPPED"; value: pg.r.short || 0; tint: (pg.r.short || 0) > 0 ? "#FF5A5A" : "white" }
        }
    }

    // ------------------------------------------------------------ week by week
    Panel {
        id: wP
        visible: !!BeAPro.info.ready
        x: 96; y: 700; width: 880; height: 260 + pg.ex
        readonly property var cx: [24, 130, 260, 380, 500, 640, 760]
        Row { x: 24; y: 16; spacing: 10; BHdr { text: "WEEK BY WEEK" } }
        Repeater {
            model: ["WEEK", "ENERGY", "SPENT", "LEFT", "HEALTH", "TP", "XFP"]
            Small { required property string modelData; required property int index
                    x: wP.cx[index]; y: 46; text: modelData; color: pg.acc; font.pixelSize: 13 }
        }
        ListView {
            id: wl
            x: 0; y: 66; width: parent.width; height: parent.height - 74; clip: true
            model: pg.r.log || []
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: wr
                required property var modelData
                width: wl.width; height: 28
                Rectangle { x: 16; y: parent.height - 1; width: parent.width - 32; height: 1; color: "#12FFFFFF" }
                Repeater {
                    model: [wr.modelData.week, wr.modelData.energyStart, wr.modelData.spent, wr.modelData.energyLeft,
                            wr.modelData.health + " %", wr.modelData.tp, wr.modelData.xfp]
                    Txt { required property var modelData; required property int index
                          x: wP.cx[index]; anchors.verticalCenter: parent.verticalCenter; text: modelData; font.pixelSize: 17 }
                }
            }
        }
    }

    // ------------------------------------------------------------ rules
    Panel {
        id: rP
        visible: !!BeAPro.info.ready
        x: 996; y: 200; width: 900; height: 470
        Row {
            x: 24; y: 20; spacing: 10
            BHdr { text: "RULES" }
            Unv { anchors.verticalCenter: parent.verticalCenter }
        }
        Column {
            x: 24; y: 54; width: 400
            Kv { width: 400; lw: 200; label: "ENERGY NOW · CAP"; value: ((pg.d.now || {}).energy !== undefined && (pg.d.now || {}).energy !== null ? pg.d.now.energy : "—") + " · " + (pg.ru.cap || "") }
            Kv { width: 430; lw: 176; label: "EVERY 7TH DAY"; value: "+" + (pg.ru.weekly || 6) + " ENERGY  ·  +" + (pg.ru.weeklyLow || 5) + " < 25 % HEALTH" }
            Kv { width: 400; lw: 200; label: "HEALTH START"; value: (pg.ru.health || "") + " %" }
            Kv { width: 400; lw: 200; label: "HEALTH PER DAY"; value: "+" + (pg.ru.daily || "") }
            Kv { width: 400; lw: 200; label: "HEALTH ACTIVITY"; value: "+" + (pg.ru.healthGain || "") + " PER ENERGY" }
            Kv { width: 400; lw: 200; label: "TRAINING BAR"; value: "+25 / USE · 95 + 2 × LEVEL" }
        }
        Small { x: 24; y: 236; text: "TRAINING USES → POINTS"; color: pg.acc; font.pixelSize: 13 }
        Row {
            x: 24; y: 258; spacing: 18
            Repeater { model: pg.d.training || []
                Column { required property var modelData
                    Small { text: modelData.uses + " USES"; font.pixelSize: 12 }
                    Txt { text: modelData.points; font.pixelSize: 22; font.weight: Font.ExtraBold } } }
        }
        // Health tiers
        Small { x: 460; y: 54; text: "HEALTH TIER"; color: pg.acc; font.pixelSize: 13 }
        Small { x: 610; y: 54; text: "PENALTY"; color: pg.acc; font.pixelSize: 13 }
        Info { x: 680; y: 52; tip: "What low Health takes off, by the game's text off ratings: 20 at 0 % Health, 0 at 100 %." }
        Column {
            x: 460; y: 76
            Repeater { model: pg.d.healthTiers || []
                Item { required property var modelData; required property int index
                    width: 410; height: 24
                    Txt { text: (index + 1) + ".  " + modelData.lo + "–" + modelData.hi + " %"; font.pixelSize: 16 }
                    Txt { x: 150; text: modelData.penHi > 0 ? "−" + modelData.penHi + " … −" + modelData.penLo : "0"; font.pixelSize: 16
                          color: modelData.penHi > 10 ? "#FF5A5A" : modelData.penHi > 0 ? "#FFB547" : "#3DDC5A" } } }
        }
        // likeability tiers
        Small { x: 460; y: 260; text: "LIKEABILITY"; color: pg.acc; font.pixelSize: 13 }
        Small { x: 610; y: 260; text: "ENERGY / +6.5"; color: pg.acc; font.pixelSize: 13 }
        Small { x: 740; y: 260; text: "DECAY / DAY"; color: pg.acc; font.pixelSize: 13 }
        Column {
            x: 460; y: 282
            Repeater { model: pg.d.meterTiers || []
                Item { required property var modelData
                    width: 410; height: 24
                    Txt { text: (modelData.lo > 0 ? "+" : "") + modelData.lo + " … " + (modelData.hi > 0 ? "+" : "") + modelData.hi; font.pixelSize: 16 }
                    Txt { x: 150; text: modelData.cost; font.pixelSize: 16 }
                    Txt { x: 280; text: "−" + modelData.decay.toFixed(2); font.pixelSize: 16; color: "#C9C9D0" } } }
        }
    }

    // ------------------------------------------------------------ X-Factors
    Panel {
        id: xP
        visible: !!BeAPro.info.ready
        x: 996; y: 690; width: 900; height: 270 + pg.ex
        Row {
            x: 24; y: 16; spacing: 10
            BHdr { text: "X-FACTORS · 3 SLOTS" }
            Info { anchors.verticalCenter: parent.verticalCenter
                   tip: "Buying or upgrading costs the FULL price of the new tier (1, then 3, then 6: Elite costs 10 XFP in all). USES = X-Factor Training uses to earn that many XFP from scratch." }
            Unv { anchors.verticalCenter: parent.verticalCenter }
        }
        Repeater {
            model: ["TIER", "PRICE", "TOTAL", "USES"]
            Small { required property string modelData; required property int index
                    x: [24, 190, 280, 370][index]; y: 48; text: modelData; color: pg.acc; font.pixelSize: 13 }
        }
        Column {
            x: 24; y: 68
            Repeater { model: pg.d.ladder || []
                Item { required property var modelData
                    width: 420; height: 30
                    Txt { text: modelData.tier + ". " + modelData.name; font.pixelSize: 18 }
                    Txt { x: 166; text: modelData.price + " XFP"; font.pixelSize: 18 }
                    Txt { x: 256; text: modelData.total; font.pixelSize: 18; font.weight: Font.ExtraBold }
                    Txt { x: 346; text: modelData.uses; font.pixelSize: 18; color: "#C9C9D0" } } }
        }
        Flow {
            x: 470; y: 48; width: 406; height: parent.height - 56; spacing: 5; clip: true
            Repeater { model: pg.d.xfNames || []
                Tag { required property string modelData; text: modelData; tint: "#C9C9D0"; tip: "" } }
        }
    }
}
