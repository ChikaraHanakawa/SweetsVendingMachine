import QtQuick

// 待機画面の下に並べる，見出しと値の小さな枠
Rectangle {
    id: root
    property string label: ""
    property string value: ""
    property color valueColor: "white"

    radius: 12
    color: "#1E2D3B"

    Column {
        anchors.centerIn: parent
        width: parent.width - 16
        spacing: 2

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: root.label
            color: "#B0BEC5"
            font.pixelSize: 18
            elide: Text.ElideRight
        }
        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: root.value
            color: root.valueColor
            font.pixelSize: 28
            font.bold: true
        }
    }
}
