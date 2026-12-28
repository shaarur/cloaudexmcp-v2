# Claudex MCP v2

[English](README.md) · [Bahasa Melayu](README.ms.md) · **Bahasa Indonesia**

Claudex mengoordinasikan pemilik, planner/reviewer, dan coding worker melalui antrean MCP lokal. Versi pengembangan saat ini adalah **2.0.0-dev.17**. Data v2 terpisah dari Claudex v1; tugas v1 tidak diimpor secara otomatis.

## Alur kerja

1. Pemilik memilih proyek Git, agent reviewer dan agent worker, lalu menyimpan rencana yang disetujui. ID agent yang tersedia: `codex`, `claude-code`, `copilot-cli`, `cursor`, dan `opencode`. Lihat [bukti dukungan host](HOST-SUPPORT.md); memilih ID saja belum membuktikan host sudah tersambung.
2. Reviewer menyimpan diskusi dan keputusan pemilik di ledger, mengarsipkan lampiran hingga 16 MiB dengan `record_plan_attachment`, lalu membuat tugas ber-ID pendek dengan kriteria penerimaan yang dibekukan.
3. Worker mengambil tugas, memperbarui lease selama bekerja, melakukan commit, dan mengirim laporan beserta bukti. Konflik cakupan atau akses dikirim kepada reviewer, bukan langsung kepada pemilik.
4. Reviewer memeriksa commit, pengujian, gambar, dan video yang relevan. Reviewer menyimpan PASS atau FAIL dengan bukti untuk setiap kriteria. FAIL membawa instruksi perbaikan yang jelas bagi worker. Pemilik hanya diminta memutuskan hal yang memang memerlukan keputusan pemilik.
5. Setelah keputusan resmi disimpan, reviewer mengirim laporan lengkap dalam bahasa pemilik. Laporan memuat kemajuan, pemeriksaan, bukti, alasan keputusan, langkah berikutnya, dan tindakan pemilik; bagian akhirnya adalah `Powered by ClaudexMcp Version 2.0.0-dev.17`.

Dashboard menampilkan proyek, tugas yang diambil, review, dan pekerjaan selesai dalam mode **Simple** atau **Advanced**. Data antrean diperbarui setiap tiga detik. Status tugas atau lease **tidak membuktikan** proses percakapan AI masih berjalan.

## Instalasi dan penggunaan

Memerlukan Python 3.10+ dan Git. Dari checkout repo ini, jalankan:

```powershell
python launcher.py --doctor
python admin.py bootstrap-owner
python launcher.py --http
```

Simpan credential pemilik yang hanya dicetak satu kali. Buka `http://127.0.0.1:8765/` lalu masukkan credential tersebut. Di Windows, `powershell -NoProfile -File scripts/install-daemon.ps1 -Port 8765` memasang atau memperbarui daemon dan watchdog tanpa popup terminal saat masuk ke komputer. Untuk memperbaiki instalasi lama, jalankan perintah yang sama dengan port yang sudah digunakan. Watchdog memulihkan **server**, bukan percakapan agent yang sudah berhenti.

Untuk plugin Codex, tambahkan marketplace dari checkout ini lalu jalankan `codex plugin add claudex-mcp-v2@shaarur-claudex`. Untuk Claude Code, jalankan `claude plugin marketplace add <path-checkout>` lalu `claude plugin install claudex-mcp-v2@shaarur-claudex`. Pada instalasi baru, jalankan `python <path-plugin>\launcher.py --prepare` sebelum koneksi MCP pertama jika `--doctor` menyatakan runtime belum siap. Sambungkan ulang host setelah instalasi atau pembaruan; panggil `get_server_version` untuk melihat versi **proses yang sedang berjalan**.

Pemilik mengikat proyek dengan `configure_agents` dan menerbitkan credential terpisah melalui `issue_role_token`. Pasangkan setiap credential memakai `python admin.py pair-client <credential-file> <project-path-or-*> <owner|reviewer|worker>`; perintah ini meminta secret tanpa menyimpannya di riwayat shell. Satu instance plugin memegang **satu peran**. Untuk HTTP lokal, gunakan `http://127.0.0.1:8765/mcp` dengan bearer credential sesuai peran.

## Menu dan pemulihan

Menu utama terdiri dari **Account** dan **Task**. Account menyediakan status linking, reconnect, remove linking, dan change role. Task menyediakan status, daftar, penghapusan tugas, dan status folder proyek. Sebelum menghapus, pemilik melihat ID, judul, status, serta dampaknya dan mengonfirmasi tugas yang dipilih. File Git dan commit tetap ada.

Sebelum memperbarui versi, buat backup konsisten dengan `python admin.py backup C:\path\backup.sqlite3`. Berkas ini berisi credential; simpan secara pribadi. Untuk rollback, hentikan server lalu jalankan `python admin.py restore C:\path\backup.sqlite3 C:\path\direktori-data-baru`. Restore tidak menimpa data aktif. Arahkan `CLAUDEX_V2_DATA` ke direktori baru dan mulai ulang prosesnya.

Jalankan `python tests/test_engine.py` untuk pengujian. Lihat [skor dan batasan](QUALITY.md) serta [roadmap 14 fase](ROADMAP-V2-14-PHASES.md). Resume percakapan otomatis dan integrasi kelima host masih dikembangkan; plugin yang terpasang belum membuktikan seluruh alur kerja host.
