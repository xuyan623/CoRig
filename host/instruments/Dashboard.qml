import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtCore

ApplicationWindow {
    id: window
    required property var layoutSpec
    required property string settingsPath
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
            property var spec: parent.spec
            color: Theme.panel
            radius: rigPalette.radius
            border.color: Theme.border
            clip: true
            Text {
                x: 12
                y: 6
                text: card.spec.label
                color: Theme.blue
                font.bold: true
                font.pixelSize: 14
            }
            BuiltinView {
                anchors.topMargin: 31
                anchors.fill: parent
                anchors.margins: 10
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
                    SplitView.preferredHeight: divider.height / divider.spec.items.length
                    SplitView.preferredWidth: divider.width / divider.spec.items.length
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
                Layout.fillWidth: true
                Repeater {
                    model: deck.spec.items
                    TabButton { required property var modelData; text: modelData.label }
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
