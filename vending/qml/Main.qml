import QtQuick
import QtQuick.Controls

Window {
    visible: true
    width: 800
    height: 480
    color: "#15202B"
    title: "SweetsVendingMachine"

    Column {
        anchors.centerIn: parent
        width: parent.width * 0.9
        spacing: 40

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: "学生証をかざしてください"
            color: "white"
            font.pixelSize: 44
            font.bold: true
        }

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            text: controller.message
            color: "#FFE082"
            font.pixelSize: 32
        }

        // dev_mode のときだけ: 学籍番号を手で入れて「かざした」ことにする
        Row {
            visible: controller.devMode
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 16

            TextField {
                id: fakeId
                width: 300
                font.pixelSize: 24
                placeholderText: "ダミー学籍番号"
                onAccepted: send.clicked()
            }

            Button {
                id: send
                text: "かざす"
                font.pixelSize: 24
                onClicked: {
                    controller.injectCard(fakeId.text)
                    fakeId.clear()
                }
            }
        }
    }
}
