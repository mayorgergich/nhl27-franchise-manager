import QtQuick
import Nhl27
import ".."
// "unverified" badge: the number comes from the game's code / tables, not yet seen in a played game
Tag { text: "UNVERIFIED"; tint: "#FFB547"; tip: BeAPro.info.unverified || "" }
