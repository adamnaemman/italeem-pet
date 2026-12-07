# Pelan v0.2 — 5 tool baharu untuk italeem-pet

Status: **rancangan sahaja**, belum ada kod. Asas: 6 tool sedia ada (`status`, `courses`,
`assignments`, `changes`, `attendance`, `report`) — semuanya "senarai item + kesan item baharu".

Prinsip yang tidak berubah: **baca sahaja**, tiada submit, tiada auto-tandakan kehadiran, tiada
MFA handling. Satu sumber logik (`app/italeem_client.py`) dikongsi oleh MCP server dan plugin.

---

## 0. Asas yang perlu dibina dahulu (kecil tapi semua tool bergantung padanya)

| Komponen | Fail | Sebab |
|---|---|---|
| **Cache TTL** | `app/italeem_cache.py` | `attendance_all()` sekarang ambil 16 kursus + 4 halaman attendance setiap panggilan. Tool submissions akan tambah lagi ~16 panggilan. Tanpa cache, poll masa kelas jadi 40+ request. |
| **Auth health** | `app/italeem_auth.py` | Bezakan *token mati* vs *cookie mati* vs *network*, dan lapor tool mana yang degrade (attendance perlukan cookie, selebihnya token). |
| **Tool spec bersama** | `app/italeem_tools.py` | Definisi nama/input/output setiap tool sekali sahaja; MCP (`mcp_server.py`) dan plugin (`plugins/italeem/`) baca senarai yang sama — elak dua skema bercanggah. |
| **Rate limit + retry** | dalam client | 4 request/s, backoff eksponen, error bertaip (`ItaleemAuthError`, `ItaleemPermissionError`, `ItaleemNetworkError`). |

**Cache design (SQLite, `data/state/cache.db`)**

```
cache(key TEXT PRIMARY KEY, payload TEXT, fetched_at INTEGER, ttl INTEGER)
```

TTL cadangan: `courses` 6 jam · `contents` 15 minit · `assignments` 10 minit ·
`submissions` 5 minit · `calendar` 10 minit · `forums` 10 minit · `attendance` 2 minit ·
`files` 15 minit. `--refresh` / `refresh: true` memaksa bypass.

---

## 1. `italeem_submissions` — "dah hantar ke belum"

**API:** `mod_assign_get_submission_status` (satu panggilan per assignment; 16 assignment → 16 call,
dicache 5 minit, concurrency 4).

**Input:** `course_code?` (tapis satu kursus), `include_submitted?` (default semua),
`refresh?`.

**Output per assignment:**
```json
{
  "course": "BICS 3302_04 SEM1",
  "assignment": "Lab 4 GAN",
  "cmid": 35601,
  "due": "2026-12-10T23:59:00+08:00",
  "extension_due": null,
  "status": "new | submitted | reopened",
  "grading": "notgraded | graded",
  "grade": "18 / 20",
  "submitted_at": "2026-12-08T21:14:00+08:00",
  "files": [{"name": "lab4.pdf", "size": 812345, "url": "..."}],
  "attempt_reopened": false
}
```

**Nilai:** membezakan *assignment wujud* daripada *assignment sudah dihantar* — inilah punca markah
hilang yang sebenar.

**Edge case:** `status: new` + `due` sudah lepas → tandakan `⚠ TERLEPAS`; `extensionduedate > 0`
→ tunjuk sebagai due efektif (ini juga menyelesaikan sebahagian #6 override due date).

**Kos:** 16 request pertama, 0 selepas cache.

---

## 2. `italeem_deadlines` — semua tarikh akhir, tersusun

**API:** `core_calendar_get_action_events_by_timesort` (1 call, 7 event dalam probe) +
`mod_quiz_get_quizzes_by_courses` untuk 8 kuiz yang langsung tiada dalam plugin sekarang.

**Input:** `days?` (default 30), `include_past?` (default false).

**Output:**
```json
[{ "date": "2026-12-12T23:59:00+08:00", "days_left": 5, "kind": "assign|quiz",
   "course": "BICS 3301_03 SEM1", "name": "Assignment 2 Turing Machine",
   "url": "...", "submitted": true }]
```

`submitted` diambil dari cache `italeem_submissions` bila ada — satu pandangan: nak dekat + dah
hantar ke belum.

**Edge case:** event kalendar boleh termasuk yang bukan due date (contoh "open"); tapis
`modulename in (assign, quiz)` dan flag `eventtype`.

---

## 3. `italeem_announcements` — 18 forum yang tak dibaca

**API:** `mod_forum_get_forums_by_courses` (1 call) → `mod_forum_get_forum_discussions`
(1 call per forum Announcements; tapis `type == "news"` atau nama mengandungi "Announce").

**Input:** `course_code?`, `since?` (ISO; default 14 hari), `unread_only?`.

**Output:**
```json
[{"course": "...", "forum": "Announcements", "discussion": "Kelas 9 Dis dibatalkan",
  "author": "Dr X", "posted": "2026-12-06T09:12:00+08:00",
  "message_excerpt": "…", "url": "..."}]
```

**State:** kunci `forum:{discussion_id}:{timemodified}` — ulasan baharu pada diskusi lama juga
dikesan.

**Kos:** 18 call (atau 4-5 kalau hanya forum jenis news). Dicache 10 minit.

---

## 4. `italeem_files` — isi sebenar folder/resource

**API:** `core_course_get_contents` (sudah ada, tapi `contents[].fileurl` dibuang) →
`core_files_get_files` untuk folder.

**Input:** `course_code`, `section?`, `since?`, `kind?` (`resource|folder|url`).

**Output:**
```json
[{"course": "...", "section": "Week 5", "module": "resource", "name": "Lab 4 GAN.pdf",
  "size": 812345, "modified": "2026-12-05T10:02:00+08:00",
  "url": "https://italeemc.iium.edu.my/pluginfile.php/...", "downloadable": true}]
```

**Nota:** `changes` sekarang cuma kata "folder X baharu". Tool ini jawab "apa dalam folder tu".
Fail assignment intro (`assign.introattachments`) disertakan sekali.

---

## 5. `italeem_auth` — kesihatan kredensial

**Input:** tiada. **Output:**
```json
{ "token": {"valid": true, "userid": 22640, "checked_at": "..."},
  "cookie": {"present": true, "valid": false, "reason": "redirect /login/index.php"},
  "features": {"assignments": "ok", "changes": "ok", "attendance": "degraded (cookie)",
               "submissions": "ok", "announcements": "ok", "files": "ok"},
  "cache": {"entries": 42, "oldest": "..."}}
```

Dijalankan automatik di awal setiap tool lain: kalau token mati → error jelas "token tamat, jalankan
`tools/italeem_token_from_session.py`"; kalau hanya cookie mati → attendance dilangkau dengan nota,
tool lain tetap jalan (sekarang ia gagal di tengah).

---

## Urutan pelaksanaan (cadangan)

| Milestone | Isi | Bukti siap |
|---|---|---|
| **M1** | Asas: cache, auth health, tool spec bersama, error types | `italeem_auth` papar status; cache hit mengurangkan request 40 → 3 (diukur) |
| **M2** | #1 submissions + #2 deadlines | ujian live: 16 assignment dengan status betul; 7 kalendar + 8 kuiz tersusun |
| **M3** | #3 announcements + #4 files | 18 forum dikesan; isi folder boleh disenaraikan |
| **M4** | Digest Telegram + cron | satu mesej pagi/selepas kelas; state dedupe terbukti (larian kedua = 0 item baharu) |
| **M5** | Override due date peribadi (extension) | due efektif vs due kursus |

M1 diletak dahulu walaupun ia #5 dalam senarai kau, sebab submissions (16 call) dan announcements
(18 call) akan buat polling masa kelas terlalu berat tanpanya. Kosnya kecil: satu fail cache + satu
fail auth.

---

## Ujian & kriteria terima

1. **Unit (offline):** JSON fixture direkodkan sekali, ujian pantas dalam `tests/` (tiada rangkaian).
2. **Live smoke:** `tools/italeem_probe.py` cetak kiraan sebenar — jangkaan: 16 kursus, 42 resource,
   18 forum, 16 assign, 8 quiz, 7 event kalendar, 2 assignment tanpa due date.
3. **Prestasi:** masa `italeem_report` selepas cache < 1.5 s (kini ~8-12 s).
4. **Kegagalan:** matikan cookie → attendance jadi "degraded", tool lain masih pulang data.

---

## Risiko

- **Kuiz:** `mod_quiz_get_quizzes_by_courses` mungkin perlukan capability lain; kalau ditolak,
  `deadlines` bergantung pada kalendar sahaja dan itu didokumenkan.
- **Forum:** sesetengah kursus sembunyikan Announcements daripada pelajar; `mod_forum_get_forums_by_courses`
  mungkin pulang 0 untuk kursus itu — jangan lapor "tiada pengumuman" tanpa nota.
- **Submission status:** `mod_assign_get_submission_status` ada `userid` default = diri sendiri;
  kalau kursus guna "group submission", status boleh berbeza — uji pada satu kursus dahulu.
- **Cache basi:** cache 2 minit untuk attendance boleh tunjuk keadaan lama semasa kelas; sediakan
  `refresh: true` pada semua tool.
