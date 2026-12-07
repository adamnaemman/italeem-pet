# PoC: Pemantauan Akademik (iTa'LeEm & i-Ma'luum) + Notifikasi Telegram

<p align="center">
  <img src="assets/italeem-pet-512.png" alt="Maskot iTa'LeEm Pet" width="180">
</p>

Proof-of-Concept untuk demonstrasi awal kepada pensyarah: bot memantau peristiwa
kursus (bahan baharu, pengumuman, tarikh akhir, pembukaan kehadiran), menyusun fail
secara lokal mengikut kod kursus, dan menghantar notifikasi melalui Telegram.

> **Skop PoC:** saluran notifikasi + penyusunan folder + rekod state (elak notifikasi
> berulang) sudah berfungsi. Sambungan langsung ke iTa'LeEm / i-Ma'luum **belum**
> dilaksanakan — ia disediakan sebagai antara muka (`app/sources/hook.py`).

---

## 1. Struktur folder

```
academic-monitor-poc/
├─ run.py                  # CLI utama (init / demo / poll / status / test-telegram)
├─ app/
│  ├─ config.py            # baca .env, tiada token dalam kod
│  ├─ models.py            # AcademicEvent + dedupe_key
│  ├─ store.py             # state/sent.json (tulis atomik)
│  ├─ sync.py              # folder kursus + simpan bahan
│  ├─ pipeline.py          # peristiwa → folder → notifier → state
│  ├─ notifier/
│  │  ├─ format.py         # format mesej HTML Telegram
│  │  ├─ console.py        # notifier demo (tanpa token)
│  │  └─ telegram.py       # penghantar Telegram (pyTelegramBotAPI)
│  └─ sources/
│     ├─ sample.py         # peristiwa contoh
│     └─ hook.py           # antara muka sumber sebenar + adapter JSON
├─ data/
│  ├─ courses/<KOD_KURSUS>/materials/   # fail bahan
│  ├─ courses/<KOD_KURSUS>/index.json   # metadata bahan
│  └─ state/sent.json                   # rekod notifikasi (anti-duplikasi)
├─ examples/sample_events.json          # contoh data untuk --source json
├─ tests/test_poc.py                    # 7 ujian
├─ requirements.txt
└─ .env.example
```

## 2. Pemasangan

```bash
python -m pip install -r requirements.txt
copy .env.example .env      # Windows (cp untuk bash)
```

Isi dalam `.env`:

```
TELEGRAM_BOT_TOKEN=...      # dari @BotFather
TELEGRAM_CHAT_ID=...        # id chat/group penerima
```

Token **tidak** ditulis dalam kod dan `.env` sudah disenaraikan dalam `.gitignore`.
Jika token tiada, PoC berjalan dengan notifier konsol — cukup untuk demo.

## 3. Demo 2–3 minit (untuk pensyarah)

```bash
python run.py init --courses BIIT3304 BICS4340   # cipta folder kursus + state
python run.py demo --notifier console            # 4 notifikasi contoh dihantar
python run.py demo --notifier console            # jalankan lagi: semua "PENDUA"
python run.py status                             # tunjuk state + bilangan bahan
```

Titik demonstrasi:
1. **Fail masuk folder yang betul** — `data/courses/BIIT3304/materials/`
2. **Notifikasi tersusun** — bahan / pengumuman / tarikh akhir / kehadiran
3. **Tiada notifikasi berulang** — larian kedua melaporkan `dihantar=0 pendua=4`

Untuk tunjuk penghantaran sebenar ke Telegram:

```bash
python run.py test-telegram
python run.py demo --notifier telegram
```

## 4. Demo dengan data "sebenar" (tanpa login)

```bash
python run.py poll --source json --file examples/sample_events.json --once
```

Format `examples/sample_events.json` menunjukkan bentuk data yang dijangka — kau boleh
salin data yang kau tangkap sendiri ke dalam fail ini dan demo tanpa bot menyentuh
mana-mana sistem IIUM.

## 5. Ujian

```bash
python -m pytest -q      # 7 lulus
```

Ujian meliputi: sanitasi kod kursus, penciptaan folder, ketahanan state, anti-duplikasi
pipeline, teks kehadiran (mesti "pengesahan manual"), penolakan
`ATTENDANCE_AUTO_SUBMIT=true`, dan penghantaran Telegram menggunakan bot palsu.

## 6. Digest harian + 11 tool iTa'LeEm

```bash
python tools/italeem_digest.py --dry-run      # lihat mesej tanpa hantar
python tools/italeem_digest.py --send --update-state
```

Digest menghantar satu mesej: kehadiran yang dibuka, assignment belum hantar + tarikh akhir,
assignment tanpa due date, pengumuman baharu, dan nota kesihatan kredensial. State
`data/state/digest-state.json` memastikan pengumuman yang sama tidak berulang.

Dijadualkan melalui Windows Task Scheduler (bukan cron Hermes, supaya tiada kos token):

| Task | Masa |
|---|---|
| `ItaleemDigest-Pagi` | 07:30 setiap hari |
| `ItaleemDigest-Petang` | 17:30 setiap hari |

Ubah masa: `Set-ScheduledTask -TaskName ItaleemDigest-Pagi -Trigger (New-ScheduledTaskTrigger -Daily -At 08:00)`

**Tool (11, MCP `mcp__italeem__*` dan plugin `italeem*`):**

`status` · `courses` · `assignments` · `changes` · `attendance` · `report` ·
`auth` · `submissions` · `deadlines` · `announcements` · `files`

Contoh: `italeem_submissions only_pending=true` → apa yang belum dihantar;
`italeem_deadlines days=14` → tarikh akhir tersusun; `italeem_announcements since_days=7`.

## 7. Due peribadi + Google Calendar (M5)

**Override peribadi** — sasarkan tarikh sendiri tanpa mengubah iTa'LeEm:

```bash
python tools/override.py set --course "BICS 4343_02 SEM1" \
  --name "Lab 4: Autoencoder and Simple GAN on Handwritten Digits is due" \
  --my-due 2026-12-10T22:00:00+08:00 --note "siap awal"
python tools/override.py list
```

`italeem_deadlines` kemudian pulang `course_due` (Moodle), `my_due` (kau), dan `date`
(effective = override jika ada).

**Google Calendar** — kalendar berasingan bernama **iTa'LeEm** (bukan kalendar utama):

```bash
python tools/italeem_calendar.py --dry-run
python tools/italeem_calendar.py --sync --days 60 [--prune]
```

- Event dikenali melalui `extendedProperties.private.italeem_id` → tarikh berubah
  dikemas kini, bukan diduplikasi (sync kedua: `created 0, updated 6`)
- Reminder: 7 hari, 1 hari, 2 jam
- Padam seluruh kalendar bila tak perlu; iTa'LeEm tidak disentuh (baca sahaja)

## 8. Muat turun semua fail ke folder akademik sedia ada

```bash
python tools/italeem_filemap.py          # petakan 170 fail -> folder D (dry-run, tulis filemap.json)
python tools/italeem_download.py --dry-run
python tools/italeem_download.py --run --workers 2
```

Padanan ikut urutan: nombor **minggu** (`Week 7` -> `07_Week-07`), nombor
**topik/chapter** (`Ch 10` -> `Ch10_Turing-Machines`), kemudian **kata kunci**
(`FIREBASE` -> `06_Week-05-Firebase`, `GROUP PROJECT` -> `30_Group-Project`). Seksyen tanpa
padanan masuk `<kursus>/_italeem/<seksyen>` supaya folder kau sendiri tidak dicampur.

Selamat: tidak menimpa fail berbeza saiz (`skip` bila saiz sama), tiada pemadaman, tulis
`.part` dahulu kemudian rename, cubaan 3x dengan masa tunggu ikut saiz fail (video kuliah
besar), dan satu sasaran hanya dimuat turun sekali (fail yang muncul dalam dua seksyen).

Hasil 7 Dis 2026: **140 fail unik, 379 MB, 0 gagal**; 118 PDF disemak dengan pymupdf
(2,118 muka surat, 0 rosak). 24 modul jenis `url` tiada fail untuk dimuat turun.
Selepas itu `robocopy /E /XO` ke `G:\My Drive\10_ACADEMIC\IIUM-life\3Y1S\<kursus>`.

## 9. Nota keselamatan & etika (bahan perbincangan dengan pensyarah)

1. **Tiada auto-submit kehadiran.** Bot hanya memberitahu "kehadiran dibuka" + pautan.
   Pengesahan dibuat oleh pengguna sendiri. `ATTENDANCE_AUTO_SUBMIT=true` akan
   menyebabkan aplikasi enggan bermula.
2. **Tiada bypass log masuk / MFA.** PoC tidak menyimpan kredensial IIUM dan tidak
   memintas mana-mana proses pengesahan.
3. **Baca sahaja.** Bila sumber sebenar disambung, ia mesti guna sesi milik pengguna
   sendiri, kadar permintaan yang sopan (rate limit), dan berhenti jika diminta.
4. **Data minimum.** Hanya metadata peristiwa + fail bahan yang berkaitan kursus.
   Folder `data/` kekal lokal dan tidak dimuat naik ke awan oleh PoC ini.
5. **Pematuhan.** Sebelum sambungan sebenar, semak terma penggunaan iTa'LeEm/i-Ma'luum
   dan dasar perlindungan data universiti; dapatkan kebenaran bertulis jika perlu.

## 10. Had semasa & langkah seterusnya

| Perkara | Status |
|---|---|
| Notifikasi Telegram | berfungsi (perlu token) |
| Folder kursus + state anti-duplikasi | berfungsi |
| `--source json` (data tangkapan manual) | berfungsi |
| `--source live` (iTa'LeEm/i-Ma'luum) | **stub** — perlu implementasi `fetch()` |
| Penjadualan (cron/Task Scheduler) | belum — boleh tambah `poll --interval` |
| Muat turun fail bahan sebenar | belum — perlu adapter sumber |

Cadangan langkah seterusnya untuk projek sebenar: implementasi satu adapter sumber
sahaja (contoh iTa'LeEm), tambah `--interval` + Task Scheduler, kemudian baru luaskan
kepada i-Ma'luum.

---

*PoC ini disediakan untuk demonstrasi akademik (BICS/FYP), bukan untuk kegunaan
operasi rasmi universiti.*
