# Case Study — Membedakan Peluang dari Kebisingan

## Masalah

Statistik sepak bola yang umum — gol, assist, penguasaan bola — menjawab
"apa yang terjadi", bukan "apa yang seharusnya terjadi". Sebuah umpan yang
membelah pertahanan dan berujung penyelamatan kiper tidak tercatat sebagai
assist, meskipun nilainya hampir sama dengan assist. Saya ingin membangun
pipeline yang bisa membedakan peluang nyata dari kebisingan, lalu mengukur
seberapa jauh model itu bisa dipercaya.

Tiga pertanyaan menjadi tulang punggung: seberapa besar peluang sebuah
tembakan berbuah gol (xG), seberapa besar sebuah posisi meningkatkan peluang
tersebut (xT), dan apakah tipe pemain bisa dipisahkan tanpa melihat nama atau
posisinya (clustering).

## Data dan kenyataan yang tidak nyaman

Saya memakai StatsBomb Open Data: La Liga 2020/2021 sebagai data latih dan
Piala Dunia 2022 sebagai data uji. Rencana awal mengasumsikan satu musim penuh
liga, sekitar 380 laga. Setelah mengunduh `matches/11/90.json`, ternyata hanya
ada **35 laga** yang dipublikasikan. Total tembakan latih 839 — cukup untuk
membangun pipeline, tidak cukup untuk mengklaim model kelas produksi.

Keputusan pertama yang penting justru bukan modeling, melainkan menerima
batasan ini dan menuliskannya di README sebelum melihat hasil. Model yang
terlihat bagus di 839 tembakan mudah terlihat bagus karena kebetulan.

## Metode

Pipeline dibagi menjadi empat lapis yang bisa diuji terpisah. Pertama, loader
idempoten: satu laga dimuat dua kali tidak menggandakan baris, dan laga yang
sudah ada dilewati saat ingest massal. Kedua, lapisan SQL: 12 query, masing-
masing satu pertanyaan, tanpa `SELECT *`. Ketiga, model: xG dengan logistic
regression dan LightGBM, dua baseline wajib, split kronologis, serta kalibrasi.
Keempat, penyajian: FastAPI dan dashboard Streamlit.

Untuk xG, fitur yang dipakai adalah jarak ke gawang, sudut gawang, bagian
tubuh, teknik, pola permainan, tekanan, first-time shot, dan flag penalti.
Sudut dihitung dari lebar gawang yang terlihat, bukan sekadar jarak Euclidean.
Untuk xT, saya membangun matriks transisi 16×12 dari event dan menyelesaikannya
dengan value iteration. Untuk clustering, semua fitur dinormalisasi per 90
menit, kiper dikeluarkan, outlier dideteksi dengan IsolationForest, dan jumlah
cluster dipilih lewat silhouette plus stabilitas bootstrap.

## Hasil

Pada test kronologis La Liga (163 tembakan, 25 gol), logistic regression
mencapai log loss 0.403, Brier 0.122, dan AUC 0.705. Baseline konversi
rata-rata liga mencapai 0.431; baseline frekuensi gol per zona 0.429. LightGBM
justru lebih buruk (0.548). Dengan 676 tembakan latih, gradient boosting
menghafal noise. Saya memilih melaporkannya apa adanya daripada menurunkan
kompleksitas model sampai terlihat menang di test yang sama.

Perbandingan split acak dan kronologis adalah bagian yang paling ingin saya
tonjolkan. Dengan ukuran test identik, split acak memberi log loss 0.254,
sedangkan kronologis 0.403 — selisih 58.9%. Split acak membuat tembakan dari
laga dan pemain yang sama muncul di latih dan uji. Angka yang lebih bagus itu
adalah ilusi, bukan peningkatan.

Saat model dilatih di seluruh La Liga lalu diuji ke Piala Dunia 2022 (1.453
tembakan), log loss turun menjadi 0.287 dan Brier 0.082. Tidak ada degradasi.
Namun saya tidak menyebut ini "generalisasi terbukti"; test La Liga hanya 163
tembakan, sehingga satu laga bisa menggeser kesimpulan.

xT lolos sanity check: nilai naik dari ~0.001 di area sendiri menjadi 0.29 di
tengah kotak penalti. Clustering memilih k=3 dengan silhouette 0.207 dan ARI
bootstrap 0.891: pekerja bertahan, finisher, dan playmaker dalam. Dua belas
outlier — Messi, Mbappé, Neymar — dilaporkan terpisah karena mereka menggeser
centroid, bukan karena mereka buruk.

## Kesalahan pertama

Kesalahan paling instruktif terjadi sebelum model apa pun dilatih. Vertical
slice pertama memuat final Argentina–France dan mencetak total xG **11.30**.
Angka itu tidak masuk akal untuk laga yang berakhir 3–3. Penyebabnya: adu
penalti (period 5) ikut terhitung, dan setiap penalti adu penalti bernilai
0.784. Setelah period 5 dikeluarkan, totalnya menjadi 5.03 — masuk akal.

Kesalahan yang sama muncul dua kali lagi dalam bentuk berbeda. Kolom menit
bermain awalnya dihitung dengan menjumlahkan durasi setiap spell posisi; pada
laga perpanjangan waktu, sebagian spell memakai jam per periode, sehingga
seorang pemain tercatat 211 menit. Perbaikannya: pakai waktu masuk spell
pertama dan waktu keluar spell terakhir. Lalu PPDA awalnya memasukkan event
`Pressure` sebagai aksi bertahan; karena StatsBomb mencatat pressure hampir
tiap detik, PPDA turun ke 1.1 dan tidak bisa dibandingkan dengan literatur.
Setelah pressure dikeluarkan, nilainya menjadi 7.9–8.6.

Pola ketiganya sama: definisi yang tampak benar secara konsep, tetapi salah
terhadap cara data benar-benar direkam. Yang menyelamatkan bukan model yang
lebih canggih, melainkan memeriksa angka pertama secara manual.

## Yang akan saya lakukan berbeda

Saya akan menulis uji integritas data sejak awal — total xG per laga, menit
maksimum, dan distribusi event — sebelum menulis model. Tiga kesalahan di atas
akan tertangkap dalam hitungan detik. Saya juga akan memisahkan penalti dari
evaluasi xG utama, karena satu situasi dengan probabilitas hampir konstan
mendominasi bin kalibrasi teratas.

## Kesimpulan

Pipeline ini menjawab pertanyaannya: umpan progresif memang menciptakan
peluang, dan xT menangkap kontribusi yang tidak terlihat di kolom assist.
Tetapi nilai sebenarnya dari project ini bukan angka metriknya. Nilainya ada
pada disiplin memilih baseline, menolak split yang membocorkan informasi, dan
menuliskan batasan sebelum dipaksa oleh pertanyaan interviewer.
