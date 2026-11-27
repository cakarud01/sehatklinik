# SehatKlinik — Sistem Informasi Klinik

Aplikasi web klinik ringan berbasis Flask dan SQLite. Antarmuka dan seluruh data aplikasi tersedia dalam bahasa Indonesia. SQLite tersimpan dalam volume persisten Docker; tidak memerlukan server basis data terpisah.

## Fitur

- Dashboard ringkasan pasien, kunjungan, antrean, dan tagihan.
- Pendaftaran serta pencarian pasien dengan nomor rekam medis otomatis.
- Pendaftaran kunjungan berdasarkan tanggal dan pengelolaan antrean.
- Rekam pemeriksaan: dokter, diagnosis, catatan/tindakan, resep, dan status kunjungan.
- Riwayat kunjungan di profil pasien.
- Pembuatan tagihan dan pencatatan pembayaran.
- Login, kata sandi tersimpan dalam bentuk hash, perlindungan CSRF, dan cookie sesi HTTP-only.
- Persistensi SQLite melalui named volume Docker.

## Menjalankan dengan Docker

1. Pastikan Docker Desktop berjalan.
2. Dari folder proyek, jalankan:

   ```sh
   docker compose up --build -d
   ```

3. Buka <http://localhost:8000>.
4. Masuk dengan akun awal `admin` / `admin123`.

Ubah kata sandi awal dan secret sebelum penggunaan selain demo. Buat berkas `.env` lokal (jangan commit) dengan nilai acak untuk `SECRET_KEY` dan kata sandi unik untuk `ADMIN_PASSWORD`. Contoh:

```dotenv
SECRET_KEY=isi-dengan-secret-acak-panjang
ADMIN_PASSWORD=kata-sandi-kuat-unik
APP_PORT=8000
```

Variabel `ADMIN_PASSWORD` hanya digunakan saat akun admin pertama kali dibuat. Mengubahnya setelah database ada tidak akan mengubah kata sandi admin yang sudah tersimpan.

Data disimpan dalam named volume `clinic_data`. Untuk melihat log: `docker compose logs -f`; untuk menghentikan aplikasi: `docker compose down`. `docker compose down -v` menghapus volume data dan jangan digunakan kecuali memang ingin menghapus data klinik.

## Menjalankan untuk pengembangan

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Buka <http://localhost:8000>. Database lokal dibuat otomatis di `data/clinic.db`. Gunakan `DATABASE_PATH`, `SECRET_KEY`, dan `ADMIN_PASSWORD` untuk mengatur lokasinya dan kredensial.

## Batas penggunaan

Versi ini merupakan fondasi operasional/demo, bukan pengganti sistem klinis tersertifikasi. Sebelum mengelola data pasien nyata, siapkan kebijakan akses per peran, HTTPS dan `COOKIE_SECURE=1`, pencadangan terenkripsi, audit log, retensi data, pengamanan infrastruktur, serta tinjauan kepatuhan privasi dan regulasi kesehatan setempat. Akun awal tidak boleh dipakai untuk penggunaan nyata.
