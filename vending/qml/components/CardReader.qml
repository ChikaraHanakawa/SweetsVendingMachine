import QtQuick

// 待機中の表示．学生証が読み取り部に近づく動きで，かざし方を示す
Item {
    id: root
    width: 300
    height: 270

    // 読み取り部
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        width: 240; height: 140
        radius: 18
        color: "#1E2D3B"
        border.color: "#4A90D9"
        border.width: 3

        // 電波
        Repeater {
            model: 3
            Rectangle {
                anchors.centerIn: parent
                width: 40 + index * 36; height: width
                radius: width / 2
                color: "transparent"
                border.color: "#8FBCE8"
                border.width: 3
                SequentialAnimation on opacity {
                    running: root.visible
                    loops: Animation.Infinite
                    PauseAnimation { duration: index * 220 }
                    NumberAnimation { from: 0.15; to: 1; duration: 350 }
                    NumberAnimation { to: 0.15; duration: 700 }
                    PauseAnimation { duration: (2 - index) * 220 }
                }
            }
        }
    }

    // 学生証
    Rectangle {
        width: 165; height: 105
        radius: 11
        anchors.horizontalCenter: parent.horizontalCenter
        color: "white"
        border.color: "#90A4AE"
        border.width: 2
        rotation: -6

        Rectangle { x: 2; y: 2; width: parent.width - 4; height: 22; radius: 9; color: "#4A90D9" }
        Rectangle { x: 15; y: 38; width: 38; height: 48; radius: 4; color: "#CFD8DC" }
        Rectangle { x: 65; y: 43; width: 80; height: 9; radius: 4; color: "#B0BEC5" }
        Rectangle { x: 65; y: 63; width: 58; height: 9; radius: 4; color: "#B0BEC5" }

        SequentialAnimation on y {
            running: root.visible
            loops: Animation.Infinite
            NumberAnimation { from: 10; to: 120; duration: 900; easing.type: Easing.InOutQuad }
            PauseAnimation { duration: 500 }
            NumberAnimation { to: 10; duration: 700; easing.type: Easing.InOutQuad }
            PauseAnimation { duration: 300 }
        }
    }
}
