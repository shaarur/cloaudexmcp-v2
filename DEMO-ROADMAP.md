# Pelan demo Claudex MCP v2

Pelan ini menggantikan sasaran pelaksanaan 14 fasa untuk **demo semasa**. Rekod 14 fasa dikekalkan sebagai sejarah dan senarai kerja integrasi host pada masa depan. Demo tidak memerlukan Claude Code, Cursor, Copilot CLI atau OpenCode dipasang atau login. Ia menggunakan klien MCP SDK sebenar dengan label peranan empat host itu, database sementara dan empat projek Git sementara. Tiada data owner atau v1 digunakan.

| Fasa | Hasil | Bukti lulus |
| --- | --- | --- |
| 1. Asas terasing | Demo boleh dijalankan tanpa konfigurasi owner | Projek dan database sementara diwujudkan; status versi dibaca |
| 2. Peranan dan skop | Worker tidak boleh mencipta task; reviewer boleh mengarah kerja | Panggilan MCP worker ditolak untuk `create_task`; reviewer berjaya mencipta task |
| 3. Sambung semula queue | Proses klien worker boleh putus dan bersambung semula | Klien MCP baharu mendapat lease yang sama dan menghantar report |
| 4. Review dan laporan | Reviewer menyimpan PASS berasas dan owner membaca laporan | Status `PASSED`, footer versi tepat, queue kembali `create_task` |
| 5. Kualiti keluaran demo | Semua label host melalui aliran yang sama tanpa aplikasi host | Empat senario lulus, 29 ujian enjin lulus, CI Windows/Linux Python 3.10/3.13 hijau |

Jalankan `python scripts/demo-hosts.py` dari akar repo. Output JSON menyenaraikan keputusan setiap label. Untuk ujian penuh, jalankan `python tests/test_engine.py`. CI menjalankan kedua-duanya.

**Batas bukti:** demo membuktikan kontrak MCP, sempadan peranan, handoff dan pemulihan lease. Ia tidak membuktikan model AI dalam empat aplikasi host, auto-resume perbualan AI, atau auto-update plugin. Jangan gambarkan aplikasi yang tidak diuji sebagai terverifikasi. Versi ini masih pembangunan, bukan release stabil.
