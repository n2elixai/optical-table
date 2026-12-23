[English](README.md) | [Türkçe](README.tr.md) | [简体中文](README.zh.md) | [हिन्दी](README.hi.md) | [Español](README.es.md) | [العربية](README.ar.md) | [Français](README.fr.md) | [বাংলা](README.bn.md) | [Português](README.pt.md) | **Bahasa Indonesia** | [Deutsch](README.de.md) | [日本語](README.ja.md) | [License](LICENSE)

# Meja Optik

Add-on Blender gratis: rakit susunan optik di meja virtual dan lihat ke mana cahaya pergi sebelum menyentuh alat yang sebenarnya. Laser, lensa, cermin, kisi, interferensi, dan difraksi, dengan ukuran nyata, dalam 3D, langsung diperbarui, dan dalam 12 bahasa.

![Meja Optik](docs/images/cover.jpg)

> **Versi uji coba.** Kami mencari orang yang bekerja di bidang optik untuk mencobanya sebelum rilis penuh pertama. Silakan ikuti [uji coba 10 menit](docs/TRIAL.md) (dalam bahasa Inggris) dan [laporkan hasilnya](https://github.com/n2elixai/optical-table/issues/new/choose), meskipun semuanya berjalan baik. Laporan dari Windows dan Linux serta perbandingan dengan susunan nyata paling membantu.

| | |
|---|---|
| ![Interferensi](docs/images/interferometer.png) Interferensi | ![Difraksi](docs/images/diffraction.png) Difraksi |
| ![Kamera dan pengukur daya](docs/images/spectrometer.png) Kamera dan pengukur daya | ![Denah tata letak siap cetak](docs/images/layout-plan.png) Denah tata letak siap cetak |

**Diuji dengan:** Blender 4.2 LTS dan 5.3 di macOS. Di Windows dan Linux baru dijalankan pengujian otomatis; belum ada orang yang memeriksa jendelanya di sana. Hasil dibandingkan dengan rumus buku teks dan [24 sistem dari literatur](literature/COMPARISON.md) (dalam bahasa Inggris). Perbandingan dengan susunan terukur belum ada.

## Pemasangan

1. Unduh `optical_table-0.12.0.zip` dari [halaman rilis](https://github.com/n2elixai/optical-table/releases). Jangan diekstrak.
2. Di Blender: Edit > Preferences > Get Extensions > panah di kanan atas > **Install from Disk**, lalu pilih berkasnya.
3. Tekan **N** di tampilan 3D dan buka tab **Optics**. Pilih bahasa dari daftar berikon bola dunia di bagian atas.

## Langkah pertama

1. Klik **Meja optik baru** lalu pilih meja kosong atau contoh siap pakai, misalnya **Cermin + lensa**.
2. Tambahkan komponen: komponen diletakkan di lubang terdekat dengan kursor 3D.
3. Geser dengan **G** dan putar dengan **R Z**; sinar langsung diperbarui. **Paskan ke lubang** menyejajarkannya dengan kisi 25 mm.
4. Masukkan ukuran dari lembar data. Jangan gunakan skala (S).
5. **Hasil** menampilkan posisi, ukuran titik, daya, dan lintasan pada layar.

Panduan lengkap: [English](README.md) · [Türkçe](README.tr.md)

## Yang tidak termasuk

- Difraksi di tepi lensa dan cermin; hanya iris yang mendifraksi.
- Sudut difraksi yang sangat besar: perhitungannya paraksial.
- Pita interferensi akibat aberasi lensa.
- Penyerapan di dalam kaca.

Terjemahan ini belum diperiksa oleh penutur asli. [Usulkan perbaikan](https://github.com/n2elixai/optical-table/issues/new/choose).

## Lisensi

GPL-3.0-or-later, lihat [LICENSE](LICENSE). Data kaca yang disertakan berlisensi CC0 (refractiveindex.info). Add-on ini tidak terafiliasi dengan Blender atau produsen komponen mana pun.
