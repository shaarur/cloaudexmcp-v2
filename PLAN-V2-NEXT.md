# Claudex MCP v2 — pelan kerja baharu

## Matlamat

Jadikan Claudex v2 pengurus kerja owner → planner/reviewer → coding worker yang mudah digunakan, boleh pulih selepas gangguan, dan boleh dipasang sebagai plugin sebenar. Kekalkan v1 berasingan. Keputusan dan bukti setiap fasa mesti disimpan sebelum versi stabil diumumkan.

## Keadaan yang telah dibuktikan

- Teras tempatan: 15 ujian lulus; skor rubrik `QUALITY.md` ialah 95/100 selepas CI Windows/Linux berjaya.
- Dashboard gelap Simple/Advanced telah diperiksa pada desktop dan mudah alih.
- MCP stdio dan HTTP, role token, pelan bersejarah, task pendek, lease, semakan imej, laporan owner, dan keputusan owner tersedia.
- Windows Scheduled Task dan watchdog pulih selepas proses server ujian dihentikan.

## Fasa 1 — integrasi plugin sebenar

1. Uji plugin yang dipasang oleh Codex, bukan hanya kod sumber: lokasi credential plugin, pairing owner/reviewer/worker, akses yang dibenarkan dan ditolak, serta version footer.
2. Sahkan manifest dan marketplace Claude Code dengan CLI sebenar apabila tersedia. Sediakan arahan yang boleh diulang untuk Cursor, Copilot CLI, dan OpenCode; tandakan setiap host sebagai diuji atau belum diuji.
3. Pastikan credential satu peranan per instance dan tidak masuk ke Git, log, atau jawapan tool. Tambah ujian regresi untuk rotasi serta pemisahan peranan.

**Syarat siap:** sekurang-kurangnya Codex plugin berjalan end-to-end melalui pemasangan sebenar; tiada laluan worker untuk tindakan owner/reviewer.

## Fasa 2 — standby dan kesinambungan sesi

1. Kekalkan engine HTTP melalui daemon tempatan. Uji cold start, logon, crash, watchdog, port sibuk, dan salinan server berganda.
2. Bezakan `server online`, `lease aktif`, dan `AI client aktif` pada dashboard. Jangan menyebut coding sedang berjalan jika lease tamat.
3. Bina adapter resume hanya untuk host yang menyediakan API/CLI sesi rasmi. Mulakan dengan satu host yang boleh diuji; klien lain kekal reconnect manual sehingga bukti tersedia.

Kajian awal adapter: Codex app-server mendokumenkan `thread/resume` dan `turn/start` untuk thread yang disimpan ([dokumen rasmi](https://developers.openai.com/siwc/token-sharing-open-source/codex-app-server)); Claude Code mendokumenkan `claude --resume <session-id> --bg` bagi sesi latar ([dokumen rasmi](https://code.claude.com/docs/en/agent-view)). Kedua-duanya memerlukan binding ID sesi yang tepat dan pengesahan keadaan sesi sebelum arahan disambung. Jangan hantar arahan ke sesi yang hanya dipadankan melalui nama projek.

**Syarat siap:** proses server pulih, task tidak hilang, dan task boleh dituntut semula tanpa arahan owner baharu.

## Fasa 3 — aliran reviewer dan bukti

1. Uji keseluruhan owner plan → task frozen → worker blocker → keputusan owner → repair → PASS/FAIL melalui MCP, termasuk imej dan video.
2. Sediakan aliran video yang boleh disemak, atau nyatakan semakan luaran yang wajib sebelum PASS.
3. Simpan report owner lengkap dalam bahasa owner, dengan pautan bukti yang boleh dibuka dan footer versi. Uji gambar yang berubah/hilang selepas dihantar.
4. Tambah audit event yang selamat untuk masalah lease, perubahan peranan, task ditutup, dan keputusan review; lindungi credential dan media sensitif.

**Syarat siap:** reviewer tidak boleh PASS tanpa bukti wajib; owner boleh memahami keputusan dan langkah seterusnya.

## Fasa 4 — UX, kemas kini dan keluaran

1. Kekalkan rupa dashboard asal; uji status kosong, banyak projek, teks panjang, mudah alih, akses papan kekunci, dan bahasa Melayu/Indonesia/Inggeris.
2. Semak versi dari release GitHub secara read-only. Kemas kini plugin mengikut mekanisme rasmi host; kemas kini engine melalui pakej versi baharu dengan backup database dan rollback.
3. Jalankan CI Windows/Linux pada Python 3.10/3.13, ujian keselamatan sempadan peranan, dan ujian pemasangan. Kemas kini skor hanya daripada bukti.
4. Selepas gate stabil lulus, commit, push branch, semak CI, kemudian keluarkan release candidate. Jangan label stable sebelum integrasi host yang dijanjikan diuji.

## Keutamaan segera

Integrasi Codex plugin terpasang → ujian MCP end-to-end reviewer/worker → CI branch → pembaikan daripada hasil ujian. Setiap fasa meninggalkan sistem yang boleh digunakan dan diuji.
