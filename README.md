# P1 — Sports Analytics: Event Data → Keputusan

Membangun database analitik dari event data pertandingan, lalu menjawab satu
pertanyaan yang tidak dijawab statistik biasa: **umpan seperti apa yang benar-benar
menciptakan peluang, dan bisakah kita mengukurnya lebih baik daripada assist?**

Project ini bukan tentang mengejar akurasi tertinggi. Yang dibuktikan: SQL yang benar,
baseline yang adil, metrik yang tepat, dan pengakuan eksplisit di mana model gagal.

**Stack:** Python 3.13, pandas, PostgreSQL 17 lokal, scikit-learn, LightGBM,
FastAPI, Streamlit. Tanpa Docker, tanpa Linux.

> **Atribusi data:** Data berasal dari [StatsBomb Open Data](https://github.com/statsbomb/open-data),
> tersedia gratis untuk penggunaan non-komersial. Semua hak data milik StatsBomb.

---

## 1. Lingkungan

| Komponen | Versi / lokasi |
|---|---|
| OS | Windows 11 |
| Python | 3.13.2 |
| PostgreSQL | 17, port 5432 |
| Database | `sports_analytics` |
| GPU | tidak dipakai (semua model tabular) |

Koneksi dibaca dari `.env`:

```
DATABASE_URL=postgresql://postgres:PASSWORD@localhost:5432/sports_analytics
```

---

## 2. Data

| Peran | Kompetisi | `competition_id` | `season_id` |
|---|---|---|---|
| Latih | La Liga 2020/2021 | 11 | 90 |
| Uji | FIFA World Cup 2022 | 43 | 106 |

ID diverifikasi langsung dari `data/competitions.json`, bukan ditebak.

**Kenyataan yang harus disebut lebih dulu:** StatsBomb Open Data hanya memuat
**35 dari 380 laga** La Liga 2020/2021. Jadi data latih xG adalah **839 tembakan**,
bukan puluhan ribu. Ini konsekuensi nyata dari data gratis, dan memengaruhi
kesimpulan di bawah (lihat §9).

Total yang dimuat:

| Item | Jumlah |
|---|---|
| Laga | 99 (35 La Liga + 64 Piala Dunia) |
| Event | 373.667 |
| Tembakan (tanpa adu penalti) | 2.292 |
| Umpan sukses | 90.989 |

---

## 3. Cara menjalankan

```powershell
cd "C:\Data Project\p1-sports-analytics"
python -m pip install -r requirements.txt

python scripts/init_db.py                     # buat database + tabel + view
python scripts/load_all.py --competition 43 --season 106
python scripts/load_all.py --competition 11 --season 90

python -m src.models.xg                       # xG + baseline + kalibrasi
python -m src.models.xt                       # xT 16x12 + pass_xt
python -m src.models.clustering               # cluster + stabilitas + radar

python scripts/run_queries.py                 # jalankan 12 query SQL
python -m uvicorn src.api.main:app --port 8000
streamlit run app/dashboard.py
```

Loader bersifat **idempoten** dan bisa dilanjutkan: laga yang sudah punya event
dilewati. Ini sudah diuji (`tests/test_loader.py`).

---

## 4. Skema

Tabel: `competitions`, `teams`, `players`, `matches`, `lineups`, `events`,
`shots`, `passes`, `xt_grid`, `pass_xt`.

View: `v_match_summary`, `v_event_types`.

Hal penting:

- `events.raw` menyimpan JSON asli (JSONB) supaya informasi yang tidak
  dinormalkan tetap bisa diakses.
- `lineups.minutes` dihitung dari spell posisi, bukan dari jumlah event.
- Adu penalti (period 5) **selalu dikeluarkan** dari agregat xG. Kalau tidak,
  total xG final Argentina–France membengkak dari 5.03 menjadi 11.30.
- Foreign key aktif; index pada `match_id`, `player_id`, `event_type`.

---

## 5. Hasil

### 5.1 xG: model vs baseline (split kronologis, La Liga)

Test = 20% laga terakhir (sejak 2021-04-22), 163 tembakan, 25 gol.

| Model | Log loss | Brier | AUC |
|---|---:|---:|---:|
| **Logistic regression** | **0.403** | **0.122** | **0.705** |
| LightGBM | 0.548 | 0.143 | 0.627 |
| Baseline (a) konversi rata-rata liga | 0.431 | 0.131 | 0.500 |
| Baseline (b) frekuensi gol per zona | 0.429 | 0.129 | 0.541 |

LightGBM kalah dari logistic regression. Penyebab utamanya sampel kecil:
676 tembakan latih tidak cukup untuk 500 pohon dengan 15 daun. Ini dilaporkan
apa adanya, bukan dituning sampai terlihat bagus di test yang sama.

### 5.2 Kalibrasi

![Kalibrasi xG](reports/figures/calibration_xg_logistic.png)

Angka expected vs observed (logistic, 10 bin):

| Bin | n | Expected | Observed | Gap |
|---|---:|---:|---:|---:|
| 1 | 17 | 0.021 | 0.059 | +0.038 |
| 4 | 16 | 0.067 | 0.125 | +0.058 |
| 7 | 16 | 0.121 | 0.125 | +0.004 |
| 9 | 16 | 0.243 | 0.375 | +0.132 |
| 10 | 17 | 0.540 | 0.294 | **−0.246** |

Bin teratas berisi penalti. Model memprediksi ~0.54, kenyataannya 0.294 —
model terlalu yakin pada penalti. Ini kelemahan yang terlihat hanya karena
kalibrasi dilaporkan, bukan hanya AUC.

### 5.3 Split acak vs kronologis

Kedua split memakai ukuran test yang sama (163 tembakan).

| Model | Log loss acak | Log loss kronologis | Selisih |
|---|---:|---:|---:|
| Logistic | 0.254 | 0.403 | **+58.9% lebih buruk** |
| LightGBM | 0.296 | 0.548 | +85.2% |
| Baseline liga | 0.351 | 0.431 | +23.0% |
| Baseline zona | 0.343 | 0.429 | +25.1% |

Split acak membuat model terlihat jauh lebih baik karena tembakan dari laga
yang sama (dan pemain yang sama) muncul di latih dan uji. Angka kronologis
adalah yang jujur untuk pemakaian ke depan.

Catatan: split acak kebetulan mendapat 18 gol, split kronologis 25 gol.
Perbedaan komposisi ini ikut memengaruhi angka, bukan hanya kebocoran informasi.

### 5.4 Generalisasi: latih La Liga, uji Piala Dunia 2022

1.453 tembakan, 169 gol.

| Model | Log loss | Brier | AUC |
|---|---:|---:|---:|
| **Logistic** | **0.287** | **0.082** | **0.796** |
| LightGBM | 0.334 | 0.093 | 0.760 |
| Baseline liga | 0.361 | 0.103 | 0.500 |
| Baseline zona | 0.339 | 0.099 | 0.640 |

Perubahan dari test kronologis La Liga ke Piala Dunia:

- Log loss: 0.403 → 0.287 (**28.8% lebih baik**, bukan turun)
- Brier: 0.122 → 0.082 (**32.4% lebih baik**)

Jadi pada dataset ini, pindah kompetisi **tidak** merusak model. Yang lebih
rapuh adalah ukuran sampel: test La Liga hanya 163 tembakan, sehingga satu
laga buruk bisa menggeser metrik. Klaim "model generalisasi" di sini harus
dibaca sebagai "tidak ada bukti degradasi", bukan "generalisasi terbukti kuat".

### 5.5 xT: sanity check

Grid 16×12 (sel ~7.5 × 6.7 m). Nilai dari value iteration `V = R + T·V`,
bukan angka hardcode. Cuplikan (x=0 adalah gawang sendiri, x=15 gawang lawan):

| y\x | 0 | 4 | 8 | 12 | 15 |
|---|---:|---:|---:|---:|---:|
| 6 (tengah) | 0.0014 | 0.0012 | 0.0029 | 0.0163 | **0.2933** |
| 5 | 0.0014 | 0.0011 | 0.0031 | 0.0170 | **0.2700** |
| 7 | 0.0007 | 0.0012 | 0.0030 | 0.0152 | 0.0879 |
| 0 (tepi) | 0.0006 | 0.0009 | 0.0020 | 0.0089 | 0.0422 |

Nilai naik konsisten menuju gawang dan tertinggi di tengah kotak penalti
(x=15, y=5–6). Nilai di area sendiri ~0.001. Pola ini lolos sanity check.

Top-10 umpan per laga tersedia lewat `GET /xt/pass` dan dashboard.

### 5.6 Clustering pemain

Fitur per-90, 224 pemain lapangan dengan ≥270 menit, 12 outlier dikeluarkan
dan dilaporkan terpisah (Messi 5.27 tembakan/90, Mbappé 4.29, Neymar 3.84, dst).

| k | Silhouette | ARI bootstrap (mean ± std) | Ukuran cluster |
|---:|---:|---:|---|
| **3** | **0.207** | **0.891 ± 0.107** | 98 / 38 / 76 |
| 4 | 0.165 | 0.612 ± 0.174 | 56 / 37 / 63 / 56 |
| 5 | 0.147 | 0.563 ± 0.118 | 49 / 46 / 34 / 41 / 42 |
| 6 | 0.156 | 0.568 ± 0.157 | 22 / 36 / 34 / 44 / 31 / 45 |

**k = 3** dipilih karena silhouette tertinggi **dan** stabilitas bootstrap
tertinggi (ARI 0.89). Bukan karena "tiga terasa pas".

| Cluster | Nama gaya bermain | Ciri utama per 90 |
|---|---|---|
| 0 (98) | **Pekerja bertahan** | 1.89 tekel, 12.6 tekanan, 13.7 umpan progresif |
| 1 (38) | **Finisher** | 2.08 tembakan, 0.39 gol, 0.27 xG |
| 2 (76) | **Playmaker dalam** | 68.0 umpan, 23.1 umpan progresif, 53.1 carry |

![Radar cluster](reports/figures/cluster_radar.png)

### 5.7 Error analysis xG (3 contoh konkret)

| Pemain | Situasi | Prediksi | Kenyataan | Mengapa salah |
|---|---|---:|---:|---|
| Bruno Fernandes | 32.7 m, sudut 8.9°, regular play | 0.018 | Gol | Tembakan jauh berkualitas rendah tetap bisa masuk; model tidak punya informasi kiper/defender |
| Rafael Leão | 23.7 m, free kick, tertekan | 0.022 | Gol | Tendangan bebas langsung tidak dibedakan dari umpan biasa; `technique` tidak cukup |
| Phil Foden | 3.9 m, sudut 91°, half volley | 0.816 | Tidak gol | Model terlalu yakin pada jarak dekat; tidak tahu posisi kiper dan sudut sempit |

---

## 6. 12 query SQL

Setiap file satu pertanyaan, tanpa `SELECT *`.

| File | Pertanyaan | Contoh hasil |
|---|---|---|
| `01_possession_share.sql` | Tim mana yang paling menguasai bola? | Barcelona 65.3% pangsa umpan |
| `02_progressive_passes_per90.sql` | Siapa paling sering memainkan umpan progresif? | Spanyol 212/90 |
| `03_ppda.sql` | Siapa paling agresif menekan? | Iran PPDA 7.88 |
| `04_zone_entries.sql` | Siapa paling sering masuk sepertiga akhir? | Spanyol 107/laga |
| `05_shot_quality_by_zone.sql` | Zona mana yang menghasilkan peluang terbaik? | Kotak: xG 0.165, konversi 16.4% |
| `06_pass_network_edges.sql` | Pasangan pemain mana yang paling terhubung? | Piqué → Umtiti 25 umpan |
| `07_top_xt_creators.sql` | Siapa pencipta peluang terbaik menurut xT? | De Bruyne 0.411 xT/90 |
| `08_league_vs_worldcup.sql` | Seberapa beda liga dan Piala Dunia? | 3.17 vs 2.64 gol/laga |
| `09_top_xg_shots.sql` | Tembakan mana yang paling berharga? | Rioja 0.976 xG |
| `10_pressing_to_shot.sql` | Tekanan tinggi berujung tembakan? | Brasil 10.2% |
| `11_player_finishing.sql` | Siapa mencetak di atas xG? | Messi +7.13 |
| `12_goal_timeline.sql` | Kapan gol paling sering tercipta? | 30–44 menit 17.1% |

Catatan PPDA: event `Pressure` sengaja tidak dipakai sebagai penyebut karena
StatsBomb mencatatnya hampir tiap detik. Yang dipakai: tekel, intersepsi, dan
pelanggaran. Tanpa penyesuaian ini PPDA turun ke ~1.1 dan tidak bisa
dibandingkan dengan literatur.

---

## 7. API

```powershell
python -m uvicorn src.api.main:app --port 8000
```

| Endpoint | Contoh |
|---|---|
| `POST /predict/xg` | `{"distance": 30, "angle": 12}` → `{"xg": 0.038}` |
| `GET /xt/pass?match_id=3869685&limit=10` | top-10 umpan menurut xT |
| `GET /players/similar?player_id=5503&k=5` | pemain mirip Messi |
| `GET /health` | status |

Latensi setiap request dicatat ke `reports/api.log` (G2).

---

## 8. Dashboard

`streamlit run app/dashboard.py` — tiga tab:

1. **Shot map + xG** — ukuran titik = xG, merah = gol, ringkasan laga.
2. **Umpan terbaik (xT)** — tabel `xt_gain` per umpan.
3. **Radar pemain** — profil z-score pemain vs rata-rata cluster.

---

## 9. Batasan yang diakui

1. **Sampel kecil.** Hanya 35 laga La Liga; 839 tembakan latih. LightGBM kalah
   dari logistic karena keterbatasan ini, bukan karena penalaan yang kurang.
2. **xT hanya dari umpan.** Carry dan dribble masuk matriks transisi, tetapi
   `pass_xt` hanya menilai umpan sukses. Pemain yang progresif lewat carry
   undervalued.
3. **Tanpa data tracking.** Tidak ada posisi pemain bertahan, kiper, atau
   tekanan nyata. Karena itu xG tidak bisa menjelaskan penyebab di luar fitur
   tembakan.
4. **Penalti.** Diberi flag `is_penalty` karena situasinya diketahui sebelum
   tembakan. Tanpa flag, model dipaksa menebak hal yang sudah pasti.
5. **PPDA bukan PPDA literatur.** Definisi penyebut disesuaikan dengan event
   StatsBomb; sudah dijelaskan di query.
6. **Tidak ada klaim Docker/Linux.** Project dijalankan dan diuji di Windows
   dengan PostgreSQL lokal.

---

## 10. Pertanyaan yang harus bisa dijawab

1. **Kenapa xT, bukan xG saja?** xG hanya menilai tembakan. xT menilai aksi
   sebelum tembakan, sehingga umpan progresif dan carry bisa dibandingkan
   kontribusinya.
2. **Baseline-mu apa?** (a) konversi rata-rata liga, (b) frekuensi gol per zona.
   Keduanya mengalahkan tebakan konstan, dan logistic mengalahkan keduanya di
   ketiga metrik.
3. **Kenapa split kronologis?** Split acak membocorkan informasi: tembakan dari
   laga dan pemain yang sama ada di latih dan uji. Selisih log loss-nya 58.9%.
4. **Apa yang rusak lebih dulu saat pindah ke Piala Dunia?** Pada data ini,
   tidak ada degradasi metrik. Yang rapuh adalah stabilitas karena test La Liga
   hanya 163 tembakan; satu laga bisa menggeser kesimpulan.
5. **Kenapa k bukan 3?** Justru k=3 yang dipilih, tetapi berdasarkan bukti:
   silhouette 0.207 (tertinggi) dan ARI bootstrap 0.891 (tertinggi). Tabel
   k=3..8 ada di §5.6.
6. **Kalau data datang tiap hari, komponen mana yang pecah?** Loader per laga
   sudah idempoten, tetapi `pass_xt` dan `xt_grid` dihitung ulang penuh. Pada
   skala harian, bagian itu perlu dibuat inkremental; query PPDA dan pass
   network juga akan melambat tanpa partisi per musim.

---

## 11. Struktur

```
p1-sports-analytics/
├── README.md
├── requirements.txt
├── scripts/
│   ├── init_db.py            (buat database + tabel + view)
│   ├── load_all.py           (ingest resume-able)
│   ├── reload_lineups.py     (isi kolom minutes)
│   ├── run_queries.py        (jalankan 12 query)
│   ├── demo_query.py         (vertical slice)
│   └── tasks.ps1             (pengganti Makefile)
├── sql/
│   ├── 01_schema.sql
│   ├── 02_views.sql
│   └── queries/              (12 file)
├── src/
│   ├── config.py
│   ├── ingest/statsbomb_loader.py
│   ├── features/xg_features.py
│   ├── models/{xg.py,xt.py,clustering.py}
│   ├── eval/{metrics.py,calibration.py}
│   └── api/main.py
├── app/dashboard.py
├── reports/
│   ├── case-study.md
│   ├── metrics_xg_*.csv
│   ├── calibration_xg_*.csv
│   ├── xt_grid.csv
│   ├── clusters.csv
│   ├── cluster_stability.csv
│   ├── error_examples_xg.csv
│   └── figures/
└── tests/
```

---

## 12. Definition of done

- [x] `python scripts/init_db.py` membuat database + tabel + view
- [x] 12 query SQL jalan dan hasilnya masuk akal
- [x] xG: 2 model + 2 baseline + split kronologis
- [x] Kalibrasi dilaporkan (gambar + tabel)
- [x] xT lolos sanity check (kotak penalti tertinggi)
- [x] Clustering dengan uji stabilitas bootstrap
- [x] 3 contoh error analysis konkret
- [x] `reports/case-study.md`
- [x] Atribusi StatsBomb
- [x] `data/` tidak masuk repo
