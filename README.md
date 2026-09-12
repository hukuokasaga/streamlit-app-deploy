# streamlit-app-deploy

EDF6（地球防衛軍6）のアーマー回収を補助する入力マクロと、その操作パネル（Streamlit）。

ミッション中の「歩き回ってアイテムを拾う」動作だけを自動化します。出撃・撤退・戦闘は手動です。
**オフライン（ひとりでプレイ）専用**。オンライン部屋では使わないでください。

```powershell
pip install -r requirements.txt -r requirements-local.txt
streamlit run app.py
```

初回は **🎯 調整タブ**で、キー配置（実際に押して確認）と視点の回転量（実測）を確定させます。
感度や解像度の数値を知らなくても 1〜2 分で決まり、結果は設定ファイルに書き込まれます。
手順の詳細は **[docs/EDF6_ARMOR.md](docs/EDF6_ARMOR.md)** を参照してください。

停止は **F12**（ゲームが最前面でも効きます）、一時停止は **F11**。
ゲーム以外のウィンドウが前に出たときは自動で待機します。

## 構成

| パス | 役割 |
|---|---|
| `app.py` | Streamlit 操作パネル（実行 / 調整 / 設定 / 画面認識セットアップ） |
| `configs/edf6_ranger_sweep.json` | レンジャー用の巡回パターンとキー割り当て |
| `edf6_farm/runner.py` | 設定を読んで手順を実行するマクロエンジン、安全装置 |
| `edf6_farm/win_input.py` | SendInput によるキー・マウス送信（Windows） |
| `edf6_farm/screen.py` | 画面キャプチャとテンプレート照合 |
| `edf6_farm/backends.py` | キーボード / 仮想コントローラー / dry-run |
| `run_farm.py`, `tools/capture.py` | コマンドライン版 |
