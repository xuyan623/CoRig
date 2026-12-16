import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtCore

ApplicationWindow {
    id: window
    required property var layoutSpec
    required property string settingsPath
    property bool preview: false
    property int showCount: 0
    property int activationCount: 0
    property bool closedByUser: false
    width: 1200
    height: 760
    color: Theme.canvas
    palette.base: rigPalette.input
    palette.window: Theme.panel
    palette.button: Theme.raised
    palette.dark: Theme.muted
    palette.buttonText: Theme.text
    palette.text: Theme.text
    palette.windowText: Theme.text
    palette.highlight: Theme.blue
    palette.highlightedText: rigPalette.on_accent
    palette.placeholderText: Theme.muted
    visible: !backgroundOnly
    Component.onCompleted: {
        if (!backgroundOnly) {
            width = Math.min(width, Screen.desktopAvailableWidth - 24)
            height = Math.min(height, Screen.desktopAvailableHeight - 64)
        }
    }
    onVisibleChanged: if (visible) showCount++
    onActiveChanged: if (active) activationCount++
    onClosing: closedByUser = true

    component Tile: Loader {
        required property var spec
        sourceComponent: spec.kind === "view" ? panel : spec.kind === "tabs" ? tabs :
                         spec.kind === "grid" ? grid : split
    }
    Component {
        id: panel
        Rectangle {
            id: card
            enabled: !window.preview
            property var spec: parent.spec
            // A tab or a composite instrument can supply its own heading and surface.
            readonly property bool bare: spec.style.chrome === false
            color: bare ? Theme.canvas : Theme.panel
            radius: bare ? 0 : rigPalette.radius
            border.color: bare ? "transparent" : Theme.border
            clip: true
            Text {
                x: 12
                y: 6
                visible: !card.bare
                text: card.spec.label
                color: Theme.blue
                font.bold: true
                font.pixelSize: 14
            }
            // Preserve a panel's design size on small screens without clipping its controls.
            Flickable {
                anchors.fill: parent
                anchors.margins: card.bare ? 0 : 8
                anchors.topMargin: card.bare ? 0 : 30
                clip: true
                interactive: false
                id: viewport
                readonly property real zoom: Math.max(0.72, Math.min(1,
                    width / Math.max(1, card.spec.style.minWidth || 1),
                    height / Math.max(1, card.spec.style.minHeight || 1)))
                contentWidth: Math.max(width, zoom * (card.spec.style.minWidth || 0))
                contentHeight: Math.max(height, zoom * (card.spec.style.minHeight || 0))
                ScrollBar.horizontal: ScrollBar {}
                ScrollBar.vertical: ScrollBar {}
                BuiltinView {
                    scale: viewport.zoom
                    transformOrigin: Item.TopLeft
                    width: viewport.contentWidth / scale
                    height: viewport.contentHeight / scale
                    nodeId: card.spec.node
                    viewKey: card.spec.view
                    viewProperties: {
                        const options = Object.assign({}, card.spec.style)
                        if (options.color && rigPalette[options.color]) options.color = rigPalette[options.color]
                        return options
                    }
                }
            }
        }
    }
    Component {
        id: grid
        GridLayout {
            property var spec: parent.spec
            columns: spec.columns
            rowSpacing: 8
            columnSpacing: 8
            Repeater {
                model: parent.spec.items
                Tile {
                    required property var modelData
                    spec: modelData
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.preferredWidth: 1
                    Layout.preferredHeight: 1
                }
            }
        }
    }
    Component {
        id: split
        SplitView {
            id: divider
            property var spec: parent.spec
            orientation: spec.kind === "row" ? Qt.Horizontal : Qt.Vertical
            handle: Rectangle {
                implicitWidth: 6
                implicitHeight: 6
                color: SplitHandle.pressed ? Theme.blue : SplitHandle.hovered ? Theme.border : Theme.canvas
            }
            Settings {
                id: storage
                location: window.settingsPath
                category: window.objectName + "/" + divider.spec.key
                property var sizes
            }
            Component.onCompleted: Qt.callLater(function(){if (storage.sizes) divider.restoreState(storage.sizes)})
            onResizingChanged: if (!resizing) storage.sizes = saveState()
            Repeater {
                model: divider.spec.items
                Tile {
                    required property var modelData
                    spec: modelData
                    SplitView.minimumHeight: 34
                    SplitView.minimumWidth: 50
                    SplitView.preferredHeight: modelData.style?.preferredHeight || divider.height / divider.spec.items.length
                    SplitView.preferredWidth: modelData.style?.preferredWidth || divider.width / divider.spec.items.length
                }
            }
        }
    }
    Component {
        id: tabs
        ColumnLayout {
            id: deck
            property var spec: parent.spec
            TabBar {
                id: selector
                objectName: "tabs." + deck.spec.key
                Layout.fillWidth: true
                Repeater {
                    model: deck.spec.items
                    TabButton {
                        required property var modelData
                        implicitHeight: 38
                        text: modelData.label
                        contentItem: Text {
                            text: parent.text
                            font.pixelSize: 14
                            font.bold: parent.checked
                            color: parent.checked ? Theme.text : Theme.muted
                            verticalAlignment: Text.AlignVCenter
                            horizontalAlignment: Text.AlignHCenter
                        }
                        background: Rectangle {
                            color: parent.checked || parent.hovered ? Theme.raised : Theme.panel
                            Rectangle {
                                width: parent.width; height: 2
                                anchors.bottom: parent.bottom
                                color: parent.parent.checked ? Theme.blue : "transparent"
                            }
                        }
                    }
                }
            }
            StackLayout {
                currentIndex: selector.currentIndex
                Layout.fillHeight: true
                Layout.fillWidth: true
                Repeater {
                    model: deck.spec.items
                    Tile { required property var modelData; spec: modelData }
                }
            }
        }
    }
    Tile { anchors.fill: parent; anchors.margins: 10; spec: window.layoutSpec }
}
