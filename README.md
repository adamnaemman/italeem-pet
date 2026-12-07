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

## 6. Nota keselamatan & etika (bahan perbincangan dengan pensyarah)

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

## 7. Had semasa & langkah seterusnya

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
