import QtQuick
import QtQuick.Controls

ListView {
    id: log
    clip: true
    spacing: 4
    ScrollBar.vertical: ScrollBar {}
    delegate: Label {
        required property string modelData
        width: log.width - 12
        textFormat: Text.PlainText
        text: modelData
        wrapMode: Text.WrapAnywhere
        font.pixelSize: 12
        color: rigPalette.muted
    }
}
