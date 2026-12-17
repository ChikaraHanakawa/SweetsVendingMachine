# SweetsVendingMachine-研究室菓子自販機システム

PaSoRi（Sony RC-S380）で学生証（FeliCa）を読み取って利用者を認証し，研究室の菓子を
払い出す自動販売機システムです．利用は一人一日一個に制限し，払い出しやレーン選択に
あわせてずんだもんの音声・効果音を再生します．あわせて21:30に退室を促すチャイムを鳴らします．

C++で動作予定．学生証の読み取りにはPasoriを持ちます．
音声再生は SFML，利用者情報は Notion API による管理を予定しています．

## 想定する動作（自販機としての最終形）

1. NFCリーダーに学生証をかざす
2. FeliCaから学籍番号を読み取る
3. Notion上の学生データベースと照合し，登録メンバーか，当日まだ利用していないかを判定する
4. GUI（WPF）でレーン（商品）を選択する
5. Arduino 経由でモータを制御し，選択されたレーンから商品を1個払い出す
6. 払い出しにあわせて効果音を再生し，利用記録を更新する（毎日0時にリセット）
7. 21:30に退室を促すチャイムを再生する

![システム構成図](assets/SweetsVendingMachine-SystemConfigurationDiagram.png)

## 筐体（ハードウェア）

3Dプリンタ製．4レーンで袋菓子を螺旋状のリングで落とす．
- TTモータ（DCギヤモータ）
- Pasori (RC-S380)
- Raspberry Pi5 (8GB)
- Urduino Uno minima

## 依存関係

### システムパッケージ

```bash
# Ubuntu / Debian
sudo apt -y update
sudo apt install cmake libsfml-dev
sudo apt install build-essential libusb-1.0-0-dev usbutils
```

### Python パッケージ

`uv` で管理しています．未インストールの場合は導入してください．

```bash
pip install uv
```

依存パッケージはリポジトリルートで `uv sync` を実行すると，`pyproject.toml` / `uv.lock` に
従って仮想環境（`.venv`）に一括導入されます（後述のビルド手順を参照）．

## USBデバイスの権限設定（Linux）

一般ユーザーが PaSoRi（RC-S380）にアクセスできるよう，udev ルールを設定します．

```bash
# udev ルール作成（RC-S380: idVendor=054c, idProduct=06c1）
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="054c", ATTRS{idProduct}=="06c1", MODE="0666", GROUP="plugdev"' \
    | sudo tee /etc/udev/rules.d/99-pasori.rules

# ルール反映
sudo udevadm control --reload-rules
sudo udevadm trigger

# ユーザーを plugdev グループに追加
sudo usermod -aG plugdev $USER

# グループ確認（plugdev が含まれていれば OK）
groups
```

> グループ変更を反映するには一度ログアウト・ログインが必要です．

### 動作確認

```bash
python3 -c "import nfc; nfc.ContactlessFrontend('usb')"
```

エラーが出なければ認識されています．

## ビルド

```bash
# リポジトリのルートで実行
uv sync                                            # Python 仮想環境と依存パッケージを準備

mkdir build && cd build
cmake -DPython_EXECUTABLE=../.venv/bin/python ..   # CMake 設定
make                                               # ビルド
```

ビルドに成功すると `build/entry_system` が生成されます．

## 実行

wav ファイルのパスが相対パスのため，**プロジェクトルートからの実行を推奨**します．

```bash
# プロジェクトルートから実行（推奨）
./build/entry_system
```

```bash
# build ディレクトリから実行する場合
cd build
./entry_system
```

カードをかざすと学籍番号が読み取られ，登録／未登録に応じた音声が再生されます
（払い出し等は実装後に動作します）．
終了するには `Ctrl+C` を押してください．

## 音量調整
alsamixer -c 1
↑で音量を上げる．Mでミュート解除．

## メンバー登録
検討中．

## ディレクトリ構成

```
```
