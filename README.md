# P1 — Sports Analytics: Event Data → Keputusan

> **STATUS: struktur saja. Implementasi belum dimulai.**

Spesifikasi lengkap: lihat `../01-P1-sports-analytics.md`
Konteks & keputusan: lihat `../START_HERE.md`

## Cara jalan (setelah implementasi)

```powershell
python scripts/init_db.py
python -m src.api
python -m streamlit run app/dashboard.py
```

## Environment

Windows 11 + PostgreSQL 17 lokal. Tanpa Docker, tanpa Linux.

Isi `.env` dengan `DATABASE_URL` sebelum menjalankan apa pun.

## Struktur

```
sql/         skema, view, 10-12 query analitik
src/         loader, fitur, model, evaluasi, API
app/         dashboard Streamlit
notebooks/   eksplorasi (bukan tempat kode final)
reports/     case study + gambar
tests/       loader & validator
```

## Checklist

- [ ] Loader idempoten
- [ ] 10-12 query SQL
- [ ] xG: 2 model + 2 baseline, split kronologis
- [ ] xT + sanity check
- [ ] Clustering + uji stabilitas
- [ ] Error analysis
- [ ] API + dashboard
- [ ] Tabel hasil di README berisi angka
- [ ] Case study 700-900 kata
