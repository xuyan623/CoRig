import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    required property string caption
    property color tone: rigPalette.muted
    spacing: 7
    Rectangle { implicitWidth: 8; implicitHeight: 8; radius: 4; color: parent.tone }
    Label { text: parent.caption; font.pixelSize: 13; color: rigPalette.text }
}
