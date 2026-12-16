import QtQuick

// Null is unavailable. Only valid readings draw the proportional fill.
Rectangle {
    property var reading: null
    property real maximum: 1
    implicitHeight: 5
    radius: 2
    color: rigPalette.border
    Rectangle {
        height: parent.height
        width: parent.width * (typeof parent.reading === "number" && parent.maximum > 0 ?
                Math.max(0, Math.min(1, parent.reading / parent.maximum)) : 0)
        color: rigPalette.accent
        radius: parent.radius
    }
}
