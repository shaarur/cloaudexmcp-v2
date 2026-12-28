# Claudex MCP v2 — roadmap 14 fasa

Disemak 28 Disember 2026. Roadmap ini menggantikan keutamaan empat fasa dalam `PLAN-V2-NEXT.md`. Setiap fasa menghasilkan perubahan kecil yang boleh diuji; fasa berikutnya bermula hanya selepas ujian fasa semasa lulus. Kerja pada v2 tidak memindahkan data atau mengubah repositori v1.

## Asas yang sudah ada

- Enjin MCP tempatan `2.0.0-dev.16`, `stdio` dan Streamable HTTP, SQLite, binding owner/reviewer/worker, task pendek, kriteria beku, lease, review, laporan owner, dan dashboard Simple/Advanced.
- Plugin Codex dipasang dan `get_server_version` menjawab; pakej plugin terpasang lulus ujian berasingan dengan credential owner/reviewer/worker. Credential host Codex sebenar belum dipair. Lima nama agent boleh dipilih sebagai peranan, tetapi itu belum membuktikan lima host sudah diuji.
- 23 ujian tempatan lulus; CI Windows/Linux Python 3.10/3.13 lulus pada commit `35f2384`; skor terverifikasi 95/100 untuk teras tempatan. Tiada jaminan chat agent hidup semula selepas proses klien keluar.

## Keputusan reka bentuk daripada kajian

1. Kekalkan `stdio` untuk plugin setempat dan Streamable HTTP untuk daemon tempatan. Kedua-duanya ialah transport MCP standard. HTTP setempat mesti kekal di loopback, semak Origin dan perlukan credential bagi panggilan terlindung. Jangan tambah sambungan awam sehingga model authorization dan ujian keselamatannya siap. [Spesifikasi transport MCP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), [panduan keselamatan MCP](https://modelcontextprotocol.io/docs/2025-11-25/tutorials/security/security_best_practices).
2. Plugin mengagihkan MCP dan panduan aliran; queue Claudex kekal sumber rasmi status, keputusan dan bukti. Keupayaan resume chat mesti dibuktikan bagi setiap host. [Dokumentasi rasmi OpenAI tentang MCP plugin](https://developers.openai.com/plugins/concepts/mcp-server), [Codex app-server](https://developers.openai.com/siwc/token-sharing-open-source/codex-app-server).
3. Claude Code menyokong pemasangan plugin melalui marketplace dan mekanisme kemas kini marketplace; kebanyakan marketplace pihak ketiga tidak mengaktifkan auto-update secara lalai. Pengguna perlu tahu versi terpasang dan versi proses berjalan secara berasingan. [Panduan pemasangan Claude Code](https://code.claude.com/docs/en/plugins/install).
4. OpenCode dan Copilot CLI mempunyai konfigurasi MCP masing-masing. OpenCode boleh meneruskan request sebelum tool server perlahan tersedia; ini penting kerana penyediaan runtime Claudex kali pertama pernah melebihi 30 saat. Sediakan runtime sebelum menyambung, kemudian uji dalam host sebenar. Hook pemasangan Codex memerlukan kepercayaan pengguna dan tidak tersedia untuk semua saluran plugin, jadi jangan dakwa persediaan automatik tanpa bukti. [OpenCode MCP](https://opencode.ai/docs/mcp-servers), [Copilot CLI MCP](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference), [panduan pakej plugin OpenAI](https://developers.openai.com/plugins/build/plugins).
5. Jangan naik taraf protokol atau SDK hanya kerana ada revisi lebih baharu. Uji rundingan versi dan keserasian klien yang dipilih. MCP task protocol dan resume perbualan host ialah perkara berbeza. [Spesifikasi transport MCP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), [OpenCode MCP](https://opencode.ai/docs/mcp-servers).

## Fasa pelaksanaan

| Fasa | Hasil untuk owner | Kerja utama | Syarat lulus |
| --- | --- | --- | --- |
| 1. Asas keluaran dan inventori | Status sebenar jelas | Bekukan baseline, matriks host/transport, kemas kini dokumen dan ujian yang telah dibuktikan | Versi enjin, manifest, plugin dan servis sepadan; CI hijau; batasan dinyatakan |
| 2. Persediaan plugin kali pertama | Plugin terus boleh sambung | Aliran `--prepare`, mesej ralat dan pemeriksaan runtime; ukur cold start | Pemasangan baharu tidak tamat masa pada host sasaran; kegagalan dependency memberi tindakan jelas |
| 3. Pairing peranan sebenar | Owner pilih reviewer/worker dengan yakin | Pair owner/reviewer/worker dalam host Codex sebenar, rotasi dan penolakan silang peranan | Panggilan owner/reviewer/worker berjaya mengikut hak; worker tidak boleh ubah pelan atau keputusan review |
| 4. Pelan owner dan skop | Tiada keputusan owner tertinggal | Ledger sumber perbincangan/attachment, perubahan pelan, kriteria beku dan konflik | Plan baharu tidak mengubah task aktif secara senyap; worker menerima arahan scoped dari reviewer sahaja |
| 5. Queue dan standby | Kerja tidak hilang selepas gangguan | Claim, heartbeat, lease tamat, reclaim, idempotency, crash recovery | Task yang ditinggalkan boleh dituntut semula tanpa task pendua; daemon kekal tersedia |
| 6. Aliran blocker dan keputusan | Owner ditanya hanya apabila perlu | Worker melapor blocker kepada reviewer; reviewer tentukan eskalasi atau arahan pembaikan | Konflik skop tidak menjadi `NEEDS_HUMAN` secara automatik; jawapan owner disimpan dan disalur semula |
| 7. Bukti dan review | PASS/FAIL berasas | Semakan kod, imej, video, hash media, preflight, keputusan setiap kriteria | PASS ditolak jika bukti wajib tidak lengkap/berubah; FAIL membawa repair instruction yang tepat |
| 8. Laporan owner | Progress mudah difahami | Laporan penuh dalam bahasa owner dengan media/pautan dan footer versi | Report rasmi tersimpan dahulu, kemudian dikirim kepada owner; status sama dengan queue |
| 9. Dashboard data live | Projek dan langkah seterusnya jelas | Audit sumber data, status lease, empty/error states, Simple/Advanced, uji poll dan mobile | Angka bersamaan state queue; data lapuk tidak kelihatan sebagai live; status chat tidak direka-reka |
| 10. Keselamatan dan pemulihan data | Data projek selamat | Uji auth HTTP, Origin, credential file, DB backup/restore, delete/rotate dan audit event | Cubaan silang peranan, akses tanpa token, restore dan deletion diuji; tiada secret masuk Git/log |
| 11. Codex lifecycle | Resume yang boleh dibuktikan | Spike adapter app-server/SDK dengan binding ID thread tepat dan event status | Ujian putus/sambung thread sebenar berjaya; jika gagal, papar reconnect manual dan jangan dakwa auto-resume |
| 12. Empat host seterusnya | Pilihan host yang jujur | Claude Code, Cursor, Copilot CLI, OpenCode: pasang, pair, panggil tool, uji update | Matriks per-host mencatat versi, transport, ujian positif/negatif dan had; host belum tersedia kekal `unverified` |
| 13. Kemas kini dan rollback | Versi baharu tidak rosakkan kerja | Semak release, backup DB, migrasi versi, rollback dan restart proses | Upgrade/rollback menggunakan data ujian mengekalkan task dan credential; versi proses dipaparkan jelas |
| 14. Release candidate | Keluaran boleh dinilai | E2E owner→reviewer→worker→report, aksesibiliti dashboard, dokumen BM/ID/EN, audit akhir | CI hijau, ujian host yang dijanjikan lulus, skor ≥90 berdasarkan rubrik tetap, kemudian tag/release candidate |

## Urutan dan kawalan kerja

- Fasa 1–3 ialah asas pemasangan dan peranan. Fasa 4–8 ialah aliran dua agent. Fasa 9–10 memastikan owner melihat state sebenar dan data selamat. Fasa 11–13 menguji janji universal dan kemas kini. Fasa 14 ialah pintu keluaran.
- Setiap fasa perlu rekod: baseline, perubahan, ujian, bukti, risiko dan status `PASS`, `FAIL` atau `BLOCKED`. Commit/push hanya selepas ujian lulus; jangan naikkan skor dengan mengubah rubrik. Kerja bebas boleh diteruskan apabila satu ujian host memerlukan input owner; fasa bergantung pada ujian itu tidak boleh ditanda `PASS`.
- Fasa yang memerlukan akses host atau credential owner sebenar boleh menggunakan data ujian dahulu. Jika ujian host tidak tersedia, tandakan secara jelas; teruskan fasa bebas tanpa mereka-reka keputusan.
- Jangan pindahkan task v1 ke v2 secara automatik. Import memerlukan reka bentuk migrasi, backup dan persetujuan owner tentang data yang dipindah.

## Rekod pelaksanaan

| Fasa | Status | Bukti semasa | Seterusnya |
| --- | --- | --- | --- |
| 1. Asas keluaran dan inventori | PASS | `2.0.0-dev.10` pada enjin dan kedua-dua manifest ketika baseline; servis tempatan melapor versi sama; CI hijau; batasan host direkod dalam `HOST-SUPPORT.md` | Persediaan plugin kali pertama |
| 2. Persediaan plugin kali pertama | PASS untuk aliran persediaan terdokumen | `--doctor` melapor ready; `--prepare` mengesahkan import sebelum menanda siap. Ujian data sementara: pemasangan sekitar 40 saat, sambungan MCP 1.07 saat; pakej plugin terpasang 1.37 saat. CI empat kombinasi lulus. | Persediaan tanpa langkah manual masih idea fasa 13; hook pemasangan tidak dijamin oleh semua host |
| 3. Pairing peranan sebenar | PASS untuk Codex terasing | `codex exec` dev.15 memanggil tool; keyring reviewer terasing mencipta task, keyring worker terasing claim dan submit report selepas commit. Penolakan silang peranan diuji di MCP. | Pairing projek owner dan host lain masih perlu bukti |
| 4. Pelan owner dan skop | PASS untuk ledger tempatan | Plan revisions, notes, kriteria beku dan konflik diuji. Lampiran ≤16 MiB diarkib dalam SQLite; backup/restore mengekalkan kandungan, dan worker ditolak daripada API lampiran. | Kandungan pelan/lampiran sebenar owner perlu dimasukkan sebelum task produksi |
| 5. Queue dan standby | PASS untuk queue tempatan | Claim/heartbeat/reclaim/credential rotation diuji; watchdog pernah memulihkan daemon selepas proses dihentikan | Resume chat host kekal fasa 11 |
| 6. Blocker dan keputusan | PASS untuk state tempatan | Worker blocker pergi ke reviewer; reviewer sahaja boleh minta keputusan owner; jawapan owner kembali ke review | Uji host sebenar dalam fasa 3/12 |
| 7. Bukti dan review | PASS untuk gate mekanikal | Imej mesti difetch, hash diperiksa semula, video memerlukan nota semakan, FAIL beri repair instruction | Ketepatan semakan agent tetap memerlukan pemeriksaan sebenar |
| 8. Laporan owner | SEPARA | Report lengkap dan footer versi disimpan sebelum tool memulangkan hasil | Penghantaran kepada owner melalui host sebenar belum diuji |
| 9. Dashboard data live | PASS untuk queue tempatan | Ujian API dan paparan desktop/mobile lulus; label `Task diambil` tidak mendakwa chat AI sedang aktif | Status proses chat sebenar kekal fasa 11 |
| 10. Keselamatan dan pemulihan data | DALAM PROSES | Origin luar ditolak pada `/mcp`; backup SQLite termasuk WAL serta restore ke direktori baharu lulus ujian; rekod fetch imej dibersihkan apabila review dibatalkan dan task dipadam | Audit credential file dan event; uji upgrade/rollback menggunakan backup |
| 11. Codex lifecycle | SPIKE SEPARA | `codex app-server` berjaya `thread/resume`; `codex exec resume <thread-id>` juga meneruskan thread tepat selepas proses CLI tamat | Bina supervisor Claudex; resume manual belum bermaksud chat aktif secara automatik |
| 12. Empat host seterusnya | DALAM PROSES | Claude Code CLI 2.1.356 dan plugin dev.15 dipasang tetapi folder belum trusted untuk health check. Copilot CLI 1.0.129 mengenali server Claudex dalam `COPILOT_HOME` ujian. OpenCode 2.6.7 membaca config ujian, `mcp list` kosong, dan `opencode run` berhenti kerana ChatGPT sign-in tamat. Cursor tiada. | Uji panggilan tool selepas host mempunyai sesi sah; jangan anggap senarai kosong OpenCode membuktikan server gagal |
| 13. Kemas kini dan rollback | SEPARA | Backup SQLite dan restore ke direktori baharu mengekalkan task serta credential; fail SQLite bukan Claudex ditolak. Smoke test salinan sementara `dev.15 → dev.14` mengekalkan task dan credential owner. | Uji restart proses/plugin sebenar selepas rollback; sesi MCP terbuka masih perlu reconnect |
| 14. Release candidate | DALAM PROSES | Projek ujian terasing: Codex worker commit dan report; reviewer mengesahkan blob commit lalu menyimpan PASS dan laporan owner dengan footer versi; queue kembali `create_task`. `axe-core 4.14.1` pada dashboard mock desktop: 0 pelanggaran automatik. README lengkap tersedia dalam EN, BM dan ID. | Uji host lain, automasi lifecycle, semakan a11y manual dan projek owner sebelum tag |
