# SweetsVendingMachine-研究室菓子自販機システム

PaSoRi（RC-S380）で学生証（FeliCa）を読み取って利用者を認証し，研究室の菓子を払い出す自動販売機です．
利用は一人一日一個．払い出しにあわせてずんだもんの音声を再生し，21:30 に退室を促すチャイムを鳴らします．

Raspberry Pi 側は Python（GUI は PySide6 + QML），モータの制御は Arduino が行います．

## 構成

図は [`docs/diagrams/`](docs/diagrams/) の `.drawio` から書き出した SVG です．図を直したら SVG も書き出し直してください（`drawio -x -f svg -o docs/diagrams/<名前>.svg docs/diagrams/<名前>.drawio`）．

### 全体構成

![全体構成](docs/diagrams/system.svg)

### ソフトウェア構成（`vending/`）

![ソフトウェア構成](docs/diagrams/software.svg)

### 画面の状態遷移

![画面の状態遷移](docs/diagrams/state.svg)

## 動作環境

- Raspberry Pi 5 + Ubuntu 24.04，タッチパネル，スピーカー，PaSoRi RC-S380，Arduino
- Python 3.12（[uv](https://docs.astral.sh/uv/) で管理）
- 筐体は [`hardware/`](hardware/) を参照

## セットアップ

```bash
pip install uv
uv sync

# USB の権限（PaSoRi・Arduino）．反映には再ログインが必要
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="054c", ATTRS{idProduct}=="06c1", MODE="0666", GROUP="plugdev"' \
    | sudo tee /etc/udev/rules.d/99-pasori.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
sudo usermod -aG plugdev,dialout $USER

# 設定ファイル
cp config.example.toml config.toml
```

`config.toml` の主な項目:

| 項目 | 内容 |
|---|---|
| `[app] dev_mode` | 画面にダミーの学籍番号の入力欄を出す（開発用） |
| `[app] admin_ids` | 管理者の学籍番号（かざすと在庫の管理画面） |
| `[serial] enabled` | `true`: Arduino で払い出す / `false`: ダミー |
| `[chime] time` | 退室チャイムの時刻 |
| `[[lanes]]` | レーンごとの番号・名前・容量 |

`database/` に置くもの（`wav/` 以外は Git 管理外）:

| ファイル | 内容 |
|---|---|
| `member.csv` | メンバー一覧（`学籍番号,氏名`）．手で作る |
| `wav/*.wav` | 音声（VOICEVOX:ずんだもん）．`tools/make_voices.py` で作る．Git 管理 |
| `usage.csv`・`inventory.json`・`vending.log` | 利用記録・在庫・ログ．自動で作られる |

## 実行・テスト

```bash
uv run vending     # 起動（Ctrl+C か，管理画面の「アプリ終了」で終了）
uv run pytest      # テスト
```

## 自動起動（Raspberry Pi）

```bash
mkdir -p ~/.config/systemd/user
cp deploy/vending.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now vending.service
```

## ディレクトリ構成

```
vending/          Raspberry Pi 側のアプリ（uv run vending）
tests/            テスト（uv run pytest）
deploy/           自動起動の設定（systemd）
tools/            音声の生成（make_voices.py）
docs/diagrams/    構成図（.drawio が元データ，.svg は書き出し）
hardware/         筐体（3D プリント部品）
database/         メンバー・記録・ログ（Git 管理外），音声 wav/（Git 管理）
src/ include/ CMakeLists.txt   旧 C++ 版（削除予定）
```

## クレジット

音声: VOICEVOX:ずんだもん
