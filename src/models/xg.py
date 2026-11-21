"""Model xG: logistic regression dan gradient boosting.

Aturan:
- split kronologis per tanggal laga
- dua baseline wajib: konversi rata-rata liga, frekuensi tembakan per zona
- metrik: log loss, Brier, AUC, kurva kalibrasi
"""
