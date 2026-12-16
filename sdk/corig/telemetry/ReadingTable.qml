import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Fixed delegates avoid rebuilding the scene on each device frame.
ColumnLayout {
    id: table
    required property var headers
    required property var rows
    property var tones: []
    property int digits: 3
    spacing: 1
    Repeater {
        model: table.rows.length + 1
        Rectangle {
            id: stripe
            required property int index
            property var cells: index ? table.rows[index-1] : table.headers
            Layout.fillWidth: true
            Layout.fillHeight: true
            implicitHeight: 29
            color: !index ? rigPalette.raised : hover.hovered ? rigPalette.hover :
                   index%2 ? rigPalette.surface : rigPalette.input
            HoverHandler { id: hover }
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                Repeater {
                    model: table.headers.length
                    Label {
                        required property int index
                        readonly property var datum: stripe.cells?.[index]
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        horizontalAlignment: index ? Text.AlignRight : Text.AlignLeft
                        font.family: stripe.index && typeof datum === "number" ? "Consolas" : rigPalette.family
                        font.pixelSize: stripe.index ? 14 : 12
                        color: !stripe.index || datum == null ? rigPalette.muted :
                               (!index ? table.tones[stripe.index-1] : null) || rigPalette.text
                        text: typeof datum === "number" ? datum.toFixed(table.digits) : datum ?? "—"
                        elide: Text.ElideRight
                        ToolTip.visible: cellHover.hovered && truncated
                        ToolTip.text: text
                        HoverHandler { id: cellHover }
                    }
                }
            }
        }
    }
}
