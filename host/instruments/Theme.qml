pragma Singleton
import QtQuick

// Existing SDK views read these names. Each value tracks the live application palette.
QtObject {
    readonly property bool dark: rigPalette.mode === "dark"
    readonly property color canvas: rigPalette.background
    readonly property color panel: rigPalette.surface
    readonly property color raised: rigPalette.raised
    readonly property color border: rigPalette.border
    readonly property color text: rigPalette.text
    readonly property color muted: rigPalette.muted
    readonly property color blue: rigPalette.accent
    readonly property color error: rigPalette.danger
    readonly property color green: rigPalette.success
}
