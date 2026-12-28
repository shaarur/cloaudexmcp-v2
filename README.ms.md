# Claudex MCP v2

[English](README.md) · **Bahasa Melayu** · [Bahasa Indonesia](README.id.md)

Claudex menyelaras owner, planner/reviewer dan coding worker melalui queue MCP tempatan. Versi pembangunan semasa ialah **2.0.0-dev.17**. Data v2 disimpan berasingan daripada Claudex v1; task v1 tidak diimport secara automatik.

## Aliran kerja

1. Owner memilih projek Git, agent reviewer dan agent worker, kemudian menyimpan pelan yang dipersetujui. ID agent yang tersedia: `codex`, `claude-code`, `copilot-cli`, `cursor` dan `opencode`. Lihat [bukti sokongan host](HOST-SUPPORT.md); pemilihan ID sahaja belum membuktikan host itu tersambung.
2. Reviewer menyimpan perbincangan dan keputusan owner dalam ledger, mengarkibkan lampiran sehingga 16 MiB dengan `record_plan_attachment`, kemudian mencipta task ber-ID pendek dengan kriteria penerimaan yang dibekukan.
3. Worker mengambil task, menjaga lease semasa bekerja, commit kod dan menghantar report serta bukti. Konflik skop atau akses dihantar kepada reviewer, bukan terus kepada owner.
4. Reviewer memeriksa commit, ujian, imej dan video yang berkaitan. Reviewer menyimpan PASS atau FAIL berserta bukti setiap kriteria. FAIL memberikan arahan pembaikan yang jelas kepada worker. Keputusan owner diminta hanya apabila reviewer menemui pilihan yang benar-benar memerlukan owner.
5. Selepas keputusan rasmi disimpan, reviewer menghantar laporan lengkap dalam bahasa owner. Laporan menyatakan kemajuan, semakan, bukti, sebab keputusan, langkah seterusnya dan tindakan owner; penutupnya ialah `Powered by ClaudexMcp Version 2.0.0-dev.17`.

Dashboard memaparkan projek, task yang diambil, review dan kerja selesai dalam mod **Simple** atau **Advanced**. Ia menyegarkan data queue setiap tiga saat. Status task atau lease **tidak membuktikan** proses chat AI masih berjalan.

## Pasang dan jalankan

Perlu Python 3.10+ dan Git. Dalam checkout repo ini, jalankan:

```powershell
python launcher.py --doctor
python admin.py bootstrap-owner
python launcher.py --http
```

Simpan credential owner yang dicetak sekali sahaja di tempat selamat. Buka `http://127.0.0.1:8765/` dan masukkannya untuk melihat dashboard. Pada Windows, `powershell -NoProfile -File scripts/install-daemon.ps1 -Port 8765` memasang atau mengemas kini daemon dan watchdog semasa log masuk tanpa popup terminal. Jika sudah memasang versi lama, jalankan arahan yang sama dengan nombor port sedia ada. Watchdog memulihkan **server**, bukan chat agent yang telah tamat.

Untuk plugin Codex, pasang marketplace daripada checkout ini dan jalankan `codex plugin add claudex-mcp-v2@shaarur-claudex`. Untuk Claude Code, jalankan `claude plugin marketplace add <path-checkout>` kemudian `claude plugin install claudex-mcp-v2@shaarur-claudex`. Bagi pemasangan baharu, jalankan `python <path-plugin>\launcher.py --prepare` sebelum sambungan MCP pertama jika `--doctor` melapor runtime belum siap. Sambung semula host selepas memasang atau mengemas kini plugin; panggil `get_server_version` untuk melihat versi **proses yang sedang berjalan**.

Owner mengikat projek dengan `configure_agents` dan mengeluarkan credential berasingan melalui `issue_role_token`. Pair setiap credential melalui `python admin.py pair-client <credential-file> <project-path-or-*> <owner|reviewer|worker>`; arahan ini meminta secret tanpa meletakkannya dalam sejarah shell. Satu instance plugin memegang **satu peranan**. Bagi HTTP tempatan, endpoint ialah `http://127.0.0.1:8765/mcp` dengan bearer credential peranan.

## Menu dan pemulihan

Menu utama mempunyai **Account** dan **Task**. Account menyediakan status linking, reconnect, remove linking dan change role. Task menyediakan status, senarai, delete task dan status folder projek. Sebelum delete, owner melihat ID, tajuk, status serta kesannya dan mengesahkan task yang dipilih. Git files dan commit tidak dipadam oleh operasi itu.

Sebelum naik taraf, buat backup konsisten dengan `python admin.py backup C:\path\backup.sqlite3`. Fail ini mengandungi credential; simpan secara peribadi. Untuk rollback, hentikan server dan jalankan `python admin.py restore C:\path\backup.sqlite3 C:\path\direktori-data-baharu`. Restore tidak menimpa data aktif. Tetapkan `CLAUDEX_V2_DATA` kepada direktori baharu dan mulakan proses semula.

Uji dengan `python tests/test_engine.py`. Lihat [skor dan had](QUALITY.md) serta [roadmap 14 fasa](ROADMAP-V2-14-PHASES.md). Resume chat automatik dan integrasi semua lima host masih dalam pembangunan; jangan anggap plugin yang terpasang sudah membuktikan seluruh workflow host.
