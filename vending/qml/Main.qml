import QtQuick
import QtQuick.Controls
import "components"

Window {
    id: win
    visible: true
    width: 1024
    height: 600
    color: "#15202B"
    title: "SweetsVendingMachine"

    readonly property string st: controller.state

    // ---- 見出し ----
    Text {
        id: header
        anchors.top: parent.top
        anchors.topMargin: 32
        anchors.horizontalCenter: parent.horizontalCenter
        text: st === "IDLE" ? "学生証をかざしてください"
            : st === "SELECT" ? "お菓子を選んでね"
            : st === "DISPENSING" ? "準備中…"
            : ""
        color: "white"
        font.pixelSize: 44
        font.bold: true
    }

    // ---- 案内文（Controller が決める） ----
    Text {
        id: message
        anchors.top: header.bottom
        anchors.topMargin: 16
        anchors.horizontalCenter: parent.horizontalCenter
        width: parent.width * 0.9
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        text: controller.message
        color: st === "ERROR" ? "#EF9A9A" : "#FFE082"
        font.pixelSize: st === "SELECT" ? 28 : 40
        font.bold: true
    }

    // ---- 中央: 状態ごとの表示 ----
    Item {
        anchors.top: message.bottom
        anchors.bottom: devRow.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 24

        // レーン選択
        Row {
            visible: st === "SELECT"
            anchors.centerIn: parent
            spacing: 24

            Repeater {
                model: controller.lanes

                ProductSlot {
                    productName: modelData.name
                    price: 0
                    status: modelData.soldOut ? "soldOut" : "available"
                    onPurchased: controller.selectLane(modelData.id)
                }
            }
        }

        // 払い出し中
        AnimatedImage {
            visible: st === "DISPENSING"
            playing: visible
            anchors.centerIn: parent
            width: 240
            height: 240
            source: "assets/zunda-preparing.gif"
            fillMode: Image.PreserveAspectFit
        }

        // 完了
        AnimatedImage {
            visible: st === "DONE"
            playing: visible
            anchors.centerIn: parent
            width: 240
            height: 240
            source: "assets/zunda-white.gif"
            fillMode: Image.PreserveAspectFit
        }
    }

    // ---- 選択をやめる ----
    BigButton {
        visible: st === "SELECT"
        anchors.right: parent.right
        anchors.bottom: devRow.top
        anchors.margins: 24
        text: "やめる"
        baseColor: "#607D8B"
        onClicked: controller.cancel()
    }

    // ---- dev_mode のときだけ: 学籍番号を手で入れて「かざした」ことにする ----
    Row {
        id: devRow
        visible: controller.devMode
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 16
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
