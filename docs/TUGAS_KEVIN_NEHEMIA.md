# Tugas Kevin (Frontend) & Nehemia (Backend & DevOps): Laporan Akhir

Kode sistem ada di folder ini. Semua `[..]` pada slide Laporan Akhir yang menjadi bagian Anda diisi dari langkah di bawah.

## Nehemia: Backend & DevOps (slide 3, 5, 9, sebagian 11)
| # | Tugas | Cara | Mengisi |
|---|---|---|---|
| 1 | Jalankan & pahami backend | `python -m unittest discover -s tests -v` (13 uji harus lulus) | bukti uji |
| 2 | Deploy ke VPS | README bagian "Deploy ke VPS". Catat alamat akhir (https://domain). | slide 2, 3, 11: alamat aplikasi |
| 3 | Pasang CI/CD | Push ke GitHub, isi 3 secret, tonton tab Actions hingga hijau. Screenshot. | slide 3: status pipeline |
| 4 | Ukur waktu respons DI VPS | `python scripts/benchmark.py https://domain 30` (pakai data uji) | slide 5: "waktu respons [..] detik" |
| 5 | Uji RBAC | `python scripts/rbac_matrix.py https://domain` (screenshot tabel) | slide 5: hasil uji akses |
| 6 | Hitung skala sistem | `python scripts/stats.py` (kini: 7 tabel, 15 endpoint, 7 halaman) | slide 5: skala |
| 7 | Backup & serah terima | Pasang cron backup; buat akun nyata (`create_user.py`); serahkan akses server + panduan ke penanggung jawab Lumans Bliss | slide 12: keberlanjutan |
| 8 | Biaya realisasi | Rekap tagihan VPS + domain (bandingkan dengan estimasi Rp1.869.837) | slide 3 & 9 |
| 9 | Ganti data demo | Matikan `SEED_DEMO`, input bahan & BOM riil bersama Lumans Bliss | semua slide |

Isian stack (slide 3): Backend Python 3.12 + Flask + PyJWT; Database SQLite (WAL); Deploy Docker + Gunicorn + Caddy (HTTPS); CI/CD GitHub Actions.

## Kevin: Frontend (slide 5 sisi antarmuka, 6, bantu 8 & 10)
| # | Tugas | Cara | Mengisi |
|---|---|---|---|
| 1 | Jalankan antarmuka | README "Jalankan di komputer sendiri" | - |
| 2 | Input data riil | Bersama Lumans Bliss: bahan, stok, minimum, BOM (menu Kelola Inventaris dan Master BOM) | data demo diganti |
| 3 | Tangkapan layar final | Dashboard, Produksi, Inventaris, Opname (ada selisih + tombol Setujui), Riwayat, Prediksi. Ukuran 1440x810. | slide 6 |
| 4 | Skenario demo video | Urutan: login 3 peran, barang masuk, BOM, produksi berhasil, produksi gagal (stok kurang), opname + persetujuan, riwayat, prediksi | video segmen 3 |
| 5 | Pelatihan staf | Pandu staf gudang, produksi, manajemen; catat jumlah sesi & peserta | slide 8 |
| 6 | Manual book | Per peran: login, input stok, produksi, opname, baca prediksi (bersama Kristiawan) | slide 8, luaran HKI |
| 7 | Perbaikan UX dari umpan balik | Catat keluhan staf saat pelatihan; perbaiki `app/static/*` | slide 8 |

Berkas antarmuka: `app/static/index.html`, `style.css`, `app.js`.
