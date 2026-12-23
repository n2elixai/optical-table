[English](README.md) | [Türkçe](README.tr.md) | [简体中文](README.zh.md) | [हिन्दी](README.hi.md) | [Español](README.es.md) | [العربية](README.ar.md) | [Français](README.fr.md) | [বাংলা](README.bn.md) | [Português](README.pt.md) | [Bahasa Indonesia](README.id.md) | [Deutsch](README.de.md) | **日本語** | [License](LICENSE)

# 光学テーブル

無料の Blender アドオンです。実物に触れる前に、仮想の光学テーブルで光学系を組み、光がどこへ進むかを確認できます。レーザー、レンズ、ミラー、回折格子、干渉、回折を、実寸の 3D でリアルタイムに計算します。12 言語に対応しています。

![光学テーブル](docs/images/cover.jpg)

> **試用版です。** 正式版の公開前に、光学に携わる方に試していただきたいと考えています。[10 分間の試用手順](docs/TRIAL.md)（英語）を行い、すべて正常に動いた場合も[結果をお知らせください](https://github.com/n2elixai/optical-table/issues/new/choose)。Windows と Linux での報告、実際の光学系との比較が特に役立ちます。

| | |
|---|---|
| ![干渉](docs/images/interferometer.png) 干渉 | ![回折](docs/images/diffraction.png) 回折 |
| ![カメラとパワーメーター](docs/images/spectrometer.png) カメラとパワーメーター | ![印刷できる配置図](docs/images/layout-plan.png) 印刷できる配置図 |

**動作確認：** macOS の Blender 4.2 LTS と 5.3 で確認しました。Windows と Linux では自動テストのみを実行しており、画面を人が確認したことはまだありません。結果は教科書の式と[文献の 24 の光学系](literature/COMPARISON.md)（英語）と比較しました。実測した光学系との比較はまだありません。

## インストール

1. [リリースページ](https://github.com/n2elixai/optical-table/releases)から `optical_table-0.12.0.zip` をダウンロードします。展開しないでください。
2. Blender で Edit > Preferences > Get Extensions > 右上の矢印 > **Install from Disk** を開き、ファイルを選びます。
3. 3D ビューで **N** を押し、**Optics** タブを開きます。言語は上部の地球アイコンのリストで選べます。

## はじめに

1. **新しい光学テーブル** をクリックし、空のテーブルか、**ミラー + レンズ** などのサンプルを選びます。
2. 部品を追加すると、3D カーソルに最も近い穴に置かれます。
3. **G** で移動、**R Z** で回転します。光線はすぐに更新されます。**穴に合わせる** で 25 mm 間隔の穴にそろえます。
4. データシートの寸法を入力します。拡大縮小（S）は使わないでください。
5. **結果** で、スクリーン上の位置、スポットサイズ、パワー、光路を確認できます。

詳しい説明書：[English](README.md) · [Türkçe](README.tr.md)

## 計算に含まれないもの

- レンズやミラーの縁での回折。回折するのはアイリスだけです。
- 非常に大きな回折角。計算は近軸近似です。
- レンズの収差による干渉縞。
- ガラス内部の吸収。

この翻訳は、まだ母語話者の確認を受けていません。[修正を提案する](https://github.com/n2elixai/optical-table/issues/new/choose)。

## ライセンス

GPL-3.0-or-later。[LICENSE](LICENSE) を参照してください。付属のガラスデータは CC0 です（refractiveindex.info）。このアドオンは Blender や部品メーカーとは関係ありません。
