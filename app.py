import json
import os
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, redirect, render_template_string, request, session, url_for
import psycopg2
from psycopg2.extras import DictCursor

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "asvera_gizli_anahtar_123")

DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)


def get_db():
    return psycopg2.connect(DATABASE_URL, cursor_factory=DictCursor)


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS sirketler (
        id SERIAL PRIMARY KEY,
        ad TEXT UNIQUE
    );
    CREATE TABLE IF NOT EXISTS subeler (
        id SERIAL PRIMARY KEY,
        sirket_id INTEGER,
        ad TEXT
    );
    CREATE TABLE IF NOT EXISTS urunler (
        id SERIAL PRIMARY KEY,
        kod TEXT UNIQUE,
        ad TEXT,
        birim TEXT DEFAULT 'Adet',
        gtip TEXT DEFAULT '',
        alis_fiyat REAL DEFAULT 0,
        satis_fiyat REAL DEFAULT 0,
        stok REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS cariler (
        id SERIAL PRIMARY KEY,
        kod TEXT UNIQUE,
        ad TEXT,
        tip TEXT,
        iskonto_orani REAL DEFAULT 0,
        telefon TEXT,
        email TEXT,
        adres TEXT
    );
    CREATE TABLE IF NOT EXISTS faturalar (
        id SERIAL PRIMARY KEY,
        no TEXT UNIQUE,
        tarih TEXT,
        cari_id INTEGER,
        tip TEXT,
        toplam REAL DEFAULT 0,
        vade_tarihi TEXT,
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
    CREATE TABLE IF NOT EXISTS kasa (
        id SERIAL PRIMARY KEY,
        ad TEXT UNIQUE,
        bakiye REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS banka (
        id SERIAL PRIMARY KEY,
        ad TEXT UNIQUE,
        iban TEXT,
        bakiye REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS tahsilat (
        id SERIAL PRIMARY KEY,
        cari_id INTEGER,
        tarih TEXT,
        tutar REAL,
        tip TEXT,
        kasa_id INTEGER,
        banka_id INTEGER,
        aciklama TEXT
    );
    CREATE TABLE IF NOT EXISTS odeme (
        id SERIAL PRIMARY KEY,
        cari_id INTEGER,
        tarih TEXT,
        tutar REAL,
        tip TEXT,
        kasa_id INTEGER,
        banka_id INTEGER,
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
    CREATE TABLE IF NOT EXISTS stok_hareketleri (
        id SERIAL PRIMARY KEY,
        urun_id INTEGER,
        tarih TEXT,
        tip TEXT,
        belge_no TEXT,
        cari_id INTEGER,
        giris REAL DEFAULT 0,
        cikis REAL DEFAULT 0,
        birim_fiyat REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS sabit_giderler (
        id SERIAL PRIMARY KEY,
        donem_ay TEXT,
        kategori TEXT,
        ad TEXT,
        tutar REAL DEFAULT 0,
        aciklama TEXT
    );
    CREATE TABLE IF NOT EXISTS ithalat_sevkiyatlar (
        id SERIAL PRIMARY KEY,
        konteyner_no TEXT UNIQUE,
        tarih TEXT,
        mensei TEXT,
        doviz TEXT DEFAULT 'USD',
        kur REAL DEFAULT 1,
        mal_bedeli_doviz REAL DEFAULT 0,
        navlun_tl REAL DEFAULT 0,
        sigorta_tl REAL DEFAULT 0,
        gumruk_vergi_tl REAL DEFAULT 0,
        toplam_maliyet_tl REAL DEFAULT 0,
        notlar TEXT
    );
    """)

    c.execute("ALTER TABLE sabit_giderler ADD COLUMN IF NOT EXISTS donem_ay TEXT;")
    c.execute("ALTER TABLE urunler ADD COLUMN IF NOT EXISTS gtip TEXT DEFAULT '';")

    c.execute("INSERT INTO sirketler (ad) VALUES ('ASVERA TİCARET') ON CONFLICT (ad) DO NOTHING;")
    c.execute("SELECT id FROM sirketler WHERE ad='ASVERA TİCARET';")
    row = c.fetchone()
    if row:
        c.execute("SELECT id FROM subeler WHERE sirket_id=%s AND ad='MERKEZ'", (row["id"],))
        if not c.fetchone():
            c.execute("INSERT INTO subeler (sirket_id, ad) VALUES (%s, 'MERKEZ');", (row["id"],))

    c.execute("SELECT id FROM cariler WHERE kod='120-01'")
    cari = c.fetchone()
    if not cari:
        c.execute(
            "INSERT INTO cariler (kod, ad, tip, iskonto_orani) VALUES ('120-01', 'Deneme Bayisi', 'musteri', 10) RETURNING id"
        )
        cari_id = c.fetchone()["id"]
    else:
        cari_id = cari["id"]

    c.execute("INSERT INTO kasa (ad, bakiye) VALUES ('Merkez Kasa', 0) ON CONFLICT (ad) DO NOTHING;")
    c.execute(
        "INSERT INTO kullanicilar (kullanici_adi, sifre, rol) VALUES ('admin', 'Asvera2026!', 'admin') ON CONFLICT (kullanici_adi) DO NOTHING;"
    )
    c.execute(
        "INSERT INTO kullanicilar (kullanici_adi, sifre, rol, cari_id) VALUES ('bayi1', '123456', 'bayi', %s) ON CONFLICT (kullanici_adi) DO NOTHING;",
        (cari_id,),
    )
    conn.commit()
    c.close()
    conn.close()


try:
    if DATABASE_URL:
        init_db()
except Exception as e:
    print(f"Veritabanı hatası: {e}")


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated_function


BASE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ASVERA ERP</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
:root { --primary: #4361ee; --success: #2ec4b6; --danger: #e71d36; --warning: #f39c12; --dark: #1e1e24; --gray: #6c757d; --border: #e9ecef; --card-shadow: 0 4px 20px rgba(0,0,0,0.05); }
body { font-family: 'Inter', sans-serif; margin: 0; background: #f0f2f5; color: #333; display: flex; height: 100vh; overflow: hidden; }
a { text-decoration: none; color: var(--primary); }
.sidebar { width: 250px; background: var(--dark); color: white; display: flex; flex-direction: column; }
.sidebar-brand { padding: 20px; font-size: 20px; font-weight: 700; color: white; border-bottom: 1px solid rgba(255,255,255,0.1); display: flex; align-items: center; gap: 10px; }
.sidebar-menu { flex: 1; padding: 16px 0; overflow-y: auto; }
.menu-item { padding: 11px 20px; display: flex; align-items: center; gap: 12px; color: #b5b5c3; font-weight: 500; font-size: 13px; transition: 0.2s; }
.menu-item:hover, .menu-item.active { background: rgba(255,255,255,0.06); color: white; border-left: 4px solid var(--primary); }
.menu-item i { width: 20px; text-align: center; }
.main-content { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
.topbar { background: white; padding: 14px 28px; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); }
.page-content { padding: 26px; overflow-y: auto; flex: 1; }
.card { background: white; border-radius: 12px; padding: 22px; box-shadow: var(--card-shadow); margin-bottom: 22px; border: 1px solid var(--border); }
.card-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 18px; padding-bottom: 14px; border-bottom: 1px solid var(--border); gap: 12px; flex-wrap: wrap; }
.card-title { font-size: 16px; font-weight: 600; color: var(--dark); display: flex; align-items: center; gap: 8px; margin: 0; }
.form-group { margin-bottom: 14px; }
label { display: block; font-size: 11px; font-weight: 600; color: var(--gray); margin-bottom: 6px; text-transform: uppercase; }
input, select, textarea { width: 100%; padding: 10px 12px; border: 1px solid var(--border); border-radius: 8px; font-family: inherit; font-size: 14px; box-sizing: border-box; background: #fcfcfc; }
input:focus, select:focus, textarea:focus { border-color: var(--primary); outline: none; background: white; }
.btn { padding: 10px 16px; border: none; border-radius: 8px; font-weight: 600; font-size: 13px; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; transition: 0.2s; font-family: inherit; }
.btn-primary { background: var(--primary); color: white; }
.btn-success { background: var(--success); color: white; }
.btn-danger { background: var(--danger); color: white; }
.btn-outline { background: transparent; border: 1px solid var(--primary); color: var(--primary); }
.btn-sm { padding: 6px 12px; font-size: 12px; }
.table-responsive { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: 11px 14px; text-align: left; border-bottom: 1px solid var(--border); font-size: 13px; }
th { background: #f8f9fa; font-weight: 600; color: var(--gray); font-size: 11px; text-transform: uppercase; }
.dashboard-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 18px; }
.stat-card { background: white; padding: 20px; border-radius: 12px; display: flex; align-items: center; gap: 16px; border: 1px solid var(--border); }
.stat-icon { width: 52px; height: 52px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 20px; color: white; flex-shrink: 0; }
.stat-info h3 { margin: 0; font-size: 21px; color: var(--dark); }
.stat-info p { margin: 4px 0 0 0; color: var(--gray); font-size: 12px; font-weight: 500; }
.total-box { background: var(--dark); color: white; border-radius: 12px; padding: 20px; }
.total-row { display: flex; justify-content: space-between; margin-bottom: 10px; font-size: 14px; }
.total-row.main { margin-top: 14px; padding-top: 14px; border-top: 1px solid rgba(255,255,255,0.12); font-size: 16px; font-weight: 700; }
@media (max-width: 992px) {
  .sidebar { width: 64px; }
  .sidebar-brand span, .menu-item span { display: none; }
  .menu-item { justify-content: center; padding: 14px; }
}
</style>
</head>
<body>
{% if session.get('logged_in') %}
<div class="sidebar">
  <div class="sidebar-brand"><i class="fas fa-cube"></i> <span>ASVERA ERP</span></div>
  <div class="sidebar-menu">
    <a href="/" class="menu-item {% if request.path == '/' %}active{% endif %}"><i class="fas fa-home"></i> <span>Ana Sayfa</span></a>
    <a href="/finans/raporlar" class="menu-item {% if request.path == '/finans/raporlar' %}active{% endif %}"><i class="fas fa-chart-pie"></i> <span>Finansal Raporlar</span></a>
    <a href="/sabit-giderler" class="menu-item {% if request.path == '/sabit-giderler' %}active{% endif %}"><i class="fas fa-file-invoice-dollar"></i> <span>Sabit Giderler</span></a>
    <a href="/ithalat" class="menu-item {% if request.path == '/ithalat' %}active{% endif %}"><i class="fas fa-ship"></i> <span>İthalat Maliyeti</span></a>
    <a href="/fatura/yeni" class="menu-item {% if request.path == '/fatura/yeni' %}active{% endif %}"><i class="fas fa-file-invoice"></i> <span>Yeni Fatura</span></a>
    <a href="/cariler" class="menu-item {% if request.path == '/cariler' %}active{% endif %}"><i class="fas fa-users"></i> <span>Cari Hesaplar</span></a>
    <a href="/urunler" class="menu-item {% if request.path == '/urunler' %}active{% endif %}"><i class="fas fa-box"></i> <span>Stok Kartları</span></a>
    <a href="/kasa" class="menu-item {% if request.path == '/kasa' %}active{% endif %}"><i class="fas fa-wallet"></i> <span>Kasa / Banka</span></a>
  </div>
</div>
<div class="main-content">
  <div class="topbar">
    <div style="font-weight: 600; color: var(--gray); font-size: 13px;">
      <i class="fas fa-building"></i> {{ session.get('sirket') }} / {{ session.get('sube') }} / Dönem: {{ session.get('donem') }}
    </div>
    <div style="display:flex; align-items:center; gap:16px;">
      <span style="font-weight:500; font-size:13px;"><i class="fas fa-user-circle"></i> {{ session.get('kullanici') }}</span>
      <a href="/cikis" class="btn btn-outline btn-sm" style="border-color:var(--danger); color:var(--danger);"><i class="fas fa-sign-out-alt"></i> Çıkış</a>
    </div>
  </div>
  <div class="page-content">
    {{ content|safe }}
  </div>
</div>
{% else %}
  {{ content|safe }}
{% endif %}
</body>
</html>"""


def page(content):
    return render_template_string(BASE, content=content)


@app.route("/login", methods=["GET", "POST"])
def login():
    hata = ""
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        k_adi = request.form["kullanici"].strip()
        k_sifre = request.form["sifre"]
        c.execute("SELECT * FROM kullanicilar WHERE kullanici_adi=%s AND sifre=%s", (k_adi, k_sifre))
        user = c.fetchone()
        if user:
            session["logged_in"] = True
            session["kullanici"] = user["kullanici_adi"]
            session["rol"] = user["rol"]
            session["cari_id"] = user["cari_id"]
            session["sirket"] = request.form["sirket"]
            session["sube"] = request.form["sube"]
            session["donem"] = request.form["donem"]
            c.close()
            conn.close()
            return redirect("/")
        hata = "<div style='background:#ffe3e3; color:#e71d36; padding:10px; border-radius:8px; margin-bottom:14px; font-size:13px;'>Hatalı kullanıcı adı veya şifre!</div>"

    c.execute("SELECT * FROM sirketler")
    sirketler = c.fetchall()
    c.execute("SELECT * FROM subeler")
    subeler = c.fetchall()
    c.close()
    conn.close()

    s_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in sirketler)
    sb_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in subeler)
    d_opts = "".join(f"<option value='{y}' {'selected' if y == 2026 else ''}>{y}</option>" for y in range(2023, 2031))

    return render_template_string(
        BASE,
        content=f"""
        <div style="min-height:100vh; display:flex; align-items:center; justify-content:center; background: linear-gradient(135deg, #1e1e24 0%, #4361ee 100%); width:100%; position:fixed; top:0; left:0;">
          <div style="background:white; padding:36px; border-radius:16px; width:100%; max-width:400px; box-shadow:0 20px 40px rgba(0,0,0,0.2);">
            <div style="text-align:center; margin-bottom:24px;">
              <i class="fas fa-cube" style="font-size:36px; color:var(--primary); margin-bottom:8px;"></i>
              <h2 style="margin:0; font-size:22px; color:var(--dark);">ASVERA ERP</h2>
              <p style="color:var(--gray); font-size:13px; margin-top:4px;">Yönetim ve Finans Paneli</p>
            </div>
            {hata}
            <form method="post">
              <div class="form-group"><label>Şirket</label><select name="sirket">{s_opts}</select></div>
              <div class="form-group"><label>Şube</label><select name="sube">{sb_opts}</select></div>
              <div class="form-group"><label>Dönem</label><select name="donem">{d_opts}</select></div>
              <div class="form-group"><label>Kullanıcı Adı</label><input name="kullanici" placeholder="admin" required></div>
              <div class="form-group"><label>Şifre</label><input type="password" name="sifre" required></div>
              <button type="submit" class="btn btn-primary" style="width:100%; justify-content:center; padding:12px;">Giriş Yap</button>
            </form>
          </div>
        </div>
        """,
    )


@app.route("/cikis")
def cikis():
    session.clear()
    return redirect("/login")


@app.route("/")
@login_required
def index():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM urunler")
    urun = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM cariler")
    cari = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM siparisler WHERE durum='bekliyor'")
    siparis = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='satis'")
    satis = c.fetchone()[0]

    c.execute("""
        SELECT u.ad, COALESCE(SUM(fk.miktar),0) as toplam_miktar
        FROM fatura_kalemleri fk
        JOIN urunler u ON u.id = fk.urun_id
        JOIN faturalar f ON f.id = fk.fatura_id
        WHERE f.tip = 'satis'
        GROUP BY u.id, u.ad
        ORDER BY toplam_miktar DESC LIMIT 5
    """)
    en_cok_satan = c.fetchall()

    c.execute("""
        SELECT SUBSTRING(tarih FROM 1 FOR 7) as ay, COALESCE(SUM(toplam),0) as toplam
        FROM faturalar
        WHERE tip = 'satis' AND LENGTH(tarih) >= 7
        GROUP BY ay
        ORDER BY ay DESC LIMIT 6
    """)
    aylik_satis = c.fetchall()
    c.close()
    conn.close()

    urun_isimleri = [u["ad"] for u in reversed(en_cok_satan)]
    urun_miktarlari = [float(u["toplam_miktar"]) for u in reversed(en_cok_satan)]
    aylar = [a["ay"] for a in reversed(aylik_satis)]
    aylik_toplamlar = [float(a["toplam"]) for a in reversed(aylik_satis)]

    return page(f"""
    <h2 style="margin-top:0; color:var(--dark);">Yönetici Paneli</h2>
    <div class="dashboard-grid">
      <div class="stat-card"><div class="stat-icon" style="background: var(--danger);"><i class="fas fa-shopping-bag"></i></div><div class="stat-info"><h3>{siparis}</h3><p>Bekleyen Sipariş</p></div></div>
      <div class="stat-card"><div class="stat-icon" style="background: var(--primary);"><i class="fas fa-box"></i></div><div class="stat-info"><h3>{urun}</h3><p>Kayıtlı Ürün</p></div></div>
      <div class="stat-card"><div class="stat-icon" style="background: var(--success);"><i class="fas fa-users"></i></div><div class="stat-info"><h3>{cari}</h3><p>Kayıtlı Cari</p></div></div>
      <div class="stat-card"><div class="stat-icon" style="background: var(--warning);"><i class="fas fa-chart-line"></i></div><div class="stat-info"><h3>{satis:,.2f} TL</h3><p>Toplam Satış</p></div></div>
    </div>

    <div style="display:grid; grid-template-columns: 1fr 1fr; gap:20px; margin-top:20px;">
      <div class="card">
        <div class="card-title" style="margin-bottom:14px;">Aylık Satış Trendi</div>
        <canvas id="satisGrafik"></canvas>
      </div>
      <div class="card">
        <div class="card-title" style="margin-bottom:14px;">En Çok Satan Ürünler</div>
        <canvas id="urunGrafik"></canvas>
      </div>
    </div>

    <script>
    new Chart(document.getElementById('satisGrafik').getContext('2d'), {{
      type: 'line',
      data: {{
        labels: {json.dumps(aylar)},
        datasets: [{{ label: 'Aylık Satış (TL)', data: {json.dumps(aylik_toplamlar)}, borderColor: '#4361ee', tension: 0.35 }}]
      }},
      options: {{ responsive: true }}
    }});
    new Chart(document.getElementById('urunGrafik').getContext('2d'), {{
      type: 'doughnut',
      data: {{
        labels: {json.dumps(urun_isimleri)},
        datasets: [{{ data: {json.dumps(urun_miktarlari)}, backgroundColor: ['#4361ee', '#2ec4b6', '#f39c12', '#e71d36', '#9b59b6'] }}]
      }},
      options: {{ responsive: true, plugins: {{ legend: {{ position: 'bottom' }} }} }}
    }});
    </script>
    """)


@app.route("/finans/raporlar")
@login_required
def finans_raporlar():
    secili_ay = request.args.get("ay") or date.today().strftime("%Y-%m")
    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='satis' AND tarih LIKE %s", (f"{secili_ay}%",))
    aylik_satis = float(c.fetchone()[0])

    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='alis' AND tarih LIKE %s", (f"{secili_ay}%",))
    aylik_alis = float(c.fetchone()[0])

    c.execute(
        "SELECT COALESCE(SUM(tutar),0) FROM sabit_giderler WHERE donem_ay=%s OR donem_ay IS NULL OR donem_ay=''",
        (secili_ay,),
    )
    aylik_sabit = float(c.fetchone()[0])

    net_kar = aylik_satis - aylik_alis - aylik_sabit

    c.execute("SELECT COALESCE(SUM(bakiye),0) FROM kasa")
    kasa_bakiye = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(bakiye),0) FROM banka")
    banka_bakiye = float(c.fetchone()[0])

    c.execute("""
        SELECT
            COALESCE(SUM(CASE WHEN tip='satis' THEN toplam ELSE 0 END),0) as toplam_alacak,
            COALESCE(SUM(CASE WHEN tip='alis' THEN toplam ELSE 0 END),0) as toplam_borc
        FROM faturalar
    """)
    bakiye_ozet = c.fetchone()

    c.execute("SELECT * FROM sabit_giderler ORDER BY kategori, ad")
    giderler = c.fetchall()
    c.close()
    conn.close()

    gider_trs = "".join(
        f"<tr><td>{g['donem_ay'] or '-'}</td><td>{g['kategori']}</td><td>{g['ad']}</td><td>{float(g['tutar']):,.2f} TL</td><td>{g['aciklama'] or '-'}</td></tr>"
        for g in giderler
    )

    return page(f"""
    <div class="card-header">
      <h2 class="card-title"><i class="fas fa-chart-pie"></i> Aylık Finansal Raporlar ({secili_ay})</h2>
      <form method="get" style="display:flex; gap:10px; align-items:center;">
        <input type="month" name="ay" value="{secili_ay}" style="width:auto;">
        <button type="submit" class="btn btn-primary btn-sm">Filtrele</button>
      </form>
    </div>

    <div class="dashboard-grid">
      <div class="stat-card"><div class="stat-icon" style="background: var(--success);"><i class="fas fa-arrow-up"></i></div><div class="stat-info"><h3>{aylik_satis:,.2f} TL</h3><p>Aylık Satış</p></div></div>
      <div class="stat-card"><div class="stat-icon" style="background: var(--danger);"><i class="fas fa-arrow-down"></i></div><div class="stat-info"><h3>{aylik_alis:,.2f} TL</h3><p>Aylık Alış</p></div></div>
      <div class="stat-card"><div class="stat-icon" style="background: var(--warning);"><i class="fas fa-file-invoice-dollar"></i></div><div class="stat-info"><h3>{aylik_sabit:,.2f} TL</h3><p>Sabit Giderler</p></div></div>
      <div class="stat-card"><div class="stat-icon" style="background: {'#2ec4b6' if net_kar >= 0 else '#e71d36'};"><i class="fas fa-balance-scale"></i></div><div class="stat-info"><h3>{net_kar:,.2f} TL</h3><p>Net Kâr / Zarar</p></div></div>
    </div>

    <div style="display:grid; grid-template-columns: 1fr 1fr; gap:20px; margin-top:20px;">
      <div class="card total-box">
        <h3 style="margin-top:0;">Nakit Akışı Özeti</h3>
        <div class="total-row"><span>Kasa Bakiyesi</span><span>{kasa_bakiye:,.2f} TL</span></div>
        <div class="total-row"><span>Banka Bakiyesi</span><span>{banka_bakiye:,.2f} TL</span></div>
        <div class="total-row main"><span>Toplam Likidite</span><span style="color:var(--success);">{kasa_bakiye + banka_bakiye:,.2f} TL</span></div>
      </div>
      <div class="card total-box">
        <h3 style="margin-top:0;">Cari Borç / Alacak Özeti</h3>
        <div class="total-row"><span>Toplam Satış Alacağı</span><span style="color:var(--success);">{float(bakiye_ozet['toplam_alacak']):,.2f} TL</span></div>
        <div class="total-row"><span>Toplam Alış Borcu</span><span style="color:#ff758f;">{float(bakiye_ozet['toplam_borc']):,.2f} TL</span></div>
        <div class="total-row main"><span>Net Cari Pozisyon</span><span>{float(bakiye_ozet['toplam_alacak']) - float(bakiye_ozet['toplam_borc']):,.2f} TL</span></div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <h3 class="card-title">Sabit Gider Kalemleri</h3>
        <a href="/sabit-giderler" class="btn btn-outline btn-sm">+ Gider Ekle</a>
      </div>
      <div class="table-responsive">
        <table>
          <tr><th>Dönem</th><th>Kategori</th><th>Gider Adı</th><th>Tutar</th><th>Açıklama</th></tr>
          {gider_trs or '<tr><td colspan="5">Kayıtlı sabit gider yok.</td></tr>'}
        </table>
      </div>
    </div>
    """)


@app.route("/sabit-giderler", methods=["GET", "POST"])
@login_required
def sabit_giderler():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        donem_ay = request.form.get("donem_ay") or date.today().strftime("%Y-%m")
        c.execute(
            "INSERT INTO sabit_giderler (donem_ay, kategori, ad, tutar, aciklama) VALUES (%s, %s, %s, %s, %s)",
            (
                donem_ay,
                request.form["kategori"],
                request.form["ad"],
                float(request.form["tutar"]),
                request.form.get("aciklama", ""),
            ),
        )
        conn.commit()
        c.close()
        conn.close()
        return redirect("/sabit-giderler")

    c.execute("SELECT * FROM sabit_giderler ORDER BY donem_ay DESC, kategori, ad")
    giderler = c.fetchall()
    c.close()
    conn.close()

    trs = "".join(
        f"<tr><td>{g['donem_ay'] or '-'}</td><td>{g['kategori']}</td><td>{g['ad']}</td><td>{float(g['tutar']):,.2f} TL</td><td>{g['aciklama'] or '-'}</td></tr>"
        for g in giderler
    )
    ay_varsayilan = date.today().strftime("%Y-%m")

    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-file-invoice-dollar"></i> Sabit Gider Yönetimi</h2></div>
    <div class="card">
      <h3 class="card-title" style="margin-bottom:14px;">Yeni Sabit Gider Ekle</h3>
      <form method="post">
        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap:14px;">
          <div class="form-group"><label>Dönem Ay</label><input type="month" name="donem_ay" value="{ay_varsayilan}" required></div>
          <div class="form-group">
            <label>Kategori</label>
            <select name="kategori">
              <option value="Kira">Kira</option>
              <option value="Personel / SGK">Personel / SGK</option>
              <option value="SMMM / Vergi">SMMM / Vergi</option>
              <option value="Elektrik / Su / Hizmet">Elektrik / Su / Hizmet</option>
              <option value="Diğer">Diğer</option>
            </select>
          </div>
          <div class="form-group"><label>Gider Adı</label><input name="ad" placeholder="Örn: OSB Fabrika Kirası" required></div>
          <div class="form-group"><label>Tutar (TL)</label><input type="number" step="0.01" name="tutar" required></div>
          <div class="form-group"><label>Açıklama</label><input name="aciklama" placeholder="İsteğe bağlı not"></div>
        </div>
        <button type="submit" class="btn btn-primary"><i class="fas fa-plus"></i> Sabit Gideri Kaydet</button>
      </form>
    </div>

    <div class="card">
      <div class="table-responsive">
        <table>
          <tr><th>Dönem</th><th>Kategori</th><th>Gider Adı</th><th>Tutar</th><th>Açıklama</th></tr>
          {trs or '<tr><td colspan="5">Henüz sabit gider kaydı bulunmuyor.</td></tr>'}
        </table>
      </div>
    </div>
    """)


@app.route("/ithalat", methods=["GET", "POST"])
@login_required
def ithalat():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        kur = float(request.form.get("kur", 1) or 1)
        mal_doviz = float(request.form.get("mal_bedeli_doviz", 0) or 0)
        navlun = float(request.form.get("navlun_tl", 0) or 0)
        sigorta = float(request.form.get("sigorta_tl", 0) or 0)
        gumruk = float(request.form.get("gumruk_vergi_tl", 0) or 0)
        toplam_tl = (mal_doviz * kur) + navlun + sigorta + gumruk

        c.execute(
            """
            INSERT INTO ithalat_sevkiyatlar
            (konteyner_no, tarih, mensei, doviz, kur, mal_bedeli_doviz, navlun_tl, sigorta_tl, gumruk_vergi_tl, toplam_maliyet_tl, notlar)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (
                request.form["konteyner_no"].strip(),
                request.form["tarih"],
                request.form.get("mensei", "Çin"),
                request.form.get("doviz", "USD"),
                kur,
                mal_doviz,
                navlun,
                sigorta,
                gumruk,
                toplam_tl,
                request.form.get("notlar", ""),
            ),
        )
        conn.commit()
        c.close()
        conn.close()
        return redirect("/ithalat")

    c.execute("SELECT * FROM ithalat_sevkiyatlar ORDER BY id DESC")
    sevkiyatlar = c.fetchall()
    c.close()
    conn.close()

    trs = "".join(
        f"<tr><td>{s['konteyner_no']}</td><td>{s['tarih']}</td><td>{s['mensei']}</td><td>{float(s['mal_bedeli_doviz']):,.2f} {s['doviz']} (@{float(s['kur']):.4f})</td><td>{float(s['navlun_tl'] + s['sigorta_tl'] + s['gumruk_vergi_tl']):,.2f} TL</td><td><strong>{float(s['toplam_maliyet_tl']):,.2f} TL</strong></td></tr>"
        for s in sevkiyatlar
    )

    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-ship"></i> İthalat & Konteyner Maliyet Modülü (Yol Haritası - Adım 1)</h2></div>
    <div class="card">
      <form method="post">
        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap:14px;">
          <div class="form-group"><label>Konteyner / Dosya No</label><input name="konteyner_no" placeholder="CNT-2026-01" required></div>
          <div class="form-group"><label>Tarih</label><input type="date" name="tarih" value="{date.today().isoformat()}" required></div>
          <div class="form-group"><label>Menşei</label><input name="mensei" value="Yiwu / Çin"></div>
          <div class="form-group"><label>Döviz</label><select name="doviz"><option value="USD">USD</option><option value="EUR">EUR</option></select></div>
          <div class="form-group"><label>Kur</label><input type="number" step="0.0001" name="kur" value="35.0000" required></div>
          <div class="form-group"><label>Mal Bedeli (Döviz)</label><input type="number" step="0.01" name="mal_bedeli_doviz" required></div>
          <div class="form-group"><label>Navlun (TL)</label><input type="number" step="0.01" name="navlun_tl" value="0"></div>
          <div class="form-group"><label>Sigorta (TL)</label><input type="number" step="0.01" name="sigorta_tl" value="0"></div>
          <div class="form-group"><label>Gümrük / Vergi (TL)</label><input type="number" step="0.01" name="gumruk_vergi_tl" value="0"></div>
        </div>
        <div class="form-group"><label>Notlar</label><input name="notlar" placeholder="Ürün grubu, GTİP veya liman detayı"></div>
        <button type="submit" class="btn btn-primary"><i class="fas fa-calculator"></i> Konteyner Maliyetini Kaydet</button>
      </form>
    </div>

    <div class="card">
      <div class="table-responsive">
        <table>
          <tr><th>Konteyner</th><th>Tarih</th><th>Menşei</th><th>Mal Bedeli</th><th>Ek Masraflar</th><th>Toplam Maliyet</th></tr>
          {trs or '<tr><td colspan="6">Henüz ithalat kaydı yok.</td></tr>'}
        </table>
      </div>
    </div>
    """)


@app.route("/fatura/yeni", methods=["GET", "POST"])
@login_required
def yeni_fatura():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        cari_id = int(request.form["cari_id"])
        urun_id = int(request.form["urun_id"])
        miktar = float(request.form["miktar"])
        birim_fiyat = float(request.form["birim_fiyat"])
        kdv = float(request.form.get("kdv_orani", 20) or 20)
        tip = request.form["tip"]
        tarih = request.form["tarih"]
        toplam = miktar * birim_fiyat * (1 + kdv / 100.0)
        no = request.form.get("no") or f"INV-{int(datetime.now().timestamp())}"

        c.execute(
            "INSERT INTO faturalar (no, tarih, cari_id, tip, toplam, doviz, kur) VALUES (%s,%s,%s,%s,%s,'TRY',1) RETURNING id",
            (no, tarih, cari_id, tip, toplam),
        )
        fatura_id = c.fetchone()["id"]
        c.execute(
            "INSERT INTO fatura_kalemleri (fatura_id, urun_id, miktar, birim_fiyat, kdv_orani) VALUES (%s,%s,%s,%s,%s)",
            (fatura_id, urun_id, miktar, birim_fiyat, kdv),
        )
        if tip == "satis":
            c.execute("UPDATE urunler SET stok = stok - %s WHERE id = %s", (miktar, urun_id))
            c.execute(
                "INSERT INTO stok_hareketleri (urun_id, tarih, tip, belge_no, cari_id, cikis, birim_fiyat) VALUES (%s,%s,'satis_fatura',%s,%s,%s,%s)",
                (urun_id, tarih, no, cari_id, miktar, birim_fiyat),
            )
        else:
            c.execute("UPDATE urunler SET stok = stok + %s WHERE id = %s", (miktar, urun_id))
            c.execute(
                "INSERT INTO stok_hareketleri (urun_id, tarih, tip, belge_no, cari_id, giris, birim_fiyat) VALUES (%s,%s,'alis_fatura',%s,%s,%s,%s)",
                (urun_id, tarih, no, cari_id, miktar, birim_fiyat),
            )
        conn.commit()
        c.close()
        conn.close()
        return redirect("/finans/raporlar")

    c.execute("SELECT id, kod, ad FROM cariler ORDER BY ad")
    cariler = c.fetchall()
    c.execute("SELECT id, kod, ad, satis_fiyat FROM urunler ORDER BY ad")
    urunler = c.fetchall()
    c.close()
    conn.close()

    c_opts = "".join(f"<option value='{x['id']}'>{x['kod']} - {x['ad']}</option>" for x in cariler)
    u_opts = "".join(f"<option value='{x['id']}'>{x['kod']} - {x['ad']} ({float(x['satis_fiyat']):,.2f} TL)</option>" for x in urunler)

    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-file-invoice"></i> Yeni Fatura Kes</h2></div>
    <div class="card">
      <form method="post">
        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap:14px;">
          <div class="form-group"><label>Fatura Tipi</label><select name="tip"><option value="satis">Satış Faturası</option><option value="alis">Alış Faturası</option></select></div>
          <div class="form-group"><label>Tarih</label><input type="date" name="tarih" value="{date.today().isoformat()}" required></div>
          <div class="form-group"><label>Belge No</label><input name="no" placeholder="Otomatik üretilir"></div>
          <div class="form-group"><label>Cari</label><select name="cari_id">{c_opts}</select></div>
          <div class="form-group"><label>Ürün</label><select name="urun_id">{u_opts}</select></div>
          <div class="form-group"><label>Miktar</label><input type="number" step="0.01" name="miktar" value="1" required></div>
          <div class="form-group"><label>Birim Fiyat (KDV Hariç)</label><input type="number" step="0.01" name="birim_fiyat" required></div>
          <div class="form-group"><label>KDV (%)</label><input type="number" step="1" name="kdv_orani" value="20"></div>
        </div>
        <button type="submit" class="btn btn-success"><i class="fas fa-check"></i> Faturayı Kaydet ve Stoğu İşle</button>
      </form>
    </div>
    """)


@app.route("/cariler", methods=["GET", "POST"])
@login_required
def cariler():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        c.execute(
            "INSERT INTO cariler (kod, ad, tip, telefon) VALUES (%s,%s,%s,%s) ON CONFLICT (kod) DO NOTHING",
            (request.form["kod"], request.form["ad"], request.form["tip"], request.form.get("telefon", "")),
        )
        conn.commit()
    c.execute("SELECT * FROM cariler ORDER BY id DESC")
    liste = c.fetchall()
    c.close()
    conn.close()
    trs = "".join(f"<tr><td>{x['kod']}</td><td>{x['ad']}</td><td>{x['tip']}</td><td>{x['telefon'] or '-'}</td></tr>" for x in liste)
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-users"></i> Cari Hesaplar</h2></div>
    <div class="card">
      <form method="post" style="display:grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap:12px;">
        <input name="kod" placeholder="Cari Kodu (120-02)" required>
        <input name="ad" placeholder="Cari Ünvanı" required>
        <select name="tip"><option value="musteri">Müşteri / Bayi</option><option value="tedarikci">Tedarikçi</option></select>
        <input name="telefon" placeholder="Telefon">
        <button type="submit" class="btn btn-primary">Cari Ekle</button>
      </form>
    </div>
    <div class="card"><div class="table-responsive"><table><tr><th>Kod</th><th>Ünvan</th><th>Tip</th><th>Telefon</th></tr>{trs}</table></div></div>
    """)


@app.route("/urunler", methods=["GET", "POST"])
@login_required
def urunler():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        c.execute(
            "INSERT INTO urunler (kod, ad, gtip, alis_fiyat, satis_fiyat, stok) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (kod) DO NOTHING",
            (
                request.form["kod"],
                request.form["ad"],
                request.form.get("gtip", ""),
                float(request.form.get("alis_fiyat", 0) or 0),
                float(request.form.get("satis_fiyat", 0) or 0),
                float(request.form.get("stok", 0) or 0),
            ),
        )
        conn.commit()
    c.execute("SELECT * FROM urunler ORDER BY id DESC")
    liste = c.fetchall()
    c.close()
    conn.close()
    trs = "".join(
        f"<tr><td>{x['kod']}</td><td>{x['ad']}</td><td>{x['gtip'] or '-'}</td><td>{float(x['alis_fiyat']):,.2f} TL</td><td>{float(x['satis_fiyat']):,.2f} TL</td><td>{float(x['stok']):,.0f}</td></tr>"
        for x in liste
    )
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-box"></i> Stok Kartları</h2></div>
    <div class="card">
      <form method="post" style="display:grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap:12px;">
        <input name="kod" placeholder="Stok Kodu" required>
        <input name="ad" placeholder="Ürün Adı" required>
        <input name="gtip" placeholder="GTİP Kodu">
        <input type="number" step="0.01" name="alis_fiyat" placeholder="Alış Fiyatı">
        <input type="number" step="0.01" name="satis_fiyat" placeholder="Satış Fiyatı">
        <input type="number" step="1" name="stok" placeholder="Açılış Stoğu">
        <button type="submit" class="btn btn-primary">Stok Ekle</button>
      </form>
    </div>
    <div class="card"><div class="table-responsive"><table><tr><th>Kod</th><th>Ürün</th><th>GTİP</th><th>Alış</th><th>Satış</th><th>Stok</th></tr>{trs}</table></div></div>
    """)


@app.route("/kasa", methods=["GET", "POST"])
@login_required
def kasa():
    conn = get_db()
    c = conn.cursor()
    if request.method == "POST":
        hesap_tipi = request.form["hesap_tipi"]
        ad = request.form["ad"]
        bakiye = float(request.form.get("bakiye", 0) or 0)
        if hesap_tipi == "kasa":
            c.execute("INSERT INTO kasa (ad, bakiye) VALUES (%s,%s) ON CONFLICT (ad) DO NOTHING", (ad, bakiye))
        else:
            c.execute("INSERT INTO banka (ad, iban, bakiye) VALUES (%s,%s,%s) ON CONFLICT (ad) DO NOTHING", (ad, request.form.get("iban", ""), bakiye))
        conn.commit()
    c.execute("SELECT * FROM kasa")
    kasalar = c.fetchall()
    c.execute("SELECT * FROM banka")
    bankalar = c.fetchall()
    c.close()
    conn.close()
    k_trs = "".join(f"<tr><td>Kasa</td><td>{x['ad']}</td><td>-</td><td>{float(x['bakiye']):,.2f} TL</td></tr>" for x in kasalar)
    b_trs = "".join(f"<tr><td>Banka</td><td>{x['ad']}</td><td>{x['iban'] or '-'}</td><td>{float(x['bakiye']):,.2f} TL</td></tr>" for x in bankalar)
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-wallet"></i> Kasa ve Banka Hesapları</h2></div>
    <div class="card">
      <form method="post" style="display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap:12px;">
        <select name="hesap_tipi"><option value="kasa">Kasa</option><option value="banka">Banka</option></select>
        <input name="ad" placeholder="Hesap Adı" required>
        <input name="iban" placeholder="IBAN (Banka ise)">
        <input type="number" step="0.01" name="bakiye" placeholder="Bakiye (TL)">
        <button type="submit" class="btn btn-primary">Hesap Ekle</button>
      </form>
    </div>
    <div class="card"><div class="table-responsive"><table><tr><th>Tür</th><th>Hesap</th><th>IBAN</th><th>Bakiye</th></tr>{k_trs}{b_trs}</table></div></div>
    """)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
