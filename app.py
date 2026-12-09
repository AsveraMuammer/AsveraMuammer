import json
import os
from datetime import date, datetime
from functools import wraps
from flask import Flask, redirect, render_template_string, request, session, url_for
import psycopg2
from psycopg2.extras import DictCursor

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "asvera_opak_erp_2026")

DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)


def get_db():
    return psycopg2.connect(DATABASE_URL, cursor_factory=DictCursor)


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS sirketler (id SERIAL PRIMARY KEY, ad TEXT UNIQUE);
    CREATE TABLE IF NOT EXISTS subeler (id SERIAL PRIMARY KEY, sirket_id INTEGER, ad TEXT);
    CREATE TABLE IF NOT EXISTS depolar (id SERIAL PRIMARY KEY, kod TEXT UNIQUE, ad TEXT, yetkili TEXT);
    CREATE TABLE IF NOT EXISTS urunler (
        id SERIAL PRIMARY KEY,
        kod TEXT UNIQUE,
        ad TEXT,
        kategori TEXT DEFAULT 'Genel',
        birim TEXT DEFAULT 'Adet',
        gtip TEXT DEFAULT '',
        alis_fiyat REAL DEFAULT 0,
        satis_fiyat REAL DEFAULT 0,
        kritik_stok REAL DEFAULT 10,
        stok REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS cariler (
        id SERIAL PRIMARY KEY,
        kod TEXT UNIQUE,
        ad TEXT,
        tip TEXT,
        vergi_no TEXT DEFAULT '',
        risk_limiti REAL DEFAULT 0,
        iskonto_orani REAL DEFAULT 0,
        telefon TEXT DEFAULT '',
        adres TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS faturalar (
        id SERIAL PRIMARY KEY,
        no TEXT UNIQUE,
        tarih TEXT,
        vade_tarihi TEXT,
        cari_id INTEGER,
        depo_id INTEGER DEFAULT 1,
        tip TEXT,
        belge_turu TEXT DEFAULT 'Fatura',
        toplam REAL DEFAULT 0,
        doviz TEXT DEFAULT 'TRY',
        kur REAL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS fatura_kalemleri (
        id SERIAL PRIMARY KEY,
        fatura_id INTEGER,
        urun_id INTEGER,
        miktar REAL,
        birim_fiyat REAL,
        kdv_orani REAL DEFAULT 20
    );
    CREATE TABLE IF NOT EXISTS stok_hareketleri (
        id SERIAL PRIMARY KEY,
        urun_id INTEGER,
        depo_id INTEGER DEFAULT 1,
        tarih TEXT,
        tip TEXT,
        belge_no TEXT,
        cari_id INTEGER,
        giris REAL DEFAULT 0,
        cikis REAL DEFAULT 0,
        birim_fiyat REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS kasa (id SERIAL PRIMARY KEY, ad TEXT UNIQUE, doviz TEXT DEFAULT 'TRY', bakiye REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS banka (id SERIAL PRIMARY KEY, ad TEXT UNIQUE, iban TEXT, doviz TEXT DEFAULT 'TRY', bakiye REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS finans_hareketleri (
        id SERIAL PRIMARY KEY,
        tarih TEXT,
        tur TEXT,
        hesap_tipi TEXT,
        hesap_id INTEGER,
        cari_id INTEGER,
        tutar REAL DEFAULT 0,
        aciklama TEXT
    );
    CREATE TABLE IF NOT EXISTS cek_senet (
        id SERIAL PRIMARY KEY,
        portfoy_no TEXT UNIQUE,
        tur TEXT,
        yon TEXT,
        cari_id INTEGER,
        vade_tarihi TEXT,
        banka_adi TEXT,
        tutar REAL DEFAULT 0,
        durum TEXT DEFAULT 'Portföyde'
    );
    CREATE TABLE IF NOT EXISTS uretim_receteleri (
        id SERIAL PRIMARY KEY,
        mamul_id INTEGER,
        hammadde_id INTEGER,
        miktar REAL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS is_emirleri (
        id SERIAL PRIMARY KEY,
        emri_no TEXT UNIQUE,
        tarih TEXT,
        mamul_id INTEGER,
        miktar REAL DEFAULT 1,
        depo_id INTEGER DEFAULT 1,
        durum TEXT DEFAULT 'Planlandı'
    );
    CREATE TABLE IF NOT EXISTS personel (
        id SERIAL PRIMARY KEY,
        sicil_no TEXT UNIQUE,
        ad_soyad TEXT,
        departman TEXT,
        gorev TEXT,
        net_maas REAL DEFAULT 0,
        sgk_maliyeti REAL DEFAULT 0,
        durum TEXT DEFAULT 'Aktif'
    );
    CREATE TABLE IF NOT EXISTS sabit_giderler (
        id SERIAL PRIMARY KEY,
        donem_ay TEXT,
        kategori TEXT,
        ad TEXT,
        tutar REAL DEFAULT 0,
        aciklama TEXT
    );
    CREATE TABLE IF NOT EXISTS kullanicilar (
        id SERIAL PRIMARY KEY,
        kullanici_adi TEXT UNIQUE,
        sifre TEXT,
        rol TEXT,
        cari_id INTEGER
    );
    CREATE TABLE IF NOT EXISTS siparisler (
        id SERIAL PRIMARY KEY,
        cari_id INTEGER,
        tarih TEXT,
        durum TEXT DEFAULT 'bekliyor',
        toplam REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS siparis_kalemleri (
        id SERIAL PRIMARY KEY,
        siparis_id INTEGER,
        urun_id INTEGER,
        miktar REAL,
        birim_fiyat REAL
    );
    """)

    c.execute("ALTER TABLE urunler ADD COLUMN IF NOT EXISTS kategori TEXT DEFAULT 'Genel';")
    c.execute("ALTER TABLE urunler ADD COLUMN IF NOT EXISTS kritik_stok REAL DEFAULT 10;")
    c.execute("ALTER TABLE faturalar ADD COLUMN IF NOT EXISTS belge_turu TEXT DEFAULT 'Fatura';")
    c.execute("ALTER TABLE sabit_giderler ADD COLUMN IF NOT EXISTS donem_ay TEXT;")

    c.execute("INSERT INTO sirketler (ad) VALUES ('ASVERA EV ÜRÜNLERİ LTD. ŞTİ.') ON CONFLICT (ad) DO NOTHING;")
    c.execute("SELECT id FROM sirketler LIMIT 1;")
    s_row = c.fetchone()
    if s_row:
        c.execute("SELECT id FROM subeler WHERE ad='BÜYÜKKAYACIK OSB MERKEZ'")
        if not c.fetchone():
            c.execute("INSERT INTO subeler (sirket_id, ad) VALUES (%s, 'BÜYÜKKAYACIK OSB MERKEZ');", (s_row["id"],))

    c.execute("INSERT INTO depolar (kod, ad, yetkili) VALUES ('D-01', 'Ana Mamul Deposu', 'Depo Sorumlusu') ON CONFLICT (kod) DO NOTHING;")
    c.execute("INSERT INTO depolar (kod, ad, yetkili) VALUES ('D-02', 'Hammadde & Profil Deposu', 'Üretim Şefi') ON CONFLICT (kod) DO NOTHING;")
    c.execute("INSERT INTO kasa (ad, doviz, bakiye) VALUES ('Merkez TL Kasa', 'TRY', 0) ON CONFLICT (ad) DO NOTHING;")

    c.execute("SELECT id FROM cariler WHERE kod='120-01'")
    cari = c.fetchone()
    if not cari:
        c.execute("INSERT INTO cariler (kod, ad, tip, iskonto_orani, risk_limiti) VALUES ('120-01', 'Örnek Anadolu Yapı Market', 'musteri', 10, 250000) RETURNING id")
        cari_id = c.fetchone()["id"]
    else:
        cari_id = cari["id"]

    c.execute("INSERT INTO kullanicilar (kullanici_adi, sifre, rol) VALUES ('admin', 'Asvera2026!', 'admin') ON CONFLICT (kullanici_adi) DO NOTHING;")
    c.execute("INSERT INTO kullanicilar (kullanici_adi, sifre, rol, cari_id) VALUES ('bayi1', '123456', 'bayi', %s) ON CONFLICT (kullanici_adi) DO NOTHING;", (cari_id,))
    conn.commit()
    c.close()
    conn.close()


try:
    if DATABASE_URL:
        init_db()
except Exception as e:
    print(f"DB init uyarısı: {e}")


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated


BASE = """<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ASVERA ERP | Kurumsal Yönetim Sistemi</title>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
:root {
  --bg: #f3f5f9;
  --surface: #ffffff;
  --sidebar: #0f172a;
  --sidebar-hover: #1e293b;
  --primary: #2563eb;
  --primary-dark: #1d4ed8;
  --success: #059669;
  --warning: #d97706;
  --danger: #dc2626;
  --text: #0f172a;
  --muted: #64748b;
  --border: #e2e8f0;
  --radius: 10px;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: 'Plus Jakarta Sans', sans-serif;
  background: var(--bg);
  color: var(--text);
  display: flex;
  height: 100vh;
  overflow: hidden;
  font-size: 13.5px;
}
a { text-decoration: none; color: inherit; }
.sidebar {
  width: 260px;
  background: var(--sidebar);
  color: #cbd5e1;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  border-right: 1px solid #1e293b;
}
.brand {
  padding: 18px 20px;
  display: flex;
  align-items: center;
  gap: 12px;
  border-bottom: 1px solid rgba(255,255,255,0.08);
  color: #fff;
}
.brand-logo {
  width: 36px;
  height: 36px;
  border-radius: 9px;
  background: linear-gradient(135deg, #2563eb, #38bdf8);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 16px;
}
.brand-text strong { display: block; font-size: 15px; letter-spacing: 0.3px; }
.brand-text span { font-size: 11px; color: #94a3b8; }
.nav { flex: 1; overflow-y: auto; padding: 12px 10px; }
.nav-group {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: #64748b;
  padding: 14px 12px 6px;
}
.nav-link {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 12px;
  border-radius: 8px;
  color: #cbd5e1;
  font-weight: 500;
  margin-bottom: 2px;
  transition: all 0.15s ease;
}
.nav-link:hover { background: var(--sidebar-hover); color: #fff; }
.nav-link.active { background: var(--primary); color: #fff; font-weight: 600; }
.nav-link i { width: 18px; text-align: center; font-size: 13px; }
.main { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
.topbar {
  height: 60px;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  padding: 0 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
}
.company-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: #f8fafc;
  border: 1px solid var(--border);
  padding: 6px 12px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  color: #334155;
}
.content { flex: 1; overflow-y: auto; padding: 24px; }
.page-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  flex-wrap: wrap;
  gap: 12px;
}
.page-head h1 { margin: 0; font-size: 20px; font-weight: 700; color: var(--text); }
.page-head p { margin: 3px 0 0; font-size: 12.5px; color: var(--muted); }
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 16px;
  margin-bottom: 20px;
}
.kpi {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 18px;
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  box-shadow: 0 1px 2px rgba(15,23,42,0.03);
}
.kpi span { font-size: 12px; color: var(--muted); font-weight: 600; display: block; }
.kpi strong { font-size: 21px; font-weight: 700; margin-top: 6px; display: block; color: var(--text); }
.kpi-icon {
  width: 40px;
  height: 40px;
  border-radius: 9px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
}
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  margin-bottom: 20px;
  box-shadow: 0 1px 2px rgba(15,23,42,0.03);
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--border);
}
.card-head h3 { margin: 0; font-size: 15px; font-weight: 700; }
.form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
  gap: 12px;
}
.field label {
  display: block;
  font-size: 11px;
  font-weight: 700;
  color: var(--muted);
  margin-bottom: 5px;
  text-transform: uppercase;
}
input, select, textarea {
  width: 100%;
  padding: 9px 11px;
  border: 1px solid #cbd5e1;
  border-radius: 7px;
  font-family: inherit;
  font-size: 13px;
  background: #fff;
  color: var(--text);
}
input:focus, select:focus { outline: none; border-color: var(--primary); box-shadow: 0 0 0 3px rgba(37,99,235,0.12); }
.btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 9px 15px;
  border-radius: 7px;
  border: none;
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: 0.15s;
}
.btn-primary { background: var(--primary); color: #fff; }
.btn-primary:hover { background: var(--primary-dark); }
.btn-success { background: var(--success); color: #fff; }
.btn-danger { background: var(--danger); color: #fff; }
.btn-ghost { background: #f8fafc; border: 1px solid var(--border); color: #334155; }
.btn-sm { padding: 6px 10px; font-size: 12px; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th {
  background: #f8fafc;
  color: #475569;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  padding: 11px 12px;
  text-align: left;
  border-bottom: 1px solid var(--border);
}
td { padding: 11px 12px; border-bottom: 1px solid #f1f5f9; font-size: 13px; }
tr:hover td { background: #f8fafc; }
.badge {
  display: inline-block;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}
.b-green { background: #dcfce7; color: #166534; }
.b-red { background: #fee2e2; color: #991b1b; }
.b-amber { background: #fef3c7; color: #92400e; }
.b-blue { background: #dbeafe; color: #1e40af; }
.grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
@media (max-width: 960px) {
  .grid-2 { grid-template-columns: 1fr; }
  .sidebar { width: 64px; }
  .brand-text, .nav-group, .nav-link span { display: none; }
  .nav-link { justify-content: center; }
}
</style>
</head>
<body>
{% if session.get('logged_in') %}
<aside class="sidebar">
  <div class="brand">
    <div class="brand-logo">A</div>
    <div class="brand-text"><strong>ASVERA ERP</strong><span>Opak Çekirdek Sürümü</span></div>
  </div>
  <nav class="nav">
    {% if session.get('rol') == 'admin' %}
      <div class="nav-group">Yönetim & Analiz</div>
      <a href="/" class="nav-link {% if request.path == '/' %}active{% endif %}"><i class="fas fa-grid-2 fas fa-th-large"></i><span>Kokpit / Özet</span></a>
      <a href="/finans/raporlar" class="nav-link {% if request.path == '/finans/raporlar' %}active{% endif %}"><i class="fas fa-chart-pie"></i><span>Aylık P&L ve Raporlar</span></a>
      <a href="/sabit-giderler" class="nav-link {% if request.path == '/sabit-giderler' %}active{% endif %}"><i class="fas fa-file-invoice-dollar"></i><span>Sabit Giderler</span></a>

      <div class="nav-group">Stok & Üretim (MRP)</div>
      <a href="/stok" class="nav-link {% if request.path == '/stok' %}active{% endif %}"><i class="fas fa-boxes-stacked fas fa-boxes"></i><span>Stok Kartları</span></a>
      <a href="/depolar" class="nav-link {% if request.path == '/depolar' %}active{% endif %}"><i class="fas fa-warehouse"></i><span>Çoklu Depo & Hareket</span></a>
      <a href="/uretim" class="nav-link {% if request.path == '/uretim' %}active{% endif %}"><i class="fas fa-industry"></i><span>Üretim Reçete & İş Emri</span></a>

      <div class="nav-group">Satış, Satınalma & B2B</div>
      <a href="/cariler" class="nav-link {% if request.path == '/cariler' %}active{% endif %}"><i class="fas fa-address-book"></i><span>Cari Hesap & Risk</span></a>
      <a href="/fatura/yeni" class="nav-link {% if request.path == '/fatura/yeni' %}active{% endif %}"><i class="fas fa-file-circle-plus fas fa-plus-square"></i><span>Fatura / İrsaliye Kes</span></a>
      <a href="/faturalar" class="nav-link {% if request.path == '/faturalar' %}active{% endif %}"><i class="fas fa-file-invoice"></i><span>Fatura & İrsaliye Listesi</span></a>
      <a href="/siparisler" class="nav-link {% if request.path == '/siparisler' %}active{% endif %}"><i class="fas fa-truck-fast fas fa-shopping-cart"></i><span>Bayi Siparişleri</span></a>

      <div class="nav-group">Finans, Muhasebe & İK</div>
      <a href="/kasa" class="nav-link {% if request.path == '/kasa' %}active{% endif %}"><i class="fas fa-landmark"></i><span>Kasa & Banka</span></a>
      <a href="/cek-senet" class="nav-link {% if request.path == '/cek-senet' %}active{% endif %}"><i class="fas fa-money-check-dollar fas fa-money-check"></i><span>Çek / Senet Portföyü</span></a>
      <a href="/muhasebe" class="nav-link {% if request.path == '/muhasebe' %}active{% endif %}"><i class="fas fa-scale-balanced fas fa-balance-scale"></i><span>Genel Muhasebe & Mizan</span></a>
      <a href="/personel" class="nav-link {% if request.path == '/personel' %}active{% endif %}"><i class="fas fa-id-card"></i><span>Personel & Bordro</span></a>
    {% else %}
      <div class="nav-group">Bayi Portalı</div>
      <a href="/bayi" class="nav-link {% if request.path == '/bayi' %}active{% endif %}"><i class="fas fa-store"></i><span>B2B Katalog & Sipariş</span></a>
    {% endif %}
  </nav>
</aside>

<div class="main">
  <header class="topbar">
    <div class="company-pill">
      <i class="fas fa-building" style="color:var(--primary)"></i>
      {{ session.get('sirket') }} • {{ session.get('sube') }} • Dönem {{ session.get('donem') }}
    </div>
    <div style="display:flex; align-items:center; gap:12px;">
      <span style="font-weight:600; color:#334155;"><i class="fas fa-user-shield" style="color:var(--primary)"></i> {{ session.get('kullanici') }}</span>
      <a href="/cikis" class="btn btn-ghost btn-sm" style="color:var(--danger);"><i class="fas fa-power-off"></i> Çıkış</a>
    </div>
  </header>
  <main class="content">
    {{ content|safe }}
  </main>
</div>
{% else %}
  {{ content|safe }}
{% endif %}
</body>
</html>"""


def page(html):
    return render_template_string(BASE, content=html)


@app.route("/login", methods=["GET", "POST"])
def login():
    err = ""
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        c.execute("SELECT * FROM kullanicilar WHERE kullanici_adi=%s AND sifre=%s", (request.form["kullanici"].strip(), request.form["sifre"]))
        u = c.fetchone()
        if u:
            session["logged_in"] = True
            session["kullanici"] = u["kullanici_adi"]
            session["rol"] = u["rol"]
            session["cari_id"] = u["cari_id"]
            session["sirket"] = request.form["sirket"]
            session["sube"] = request.form["sube"]
            session["donem"] = request.form["donem"]
            c.close()
            conn.close()
            return redirect("/" if u["rol"] == "admin" else "/bayi")
        err = "<div style='background:#fee2e2;color:#991b1b;padding:10px;border-radius:8px;margin-bottom:14px;font-weight:600;'>Kullanıcı adı veya şifre hatalı.</div>"

    c.execute("SELECT ad FROM sirketler")
    sirketler = c.fetchall()
    c.execute("SELECT ad FROM subeler")
    subeler = c.fetchall()
    c.close()
    conn.close()

    s_opt = "".join(f"<option value='{x['ad']}'>{x['ad']}</option>" for x in sirketler)
    sb_opt = "".join(f"<option value='{x['ad']}'>{x['ad']}</option>" for x in subeler)
    d_opt = "".join(f"<option value='{y}' {'selected' if y==2026 else ''}>{y}</option>" for y in range(2024, 2030))

    return render_template_string(BASE, content=f"""
    <div style="width:100%;height:100vh;display:flex;align-items:center;justify-content:center;background:radial-gradient(circle at top right,#1e3a8a,#0f172a);">
      <div style="background:#fff;width:100%;max-width:410px;padding:34px;border-radius:14px;box-shadow:0 25px 50px rgba(0,0,0,0.35);">
        <div style="text-align:center;margin-bottom:22px;">
          <div style="width:48px;height:48px;background:#2563eb;color:#fff;border-radius:12px;display:inline-flex;align-items:center;justify-content:center;font-size:20px;font-weight:700;margin-bottom:10px;">A</div>
          <h2 style="margin:0;font-size:21px;">ASVERA ERP</h2>
          <p style="margin:4px 0 0;color:#64748b;font-size:12.5px;">Kurumsal Kaynak Planlama & Ön Muhasebe</p>
        </div>
        {err}
        <form method="post">
          <div class="field" style="margin-bottom:11px;"><label>Şirket</label><select name="sirket">{s_opt}</select></div>
          <div class="field" style="margin-bottom:11px;"><label>Şube</label><select name="sube">{sb_opt}</select></div>
          <div class="field" style="margin-bottom:11px;"><label>Mali Dönem</label><select name="donem">{d_opt}</select></div>
          <div class="field" style="margin-bottom:11px;"><label>Kullanıcı Adı</label><input name="kullanici" placeholder="admin veya bayi1" required></div>
          <div class="field" style="margin-bottom:16px;"><label>Şifre</label><input type="password" name="sifre" required></div>
          <button type="submit" class="btn btn-primary" style="width:100%;justify-content:center;padding:11px;">Sisteme Giriş Yap</button>
        </form>
      </div>
    </div>
    """)


@app.route("/cikis")
def cikis():
    session.clear()
    return redirect("/login")


@app.route("/")
@login_required
def index():
    if session.get("rol") != "admin":
        return redirect("/bayi")
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='satis'")
    satis = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='alis'")
    alis = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(bakiye),0) FROM kasa")
    kasa_top = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(bakiye),0) FROM banka")
    banka_top = float(c.fetchone()[0])
    c.execute("SELECT COUNT(*) FROM urunler WHERE stok <= kritik_stok")
    kritik_say = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM is_emirleri WHERE durum != 'Tamamlandı'")
    acik_uretim = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(tutar),0) FROM cek_senet WHERE durum='Portföyde'")
    portfoy_cek = float(c.fetchone()[0])

    c.execute("""
        SELECT SUBSTRING(tarih FROM 1 FOR 7) as ay,
               COALESCE(SUM(CASE WHEN tip='satis' THEN toplam ELSE 0 END),0) as satis,
               COALESCE(SUM(CASE WHEN tip='alis' THEN toplam ELSE 0 END),0) as alis
        FROM faturalar WHERE LENGTH(tarih) >= 7
        GROUP BY ay ORDER BY ay DESC LIMIT 6
    """)
    trend = list(reversed(c.fetchall()))
    c.close()
    conn.close()

    aylar = [r["ay"] for r in trend]
    satis_serisi = [float(r["satis"]) for r in trend]
    alis_serisi = [float(r["alis"]) for r in trend]

    return page(f"""
    <div class="page-head">
      <div><h1>Yönetici Kokpiti</h1><p>ASVERA genel finans, stok, üretim ve çek/senet özeti</p></div>
      <div style="display:flex;gap:8px;">
        <a href="/fatura/yeni" class="btn btn-primary"><i class="fas fa-plus"></i> Yeni Fatura</a>
        <a href="/uretim" class="btn btn-ghost"><i class="fas fa-industry"></i> İş Emri Aç</a>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi"><div><span>Toplam Satış Cirosu</span><strong>{satis:,.2f} ₺</strong></div><div class="kpi-icon" style="background:#dbeafe;color:#1d4ed8;"><i class="fas fa-chart-line"></i></div></div>
      <div class="kpi"><div><span>Kasa + Banka Likidite</span><strong>{kasa_top + banka_top:,.2f} ₺</strong></div><div class="kpi-icon" style="background:#dcfce7;color:#15803d;"><i class="fas fa-wallet"></i></div></div>
      <div class="kpi"><div><span>Portföydeki Çek/Senet</span><strong>{portfoy_cek:,.2f} ₺</strong></div><div class="kpi-icon" style="background:#fef3c7;color:#b45309;"><i class="fas fa-money-check"></i></div></div>
      <div class="kpi"><div><span>Kritik Stok / Açık Üretim</span><strong>{kritik_say} Ürün / {acik_uretim} Emir</strong></div><div class="kpi-icon" style="background:#fee2e2;color:#b91c1c;"><i class="fas fa-triangle-exclamation fas fa-exclamation-triangle"></i></div></div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-head"><h3>Aylık Satış vs Alış Karşılaştırması</h3></div>
        <canvas id="c1" height="140"></canvas>
      </div>
      <div class="card">
        <div class="card-head"><h3>Modül Hızlı Erişim</h3></div>
        <div class="form-grid">
          <a href="/stok" class="btn btn-ghost" style="justify-content:center;padding:16px;"><i class="fas fa-boxes"></i> Stok Kartları</a>
          <a href="/depolar" class="btn btn-ghost" style="justify-content:center;padding:16px;"><i class="fas fa-warehouse"></i> Depo Transfer</a>
          <a href="/uretim" class="btn btn-ghost" style="justify-content:center;padding:16px;"><i class="fas fa-cogs"></i> Üretim & Reçete</a>
          <a href="/cek-senet" class="btn btn-ghost" style="justify-content:center;padding:16px;"><i class="fas fa-money-check"></i> Çek / Senet</a>
          <a href="/muhasebe" class="btn btn-ghost" style="justify-content:center;padding:16px;"><i class="fas fa-balance-scale"></i> Mizan & Yevmiye</a>
          <a href="/personel" class="btn btn-ghost" style="justify-content:center;padding:16px;"><i class="fas fa-users"></i> Personel & Bordro</a>
        </div>
      </div>
    </div>
    <script>
    new Chart(document.getElementById('c1'), {{
      type: 'bar',
      data: {{
        labels: {json.dumps(aylar)},
        datasets: [
          {{ label: 'Satış (₺)', data: {json.dumps(satis_serisi)}, backgroundColor: '#2563eb', borderRadius: 5 }},
          {{ label: 'Alış (₺)', data: {json.dumps(alis_serisi)}, backgroundColor: '#94a3b8', borderRadius: 5 }}
        ]
      }},
      options: {{ responsive: true }}
    }});
    </script>
    """)


@app.route("/stok", methods=["GET", "POST"])
@login_required
def stok():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        c.execute(
            """INSERT INTO urunler (kod, ad, kategori, birim, gtip, alis_fiyat, satis_fiyat, kritik_stok, stok)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (kod) DO NOTHING""",
            (
                request.form["kod"].strip(),
                request.form["ad"].strip(),
                request.form.get("kategori", "Merdiven"),
                request.form.get("birim", "Adet"),
                request.form.get("gtip", ""),
                float(request.form.get("alis_fiyat", 0) or 0),
                float(request.form.get("satis_fiyat", 0) or 0),
                float(request.form.get("kritik_stok", 10) or 10),
                float(request.form.get("stok", 0) or 0),
            ),
        )
        conn.commit()
    c.execute("SELECT * FROM urunler ORDER BY id DESC")
    urunler = c.fetchall()
    c.close()
    conn.close()

    rows = ""
    for u in urunler:
        durum = "<span class='badge b-red'>Kritik</span>" if float(u["stok"]) <= float(u["kritik_stok"]) else "<span class='badge b-green'>Normal</span>"
        rows += f"<tr><td><strong>{u['kod']}</strong></td><td>{u['ad']}</td><td>{u['kategori']}</td><td>{u['gtip'] or '-'}</td><td>{float(u['alis_fiyat']):,.2f} ₺</td><td>{float(u['satis_fiyat']):,.2f} ₺</td><td><strong>{float(u['stok']):,.0f} {u['birim']}</strong></td><td>{durum}</td></tr>"

    return page(f"""
    <div class="page-head"><div><h1>Stok Kartları</h1><p>Mamul, yarı mamul ve hammadde tanımları</p></div></div>
    <div class="card">
      <div class="card-head"><h3>Yeni Stok Kartı Tanımla</h3></div>
      <form method="post">
        <div class="form-grid">
          <div class="field"><label>Stok Kodu</label><input name="kod" placeholder="ASV-MRD-04" required></div>
          <div class="field"><label>Ürün Adı</label><input name="ad" placeholder="4 Basamaklı Alüminyum Merdiven" required></div>
          <div class="field"><label>Kategori</label><select name="kategori"><option>Merdiven</option><option>Kurutmalık</option><option>Ütü Masası</option><option>Kamp & Bahçe</option><option>Hammadde</option></select></div>
          <div class="field"><label>GTİP Kodu</label><input name="gtip" placeholder="7616.99.90"></div>
          <div class="field"><label>Alış Maliyeti (₺)</label><input type="number" step="0.01" name="alis_fiyat" value="0"></div>
          <div class="field"><label>Satış Fiyatı (₺)</label><input type="number" step="0.01" name="satis_fiyat" value="0"></div>
          <div class="field"><label>Kritik Stok</label><input type="number" step="1" name="kritik_stok" value="10"></div>
          <div class="field"><label>Açılış Miktarı</label><input type="number" step="1" name="stok" value="0"></div>
        </div>
        <button type="submit" class="btn btn-primary" style="margin-top:12px;"><i class="fas fa-save"></i> Stok Kartını Kaydet</button>
      </form>
    </div>
    <div class="card"><div class="table-wrap"><table><tr><th>Kod</th><th>Ürün Adı</th><th>Kategori</th><th>GTİP</th><th>Alış</th><th>Satış</th><th>Mevcut Stok</th><th>Durum</th></tr>{rows or '<tr><td colspan="8">Kayıtlı stok kartı bulunmuyor.</td></tr>'}</table></div></div>
    """)


@app.route("/depolar", methods=["GET", "POST"])
@login_required
def depolar():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        if request.form.get("form_tip") == "yeni_depo":
            c.execute("INSERT INTO depolar (kod, ad, yetkili) VALUES (%s,%s,%s) ON CONFLICT (kod) DO NOTHING",
                      (request.form["kod"], request.form["ad"], request.form.get("yetkili", "")))
        elif request.form.get("form_tip") == "transfer":
            u_id = int(request.form["urun_id"])
            miktar = float(request.form["miktar"])
            c.execute("INSERT INTO stok_hareketleri (urun_id, depo_id, tarih, tip, belge_no, cikis) VALUES (%s,%s,%s,'depo_transfer','TRF',%s)",
                      (u_id, int(request.form["kaynak_depo"]), date.today().isoformat(), miktar))
            c.execute("INSERT INTO stok_hareketleri (urun_id, depo_id, tarih, tip, belge_no, giris) VALUES (%s,%s,%s,'depo_transfer','TRF',%s)",
                      (u_id, int(request.form["hedef_depo"]), date.today().isoformat(), miktar))
        conn.commit()

    c.execute("SELECT * FROM depolar ORDER BY id")
    depo_list = c.fetchall()
    c.execute("SELECT id, kod, ad FROM urunler ORDER BY ad")
    urun_list = c.fetchall()
    c.execute("""
        SELECT sh.*, u.ad as urun_ad, d.ad as depo_ad
        FROM stok_hareketleri sh
        LEFT JOIN urunler u ON u.id = sh.urun_id
        LEFT JOIN depolar d ON d.id = sh.depo_id
        ORDER BY sh.id DESC LIMIT 25
    """)
    hareketler = c.fetchall()
    c.close()
    conn.close()

    d_opts = "".join(f"<option value='{d['id']}'>{d['kod']} - {d['ad']}</option>" for d in depo_list)
    u_opts = "".join(f"<option value='{u['id']}'>{u['kod']} - {u['ad']}</option>" for u in urun_list)
    d_rows = "".join(f"<tr><td><strong>{d['kod']}</strong></td><td>{d['ad']}</td><td>{d['yetkili'] or '-'}</td></tr>" for d in depo_list)
    h_rows = "".join(f"<tr><td>{h['tarih']}</td><td>{h['depo_ad'] or 'Merkez'}</td><td>{h['urun_ad'] or '-'}</td><td><span class='badge b-blue'>{h['tip']}</span></td><td>{float(h['giris']):,.0f}</td><td>{float(h['cikis']):,.0f}</td></tr>" for h in hareketler)

    return page(f"""
    <div class="page-head"><div><h1>Çoklu Depo & Stok Hareketleri</h1><p>Opak çoklu depo yapısı ve depolar arası sevk fişleri</p></div></div>
    <div class="grid-2">
      <div class="card">
        <div class="card-head"><h3>Yeni Depo Tanımla</h3></div>
        <form method="post">
          <input type="hidden" name="form_tip" value="yeni_depo">
          <div class="form-grid">
            <div class="field"><label>Depo Kodu</label><input name="kod" placeholder="D-03" required></div>
            <div class="field"><label>Depo Adı</label><input name="ad" placeholder="Sevkiyat Deposu" required></div>
            <div class="field"><label>Yetkili</label><input name="yetkili" placeholder="Ad Soyad"></div>
          </div>
          <button type="submit" class="btn btn-primary" style="margin-top:12px;">Depo Ekle</button>
        </form>
      </div>
      <div class="card">
        <div class="card-head"><h3>Depolar Arası Transfer Fişi</h3></div>
        <form method="post">
          <input type="hidden" name="form_tip" value="transfer">
          <div class="form-grid">
            <div class="field"><label>Ürün</label><select name="urun_id">{u_opts}</select></div>
            <div class="field"><label>Kaynak Depo</label><select name="kaynak_depo">{d_opts}</select></div>
            <div class="field"><label>Hedef Depo</label><select name="hedef_depo">{d_opts}</select></div>
            <div class="field"><label>Miktar</label><input type="number" step="1" name="miktar" value="1" required></div>
          </div>
          <button type="submit" class="btn btn-success" style="margin-top:12px;">Transferi İşle</button>
        </form>
      </div>
    </div>
    <div class="card"><div class="card-head"><h3>Tanımlı Depolar</h3></div><div class="table-wrap"><table><tr><th>Kod</th><th>Depo Adı</th><th>Yetkili</th></tr>{d_rows}</table></div></div>
    <div class="card"><div class="card-head"><h3>Son Stok Hareketleri</h3></div><div class="table-wrap"><table><tr><th>Tarih</th><th>Depo</th><th>Ürün</th><th>İşlem</th><th>Giriş</th><th>Çıkış</th></tr>{h_rows}</table></div></div>
    """)


@app.route("/uretim", methods=["GET", "POST"])
@login_required
def uretim():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        ftip = request.form.get("form_tip")
        if ftip == "recete":
            c.execute("INSERT INTO uretim_receteleri (mamul_id, hammadde_id, miktar) VALUES (%s,%s,%s)",
                      (int(request.form["mamul_id"]), int(request.form["hammadde_id"]), float(request.form["miktar"])))
        elif ftip == "is_emri":
            mamul_id = int(request.form["mamul_id"])
            miktar = float(request.form["miktar"])
            emri_no = f"IE-{int(datetime.now().timestamp())}"
            c.execute("INSERT INTO is_emirleri (emri_no, tarih, mamul_id, miktar, durum) VALUES (%s,%s,%s,%s,'Tamamlandı')",
                      (emri_no, date.today().isoformat(), mamul_id, miktar))
            c.execute("UPDATE urunler SET stok = stok + %s WHERE id = %s", (miktar, mamul_id))
            c.execute("SELECT hammadde_id, miktar FROM uretim_receteleri WHERE mamul_id = %s", (mamul_id,))
            for r in c.fetchall():
                sarf = float(r["miktar"]) * miktar
                c.execute("UPDATE urunler SET stok = stok - %s WHERE id = %s", (sarf, r["hammadde_id"]))
        conn.commit()

    c.execute("SELECT id, kod, ad FROM urunler ORDER BY ad")
    urunler = c.fetchall()
    c.execute("""
        SELECT r.id, m.ad as mamul, h.ad as hammadde, r.miktar
        FROM uretim_receteleri r
        JOIN urunler m ON m.id = r.mamul_id
        JOIN urunler h ON h.id = r.hammadde_id
    """)
    receteler = c.fetchall()
    c.execute("""
        SELECT ie.*, u.ad as mamul
        FROM is_emirleri ie
        JOIN urunler u ON u.id = ie.mamul_id
        ORDER BY ie.id DESC
    """)
    emirler = c.fetchall()
    c.close()
    conn.close()

    u_opts = "".join(f"<option value='{u['id']}'>{u['kod']} - {u['ad']}</option>" for u in urunler)
    r_rows = "".join(f"<tr><td>{r['mamul']}</td><td>{r['hammadde']}</td><td>{float(r['miktar']):,.2f}</td></tr>" for r in receteler)
    e_rows = "".join(f"<tr><td><strong>{e['emri_no']}</strong></td><td>{e['tarih']}</td><td>{e['mamul']}</td><td>{float(e['miktar']):,.0f}</td><td><span class='badge b-green'>{e['durum']}</span></td></tr>" for e in emirler)

    return page(f"""
    <div class="page-head"><div><h1>Üretim Yönetimi (Reçete & İş Emri)</h1><p>Opak MRP modülü: Ürün ağacı (BOM) ve otomatik hammadde sarfiyatı</p></div></div>
    <div class="grid-2">
      <div class="card">
        <div class="card-head"><h3>Ürün Reçetesi (BOM) Tanımla</h3></div>
        <form method="post">
          <input type="hidden" name="form_tip" value="recete">
          <div class="form-grid">
            <div class="field"><label>Mamul Ürün</label><select name="mamul_id">{u_opts}</select></div>
            <div class="field"><label>Kullanılan Hammadde</label><select name="hammadde_id">{u_opts}</select></div>
            <div class="field"><label>1 Adet İçin Miktar</label><input type="number" step="0.01" name="miktar" value="1" required></div>
          </div>
          <button type="submit" class="btn btn-primary" style="margin-top:12px;">Reçete Satırı Ekle</button>
        </form>
      </div>
      <div class="card">
        <div class="card-head"><h3>Üretim İş Emri Başlat & Tamamla</h3></div>
        <form method="post">
          <input type="hidden" name="form_tip" value="is_emri">
          <div class="form-grid">
            <div class="field"><label>Üretilecek Mamul</label><select name="mamul_id">{u_opts}</select></div>
            <div class="field"><label>Üretim Miktarı</label><input type="number" step="1" name="miktar" value="10" required></div>
          </div>
          <button type="submit" class="btn btn-success" style="margin-top:12px;">Üretimi Tamamla (Stokları Güncelle)</button>
        </form>
      </div>
    </div>
    <div class="grid-2">
      <div class="card"><div class="card-head"><h3>Tanımlı Reçeteler</h3></div><div class="table-wrap"><table><tr><th>Mamul</th><th>Hammadde</th><th>Birim Sarfiyat</th></tr>{r_rows or '<tr><td colspan="3">Reçete yok.</td></tr>'}</table></div></div>
      <div class="card"><div class="card-head"><h3>Tamamlanan İş Emirleri</h3></div><div class="table-wrap"><table><tr><th>İş Emri No</th><th>Tarih</th><th>Mamul</th><th>Miktar</th><th>Durum</th></tr>{e_rows or '<tr><td colspan="5">İş emri yok.</td></tr>'}</table></div></div>
    </div>
    """)


@app.route("/cariler", methods=["GET", "POST"])
@login_required
def cariler():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        c.execute(
            "INSERT INTO cariler (kod, ad, tip, vergi_no, risk_limiti, iskonto_orani, telefon) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (kod) DO NOTHING",
            (
                request.form["kod"].strip(),
                request.form["ad"].strip(),
                request.form["tip"],
                request.form.get("vergi_no", ""),
                float(request.form.get("risk_limiti", 0) or 0),
                float(request.form.get("iskonto_orani", 0) or 0),
                request.form.get("telefon", ""),
            ),
        )
        conn.commit()
    c.execute("SELECT * FROM cariler ORDER BY id DESC")
    liste = c.fetchall()
    c.close()
    conn.close()
    rows = "".join(
        f"<tr><td><strong>{x['kod']}</strong></td><td>{x['ad']}</td><td><span class='badge {'b-blue' if x['tip']=='musteri' else 'b-amber'}'>{x['tip'].upper()}</span></td><td>{x['vergi_no'] or '-'}</td><td>%{float(x['iskonto_orani']):.0f
