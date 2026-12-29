# 開発ガイド

[README](../README.md) · [セットアップ](setup.md) · [通信の図解（単体 HTML）](architecture.html)

## コードの配置

リポジトリ直下の起動ファイルは IBus の登録先、systemd の起動コマンド、設定画面の呼び出しを維持するための入口です。処理を変更する場合は `agentic_ime/` 以下を編集してください。

| ファイル | 担当 |
| --- | --- |
| `engine.py` | IBus の起動、キー処理、候補の表示、AI 応答の取り消し |
| `mozc.py` | Mozc のセッションと Linux の抽象 Unix ソケット通信 |
| `service.py` | ローカルの AI リクエスト受付、外部 API への問い合わせ |
| `common.py` / `usage.py` | 設定、応答の検証、利用量の集計 |
| `preferences.py` / `skill_settings.py` | GTK 4 と libadwaita の設定画面 |
| `skills.py` / `report.py` | 指示書の読み込み、出力条件、別画面の評価レポート |

## 入力経路

1. IBus が D-Bus 経由でキーを渡し、`Engine.do_process_key_event` が処理します。戻り値は処理済みかどうかです。確定文字列は別途 `commit_text` で渡します。
2. 通常入力では `Session.call` が Mozc に Protocol Buffers の Input を送り、Output を同期的に読みます。セッション ID が変換状態をつなぎます。
3. AI 操作では `send` が別スレッドから `$XDG_RUNTIME_DIR/agentic-ime-v2.sock` に改行区切りで JSON を 1 件送ります。サービスは必要に応じて指示書を読み、設定先へ HTTPS で送ります。応答はメインループに戻し、取り消し済みなら破棄します。

## テスト

`bash setup.sh` を済ませてから、ルートで実行します。テストは一時ホーム、専用の D-Bus セッション、ローカル Mozc を使います。AI の応答はテスト用に差し替えるため、API キーは不要です。

```sh
env -u DISPLAY -u WAYLAND_DISPLAY dbus-run-session -- .venv/bin/python -m unittest discover -s tests -v
```

変更後は GTK アプリと普段使うエディタで、Shift+Space の往復、文節の移動、選択文の採用と取り消し、生成中のフォーカス移動も確認してください。ログやスクリーンショットには公開できる例文を使います。

`.venv/bin/python -m tools.benchmark` は合成 100 例での Mozc 候補の評価です。任意の `--online` は旧候補並べ替え方式を評価します。最大 100 件を設定先に送信し、料金が発生し得ます。現在の手動生成の品質を測るテストではありません。

## 生成物と外部コード

- `.build/` は取得したソース、IBus 登録 XML、systemd ユニットの作業場所です。`.venv/` はこのプロジェクト専用です。
- `ipc/` と `protocol/` は [Debian 配布の Mozc ソース](https://deb.debian.org/debian/pool/main/m/mozc/mozc_2.28.4715.102+dfsg.orig.tar.xz) から生成されます。取得元と検証用ハッシュは [setup.sh](../setup.sh) にあります。これらは Git に含めません。再配布する場合は上流のライセンスと著作権表示を確認してください。
- 実行時の設定は `$XDG_CONFIG_HOME/agentic-ime/`（既定は `~/.config/agentic-ime/`）に保存します。個人設定や API キーはコミットしないでください。

## ローカル候補評価の測定

### Mitsume

Linux で Git、Python 3.11 以上、Rust/Cargo、CMake、C++ コンパイラが必要です。[Mozkey の採点アダプター](https://github.com/koyasi777/mozkey/tree/a8b3c1b8f8da2aa7df9506ff98515e49453e33fe/tools/mitsume) と同じ版の mitsume-engine、ggml、モデルを取得し、モデルの SHA-256 を検証します。成果物は .build 内です。Nano だけなら --medium を省きます。

```sh
.venv/bin/python -m tools.setup_mitsume --medium
mkdir -p .build/local-test/mozc
XDG_CONFIG_HOME="$PWD/.build/local-test" .venv/bin/python -m tools.local_benchmark --mitsume nano
XDG_CONFIG_HOME="$PWD/.build/local-test" .venv/bin/python -m tools.local_benchmark --mitsume medium
```

測定は100例の候補採点で、初回の起動とモデル読み込みも含めます。入力待機45msと Mozc の候補取得は除外します。CPU 4スレッドで動作し、標準入出力を利用するため HTTP サーバーは不要です。

### LFM3

llama.cpp のチャット API をループバック限定で起動します。文法制約と1トークン生成に対応したモデルを使用してください。CPU 8スレッドでの測定例です。

```sh
llama-server -m /path/to/model.gguf --alias lfm3 --host 127.0.0.1 --port 18843 -ngl 0 -np 1 -c 1024 -t 8 -tb 8 --jinja --reasoning off --repeat-penalty 1.1
```

別の端末で実行します。Mozc の学習履歴を分離し、合成例だけを使います。

```sh
mkdir -p .build/local-test/mozc
XDG_CONFIG_HOME="$PWD/.build/local-test" .venv/bin/python -m tools.local_benchmark --port 18843
```

100例について Mozc 先頭の正解数、ローカル選択の正解数、応答が120・300・500msを超えたら Mozc に戻した場合の正解数、HTTP往復の中央値・P95を表示します。入力停止後の180msと Mozc 候補取得時間は含みません。ベンチマークは設定画面のスイッチと独立しています。
