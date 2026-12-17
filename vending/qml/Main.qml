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
    property string adminTab: "stock"  // 管理画面で開いているタブ
    property bool showRegistered: false  // 管理画面の「カード」で，登録済みの人を見ている
    property string cancelling: ""       // 「取り消す」を 1 回押した行（もう 1 回押すと取り消す）
    onShowRegisteredChanged: cancelling = ""
    onAdminTabChanged: {
        showRegistered = false
        cancelling = ""
    }
    onStChanged: if (st !== "ADMIN") adminTab = "stock"

    // 待機画面に出す日時と利用人数（待機中だけ 1 秒ごとに更新する）
    property date now: new Date()
    property int todayCount: 0
    Timer {
        interval: 1000
        repeat: true
        running: st === "IDLE"
        triggeredOnStart: true
        onTriggered: {
            now = new Date()
            todayCount = controller.todayCount()
        }
    }

    // ---- ロゴ ----
    Image {
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.margins: 24
        width: 96
        source: "assets/logo.png"
        fillMode: Image.PreserveAspectFit
        mipmap: true
    }

    // ---- 日付と時刻（待機中） ----
    Column {
        visible: st === "IDLE"
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.margins: 24

        Text {
            anchors.right: parent.right
            text: Qt.formatDate(now, "M月d日") + "（" + "日月火水木金土"[now.getDay()] + "）"
            color: "#B0BEC5"
            font.pixelSize: 22
        }
        Text {
            anchors.right: parent.right
            text: Qt.formatTime(now, "HH:mm")
            color: "white"
            font.pixelSize: 44
            font.bold: true
        }
    }

    // ---- 見出し ----
    Text {
        id: header
        anchors.top: parent.top
        anchors.topMargin: 32
        anchors.horizontalCenter: parent.horizontalCenter
        text: st === "IDLE" ? "学生証をかざしてね！"
            : st === "CHOOSE" ? "どちらを使いますか？"
            : st === "CHECKING" || st === "REGISTER" ? "はじめての方ですね"
            : st === "SELECT" ? "お菓子を選んでね"
            : st === "DISPENSING" ? "準備中…"
            : st === "ADMIN" ? "管理モード"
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
        // 待機中は，カードリーダーの状態と決まりごとを出す
        readonly property bool noReader: st === "IDLE" && !controller.nfcConnected
        text: noReader ? "カードリーダーがつながっていないのだ．管理者に知らせてね"
            : st === "IDLE" ? "お菓子は 1 人 1 日 1 個までなのだ"
            : controller.message
        color: st === "ERROR" || noReader ? "#EF9A9A" : st === "IDLE" ? "#B0BEC5" : "#FFE082"
        font.pixelSize: st === "IDLE" ? 22
            : st === "SELECT" || st === "ADMIN" || st === "REGISTER" ? 28 : 40
        font.bold: true
    }

    // ---- 中央: 状態ごとの表示 ----
    Item {
        anchors.top: message.bottom
        anchors.bottom: bottomBar.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 24

        // 待機中: カードのかざし方
        CardReader {
            visible: st === "IDLE"
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -4  // 上の案内文と下の枠に重ならないように
        }

        // 管理者: お菓子か管理画面かを選ぶ
        Row {
            visible: st === "CHOOSE"
            anchors.centerIn: parent
            spacing: 40

            BigButton {
                width: 360; height: 160
                text: "お菓子を受け取る"
                fontSize: 32
                onClicked: controller.chooseUser()
            }
            BigButton {
                width: 360; height: 160
                text: "管理画面を開く"
                fontSize: 32
                baseColor: "#607D8B"
                onClicked: controller.chooseAdmin()
            }
        }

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

        // 払い出し中・初めてのカードの確認中
        AnimatedImage {
            visible: st === "DISPENSING" || st === "CHECKING"
            playing: visible
            anchors.centerIn: parent
            width: 240
            height: 240
            source: "assets/zunda-preparing.gif"
            fillMode: Image.PreserveAspectFit
        }

        // 管理画面（在庫の調整）
        Column {
            visible: st === "ADMIN" && adminTab === "stock"
            anchors.centerIn: parent
            spacing: 12

            Repeater {
                model: controller.lanes

                Row {
                    spacing: 16

                    Text {
                        width: 240
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData.id + ". " + modelData.name
                        color: "white"
                        font.pixelSize: 28
                        elide: Text.ElideRight
                    }
                    Text {
                        width: 110
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData.stock + " / " + modelData.capacity
                        color: modelData.soldOut ? "#EF9A9A" : "#FFE082"
                        font.pixelSize: 28
                        font.bold: true
                    }
                    Button {
                        width: 72; height: 56
                        text: "−"
                        font.pixelSize: 28
                        onClicked: controller.adjustStock(modelData.id, -1)
                    }
                    Button {
                        width: 72; height: 56
                        text: "+"
                        font.pixelSize: 28
                        onClicked: controller.adjustStock(modelData.id, 1)
                    }
                    Button {
                        width: 120; height: 56
                        text: "満タン"
                        font.pixelSize: 24
                        onClicked: controller.refillLane(modelData.id)
                    }
                }
            }
        }

        // 管理画面（音声の確認）
        Grid {
            visible: st === "ADMIN" && adminTab === "sound"
            anchors.centerIn: parent
            columns: 3
            spacing: 12

            Repeater {
                model: controller.sounds

                Button {
                    width: 300; height: 56
                    enabled: modelData.exists
                    text: modelData.label + (modelData.exists ? "" : "（ファイルなし）")
                    font.pixelSize: 24
                    onClicked: controller.playSound(modelData.name)
                }
            }
            Button {
                width: 300; height: 56
                text: "チャイム（今日の曲）"
                font.pixelSize: 24
                onClicked: controller.playChime()
            }
            Button {
                width: 300; height: 56
                text: "止める"
                font.pixelSize: 24
                onClicked: controller.stopSound()
            }
        }

        // 初めてのカード: 選んだ名前でよいかを確かめる
        Row {
            visible: st === "REGISTER" && controller.registerFor !== ""
            anchors.centerIn: parent
            spacing: 40

            BigButton {
                width: 300; height: 130
                text: "はい"
                fontSize: 32
                onClicked: controller.confirmRegister()
            }
            BigButton {
                width: 300; height: 130
                text: "選び直す"
                fontSize: 32
                baseColor: "#607D8B"
                onClicked: controller.reselectPerson()
            }
        }

        // 管理画面（カードの登録）
        Text {
            visible: st === "ADMIN" && adminTab === "card" && !showRegistered && controller.withoutCard.length === 0
            anchors.centerIn: parent
            horizontalAlignment: Text.AlignHCenter
            text: "カードが未登録の人はいません\n新しい人は，Notion に氏名を書いてから\n「今すぐ同期」を押す"
            color: "#B0BEC5"
            font.pixelSize: 24
        }
        // カードが未登録の人（管理画面と，初めてのカードの登録で使う）
        Flickable {
            visible: (st === "ADMIN" && adminTab === "card" && !showRegistered)
                  || (st === "REGISTER" && controller.registerFor === "")
            anchors.left: parent.left
            anchors.right: st === "ADMIN" ? syncButton.left : parent.right
            anchors.rightMargin: st === "ADMIN" ? 16 : 0
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            contentHeight: people.height
            clip: true

            Grid {
                id: people
                x: st === "REGISTER" ? (parent.width - width) / 2 : 0
                columns: 3
                spacing: 12

                Repeater {
                    model: controller.withoutCard

                    Button {
                        width: 250; height: 60
                        text: modelData.name
                        font.pixelSize: 24
                        highlighted: controller.registerFor === modelData.id
                        font.bold: highlighted
                        onClicked: controller.selectPerson(modelData.id)
                    }
                }
            }
        }

        // 管理画面（登録済みのカード．新しい順）
        ListView {
            visible: st === "ADMIN" && adminTab === "card" && showRegistered
            anchors.left: parent.left
            anchors.right: syncButton.left
            anchors.rightMargin: 16
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            clip: true
            spacing: 6
            model: controller.registeredCards

            delegate: Row {
                spacing: 12

                Repeater {
                    model: [[200, modelData.name], [120, modelData.id], [230, modelData.at]]

                    Text {
                        width: modelData[0]
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData[1]
                        color: "white"
                        font.pixelSize: 22
                        elide: Text.ElideRight
                    }
                }
                Button {
                    width: 190; height: 50
                    text: cancelling === modelData.id ? "本当に取り消す" : "取り消す"
                    font.pixelSize: 20
                    font.bold: cancelling === modelData.id
                    onClicked: {
                        if (cancelling === modelData.id) {
                            cancelling = ""
                            controller.unregisterCard(modelData.id)
                        } else {
                            cancelling = modelData.id
                        }
                    }
                }
            }
        }
        Button {
            visible: st === "ADMIN" && adminTab === "card"
            anchors.horizontalCenter: syncButton.horizontalCenter
            anchors.top: syncButton.bottom
            anchors.topMargin: 12
            width: 140; height: 68
            text: showRegistered ? "未登録の人" : "登録済み"
            font.pixelSize: 22
            onClicked: {
                showRegistered = !showRegistered
                controller.refreshAdmin()  // 登録の途中なら，やめる
            }
        }

        // 管理画面（今日の利用．新しい順）
        Text {
            visible: st === "ADMIN" && adminTab === "usage" && controller.todayUsage.length === 0
            anchors.centerIn: parent
            text: "今日はまだ誰も受け取っていません"
            color: "#B0BEC5"
            font.pixelSize: 24
        }
        ListView {
            visible: st === "ADMIN" && adminTab === "usage"
            anchors.fill: parent
            anchors.leftMargin: 40
            clip: true
            spacing: 6
            model: controller.todayUsage

            delegate: Row {
                spacing: 12

                Repeater {
                    model: [[100, modelData.at], [260, modelData.name], [220, modelData.lane]]

                    Text {
                        width: modelData[0]
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData[1]
                        color: "white"
                        font.pixelSize: 22
                        elide: Text.ElideRight
                    }
                }
                Button {
                    width: 190; height: 50
                    text: cancelling === modelData.id ? "本当に取り消す" : "取り消す"
                    font.pixelSize: 20
                    font.bold: cancelling === modelData.id
                    onClicked: {
                        if (cancelling === modelData.id) {
                            cancelling = ""
                            controller.cancelUsage(modelData.id)
                        } else {
                            cancelling = modelData.id
                        }
                    }
                }
            }
        }

        // 管理画面（状態）
        Column {
            visible: st === "ADMIN" && adminTab === "info"
            anchors.left: parent.left
            anchors.leftMargin: 40
            anchors.verticalCenter: parent.verticalCenter
            spacing: 4

            Repeater {
                model: controller.adminInfo

                Row {
                    Text {
                        width: 200
                        text: modelData.label
                        color: "#B0BEC5"
                        font.pixelSize: 22
                    }
                    Text {
                        width: 560
                        text: modelData.value
                        color: "white"
                        font.pixelSize: 22
                    }
                }
            }
        }

        Button {
            id: syncButton
            visible: st === "ADMIN" && (adminTab === "info" || adminTab === "card") && controller.notionEnabled
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: 140; height: 68
            text: "今すぐ同期"
            font.pixelSize: 22
            onClicked: controller.syncNotion()
        }

        // 管理画面（ログ）
        Text {
            visible: st === "ADMIN" && adminTab === "log"
            anchors.fill: parent
            verticalAlignment: Text.AlignVCenter
            text: controller.recentLog
            textFormat: Text.PlainText
            color: "white"
            font.pixelSize: 14
            elide: Text.ElideRight
            clip: true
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

    // ---- 下のボタン列 ----
    Item {
        id: bottomBar
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 16
        height: 80

        // 待機中: 本日の利用人数と，お菓子の残り
        Row {
            id: infoRow
            visible: st === "IDLE"
            anchors.fill: parent
            spacing: 12

            readonly property real cellWidth:
                (width - spacing * controller.lanes.length) / (controller.lanes.length + 1)

            InfoCell {
                width: infoRow.cellWidth; height: infoRow.height
                label: "本日の利用"
                value: todayCount + " 人"
            }
            Repeater {
                model: controller.lanes

                InfoCell {
                    width: infoRow.cellWidth; height: infoRow.height
                    label: modelData.name
                    value: modelData.soldOut ? "売り切れ" : "あと " + modelData.stock + " 個"
                    valueColor: modelData.soldOut ? "#EF9A9A" : "#FFE082"
                }
            }
        }

        // 初めてのカード: 注意書き
        Text {
            visible: st === "REGISTER"
            anchors.left: parent.left
            anchors.leftMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            text: "かざした学生証の番号と日時を記録します．ほかの人の名前を選ばないでください\n名前が無いときは「やめる」を押し，管理者に伝えてください"
            color: "#B0BEC5"
            font.pixelSize: 18
        }

        // 選択をやめる
        BigButton {
            visible: st === "SELECT" || st === "CHOOSE" || st === "REGISTER"
            anchors.right: parent.right
            text: "やめる"
            baseColor: "#607D8B"
            onClicked: controller.cancel()
        }

        // 管理画面: アプリ終了 / タブ / 閉じる
        BigButton {
            visible: st === "ADMIN"
            anchors.left: parent.left
            text: "アプリ終了"
            baseColor: "#C0392B"
            onClicked: controller.quitApp()
        }
        Row {
            visible: st === "ADMIN"
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 8

            Repeater {
                model: [
                    { key: "stock", label: "在庫" },
                    { key: "usage", label: "利用" },
                    ...(controller.notionEnabled ? [{ key: "card", label: "カード" }] : []),
                    { key: "sound", label: "音声" },
                    { key: "info", label: "状態" },
                    { key: "log", label: "ログ" }
                ]

                Button {
                    width: 84; height: 68  // 6 個並べても，左右のボタンに重ならない幅
                    text: modelData.label
                    font.pixelSize: 24
                    highlighted: adminTab === modelData.key
                    font.bold: highlighted
                    onClicked: {
                        adminTab = modelData.key
                        controller.refreshAdmin()
                    }
                }
            }
        }
        BigButton {
            visible: st === "ADMIN"
            anchors.right: parent.right
            text: "閉じる"
            baseColor: "#607D8B"
            onClicked: controller.closeAdmin()
        }
    }
}
