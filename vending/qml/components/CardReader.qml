import QtQuick

// 待機中の表示．学生証を PaSoRi にタッチする動きで，かざし方を示す
Item {
    id: root
    width: 560
    height: 360

    property real move: 0  // 0: 右下で待つ  1: 読み取り部の真上
    property real lift: 1  // 1: 浮いている  0: 触れている

    Image {
        id: reader
        anchors.horizontalCenter: parent.horizontalCenter
        height: parent.height
        source: "../assets/pasori.png"
        fillMode: Image.PreserveAspectFit
        mipmap: true
    }

    // 読み取れたときに広がる光
    Repeater {
        id: rings
        model: 2
        Rectangle {
            id: ring
            property real t: 0
            function play() { ringAnim.restart() }

            x: root.width / 2 - width / 2
            y: root.height * 0.6 - height / 2
            width: 120 + 230 * t; height: width
            radius: width / 2
            color: "transparent"
            border.color: "#8FBCE8"
            border.width: 4
            opacity: t > 0 ? 1 - t : 0

            SequentialAnimation {
                id: ringAnim
                PauseAnimation { duration: index * 200 }
                NumberAnimation { target: ring; property: "t"; from: 0; to: 1; duration: 800; easing.type: Easing.OutQuad }
            }
        }
    }

    // 学生証（浮いているほど大きく，影が離れる）
    Item {
        id: card
        width: 238; height: 150
        x: root.width / 2 - width / 2 + 190 * (1 - root.move)
        y: root.height * 0.6 - height / 2 + 50 * (1 - root.move) - 16 * root.lift
        scale: 1 + 0.12 * root.lift
        rotation: -3 + 13 * (1 - root.move)

        Image {
            width: parent.width * 956 / 856; height: parent.height * 640 / 540
            x: (parent.width - width) / 2 + 2 + 12 * root.lift
            y: (parent.height - height) / 2 + 3 + 24 * root.lift
            source: "../assets/card-shadow.png"
            opacity: 0.6 - 0.25 * root.lift
        }
        Image {
            anchors.fill: parent
            source: "../assets/student-card.png"
            mipmap: true
            antialiasing: true
        }
    }

    SequentialAnimation {
        running: root.visible
        loops: Animation.Infinite

        PropertyAction { target: root; property: "move"; value: 0 }
        PropertyAction { target: root; property: "lift"; value: 1 }
        PauseAnimation { duration: 500 }
        NumberAnimation { target: root; property: "move"; from: 0; to: 1; duration: 800; easing.type: Easing.InOutCubic }
        NumberAnimation { target: root; property: "lift"; from: 1; to: 0; duration: 220; easing.type: Easing.InQuad }
        ScriptAction { script: { for (let i = 0; i < rings.count; i++) rings.itemAt(i).play() } }
        PauseAnimation { duration: 1100 }
        NumberAnimation { target: root; property: "lift"; to: 1; duration: 250; easing.type: Easing.OutQuad }
        NumberAnimation { target: root; property: "move"; to: 0; duration: 800; easing.type: Easing.InOutCubic }
    }
}
