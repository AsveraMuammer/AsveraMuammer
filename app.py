import os
import psycopg2
from psycopg2.extras import DictCursor
from datetime import date, datetime, timedelta
from flask import Flask, request, redirect, render_template_string, session, url_for
from functools import wraps
import json

app = Flask(__name__)
app.secret_key = 'asvera_gizli_anahtar_123'
DATABASE_URL = os.environ.get('DATABASE_URL')

if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

def get_db():
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=DictCursor)
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute('''
    CREATE TABLE IF NOT EXISTS sirketler (id SERIAL PRIMARY KEY, ad TEXT UNIQUE);
    CREATE TABLE IF NOT EXISTS subeler (id SERIAL PRIMARY KEY, sirket_id INTEGER, ad TEXT);
    CREATE TABLE IF NOT EXISTS urunler (id SERIAL PRIMARY KEY, kod TEXT UNIQUE, ad TEXT, birim TEXT, alis_fiyat REAL DEFAULT 0, satis_fiyat REAL DEFAULT 0, stok REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS cariler (id SERIAL PRIMARY KEY, kod TEXT UNIQUE, ad TEXT, tip TEXT, iskonto_orani REAL DEFAULT 0, telefon TEXT, email TEXT, adres TEXT);
    CREATE TABLE IF NOT EXISTS faturalar (id SERIAL PRIMARY KEY, no TEXT UNIQUE, tarih TEXT, cari_id INTEGER, tip TEXT, toplam REAL DEFAULT 0, vade_tarihi TEXT, doviz TEXT, kur REAL);
    CREATE TABLE IF NOT EXISTS fatura_kalemleri (id SERIAL PRIMARY KEY, fatura_id INTEGER, urun_id INTEGER, miktar REAL, birim_fiyat REAL, kdv_orani REAL DEFAULT 20);
    CREATE TABLE IF NOT EXISTS kasa (id SERIAL PRIMARY KEY, ad TEXT UNIQUE, bakiye REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS banka (id SERIAL PRIMARY KEY, ad TEXT UNIQUE, iban TEXT, bakiye REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS tahsilat (id SERIAL PRIMARY KEY, cari_id INTEGER, tarih TEXT, tutar REAL, tip TEXT, kasa_id INTEGER, banka_id INTEGER, aciklama TEXT);
    CREATE TABLE IF NOT EXISTS odeme (id SERIAL PRIMARY KEY, cari_id INTEGER, tarih TEXT, tutar REAL, tip TEXT, kasa_id INTEGER, banka_id INTEGER, aciklama TEXT);
    
    CREATE TABLE IF NOT EXISTS kullanicilar (id SERIAL PRIMARY KEY, kullanici_adi TEXT UNIQUE, sifre TEXT, rol TEXT, cari_id INTEGER);
    CREATE TABLE IF NOT EXISTS siparisler (id SERIAL PRIMARY KEY, cari_id INTEGER, tarih TEXT, durum TEXT DEFAULT 'bekliyor', toplam REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS siparis_kalemleri (id SERIAL PRIMARY KEY, siparis_id INTEGER, urun_id INTEGER, miktar REAL, birim_fiyat REAL);
    
    CREATE TABLE IF NOT EXISTS stok_hareketleri (
        id SERIAL PRIMARY KEY, urun_id INTEGER, tarih TEXT, tip TEXT, belge_no TEXT, cari_id INTEGER, giris REAL DEFAULT 0, cikis REAL DEFAULT 0, birim_fiyat REAL DEFAULT 0
    );
    
    -- YENİ: Sabit Giderler Tablosu
    CREATE TABLE IF NOT EXISTS sabit_giderler (
        id SERIAL PRIMARY KEY, ad TEXT, tutar REAL DEFAULT 0, kategori TEXT, aciklama TEXT
    );
    ''')
    
    c.execute("INSERT INTO sirketler (ad) VALUES ('ASVERA TİCARET') ON CONFLICT (ad) DO NOTHING;")
    c.execute("SELECT id FROM sirketler WHERE ad='ASVERA TİCARET';")
    row = c.fetchone()
    if row:
        c.execute("INSERT INTO subeler (sirket_id, ad) VALUES (%s, 'MERKEZ') ON CONFLICT DO NOTHING;", (row['id'],))

    c.execute("SELECT id FROM cariler WHERE kod='120-01'")
    cari = c.fetchone()
    if not cari:
        c.execute("INSERT INTO cariler (kod, ad, tip, iskonto_orani) VALUES ('120-01', 'Deneme Bayisi', 'musteri', 10) RETURNING id")
        cari_id = c.fetchone()['id']
    else:
        cari_id = cari['id']

    c.execute("INSERT INTO kullanicilar (kullanici_adi, sifre, rol) VALUES ('admin', 'Asvera2026!', 'admin') ON CONFLICT (kullanici_adi) DO NOTHING;")
    c.execute("INSERT INTO kullanicilar (kullanici_adi, sifre, rol, cari_id) VALUES ('bayi1', '123456', 'bayi', %s) ON CONFLICT (kullanici_adi) DO NOTHING;", (cari_id,))
    
    conn.commit(); c.close(); conn.close()

try:
    init_db()
except Exception as e:
    print(f"Veritabanı hatası: {e}")

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- MODERN VE ŞIK TASARIM (BASE HTML) ---
BASE = """
<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ASVERA ERP</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
:root { --primary: #4361ee; --success: #2ec4b6; --danger: #e71d36; --dark: #1e1e24; --gray: #6c757d; --border: #e9ecef; --card-shadow: 0 4px 20px rgba(0,0,0,0.05); }
body { font-family: 'Inter', sans-serif; margin: 0; background: #f0f2f5; color: #333; display: flex; height: 100vh; overflow: hidden; }
a { text-decoration: none; color: var(--primary); }
.sidebar { width: 250px; background: var(--dark); color: white; display: flex; flex-direction: column; }
.sidebar-brand { padding: 20px; font-size: 20px; font-weight: 700; color: white; border-bottom: 1px solid rgba(255,255,255,0.1); display: flex; align-items: center; gap: 10px; }
.sidebar-menu { flex: 1; padding: 20px 0; overflow-y: auto; }
.menu-item { padding: 12px 20px; display: flex; align-items: center; gap: 12px; color: #a0a0a0; font-weight: 500; transition: 0.2s; }
.menu-item:hover, .menu-item.active { background: rgba(255,255,255,0.05); color: white; border-left: 4px solid var(--primary); }
.menu-item i { width: 20px; text-align: center; }
.main-content { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
.topbar { background: white; padding: 15px 30px; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); }
.page-content { padding: 30px; overflow-y: auto; flex: 1; }
.card { background: white; border-radius: 12px; padding: 25px; box-shadow: var(--card-shadow); margin-bottom: 25px; border: 1px solid var(--border); }
.card-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; padding-bottom: 15px; border-bottom: 1px solid var(--border); }
.card-title { font-size: 16px; font-weight: 600; color: var(--dark); display: flex; align-items: center; gap: 8px; }
.form-group { margin-bottom: 15px; }
label { display: block; font-size: 12px; font-weight: 600; color: var(--gray); margin-bottom: 6px; text-transform: uppercase; }
input, select, textarea { width: 100%; padding: 10px 14px; border: 1px solid var(--border); border-radius: 8px; font-family: inherit; font-size: 14px; box-sizing: border-box; background: #fcfcfc; }
input:focus, select:focus { border-color: var(--primary); outline: none; background: white; }
input[readonly] { background: #e9ecef; cursor: not-allowed; }
.btn { padding: 10px 18px; border: none; border-radius: 8px; font-weight: 600; font-size: 14px; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; transition: 0.2s; font-family: inherit; }
.btn:hover { transform: translateY(-1px); box-shadow: 0 4px 10px rgba(0,0,0,0.15); }
.btn-primary { background: var(--primary); color: white; }
.btn-success { background: var(--success); color: white; }
.btn-danger { background: var(--danger); color: white; }
.btn-outline { background: transparent; border: 1px solid var(--primary); color: var(--primary); }
.btn-sm { padding: 6px 12px; font-size: 12px; }
.table-responsive { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: 12px 15px; text-align: left; border-bottom: 1px solid var(--border); font-size: 13px; }
th { background: #f8f9fa; font-weight: 600; color: var(--gray); font-size: 11px; text-transform: uppercase; }
tr:hover { background: #fcfcfc; }
.dashboard-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 20px; }
.stat-card { background: white; padding: 25px; border-radius: 12px; display: flex; align-items: center; gap: 20px; border: 1px solid var(--border); }
.stat-icon { width: 60px; height: 60px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 24px; color: white; }
.stat-info h3 { margin: 0; font-size: 24px; color: var(--dark); }
.stat-info p { margin: 5px 0 0 0; color: var(--gray); font-size: 13px; font-weight: 500; }
.fatura-layout { display: grid; grid-template-columns: 2fr 1fr; gap: 20px; align-items: start; }
.iskonto-panel { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.total-box { background: var(--dark); color: white; border-radius: 12px; padding: 25px; }
.total-row { display: flex; justify-content: space-between; margin-bottom: 12px; font-size: 14px; color: #a0a0a0; }
.total-row.main { margin-top: 20px; padding-top: 20px; border-top: 1px solid rgba(255,255,255,0.1); color: white; font-size: 18px; font-weight: 700; }
.total-row.main span.amount { color: #2ec4b6; font-size: 28px; }
.modal { display: none; position: fixed; z-index: 1050; left: 0; top: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.5); backdrop-filter: blur(4px); }
.modal-content { background: white; margin: 5% auto; width: 80%; max-width: 800px; border-radius: 12px; overflow: hidden; }
.modal-header { padding: 20px; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; align-items: center; }
.modal-body { padding: 20px; max-height: 60vh; overflow-y: auto; }
.close { cursor: pointer; font-size: 24px; color: var(--gray); }
.badge { padding: 5px 10px; border-radius: 20px; font-size: 11px; font-weight: 600; }
.badge-success { background: #e3f9f6; color: #0d9488; }
.badge-danger { background: #fee2e2; color: #dc2626; }
.badge-warning { background: #fef3c7; color: #d97706; }
.badge-info { background: #e0f2fe; color: #0284c7; }
@media (max-width: 992px) { .fatura-layout { grid-template-columns: 1fr; } .sidebar { width: 70px; } .sidebar-brand span, .menu-item span { display: none; } .menu-item { justify-content: center; padding: 15px; } .menu-item i { margin: 0; font-size: 20px; } }
</style>
</head><body>

{% if session.get('logged_in') %}
<div class="sidebar">
    <div class="sidebar-brand"><i class="fas fa-cube text-primary"></i> <span>ASVERA ERP</span></div>
    <div class="sidebar-menu">
        {% if session.get('rol') == 'admin' %}
            <a href="/" class="menu-item {% if request.path == '/' %}active{% endif %}"><i class="fas fa-home"></i> <span>Ana Sayfa</span></a>
            <a href="/admin/siparisler" class="menu-item {% if request.path == '/admin/siparisler' %}active{% endif %}"><i class="fas fa-shopping-bag"></i> <span>Gelen Siparişler</span></a>
            <a href="/fatura/yeni" class="menu-item {% if request.path == '/fatura/yeni' %}active{% endif %}"><i class="fas fa-file-invoice"></i> <span>Yeni Fatura</span></a>
            <a href="/faturalar" class="menu-item {% if request.path == '/faturalar' %}active{% endif %}"><i class="fas fa-list"></i> <span>Fatura Listesi</span></a>
            <a href="/cariler" class="menu-item {% if request.path == '/cariler' %}active{% endif %}"><i class="fas fa-users"></i> <span>Cari Hesaplar</span></a>
            <a href="/urunler" class="menu-item {% if request.path == '/urunler' %}active{% endif %}"><i class="fas fa-box"></i> <span>Stok Kartları</span></a>
            <a href="/stok/hareketler" class="menu-item {% if request.path == '/stok/hareketler' %}active{% endif %}"><i class="fas fa-exchange-alt"></i> <span>Stok Hareketleri</span></a>
            <a href="/finans/raporlar" class="menu-item {% if request.path == '/finans/raporlar' %}active{% endif %}"><i class="fas fa-chart-pie"></i> <span>Finansal Raporlar</span></a>
            <a href="/sabit-giderler" class="menu-item {% if request.path == '/sabit-giderler' %}active{% endif %}"><i class="fas fa-file-invoice-dollar"></i> <span>Sabit Giderler</span></a>
            <a href="/kasa" class="menu-item {% if request.path == '/kasa' %}active{% endif %}"><i class="fas fa-wallet"></i> <span>Kasa / Banka</span></a>
            <a href="/tahsilat" class="menu-item {% if request.path == '/tahsilat' %}active{% endif %}"><i class="fas fa-hand-holding-usd"></i> <span>Tahsilat</span></a>
            <a href="/odeme" class="menu-item {% if request.path == '/odeme' %}active{% endif %}"><i class="fas fa-money-bill-wave"></i> <span>Ödeme</span></a>
        {% else %}
            <a href="/bayi" class="menu-item {% if request.path == '/bayi' %}active{% endif %}"><i class="fas fa-home"></i> <span>Bayi Paneli</span></a>
            <a href="/bayi/katalog" class="menu-item {% if request.path == '/bayi/katalog' %}active{% endif %}"><i class="fas fa-shopping-cart"></i> <span>Sipariş Ver</span></a>
            <a href="/bayi/siparislerim" class="menu-item {% if request.path == '/bayi/siparislerim' %}active{% endif %}"><i class="fas fa-list"></i> <span>Siparişlerim</span></a>
            <a href="/bayi/ekstre" class="menu-item {% if request.path == '/bayi/ekstre' %}active{% endif %}"><i class="fas fa-file-invoice"></i> <span>Ekstrem</span></a>
        {% endif %}
    </div>
</div>
<div class="main-content">
    <div class="topbar">
        <div style="font-weight: 600; color: var(--gray);"><i class="fas fa-building"></i> {{ session.get('sirket') }} / {{ session.get('sube') }} / Dönem: {{ session.get('donem') }}</div>
        <div style="display:flex; align-items:center; gap:20px;">
            <span style="font-weight:500;"><i class="fas fa-user-circle"></i> {{ session.get('kullanici') }}</span>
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
</body></html>
"""

def page(content): return render_template_string(BASE, content=content)

@app.route('/login', methods=['GET', 'POST'])
def login():
    hata = ""
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        k_adi = request.form['kullanici']; k_sifre = request.form['sifre']
        c.execute("SELECT * FROM kullanicilar WHERE kullanici_adi=%s AND sifre=%s", (k_adi, k_sifre))
        user = c.fetchone()
        if user:
            session['logged_in'] = True
            session['kullanici'] = user['kullanici_adi']
            session['rol'] = user['rol']
            session['cari_id'] = user['cari_id']
            session['sirket'] = request.form['sirket']
            session['sube'] = request.form['sube']
            session['donem'] = request.form['donem']
            if user['rol'] == 'admin': return redirect('/')
            else: return redirect('/bayi')
        else:
            hata = "<div style='background:#ffe3e3; color:#e71d36; padding:10px; border-radius:8px; margin-bottom:15px; font-size:13px;'>Hatalı giriş!</div>"
    c.execute("SELECT * FROM sirketler"); sirketler = c.fetchall()
    c.execute("SELECT * FROM subeler"); subeler = c.fetchall(); c.close(); conn.close()
    s_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in sirketler)
    sb_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in subeler)
    d_opts = "".join(f"<option value='{y}'>{y}</option>" for y in range(2023, 2031))
    return render_template_string(BASE, content=f"""
    <div style="min-height:100vh; display:flex; align-items:center; justify-content:center; background: linear-gradient(135deg, #1e1e24 0%, #4361ee 100%); width:100%; position:absolute; top:0; left:0;">
        <div style="background:white; padding:40px; border-radius:16px; width:100%; max-width:400px; box-shadow:0 20px 40px rgba(0,0,0,0.2);">
            <div style="text-align:center; margin-bottom:30px;"><i class="fas fa-cube" style="font-size:40px; color:var(--primary); margin-bottom:10px;"></i><h2 style="margin:0; font-size:24px; color:var(--dark);">ASVERA ERP</h2><p style="color:var(--gray); font-size:14px; margin-top:5px;">Sisteme giriş yapın</p></div>
            {hata}
            <form method="post">
            <div class="form-group"><label>Şirket</label><select name="sirket">{s_opts}</select></div>
            <div class="form-group"><label>Şube</label><select name="sube">{sb_opts}</select></div>
            <div class="form-group"><label>Dönem</label><select name="donem">{d_opts}</select></div>
            <div class="form-group"><label>Kullanıcı Adı</label><input name="kullanici" placeholder="admin veya bayi1" required></div>
            <div class="form-group"><label>Şifre</label><input type="password" name="sifre" required></div>
            <button type="submit" class="btn btn-primary" style="width:100%; justify-content:center; padding:12px; margin-top:10px;">Giriş Yap <i class="fas fa-arrow-right"></i></button>
            </form>
            <p style="text-align:center; font-size:11px; color:gray; margin-top:15px;">Admin: admin / Asvera2026!<br>Bayi: bayi1 / 123456</p>
        </div>
    </div>""")

@app.route('/cikis')
def cikis():
    session.clear()
    return redirect('/login')

# ==================== YÖNETİCİ (ADMIN) EKRANLARI ====================

@app.route('/')
@login_required
def index():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    
    c.execute("SELECT COUNT(*) FROM urunler"); urun = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM cariler"); cari = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM siparisler WHERE durum='bekliyor'"); siparis = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='satis'"); satis = c.fetchone()[0]
    
    c.execute("""
        SELECT u.ad, SUM(fk.miktar) as toplam_miktar 
        FROM fatura_kalemleri fk 
        JOIN urunler u ON u.id = fk.urun_id 
        JOIN faturalar f ON f.id = fk.fatura_id 
        WHERE f.tip = 'satis'
        GROUP BY u.id, u.ad 
        ORDER BY toplam_miktar DESC LIMIT 5
    """)
    en_cok_satan = c.fetchall()
    
    c.execute("""
        SELECT TO_CHAR(TO_DATE(tarih, 'YYYY-MM-DD'), 'YYYY-MM') as ay, SUM(toplam) as toplam
        FROM faturalar 
        WHERE tip = 'satis' 
        GROUP BY ay 
        ORDER BY ay DESC LIMIT 6
    """)
    aylik_satis = c.fetchall()
    c.close(); conn.close()
    
    urun_isimleri = [u['ad'] for u in reversed(en_cok_satan)]
    urun_miktarlari = [float(u['toplam_miktar']) for u in reversed(en_cok_satan)]
    aylar = [a['ay'] for a in reversed(aylik_satis)]
    aylik_toplamlar = [float(a['toplam']) for a in reversed(aylik_satis)]

    return page(f"""
    <h2 style="margin-top:0; color:var(--dark);">Yönetici Paneli 👋</h2>
    <div class="dashboard-grid">
        <div class="stat-card"><div class="stat-icon" style="background: #e71d36;"><i class="fas fa-shopping-bag"></i></div><div class="stat-info"><h3>{siparis}</h3><p>Bekleyen Sipariş</p></div></div>
        <div class="stat-card"><div class="stat-icon" style="background: #4361ee;"><i class="fas fa-box"></i></div><div class="stat-info"><h3>{urun}</h3><p>Kayıtlı Ürün</p></div></div>
        <div class="stat-card"><div class="stat-icon" style="background: #2ec4b6;"><i class="fas fa-users"></i></div><div class="stat-info"><h3>{cari}</h3><p>Kayıtlı Cari</p></div></div>
        <div class="stat-card"><div class="stat-icon" style="background: #f39c12;"><i class="fas fa-chart-line"></i></div><div class="stat-info"><h3>{satis:,.2f} TL</h3><p>Toplam Satış</p></div></div>
    </div>
    
    <div style="display:grid; grid-template-columns: 1fr 1fr; gap:20px; margin-top:20px;">
        <div class="card">
            <div class="card-title" style="margin-bottom:15px;">Son 6 Ayın Satış Trendi</div>
            <canvas id="satisGrafik"></canvas>
        </div>
        <div class="card">
            <div class="card-title" style="margin-bottom:15px;">En Çok Satan Ürünler</div>
            <canvas id="urunGrafik"></canvas>
        </div>
    </div>

    <div style="margin-top:40px;">
        <h3 style="color:var(--dark); margin-bottom:15px;">Hızlı İşlemler</h3>
        <div style="display:flex; gap:15px; flex-wrap:wrap;">
            <a href="/admin/siparisler" class="btn btn-primary"><i class="fas fa-check"></i> Siparişleri Onayla</a>
            <a href="/fatura/yeni" class="btn btn-success"><i class="fas fa-plus"></i> Manuel Fatura Kes</a>
            <a href="/finans/raporlar" class="btn btn-outline"><i class="fas fa-chart-pie"></i> Finansal Raporlar</a>
        </div>
    </div>
    
    <script>
    const ctx1 = document.getElementById('satisGrafik').getContext('2d');
    new Chart(ctx1, {{
        type: 'line',
        data: {{
            labels: {json.dumps(aylar)},
            datasets: [{{
                label: 'Aylık Satış (TL)',
                data: {json.dumps(aylik_toplamlar)},
                borderColor: '#4361ee',
                backgroundColor: 'rgba(67, 97, 238, 0.1)',
                fill: true,
                tension: 0.4
            }}]
        }},
        options: {{ responsive: true, plugins: {{ legend: {{ display: false }} }} }}
    }});

    const ctx2 = document.getElementById('urunGrafik').getContext('2d');
    new Chart(ctx2, {{
        type: 'doughnut',
        data: {{
            labels: {json.dumps(urun_isimleri)},
            datasets: [{{
                data: {json.dumps(urun_miktarlari)},
                backgroundColor: ['#4361ee', '#2ec4b6', '#f39c12', '#e71d36', '#9b59b6']
            }}]
        }},
        options: {{ responsive: true, plugins: {{ legend: {{ position: 'bottom' }} }} }}
    }});
    </script>""")

# --- FİNANSAL RAPORLAR (YENİ) ---
@app.route('/finans/raporlar')
@login_required
def finans_raporlar():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    
    # Aylık Kâr-Zarar
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='satis'"); toplam_satis = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='alis'"); toplam_alis = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(tutar),0) FROM sabit_giderler"); toplam_sabit = c.fetchone()[0]
    net_kar = toplam_satis - toplam_alis - toplam_sabit
    
    # Nakit Akışı
    c.execute("SELECT COALESCE(SUM(bakiye),0) FROM kasa"); kasa_bakiye = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(bakiye),0) FROM banka"); banka_bakiye = c.fetchone()[0]
    
    # Borç/Alacak Özeti
    c.execute("""
        SELECT 
            COALESCE(SUM(CASE WHEN tip='satis' THEN toplam ELSE 0 END),0) as toplam_alacak,
            COALESCE(SUM(CASE WHEN tip='alis' THEN toplam ELSE 0 END),0) as toplam_borc
        FROM faturalar
    """)
    bakiye_ozet = c.fetchone()
    
    # Sabit Giderler Listesi
    c.execute("SELECT * FROM sabit_giderler ORDER BY kategori, ad")
    giderler = c.fetchall()
    c.close(); conn.close()
    
    gider_trs = "".join(f"<tr><td>{g['kategori']}</td><td>{g['ad']}</td><td>{g['tutar']:,.2f} TL</td><td>{g['aciklama'] or '-'}</td></tr>" for g in giderler)
    
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-chart-pie"></i> Aylık Finansal Raporlar</h2></div>
    
    <div class="dashboard-grid">
        <div class="stat-card"><div class="stat-icon" style="background: #2ec4b6;"><i class="fas fa-arrow-up"></i></div><div class="stat-info"><h3>{toplam_satis:,.2f} TL</h3><p>Toplam Satış</p></div></div>
        <div class="stat-card"><div class="stat-icon" style="background: #e71d36;"><i class="fas fa-arrow-down"></i></div><div class="stat-info"><h3>{toplam_alis:,.2f} TL</h3><p>Toplam Alış</p></div></div>
        <div class="stat-card"><div class="stat-icon" style="background: #f39c12;"><i class="fas fa-file-invoice-dollar"></i></div><div class="stat-info"><h3>{toplam_sabit:,.2f} TL</h3><p>Sabit Giderler</p></div></div>
        <div class="stat-card"><div class="stat-icon" style="background: {'#2ec4b6' if net_kar >= 0 else '#e71d36'};"><i class="fas fa-balance-scale"></i></div><div class="stat-info"><h3>{net_kar:,.2f} TL</h3><p>Net Kâr</p></div></div>
    </div>

    <div style="display:grid; grid-template-columns: 1fr 1fr; gap:20px; margin-top:20px;">
        <div class="card">
            <div class="card-title" style="margin-bottom:15px;">Nakit Akışı Özeti</div>
            <div class="total-row"><span>Kasa Bakiyesi</span> <span style="font-weight:bold;">{kasa_bakiye:,.2f} TL</span></div>
            <div class="total-row"><span>Banka Bakiyesi</span> <span style="font-weight:bold;">{banka_bakiye:,.2f} TL</span></div>
            <div class="total-row main"><span>Toplam Nakit</span> <span class="amount">{kasa_bakiye + banka_bakiye:,.2f} TL</span></div>
        </div>
        <div class="card">
            <div class="card-title" style="margin-bottom:15px;">Borç / Alacak Özeti</div>
            <div class="total-row"><span>Toplam Alacak</span> <span style="font-weight:bold; color:var(--success);">{bakiye_ozet['toplam_alacak']:,.2f} TL</span></div>
            <div class="total-row"><span>Toplam Borç</span> <span style="font-weight:bold; color:var(--danger);">{bakiye_ozet['toplam_borc']:,.2f} TL</span></div>
            <div class="total-row main"><span>Net Bakiye</span> <span class="amount">{bakiye_ozet['toplam_alacak'] - bakiye_ozet['toplam_borc']:,.2f} TL</span></div>
        </div>
    </div>

    <div class="card" style="margin-top:20px;">
        <div class="card-title" style="margin-bottom:15px;">Sabit Gider Listesi</div>
        <div class="table-responsive"><table><tr><th>Kategori</th><th>Gider Adı</th><th>Tutar</th><th>Açıklama</th></tr>{gider_trs}</table></div>
    </div>""")

# --- SABİT GİDERLER (YENİ) ---
@app.route('/sabit-giderler', methods=['GET', 'POST'])
@login_required
def sabit_giderler():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        c.execute("INSERT INTO sabit_giderler (ad, tutar, kategori, aciklama) VALUES (%s,%s,%s,%s)", 
                  (request.form['ad'], float(request.form['tutar']), request.form['kategori'], request.form.get('aciklama','')))
        conn.commit(); c.close(); conn.close(); return redirect('/sabit-giderler')
    
    c.execute("SELECT * FROM sabit_giderler ORDER BY kategori, ad")
    giderler = c.fetchall(); c.close(); conn.close()
    
    gider_trs = "".join(f"<tr><td>{g['kategori']}</td><td>{g['ad']}</td><td>{g['tutar']:,.2f} TL</td><td>{g['aciklama'] or '-'}</td></tr>" for g in giderler)
    
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-file-invoice-dollar"></i> Sabit Gider Yönetimi</h2></div>
    <div class="card">
        <h3 class="card-title" style="margin-bottom:15px;">Yeni Sabit Gider Ekle</h3>
        <form method="post">
            <div style="display:grid; grid-template-columns: 1fr 2fr 1fr 2fr; gap:15px;">
                <div class="form-group"><label>Kategori</label><select name="kategori"><option value="Kira">Kira</option><option value="Personel">Personel</option><option value="Vergi">Vergi</option><option value="Hizmet">Hizmet</option><option value="Diğer">Diğer</option></select></div>
                <div class="form-group"><label>Gider Adı</label><input name="ad" placeholder="Örn: Ofis Kirası" required></div>
                <div class="form-group"><label>Tutar</label><input name="tutar" type="number" step="0.01" required></div>
                <div class="form-group"><label>Açıklama</label><input name="aciklama"></div>
            </div>
            <button type="submit" class="btn btn-success"><i class="fas fa-plus"></i> Gider Ekle</button>
        </form>
    </div>
    <div class="card" style="padding:0; overflow:hidden;"><div class="table-responsive"><table><tr><th>Kategori</th><th>Gider Adı</th><th>Tutar</th><th>Açıklama</th></tr>{gider_trs}</table></div></div>""")

# --- STOK HAREKETLERİ ---
@app.route('/stok/hareketler')
@login_required
def stok_hareketler():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute('''
        SELECT sh.*, u.kod as u_kod, u.ad as u_ad, ca.ad as cari_ad 
        FROM stok_hareketleri sh 
        JOIN urunler u ON u.id = sh.urun_id 
        LEFT JOIN cariler ca ON ca.id = sh.cari_id
        ORDER BY sh.id DESC LIMIT 500
    ''')
    rows = c.fetchall(); c.close(); conn.close()
    
    trs = ""
    for r in rows:
        tip_badge = "<span class='badge badge-success'>GİRİŞ</span>" if r['tip'] == 'giris' else "<span class='badge badge-danger'>ÇIKIŞ</span>"
        cari_adi = r['cari_ad'] if r['cari_ad'] else '-'
        trs += f"<tr><td>{r['tarih']}</td><td>{tip_badge}</td><td>{r['belge_no']}</td><td>{r['u_kod']} - {r['u_ad']}</td><td>{cari_adi}</td><td style='color:var(--success); font-weight:bold;'>{r['giris'] if r['giris']>0 else ''}</td><td style='color:var(--danger); font-weight:bold;'>{r['cikis'] if r['cikis']>0 else ''}</td><td>{r['birim_fiyat']:,.2f} TL</td></tr>"

    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-exchange-alt"></i> Stok Hareketleri (Depo Logu)</h2></div>
    <div class="card" style="padding:0; overflow:hidden;">
        <div class="table-responsive"><table><tr><th>Tarih</th><th>İşlem</th><th>Belge No</th><th>Ürün</th><th>Cari</th><th>Giriş</th><th>Çıkış</th><th>Birim Fiyat</th></tr>{trs}</table></div>
    </div>""")

# --- SİPARİŞ YÖNETİMİ ---
@app.route('/admin/siparisler')
@login_required
def admin_siparisler():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT s.*, c.ad as cari_ad FROM siparisler s JOIN cariler c ON c.id=s.cari_id ORDER BY s.id DESC")
    rows = c.fetchall(); c.close(); conn.close()
    
    trs = ""
    for r in rows:
        renk = "warning" if r['durum'] == 'bekliyor' else ("info" if r['durum'] == 'faturalandi' else "success")
        btn_detay = f"<a href='/admin/siparis_detay/{r['id']}' class='btn btn-outline btn-sm'><i class='fas fa-eye'></i></a>"
        btn_fatura = f"<a href='/admin/siparis/faturala/{r['id']}' class='btn btn-primary btn-sm' onclick=\"return confirm('Sipariş faturaya dönüştürülsün mü?');\"><i class='fas fa-file-invoice'></i> Faturala</a>" if r['durum'] == 'bekliyor' else ""
        btn_sevk = f"<a href='/admin/siparis/sevk/{r['id']}' class='btn btn-success btn-sm'><i class='fas fa-truck'></i> Sevk Et</a>" if r['durum'] == 'faturalandi' else ""
        
        trs += f"<tr><td><b>#{r['id']}</b></td><td>{r['tarih']}</td><td>{r['cari_ad']}</td><td>{r['toplam']:,.2f} TL</td><td><span class='badge badge-{renk}'>{r['durum'].replace('_', ' ').upper()}</span></td><td>{btn_detay} {btn_fatura} {btn_sevk}</td></tr>"
        
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-shopping-bag"></i> Bayi Siparişleri</h2></div>
    <div class="card" style="padding:0; overflow:hidden;">
        <div class="table-responsive"><table><tr><th>Sipariş No</th><th>Tarih</th><th>Bayi</th><th>Toplam</th><th>Durum</th><th>İşlem</th></tr>{trs}</table></div>
    </div>""")

@app.route('/admin/siparis_detay/<int:sid>')
@login_required
def admin_siparis_detay(sid):
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT s.*, c.ad as cari_ad FROM siparisler s JOIN cariler c ON c.id=s.cari_id WHERE s.id=%s", (sid,))
    siparis = c.fetchone()
    c.execute("SELECT sk.*, u.kod as u_kod, u.ad as u_ad FROM siparis_kalemleri sk JOIN urunler u ON u.id=sk.urun_id WHERE sk.siparis_id=%s", (sid,))
    kalemler = c.fetchall()
    c.close(); conn.close()
    
    trs = "".join(f"<tr><td>{k['u_kod']}</td><td>{k['u_ad']}</td><td>{k['miktar']}</td><td>{k['birim_fiyat']:,.2f} TL</td><td>{(k['miktar']*k['birim_fiyat']):,.2f} TL</td></tr>" for k in kalemler)
    
    return page(f"""
    <div class="card-header"><h2 class="card-title">Sipariş Detayı #{siparis['id']}</h2><a href="/admin/siparisler" class="btn btn-outline">Geri Dön</a></div>
    <div class="card">
        <div style="display:grid; grid-template-columns: 1fr 1fr 1fr; gap:20px; margin-bottom:20px;">
            <div><label>Bayi</label><div style="font-weight:600;">{siparis['cari_ad']}</div></div>
            <div><label>Tarih</label><div style="font-weight:600;">{siparis['tarih']}</div></div>
            <div><label>Durum</label><div><span class="badge badge-warning">{siparis['durum'].upper()}</span></div></div>
        </div>
        <table><tr><th>Ürün Kodu</th><th>Ürün Adı</th><th>Miktar</th><th>Birim Fiyat</th><th>Toplam</th></tr>{trs}</table>
        <div style="text-align:right; font-size:20px; font-weight:bold; margin-top:20px;">Genel Toplam: {siparis['toplam']:,.2f} TL</div>
    </div>""")

@app.route('/admin/siparis/faturala/<int:sid>')
@login_required
def admin_siparis_faturala(sid):
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM siparisler WHERE id=%s AND durum='bekliyor'", (sid,)); siparis = c.fetchone()
    if not siparis: c.close(); conn.close(); return page("<div class='card'>Sipariş bulunamadı veya zaten işlenmiş.</div>")
    
    c.execute("SELECT * FROM siparis_kalemleri WHERE siparis_id=%s", (sid,)); kalemler = c.fetchall()
    
    no = f"SAT-{date.today().strftime('%Y%m%d')}-{c.execute('SELECT COUNT(*)+1 FROM faturalar').fetchone()[0]:04d}"
    c.execute("INSERT INTO faturalar(no, tarih, cari_id, tip, toplam) VALUES (%s, %s, %s, 'satis', %s) RETURNING id", (no, date.today().isoformat(), siparis['cari_id'], siparis['toplam']))
    fid = c.fetchone()['id']
    
    for k in kalemler:
        c.execute("INSERT INTO fatura_kalemleri (fatura_id, urun_id, miktar, birim_fiyat, kdv_orani) VALUES (%s,%s,%s,%s,20)", (fid, k['urun_id'], k['miktar'], k['birim_fiyat']))
        c.execute("UPDATE urunler SET stok=stok-%s WHERE id=%s", (k['miktar'], k['urun_id']))
        c.execute("INSERT INTO stok_hareketleri (urun_id, tarih, tip, belge_no, cari_id, cikis, birim_fiyat) VALUES (%s, %s, 'cikis', %s, %s, %s, %s)", 
                  (k['urun_id'], date.today().isoformat(), no, siparis['cari_id'], k['miktar'], k['birim_fiyat']))
        
    c.execute("UPDATE siparisler SET durum='faturalandi' WHERE id=%s", (sid,))
    conn.commit(); c.close(); conn.close()
    return redirect('/admin/siparisler')

@app.route('/admin/siparis/sevk/<int:sid>')
@login_required
def admin_siparis_sevk(sid):
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("UPDATE siparisler SET durum='sevk_edildi' WHERE id=%s", (sid,))
    conn.commit(); c.close(); conn.close()
    return redirect('/admin/siparisler')

# --- ÜRÜNLER ---
@app.route('/urunler', methods=['GET','POST'])
@login_required
def urunler():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        try:
            c.execute("INSERT INTO urunler(kod,ad,birim,alis_fiyat,satis_fiyat,stok) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id", 
                      (request.form['kod'], request.form['ad'], request.form['birim'], float(request.form['alis_fiyat']), float(request.form['satis_fiyat']), float(request.form['stok'])))
            uid = c.fetchone()['id']
            if float(request.form['stok']) > 0:
                c.execute("INSERT INTO stok_hareketleri (urun_id, tarih, tip, belge_no, giris, birim_fiyat) VALUES (%s, %s, 'giris', 'AÇILIŞ', %s, %s)", 
                          (uid, date.today().isoformat(), float(request.form['stok']), float(request.form['alis_fiyat'])))
            conn.commit()
        except Exception as e:
            conn.close(); return page(f"<div class='card' style='color:red;'>Hata: {e} <br><a href='/urunler'>Geri</a></div>")
        c.close(); conn.close(); return redirect('/urunler')
    c.execute("SELECT * FROM urunler ORDER BY kod"); rows = c.fetchall(); c.close(); conn.close()
    trs = "".join(f"<tr><td><b>{r['kod']}</b></td><td>{r['ad']}</td><td>{r['stok']} {r['birim']}</td><td>{r['satis_fiyat']:.2f} TL</td><td><a href='/urun/sil/{r['id']}' onclick=\"return confirm('Silmek istediğinize emin misiniz?');\" class='btn btn-danger btn-sm'><i class='fas fa-trash'></i></a></td></tr>" for r in rows)
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-box"></i> Stok Kartları</h2></div>
    <div class="card">
        <h3 class="card-title" style="margin-bottom:15px;">Yeni Ürün Ekle</h3>
        <form method="post">
            <div style="display:grid; grid-template-columns: 1fr 2fr 1fr 1fr 1fr 1fr; gap:15px;">
                <div class="form-group"><label>Stok Kodu</label><input name="kod" required></div>
                <div class="form-group"><label>Ürün Adı</label><input name="ad" required></div>
                <div class="form-group"><label>Birim</label><input name="birim" value="ADET"></div>
                <div class="form-group"><label>Alış Fiyatı</label><input name="alis_fiyat" type="number" step="0.01" value="0"></div>
                <div class="form-group"><label>Satış Fiyatı</label><input name="satis_fiyat" type="number" step="0.01" value="0"></div>
                <div class="form-group"><label>Açılış Stok</label><input name="stok" type="number" step="0.01" value="0"></div>
            </div>
            <button type="submit" class="btn btn-success"><i class="fas fa-plus"></i> Ürün Ekle</button>
        </form>
    </div>
    <div class="card" style="padding:0; overflow:hidden;"><div class="table-responsive"><table><tr><th>Kod</th><th>Ürün Adı</th><th>Stok</th><th>Satış Fiyatı</th><th>İşlem</th></tr>{trs}</table></div></div>""")

@app.route('/urun/sil/<int:id>')
@login_required
def urun_sil(id):
    conn = get_db(); c = conn.cursor()
    try: c.execute("DELETE FROM urunler WHERE id=%s", (id,)); conn.commit()
    except: pass
    c.close(); conn.close(); return redirect('/urunler')

# --- CARİLER ---
@app.route('/cariler', methods=['GET','POST'])
@login_required
def cariler():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        try:
            c.execute("INSERT INTO cariler(kod,ad,tip,iskonto_orani,telefon,email,adres) VALUES (%s,%s,%s,%s,%s,%s,%s)", (request.form['kod'], request.form['ad'], request.form['tip'], float(request.form['iskonto_orani'] or 0), request.form.get('telefon',''), request.form.get('email',''), request.form.get('adres','')))
            conn.commit()
        except Exception as e:
            conn.close(); return page(f"<div class='card' style='color:red;'>Hata: {e} <br><a href='/cariler'>Geri</a></div>")
        c.close(); conn.close(); return redirect('/cariler')
    c.execute("SELECT * FROM cariler ORDER BY kod"); rows = c.fetchall(); c.close(); conn.close()
    trs = "".join(f"<tr><td><b>{r['kod']}</b></td><td>{r['ad']}</td><td>{r['tip'].upper()}</td><td>%{r['iskonto_orani']}</td><td><a href='/cari/ekstre/{r['id']}' class='btn btn-outline btn-sm'><i class='fas fa-file-alt'></i> Ekstre</a> <a href='/cari/sil/{r['id']}' onclick=\"return confirm('Silmek istediğinize emin misiniz?');\" class='btn btn-danger btn-sm'><i class='fas fa-trash'></i></a></td></tr>" for r in rows)
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-users"></i> Cari Hesaplar</h2></div>
    <div class="card">
        <h3 class="card-title" style="margin-bottom:15px;">Yeni Cari Ekle</h3>
        <form method="post">
            <div style="display:grid; grid-template-columns: 1fr 2fr 1fr 1fr; gap:15px;">
                <div class="form-group"><label>Kod</label><input name="kod" required></div>
                <div class="form-group"><label>Ünvan / Ad</label><input name="ad" required></div>
                <div class="form-group"><label>Tip</label><select name="tip"><option value="musteri">Müşteri</option><option value="tedarikci">Tedarikçi</option></select></div>
                <div class="form-group"><label>İskonto (%)</label><input name="iskonto_orani" type="number" step="0.01" value="0"></div>
            </div>
            <div style="display:grid; grid-template-columns: 1fr 1fr 2fr; gap:15px;">
                <div class="form-group"><label>Telefon</label><input name="telefon"></div>
                <div class="form-group"><label>E-Posta</label><input name="email"></div>
                <div class="form-group"><label>Adres</label><input name="adres"></div>
            </div>
            <button type="submit" class="btn btn-success"><i class="fas fa-plus"></i> Cari Ekle</button>
        </form>
    </div>
    <div class="card" style="padding:0; overflow:hidden;"><div class="table-responsive"><table><tr><th>Kod</th><th>Ünvan</th><th>Tip</th><th>İskonto</th><th>İşlem</th></tr>{trs}</table></div></div>""")

@app.route('/cari/sil/<int:id>')
@login_required
def cari_sil(id):
    conn = get_db(); c = conn.cursor()
    try: c.execute("DELETE FROM cariler WHERE id=%s", (id,)); conn.commit()
    except: pass 
    c.close(); conn.close(); return redirect('/cariler')

# --- FATURALAR ---
@app.route('/faturalar')
@login_required
def faturalar():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad FROM faturalar f JOIN cariler c ON c.id=f.cari_id ORDER BY f.id DESC"); rows = c.fetchall()
    c.close(); conn.close()
    trs = "".join(f"<tr><td><b>{r['no']}</b></td><td>{r['tarih']}</td><td><span class='badge {'badge-success' if r['tip']=='satis' else 'badge-danger'}'>{r['tip'].upper()}</span></td><td>{r['cari_ad']}</td><td style='font-weight:bold; color:var(--success);'>{r['toplam']:,.2f} TL</td><td><a href='/fatura/{r['id']}' class='btn btn-outline btn-sm'><i class='fas fa-eye'></i> Detay</a></td></tr>" for r in rows)
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-list"></i> Fatura Listesi</h2><a href="/fatura/yeni" class="btn btn-primary"><i class="fas fa-plus"></i> Yeni Fatura Kes</a></div>
    <div class="card" style="padding:0; overflow:hidden;"><div class="table-responsive"><table><tr><th>Fatura No</th><th>Tarih</th><th>Tip</th><th>Cari Hesap</th><th>Toplam</th><th>İşlem</th></tr>{trs}</table></div></div>""")

@app.route('/fatura/yeni', methods=['GET','POST'])
@login_required
def fatura_yeni():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        tip = request.form['tip']; cari_id = int(request.form['cari_id']); tarih = request.form['tarih']
        vade_tarihi = request.form.get('vade_tarihi', '')
        doviz = request.form.get('doviz', 'TL')
        kur = float(request.form.get('kur', 1.0))
        urun_ids = request.form.getlist('urun_id'); miktarlar = request.form.getlist('miktar'); fiyatlar = request.form.getlist('birim_fiyat'); kdvs = request.form.getlist('kdv')
        
        if not urun_ids: c.close(); conn.close(); return page("<div class='card' style='color:red;'>Faturaya ürün eklemediniz. <a href='/fatura/yeni'>Geri Dön</a></div>")
        brut_toplam = 0; toplam_kdv = 0; kalemler = []
        for i in range(len(urun_ids)):
            uid = int(urun_ids[i]); mik = float(miktarlar[i]); fiy = float(fiyatlar[i]); kdv_orani = float(kdvs[i])
            c.execute("SELECT * FROM urunler WHERE id=%s",(uid,)); u = c.fetchone()
            if tip == 'satis' and mik > u['stok']: c.close(); conn.close(); return page(f"<div class='card' style='color:red;'><b>Yetersiz stok:</b> {u['kod']}<br><a href='/fatura/yeni'>Geri</a></div>")
            satir_tutar = mik * fiy; brut_toplam += satir_tutar; toplam_kdv += satir_tutar * (kdv_orani / 100); kalemler.append((uid, mik, fiy, kdv_orani))
            
        isk_satir = float(request.form.get('isk_satir', 0)); isk_alt1 = float(request.form.get('isk_alt1', 0)); isk_alt2 = float(request.form.get('isk_alt2', 0)); isk_alt3 = float(request.form.get('isk_alt3', 0))
        toplam_iskonto = isk_satir + isk_alt1 + isk_alt2 + isk_alt3
        ara_toplam = max(0, brut_toplam - toplam_iskonto)
        if brut_toplam > 0: toplam_kdv = toplam_kdv * (ara_toplam / brut_toplam)
        genel_toplam = ara_toplam + toplam_kdv
        
        c.execute("SELECT COUNT(*)+1 FROM faturalar"); count = c.fetchone()[0]
        no = f"{tip.upper()[:3]}-{date.today().strftime('%Y%m%d')}-{count:04d}"
        c.execute("INSERT INTO faturalar(no,tarih,cari_id,tip,toplam,vade_tarihi,doviz,kur) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id", 
                  (no, tarih, cari_id, tip, genel_toplam, vade_tarihi, doviz, kur)); fid = c.fetchone()['id']
                  
        for uid, mik, fiy, kdv_orani in kalemler:
            c.execute("INSERT INTO fatura_kalemleri(fatura_id,urun_id,miktar,birim_fiyat,kdv_orani) VALUES (%s,%s,%s,%s,%s)", (fid, uid, mik, fiy, kdv_orani))
            if tip == 'satis': 
                c.execute("UPDATE urunler SET stok=stok-%s WHERE id=%s",(mik,uid))
                c.execute("INSERT INTO stok_hareketleri (urun_id, tarih, tip, belge_no, cari_id, cikis, birim_fiyat) VALUES (%s, %s, 'cikis', %s, %s, %s, %s)", (uid, tarih, no, cari_id, mik, fiy))
            else: 
                c.execute("UPDATE urunler SET stok=stok+%s WHERE id=%s",(mik,uid))
                c.execute("INSERT INTO stok_hareketleri (urun_id, tarih, tip, belge_no, cari_id, giris, birim_fiyat) VALUES (%s, %s, 'giris', %s, %s, %s, %s)", (uid, tarih, no, cari_id, mik, fiy))
                
        conn.commit(); c.close(); conn.close(); return redirect('/faturalar')
    c.execute("SELECT * FROM urunler ORDER BY kod"); urun_rows = c.fetchall()
    c.execute("SELECT * FROM cariler ORDER BY kod"); cari_rows = c.fetchall(); c.close(); conn.close()
    urun_json = json.dumps([{'id': u['id'], 'kod': u['kod'], 'ad': u['ad'], 'fiyat': u['satis_fiyat'], 'stok': u['stok']} for u in urun_rows])
    cari_json = json.dumps([{'id': c['id'], 'kod': c['kod'], 'ad': c['ad'], 'iskonto': c['iskonto_orani']} for c in cari_rows])
    html = f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-file-invoice"></i> Yeni Fatura Girişi</h2><a href="/faturalar" class="btn btn-outline"><i class="fas fa-arrow-left"></i> Geri Dön</a></div>
    <form method="post" id="faturaForm">
    <div class="fatura-layout">
        <div>
            <div class="card">
                <div style="display:grid; grid-template-columns: 2fr 1fr 1fr; gap:15px;">
                    <div class="form-group"><label>Cari Hesap (Müşteri)</label><div style="display:flex; gap:10px;"><input type="text" id="cari_adi_goster" placeholder="Tıklayın..." readonly onclick="openCariModal()" style="background:#fff; cursor:pointer; font-weight:600; color:var(--primary);"><input type="hidden" name="cari_id" id="cari_id_gizli" required><button type="button" onclick="openCariModal()" class="btn btn-outline"><i class="fas fa-search"></i> Seç</button></div></div>
                    <div class="form-group"><label>Fatura Tipi</label><select name="tip"><option value="satis">Satış Faturası</option><option value="alis">Alış Faturası</option></select></div>
                    <div class="form-group"><label>Tarih</label><input type="date" name="tarih" id="f_tarih" value="{date.today().isoformat()}" required onchange="hesaplaVade()"></div>
                </div>
                <div style="display:grid; grid-template-columns: 1fr 1fr 1fr 1fr; gap:15px; margin-top:15px; padding-top:15px; border-top:1px dashed var(--border);">
                    <div class="form-group"><label>Vade Günü</label><input type="number" id="vade_gun" value="0" onchange="hesaplaVade()"></div>
                    <div class="form-group"><label>Vade Tarihi</label><input type="date" name="vade_tarihi" id="vade_tarihi" readonly style="background:#f8f9fa;"></div>
                    <div class="form-group"><label>Döviz</label><select name="doviz"><option>TL</option><option>USD</option><option>EUR</option></select></div>
                    <div class="form-group"><label>Kur</label><input type="number" name="kur" value="1.0000" step="0.0001"></div>
                </div>
            </div>
            <div class="card" style="padding:0;">
                <div style="padding:20px; border-bottom:1px solid var(--border); display:flex; justify-content:space-between; align-items:center; background:#f8f9fa; border-radius:12px 12px 0 0;"><div style="font-weight:600; color:var(--dark);"><i class="fas fa-shopping-cart"></i> Fatura Kalemleri</div><button type="button" onclick="openStokModal()" class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> Ürün Ekle</button></div>
                <div class="table-responsive"><table id="fatura_tablosu"><thead><tr><th style="width:40px;">#</th><th>Ürün / Stok Adı</th><th style="width:100px;">Miktar</th><th style="width:120px;">Birim Fiyat</th><th style="width:80px;">KDV %</th><th style="width:120px;">Tutar</th><th style="width:50px;"></th></tr></thead><tbody id="fatura_satirlari"></tbody></table></div>
            </div>
        </div>
        <div>
            <div class="card" style="background:#f8f9fa;"><div class="card-title" style="font-size:14px; margin-bottom:15px;"><i class="fas fa-percent"></i> İskontolar (Manuel)</div><div class="iskonto-panel">
                <div class="form-group"><label>Satır İsk.</label><input type="number" id="isk_satir" value="0" step="0.01" oninput="hesapla()"></div>
                <div class="form-group"><label>Alt İsk. 1</label><input type="number" id="isk_alt1" value="0" step="0.01" oninput="hesapla()"></div>
                <div class="form-group"><label>Alt İsk. 2</label><input type="number" id="isk_alt2" value="0" step="0.01" oninput="hesapla()"></div>
                <div class="form-group"><label>Alt İsk. 3</label><input type="number" id="isk_alt3" value="0" step="0.01" oninput="hesapla()"></div>
            </div></div>
            <div class="total-box">
                <div class="total-row"><span>Brüt Toplam</span> <span id="t_brut">0,00 TL</span></div>
                <div class="total-row"><span>Toplam İskonto</span> <span id="t_iskonto" style="color:var(--danger);">0,00 TL</span></div>
                <div class="total-row"><span>Ara Toplam</span> <span id="t_ara">0,00 TL</span></div>
                <div class="total-row"><span>KDV Toplamı</span> <span id="t_kdv">0,00 TL</span></div>
                <div class="total-row main"><span>GENEL TOPLAM</span> <span class="amount" id="t_genel">0,00 TL</span></div>
                <button type="submit" class="btn btn-success" style="width:100%; justify-content:center; padding:15px; margin-top:20px; font-size:16px;"><i class="fas fa-save"></i> Faturayı Kaydet</button>
            </div>
        </div>
    </div>
    </form>
    <div id="cariModal" class="modal"><div class="modal-content"><div class="modal-header"><h3><i class="fas fa-search"></i> Cari Hesap Ara</h3><span class="close" onclick="closeCariModal()">&times;</span></div><div class="modal-body"><input type="text" id="cariAramaKutusu" onkeyup="cariAra()" placeholder="Cari kodu veya adı yazın..." style="margin-bottom:15px;"><div class="table-responsive" style="max-height:400px;"><table><thead><tr><th>Kod</th><th>Ünvan</th><th>İskonto</th></tr></thead><tbody id="cariListesi"></tbody></table></div></div></div></div>
    <div id="stokModal" class="modal"><div class="modal-content"><div class="modal-header"><h3><i class="fas fa-search"></i> Stok / Ürün Ara</h3><span class="close" onclick="closeStokModal()">&times;</span></div><div class="modal-body"><input type="text" id="stokAramaKutusu" onkeyup="stokAra()" placeholder="Stok kodu veya adı yazın..." style="margin-bottom:15px;"><div class="table-responsive" style="max-height:400px;"><table><thead><tr><th>Kod</th><th>Ürün Adı</th><th>Fiyat</th><th>Stok</th></tr></thead><tbody id="stokListesi"></tbody></table></div></div></div></div>
    <script>
    const urunler = {urun_json}; const cariler = {cari_json}; let siraNo = 1;
    function hesaplaVade() {{ const tarihInput = document.getElementById('f_tarih').value; const gun = parseInt(document.getElementById('vade_gun').value) || 0; if(tarihInput) {{ const d = new Date(tarihInput); d.setDate(d.getDate() + gun); document.getElementById('vade_tarihi').value = d.toISOString().split('T')[0]; }} }}
    function openCariModal() {{ document.getElementById('cariModal').style.display = 'block'; cariAra(); }}
    function closeCariModal() {{ document.getElementById('cariModal').style.display = 'none'; }}
    function cariAra() {{ const q = document.getElementById('cariAramaKutusu').value.toLowerCase(); const tbody = document.getElementById('cariListesi'); tbody.innerHTML = ''; cariler.filter(c => c.kod.toLowerCase().includes(q) || c.ad.toLowerCase().includes(q)).forEach(c => {{ const tr = document.createElement('tr'); tr.onclick = () => secCari(c.id, c.kod, c.ad, c.iskonto); tr.innerHTML = `<td><b>${{c.kod}}</b></td><td>${{c.ad}}</td><td>%${{c.iskonto}}</td>`; tbody.appendChild(tr); }}); }}
    function secCari(id, kod, ad, iskonto) {{ document.getElementById('cari_id_gizli').value = id; document.getElementById('cari_adi_goster').value = kod + ' - ' + ad; if(iskonto > 0) {{ const brut = document.getElementById('t_brut').innerText.replace(' TL', '').replace('\\.', '').replace(',', '.'); if(parseFloat(brut) > 0) document.getElementById('isk_alt1').value = (parseFloat(brut) * (iskonto / 100)).toFixed(2); }} closeCariModal(); hesapla(); }}
    function openStokModal() {{ document.getElementById('stokModal').style.display = 'block'; stokAra(); }}
    function closeStokModal() {{ document.getElementById('stokModal').style.display = 'none'; }}
    function stokAra() {{ const q = document.getElementById('stokAramaKutusu').value.toLowerCase(); const tbody = document.getElementById('stokListesi'); tbody.innerHTML = ''; urunler.filter(u => u.kod.toLowerCase().includes(q) || u.ad.toLowerCase().includes(q)).forEach(u => {{ const tr = document.createElement('tr'); tr.onclick = () => ekleSatir(u.id, u.kod, u.ad, u.fiyat, u.stok); tr.innerHTML = `<td><b>${{u.kod}}</b></td><td>${{u.ad}}</td><td>${{u.fiyat.toFixed(2)}} TL</td><td>${{u.stok}}</td>`; tbody.appendChild(tr); }}); }}
    function ekleSatir(id, kod, ad, fiyat, stok) {{ const tbody = document.getElementById('fatura_satirlari'); const tr = document.createElement('tr'); tr.innerHTML = `<td style="text-align:center; font-weight:bold; color:var(--primary);">${{siraNo++}}</td><td><b>${{kod}}</b> - ${{ad}}<input type="hidden" name="urun_id" value="${{id}}"><div style="font-size:11px; color:var(--gray); margin-top:3px;">Kalan Stok: ${{stok}}</div></td><td><input type="number" name="miktar" value="1" min="0.01" step="0.01" oninput="hesapla()" required style="padding:6px;"></td><td><input type="number" name="birim_fiyat" value="${{fiyat}}" min="0" step="0.01" oninput="hesapla()" required style="padding:6px;"></td><td><input type="number" name="kdv" value="20" min="0" max="100" step="0.01" oninput="hesapla()" required style="padding:6px;"></td><td style="text-align:right; font-weight:600; color:var(--dark); vertical-align:middle;" class="satir_toplam">0,00 TL</td><td style="text-align:center;"><button type="button" onclick="this.closest('tr').remove(); hesapla();" class="btn btn-danger btn-sm" style="padding:6px;"><i class="fas fa-times"></i></button></td>`; tbody.appendChild(tr); closeStokModal(); hesapla(); }}
    function hesapla() {{ let brutToplam = 0; let kdvToplam = 0; const satirlar = document.querySelectorAll('#fatura_satirlari tr'); satirlar.forEach(tr => {{ const mik = parseFloat(tr.querySelector('input[name="miktar"]').value) || 0; const fiy = parseFloat(tr.querySelector('input[name="birim_fiyat"]').value) || 0; const kdvOrani = parseFloat(tr.querySelector('input[name="kdv"]').value) || 0; const sToplam = mik * fiy; const sKdv = sToplam * (kdvOrani/100); tr.querySelector('.satir_toplam').innerText = (sToplam + sKdv).toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}}) + ' TL'; brutToplam += sToplam; kdvToplam += sKdv; }}); const iskSatir = parseFloat(document.getElementById('isk_satir').value) || 0; const iskAlt1 = parseFloat(document.getElementById('isk_alt1').value) || 0; const iskAlt2 = parseFloat(document.getElementById('isk_alt2').value) || 0; const iskAlt3 = parseFloat(document.getElementById('isk_alt3').value) || 0; const toplamIskonto = iskSatir + iskAlt1 + iskAlt2 + iskAlt3; const araToplam = Math.max(0, brutToplam - toplamIskonto); let yeniKdvToplam = 0; if(brutToplam > 0) yeniKdvToplam = kdvToplam * (araToplam / brutToplam); const genelToplam = araToplam + yeniKdvToplam; document.getElementById('t_brut').innerText = brutToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}}) + ' TL'; document.getElementById('t_iskonto').innerText = toplamIskonto.toLocaleString('tr-TR', {{minimumFractionDigits:2}}) + ' TL'; document.getElementById('t_ara').innerText = araToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}}) + ' TL'; document.getElementById('t_kdv').innerText = yeniKdvToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}}) + ' TL'; document.getElementById('t_genel').innerText = genelToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}}) + ' TL'; }}
    </script>"""
    return page(html)

@app.route('/fatura/<int:fid>')
@login_required
def fatura_detay(fid):
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad, c.kod as cari_kod FROM faturalar f JOIN cariler c ON c.id=f.cari_id WHERE f.id=%s",(fid,)); f = c.fetchone()
    c.execute("SELECT k.*, u.kod as ukod, u.ad as uad FROM fatura_kalemleri k JOIN urunler u ON u.id=k.urun_id WHERE k.fatura_id=%s",(fid,)); kalemler = c.fetchall()
    c.close(); conn.close()
    if not f: return page("<div class='card'>Fatura bulunamadı.</div>")
    trs = "".join(f"<tr><td><b>{k['ukod']}</b></td><td>{k['uad']}</td><td>{k['miktar']}</td><td>{k['birim_fiyat']:.2f} TL</td><td>%{k['kdv_orani']}</td><td style='font-weight:bold; color:var(--primary);'>{(k['miktar']*k['birim_fiyat']*(1+k['kdv_orani']/100)):.2f} TL</td></tr>" for k in kalemler)
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-file-invoice"></i> Fatura Detayı: {f['no']}</h2><div style="display:flex; gap:10px;"><button onclick='window.print()' class="btn btn-outline"><i class="fas fa-print"></i> Yazdır</button><a href='/faturalar' class="btn btn-primary"><i class="fas fa-arrow-left"></i> Geri Dön</a></div></div>
    <div class="card"><div style="display:grid; grid-template-columns: 1fr 1fr 1fr 1fr; gap:20px;">
        <div><label>Cari Hesap</label><div style="font-weight:600; font-size:16px;">{f['cari_kod']} - {f['cari_ad']}</div></div>
        <div><label>Tarih / Tip</label><div style="font-weight:600;">{f['tarih']} <span style="color:var(--gray);">({f['tip'].upper()})</span></div></div>
        <div><label>Vade Tarihi</label><div style="font-weight:600;">{f['vade_tarihi'] if f['vade_tarihi'] else '-'}</div></div>
        <div><label>Genel Toplam</label><div style="font-weight:700; font-size:24px; color:var(--success);">{f['toplam']:,.2f} TL</div></div>
    </div></div>
    <div class="card" style="padding:0; overflow:hidden;"><div class="table-responsive"><table><tr><th>Kod</th><th>Ürün / Hizmet</th><th>Miktar</th><th>Birim Fiyat</th><th>KDV</th><th>Satır Toplamı</th></tr>{trs}</table></div></div>""")

# --- KASA, TAHSİLAT, ÖDEME ---
@app.route('/kasa', methods=['GET','POST'])
@login_required
def kasa():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        tip = request.form['tip']
        try:
            if tip == 'kasa': c.execute("INSERT INTO kasa(ad,bakiye) VALUES (%s,%s)", (request.form['ad'], float(request.form.get('bakiye',0))))
            else: c.execute("INSERT INTO banka(ad,iban,bakiye) VALUES (%s,%s,%s)", (request.form['ad'], request.form.get('iban',''), float(request.form.get('bakiye',0))))
            conn.commit()
        except Exception as e:
            conn.close(); return page(f"<div class='card' style='color:red;'>Hata: {e} <a href='/kasa'>Geri</a></div>")
        c.close(); conn.close(); return redirect('/kasa')
    c.execute("SELECT * FROM kasa ORDER BY ad"); kasalar = c.fetchall()
    c.execute("SELECT * FROM banka ORDER BY ad"); bankalar = c.fetchall()
    c.close(); conn.close()
    k_tr = "".join(f"<tr><td><b>{k['ad']}</b></td><td style='font-weight:bold; color:var(--success);'>{k['bakiye']:,.2f} TL</td></tr>" for k in kasalar)
    b_tr = "".join(f"<tr><td><b>{b['ad']}</b></td><td>{b['iban'] or '-'}</td><td style='font-weight:bold; color:var(--success);'>{b['bakiye']:,.2f} TL</td></tr>" for b in bankalar)
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-wallet"></i> Kasa / Banka Tanımları</h2></div>
    <div class="card">
        <h3 class="card-title" style="margin-bottom:15px;">Yeni Hesap Ekle</h3>
        <form method="post">
            <div style="display:grid; grid-template-columns: 1fr 2fr 2fr 1fr; gap:15px;">
                <div class="form-group"><label>Hesap Tipi</label><select name="tip"><option value="kasa">Nakit Kasa</option><option value="banka">Banka Hesabı</option></select></div>
                <div class="form-group"><label>Hesap Adı</label><input name="ad" placeholder="Örn: Merkez Kasa / Ziraat" required></div>
                <div class="form-group"><label>IBAN (Banka için)</label><input name="iban"></div>
                <div class="form-group"><label>Açılış Bakiyesi</label><input name="bakiye" type="number" step="0.01" value="0"></div>
            </div>
            <button type="submit" class="btn btn-success"><i class="fas fa-plus"></i> Hesap Ekle</button>
        </form>
    </div>
    <div style="display:grid; grid-template-columns: 1fr 1fr; gap:20px;">
        <div class="card" style="padding:0; overflow:hidden;"><div style="padding:15px; background:#f8f9fa; font-weight:600; border-bottom:1px solid var(--border);">Nakit Kasalar</div><table><tr><th>Kasa Adı</th><th>Bakiye</th></tr>{k_tr}</table></div>
        <div class="card" style="padding:0; overflow:hidden;"><div style="padding:15px; background:#f8f9fa; font-weight:600; border-bottom:1px solid var(--border);">Banka Hesapları</div><table><tr><th>Banka Adı</th><th>IBAN</th><th>Bakiye</th></tr>{b_tr}</table></div>
    </div>""")

@app.route('/tahsilat', methods=['GET','POST'])
@login_required
def tahsilat():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        kasa_id = request.form.get('kasa_id') or None; banka_id = request.form.get('banka_id') or None
        if (kasa_id and banka_id) or (not kasa_id and not banka_id): c.close(); conn.close(); return page("<div class='card' style='color:red;'>Kasa VEYA banka seçilmeli. <a href='/tahsilat'>Geri</a></div>")
        tutar = float(request.form['tutar'])
        if tutar <= 0: c.close(); conn.close(); return page("<div class='card' style='color:red;'>Tutar 0'dan büyük olmalı. <a href='/tahsilat'>Geri</a></div>")
        c.execute("INSERT INTO tahsilat(cari_id,tarih,tutar,tip,kasa_id,banka_id,aciklama) VALUES (%s,%s,%s,%s,%s,%s,%s)", (request.form['cari_id'], request.form['tarih'], tutar, request.form['tip'], kasa_id, banka_id, request.form.get('aciklama','')))
        if kasa_id: c.execute("UPDATE kasa SET bakiye=bakiye+%s WHERE id=%s",(tutar,kasa_id))
        if banka_id: c.execute("UPDATE banka SET bakiye=bakiye+%s WHERE id=%s",(tutar,banka_id))
        conn.commit(); c.close(); conn.close(); return redirect('/tahsilat')
    c.execute("SELECT t.*, c.ad as cari_ad, k.ad as kasa_ad, b.ad as banka_ad FROM tahsilat t JOIN cariler c ON c.id=t.cari_id LEFT JOIN kasa k ON k.id=t.kasa_id LEFT JOIN banka b ON b.id=t.banka_id ORDER BY t.id DESC"); rows = c.fetchall()
    c.execute("SELECT * FROM cariler WHERE tip='musteri' ORDER BY kod"); musteriler = c.fetchall()
    c.execute("SELECT * FROM kasa ORDER BY ad"); kasalar = c.fetchall()
    c.execute("SELECT * FROM banka ORDER BY ad"); bankalar = c.fetchall(); c.close(); conn.close()
    m_opts = "".join(f"<option value='{m['id']}'>{m['kod']} - {m['ad']}</option>" for m in musteriler)
    k_opts = "".join(f"<option value='{k['id']}'>{k['ad']}</option>" for k in kasalar)
    b_opts = "".join(f"<option value='{b['id']}'>{b['ad']}</option>" for b in bankalar)
    trs = "".join(f"<tr><td>{r['tarih']}</td><td><b>{r['cari_ad']}</b></td><td style='color:var(--success);font-weight:bold;'>{r['tutar']:,.2f} TL</td><td>{r['tip'].upper()}</td><td>{r['kasa_ad'] or r['banka_ad']}</td></tr>" for r in rows)
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-hand-holding-usd"></i> Tahsilat İşlemleri (Gelen Para)</h2></div>
    <div class="card">
        <h3 class="card-title" style="margin-bottom:15px;">Yeni Tahsilat Ekle</h3>
        <form method="post">
            <div style="display:grid; grid-template-columns: 2fr 1fr 1fr 1fr; gap:15px;">
                <div class="form-group"><label>Müşteri</label><select name="cari_id" required>{m_opts}</select></div>
                <div class="form-group"><label>Tarih</label><input type="date" name="tarih" value="{date.today().isoformat()}" required></div>
                <div class="form-group"><label>Tutar</label><input name="tutar" type="number" step="0.01" required></div>
                <div class="form-group"><label>Ödeme Şekli</label><select name="tip"><option value="nakit">Nakit</option><option value="havale">Havale/EFT</option><option value="cek">Çek</option></select></div>
            </div>
            <div style="display:grid; grid-template-columns: 1fr 1fr 2fr; gap:15px;">
                <div class="form-group"><label>Kasa (Nakit için)</label><select name="kasa_id"><option value="">-</option>{k_opts}</select></div>
                <div class="form-group"><label>Banka (Havale için)</label><select name="banka_id"><option value="">-</option>{b_opts}</select></div>
                <div class="form-group"><label>Açıklama</label><input name="aciklama"></div>
            </div>
            <button type="submit" class="btn btn-success"><i class="fas fa-check"></i> Tahsilatı Kaydet</button>
        </form>
    </div>
    <div class="card" style="padding:0; overflow:hidden;"><div class="table-responsive"><table><tr><th>Tarih</th><th>Müşteri</th><th>Tutar</th><th>Tip</th><th>Hesap</th></tr>{trs}</table></div></div>""")

@app.route('/odeme', methods=['GET','POST'])
@login_required
def odeme():
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        kasa_id = request.form.get('kasa_id') or None; banka_id = request.form.get('banka_id') or None
        if (kasa_id and banka_id) or (not kasa_id and not banka_id): c.close(); conn.close(); return page("<div class='card' style='color:red;'>Kasa VEYA banka seçilmeli. <a href='/odeme'>Geri</a></div>")
        tutar = float(request.form['tutar'])
        if tutar <= 0: c.close(); conn.close(); return page("<div class='card' style='color:red;'>Tutar 0'dan büyük olmalı. <a href='/odeme'>Geri</a></div>")
        uyari = ""
        if kasa_id:
            c.execute("SELECT bakiye FROM kasa WHERE id=%s",(kasa_id,)); kb = c.fetchone()['bakiye']
            if kb < tutar: uyari = f"<div class='card' style='color:red;'>Uyarı: Kasa bakiyesi yetersiz (Mevcut: {kb:.2f}). Yine de kaydedildi.</div>"
            c.execute("UPDATE kasa SET bakiye=bakiye-%s WHERE id=%s",(tutar,kasa_id))
        if banka_id:
            c.execute("SELECT bakiye FROM banka WHERE id=%s",(banka_id,)); bb = c.fetchone()['bakiye']
            if bb < tutar: uyari = f"<div class='card' style='color:red;'>Uyarı: Banka bakiyesi yetersiz (Mevcut: {bb:.2f}). Yine de kaydedildi.</div>"
            c.execute("UPDATE banka SET bakiye=bakiye-%s WHERE id=%s",(tutar,banka_id))
        c.execute("INSERT INTO odeme(cari_id,tarih,tutar,tip,kasa_id,banka_id,aciklama) VALUES (%s,%s,%s,%s,%s,%s,%s)", (request.form['cari_id'], request.form['tarih'], tutar, request.form['tip'], kasa_id, banka_id, request.form.get('aciklama','')))
        conn.commit(); c.close(); conn.close()
        if uyari: return page(uyari + "<div class='card'><a href='/odeme'>Geri Dön</a></div>")
        return redirect('/odeme')
    c.execute("SELECT o.*, c.ad as cari_ad, k.ad as kasa_ad, b.ad as banka_ad FROM odeme o JOIN cariler c ON c.id=o.cari_id LEFT JOIN kasa k ON k.id=o.kasa_id LEFT JOIN banka b ON b.id=o.banka_id ORDER BY o.id DESC"); rows = c.fetchall()
    c.execute("SELECT * FROM cariler WHERE tip='tedarikci' ORDER BY kod"); tedarikciler = c.fetchall()
    c.execute("SELECT * FROM kasa ORDER BY ad"); kasalar = c.fetchall()
    c.execute("SELECT * FROM banka ORDER BY ad"); bankalar = c.fetchall(); c.close(); conn.close()
    t_opts = "".join(f"<option value='{t['id']}'>{t['kod']} - {t['ad']}</option>" for t in tedarikciler)
    k_opts = "".join(f"<option value='{k['id']}'>{k['ad']}</option>" for k in kasalar)
    b_opts = "".join(f"<option value='{b['id']}'>{b['ad']}</option>" for b in bankalar)
    trs = "".join(f"<tr><td>{r['tarih']}</td><td><b>{r['cari_ad']}</b></td><td style='color:var(--danger);font-weight:bold;'>{r['tutar']:,.2f} TL</td><td>{r['tip'].upper()}</td><td>{r['kasa_ad'] or r['banka_ad']}</td></tr>" for r in rows)
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-money-bill-wave"></i> Ödeme İşlemleri (Giden Para)</h2></div>
    <div class="card">
        <h3 class="card-title" style="margin-bottom:15px;">Yeni Ödeme Ekle</h3>
        <form method="post">
            <div style="display:grid; grid-template-columns: 2fr 1fr 1fr 1fr; gap:15px;">
                <div class="form-group"><label>Tedarikçi</label><select name="cari_id" required>{t_opts}</select></div>
                <div class="form-group"><label>Tarih</label><input type="date" name="tarih" value="{date.today().isoformat()}" required></div>
                <div class="form-group"><label>Tutar</label><input name="tutar" type="number" step="0.01" required></div>
                <div class="form-group"><label>Ödeme Şekli</label><select name="tip"><option value="nakit">Nakit</option><option value="havale">Havale/EFT</option><option value="cek">Çek</option></select></div>
            </div>
            <div style="display:grid; grid-template-columns: 1fr 1fr 2fr; gap:15px;">
                <div class="form-group"><label>Kasa</label><select name="kasa_id"><option value="">-</option>{k_opts}</select></div>
                <div class="form-group"><label>Banka</label><select name="banka_id"><option value="">-</option>{b_opts}</select></div>
                <div class="form-group"><label>Açıklama</label><input name="aciklama"></div>
            </div>
            <button type="submit" class="btn btn-danger"><i class="fas fa-check"></i> Ödemeyi Kaydet</button>
        </form>
    </div>
    <div class="card" style="padding:0; overflow:hidden;"><div class="table-responsive"><table><tr><th>Tarih</th><th>Tedarikçi</th><th>Tutar</th><th>Tip</th><th>Hesap</th></tr>{trs}</table></div></div>""")

@app.route('/cari/ekstre/<int:cid>')
@login_required
def cari_ekstre(cid):
    if session.get('rol') != 'admin': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM cariler WHERE id=%s",(cid,)); cari = c.fetchone()
    if not cari: c.close(); conn.close(); return page("<div class='card'>Cari bulunamadı.</div>")
    
    hareketler = []
    c.execute("SELECT * FROM faturalar WHERE cari_id=%s AND tip='satis'",(cid,))
    for f in c.fetchall(): hareketler.append((f['tarih'], 'Satış Faturası', f['no'], f['vade_tarihi'] or '-', f['toplam'], 0, f['id']))
    c.execute("SELECT * FROM faturalar WHERE cari_id=%s AND tip='alis'",(cid,))
    for f in c.fetchall(): hareketler.append((f['tarih'], 'Alış Faturası', f['no'], f['vade_tarihi'] or '-', 0, f['toplam'], f['id']))
    c.execute("SELECT * FROM tahsilat WHERE cari_id=%s",(cid,))
    for t in c.fetchall(): hareketler.append((t['tarih'], 'Tahsilat', t['aciklama'] or '-', t['tarih'], 0, t['tutar'], None))
    c.execute("SELECT * FROM odeme WHERE cari_id=%s",(cid,))
    for o in c.fetchall(): hareketler.append((o['tarih'], 'Ödeme', o['aciklama'] or '-', o['tarih'], o['tutar'], 0, None))
    
    c.close(); conn.close()
    hareketler.sort(key=lambda x: x[0])
    
    trs = ""; tb = 0; ta = 0; bakiye = 0
    for h in hareketler:
        tb += h[4]; ta += h[5]; bakiye += (h[4] - h[5])
        detay_btn = f"<a href='/fatura/{h[6]}' class='btn btn-outline btn-sm'><i class='fas fa-eye'></i> Detay</a>" if h[6] else ""
        trs += f"<tr><td>{h[0]}</td><td>{h[1]}</td><td>{h[2]}</td><td>{h[3]}</td><td style='color:var(--danger); font-weight:600;'>{h[4]:,.2f} TL</td><td style='color:var(--success); font-weight:600;'>{h[5]:,.2f} TL</td><td style='font-weight:bold;'>{bakiye:,.2f} TL</td><td>{detay_btn}</td></tr>"
        
    durum = f"<span class='badge badge-success'>Alacaklıyız: {bakiye:,.2f} TL</span>" if bakiye >= 0 else f"<span class='badge badge-danger'>Borçluyuz: {abs(bakiye):,.2f} TL</span>"
    
    return page(f"""
    <div class="card-header">
        <h2 class="card-title"><i class="fas fa-file-alt"></i> Cari Ekstre: {cari['kod']} - {cari['ad']}</h2>
        <a href="/cariler" class="btn btn-outline"><i class="fas fa-arrow-left"></i> Geri Dön</a>
    </div>
    <div class="card" style="display:flex; justify-content:space-between; align-items:center; background:#f8f9fa;">
        <div><label>Tip</label><div style="font-weight:600;">{cari['tip'].upper()}</div></div>
        <div><label>Telefon</label><div style="font-weight:600;">{cari['telefon'] or '-'}</div></div>
        <div><label>Genel Bakiye Durumu</label><div style="font-size:20px; font-weight:bold;">{durum}</div></div>
    </div>
    <div class="card" style="padding:0; overflow:hidden;">
        <div class="table-responsive">
            <table><tr><th>Tarih</th><th>Hareket Türü</th><th>Belge / Açıklama</th><th>Vade Tarihi</th><th>Borç</th><th>Alacak</th><th>Bakiye</th><th>İşlem</th></tr>{trs}
            <tr style="background:#f8f9fa; font-weight:bold; font-size:16px;"><td colspan="4" style="text-align:right;">TOPLAMLAR</td><td style="color:var(--danger);">{tb:,.2f} TL</td><td style="color:var(--success);">{ta:,.2f} TL</td><td>{bakiye:,.2f} TL</td><td></td></tr></table>
        </div>
    </div>""")

# ==================== BAYİ (B2B) EKRANLARI ====================

@app.route('/bayi')
@login_required
def bayi_index():
    if session.get('rol') != 'bayi': return redirect('/cikis')
    cari_id = session.get('cari_id')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM cariler WHERE id=%s", (cari_id,)); cari = c.fetchone()
    c.execute("SELECT COUNT(*) FROM siparisler WHERE cari_id=%s", (cari_id,)); siparis_say = c.fetchone()[0]
    c.close(); conn.close()
    return page(f"""
    <h2 style="margin-top:0; color:var(--dark);">Hoş Geldiniz, {cari['ad']} 👋</h2>
    <div class="dashboard-grid">
        <div class="stat-card"><div class="stat-icon" style="background: #4361ee;"><i class="fas fa-shopping-bag"></i></div><div class="stat-info"><h3>{siparis_say}</h3><p>Siparişlerim</p></div></div>
        <div class="stat-card"><div class="stat-icon" style="background: #2ec4b6;"><i class="fas fa-percent"></i></div><div class="stat-info"><h3>%{cari['iskonto_orani']}</h3><p>Özel İskontom</p></div></div>
    </div>
    <div style="margin-top:40px;">
        <div style="display:flex; gap:15px; flex-wrap:wrap;">
            <a href="/bayi/katalog" class="btn btn-primary"><i class="fas fa-shopping-cart"></i> Yeni Sipariş Ver</a>
            <a href="/bayi/ekstre" class="btn btn-success"><i class="fas fa-file-invoice"></i> Ekstremi Gör</a>
        </div>
    </div>""")

@app.route('/bayi/katalog')
@login_required
def bayi_katalog():
    if session.get('rol') != 'bayi': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM urunler WHERE stok > 0 ORDER BY kod"); urunler = c.fetchall()
    c.execute("SELECT iskonto_orani FROM cariler WHERE id=%s", (session.get('cari_id'),)); iskonto = c.fetchone()['iskonto_orani']
    c.close(); conn.close()
    
    return page(f"""
    <div class="card-header"><h2 class="card-title"><i class="fas fa-shopping-cart"></i> Sipariş Kataloğu</h2><span class="badge badge-success" style="font-size:14px;">İskontonuz: %{iskonto}</span></div>
    <div style="display:grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap:20px;">
    """ + "".join(f"""
        <div class="card" style="margin:0; padding:20px; display:flex; flex-direction:column; justify-content:space-between;">
            <div>
                <div style="font-size:12px; color:var(--gray); margin-bottom:5px;">{u['kod']}</div>
                <h3 style="margin:0 0 10px 0; font-size:16px;">{u['ad']}</h3>
                <div style="color:var(--gray); font-size:12px; text-decoration:line-through;">Liste: {u['satis_fiyat']:.2f} TL</div>
                <div style="font-size:20px; font-weight:700; color:var(--primary); margin-bottom:10px;">{u['satis_fiyat']*(1-iskonto/100):,.2f} TL</div>
                <div style="font-size:12px; color:var(--success);"><i class="fas fa-check-circle"></i> Stokta: {u['stok']}</div>
            </div>
            <button onclick="sepeteEkle({u['id']}, '{u['kod']}', '{u['ad']}', {u['satis_fiyat']*(1-iskonto/100)}, {u['stok']})" class="btn btn-primary btn-sm" style="width:100%; justify-content:center; margin-top:15px;"><i class="fas fa-plus"></i> Sepete Ekle</button>
        </div>
    """ for u in urunler) + """
    </div>

    <div style="position:fixed; bottom:30px; right:30px; z-index:1000;">
        <button onclick="openSepetModal()" class="btn btn-success" style="padding:15px 25px; border-radius:50px; font-size:16px; box-shadow:0 10px 20px rgba(46,196,182,0.4);">
            <i class="fas fa-shopping-basket"></i> Sepeti Onayla (<span id="sepetAdet">0</span>)
        </button>
    </div>

    <div id="sepetModal" class="modal"><div class="modal-content">
        <div class="modal-header"><h3><i class="fas fa-shopping-basket"></i> Sipariş Sepeti</h3><span class="close" onclick="closeSepetModal()">&times;</span></div>
        <div class="modal-body">
            <table id="sepetTablosu" style="margin-bottom:20px;"><thead><tr><th>Ürün</th><th>Miktar</th><th>Fiyat</th><th>Tutar</th><th>Sil</th></tr></thead><tbody id="sepetListesi"></tbody></table>
            <div style="text-align:right; font-size:24px; font-weight:700; color:var(--primary); margin-bottom:20px;">Toplam: <span id="sepetToplam">0,00 TL</span></div>
            <form method="post" action="/bayi/siparis_ver" id="siparisForm">
                <input type="hidden" name="sepet_json" id="sepet_json_gizli">
                <button type="submit" class="btn btn-success" style="width:100%; justify-content:center; padding:15px; font-size:16px;"><i class="fas fa-check"></i> Siparişi Tamamla</button>
            </form>
        </div>
    </div></div>

    <script>
    let sepet = [];
    function sepeteEkle(id, kod, ad, fiyat, stok) {
        const mevcut = sepet.find(x => x.id === id);
        if(mevcut) { if(mevcut.miktar < stok) { mevcut.miktar++; } else { alert('Stok limiti aşıldı!'); } }
        else { sepet.push({ id, kod, ad, fiyat, miktar: 1 }); }
        sepetiGuncelle();
    }
    function sepettenSil(id) { sepet = sepet.filter(x => x.id !== id); sepetiGuncelle(); }
    function sepetiGuncelle() {
        document.getElementById('sepetAdet').innerText = sepet.reduce((a,b) => a + b.miktar, 0);
        const tbody = document.getElementById('sepetListesi'); tbody.innerHTML = '';
        let toplam = 0;
        sepet.forEach(x => {
            const tutar = x.miktar * x.fiyat; toplam += tutar;
            const tr = document.createElement('tr');
            tr.innerHTML = `<td>${x.kod} - ${x.ad}</td><td><input type="number" value="${x.miktar}" min="1" onchange="miktarDegistir(${x.id}, this.value)" style="width:60px; padding:4px;"></td><td>${x.fiyat.toLocaleString('tr-TR')} TL</td><td style="font-weight:bold;">${tutar.toLocaleString('tr-TR')} TL</td><td><button type="button" onclick="sepettenSil(${x.id})" class="btn btn-danger btn-sm">X</button></td>`;
            tbody.appendChild(tr);
        });
        document.getElementById('sepetToplam').innerText = toplam.toLocaleString('tr-TR', {minimumFractionDigits:2}) + ' TL';
        document.getElementById('sepet_json_gizli').value = JSON.stringify(sepet);
    }
    function miktarDegistir(id, yeniMiktar) { const urun = sepet.find(x => x.id === id); if(urun) { urun.miktar = parseInt(yeniMiktar); sepetiGuncelle(); } }
    function openSepetModal() { document.getElementById('sepetModal').style.display = 'block'; }
    function closeSepetModal() { document.getElementById('sepetModal').style.display = 'none'; }
    </script>""")

@app.route('/bayi/siparis_ver', methods=['POST'])
@login_required
def bayi_siparis_ver():
    if session.get('rol') != 'bayi': return redirect('/cikis')
    sepet = json.loads(request.form.get('sepet_json', '[]'))
    if not sepet: return redirect('/bayi/katalog')
    conn = get_db(); c = conn.cursor()
    toplam = sum(x['miktar'] * x['fiyat'] for x in sepet)
    c.execute("INSERT INTO siparisler(cari_id, tarih, toplam) VALUES (%s, %s, %s) RETURNING id", (session.get('cari_id'), date.today().isoformat(), toplam))
    sid = c.fetchone()['id']
    for x in sepet:
        c.execute("INSERT INTO siparis_kalemleri(siparis_id, urun_id, miktar, birim_fiyat) VALUES (%s,%s,%s,%s)", (sid, x['id'], x['miktar'], x['fiyat']))
    conn.commit(); c.close(); conn.close()
    return redirect('/bayi/siparislerim')

@app.route('/bayi/siparislerim')
@login_required
def bayi_siparislerim():
    if session.get('rol') != 'bayi': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM siparisler WHERE cari_id=%s ORDER BY id DESC", (session.get('cari_id'),)); rows = c.fetchall()
    c.close(); conn.close()
    
    trs = ""
    for r in rows:
        renk = "warning" if r['durum']=='bekliyor' else ("info" if r['durum']=='faturalandi' else "success")
        trs += f"<tr><td><b>#{r['id']}</b></td><td>{r['tarih']}</td><td>{r['toplam']:,.2f} TL</td><td><span class='badge badge-{renk}'>{r['durum'].replace('_',' ').upper()}</span></td><td><a href='/bayi/siparis_detay/{r['id']}' class='btn btn-outline btn-sm'>Detay</a></td></tr>"
    return page(f"<div class='card-header'><h2 class='card-title'>Siparişlerim</h2><a href='/bayi/katalog' class='btn btn-primary'>Yeni Sipariş</a></div><div class='card'><table><tr><th>Sipariş No</th><th>Tarih</th><th>Toplam</th><th>Durum</th><th>İşlem</th></tr>{trs}</table></div>")

@app.route('/bayi/siparis_detay/<int:sid>')
@login_required
def bayi_siparis_detay(sid):
    if session.get('rol') != 'bayi': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM siparisler WHERE id=%s AND cari_id=%s", (sid, session.get('cari_id'))); siparis = c.fetchone()
    if not siparis: c.close(); conn.close(); return page("<div class='card'>Sipariş bulunamadı.</div>")
    c.execute("SELECT sk.*, u.kod as u_kod, u.ad as u_ad FROM siparis_kalemleri sk JOIN urunler u ON u.id=sk.urun_id WHERE sk.siparis_id=%s", (sid,)); kalemler = c.fetchall()
    c.close(); conn.close()
    trs = "".join(f"<tr><td>{k['u_kod']}</td><td>{k['u_ad']}</td><td>{k['miktar']}</td><td>{k['birim_fiyat']:,.2f} TL</td><td>{(k['miktar']*k['birim_fiyat']):,.2f} TL</td></tr>" for k in kalemler)
    renk = "warning" if siparis['durum']=='bekliyor' else ("info" if siparis['durum']=='faturalandi' else "success")
    return page(f"""
    <div class="card-header"><h2 class="card-title">Sipariş Detayı #{siparis['id']}</h2><a href="/bayi/siparislerim" class="btn btn-outline">Geri Dön</a></div>
    <div class="card">
        <div style="margin-bottom:20px;"><label>Durum</label><span class="badge badge-{renk}">{siparis['durum'].replace('_',' ').upper()}</span></div>
        <table><tr><th>Ürün Kodu</th><th>Ürün Adı</th><th>Miktar</th><th>Birim Fiyat</th><th>Toplam</th></tr>{trs}</table>
        <div style="text-align:right; font-size:20px; font-weight:bold; margin-top:20px;">Genel Toplam: {siparis['toplam']:,.2f} TL</div>
    </div>""")

@app.route('/bayi/ekstre')
@login_required
def bayi_ekstre():
    if session.get('rol') != 'bayi': return redirect('/cikis')
    cari_id = session.get('cari_id')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM cariler WHERE id=%s",(cari_id,)); cari = c.fetchone()
    hareketler = []
    c.execute("SELECT * FROM faturalar WHERE cari_id=%s AND tip='satis'",(cari_id,))
    for f in c.fetchall(): hareketler.append((f['tarih'], 'Satış Faturası', f['no'], f['vade_tarihi'] or '-', f['toplam'], 0, f['id']))
    c.execute("SELECT * FROM tahsilat WHERE cari_id=%s",(cari_id,))
    for t in c.fetchall(): hareketler.append((t['tarih'], 'Tahsilat', t['aciklama'] or '-', t['tarih'], 0, t['tutar'], None))
    c.close(); conn.close()
    hareketler.sort(key=lambda x: x[0])
    trs = ""; tb = 0; ta = 0; bakiye = 0
    for h in hareketler:
        tb += h[4]; ta += h[5]; bakiye += (h[4] - h[5])
        fatura_link = f"<a href='/bayi/fatura_detay/{h[6]}' class='btn btn-outline btn-sm'>Gör</a>" if h[6] else ""
        trs += f"<tr><td>{h[0]}</td><td>{h[1]}</td><td>{h[2]} {fatura_link}</td><td>{h[3]}</td><td style='color:var(--danger);'>{h[4]:,.2f} TL</td><td style='color:var(--success);'>{h[5]:,.2f} TL</td><td style='font-weight:bold;'>{bakiye:,.2f} TL</td></tr>"
    
    durum = f"<span class='badge badge-danger'>Borç: {bakiye:,.2f} TL</span>" if bakiye >= 0 else f"<span class='badge badge-success'>Alacak: {abs(bakiye):,.2f} TL</span>"
    return page(f"<div class='card-header'><h2 class='card-title'>Hesap Ekstrem</h2><div style='font-size:20px; font-weight:bold;'>{durum}</div></div><div class='card'><table><tr><th>Tarih</th><th>Hareket</th><th>Belge</th><th>Vade Tarihi</th><th>Borç</th><th>Alacak</th><th>Bakiye</th></tr>{trs}</table></div>")

@app.route('/bayi/fatura_detay/<int:fid>')
@login_required
def bayi_fatura_detay(fid):
    if session.get('rol') != 'bayi': return redirect('/cikis')
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, cr.ad as cari_ad FROM faturalar f JOIN cariler cr ON cr.id=f.cari_id WHERE f.id=%s AND f.cari_id=%s", (fid, session.get('cari_id'))); f = c.fetchone()
    if not f: c.close(); conn.close(); return page("<div class='card'>Fatura bulunamadı.</div>")
    c.execute("SELECT k.*, u.kod as ukod, u.ad as uad FROM fatura_kalemleri k JOIN urunler u ON u.id=k.urun_id WHERE k.fatura_id=%s",(fid,)); kalemler = c.fetchall()
    c.close(); conn.close()
    trs = "".join(f"<tr><td><b>{k['ukod']}</b></td><td>{k['uad']}</td><td>{k['miktar']}</td><td>{k['birim_fiyat']:.2f} TL</td><td>%{k['kdv_orani']}</td><td style='font-weight:bold;'>{(k['miktar']*k['birim_fiyat']*(1+k['kdv_orani']/100)):.2f} TL</td></tr>" for k in kalemler)
    return page(f"""
    <div class="card-header"><h2 class="card-title">Fatura Detayı: {f['no']}</h2><a href="/bayi/ekstre" class="btn btn-outline">Geri Dön</a></div>
    <div class="card">
        <div style="display:grid; grid-template-columns: 1fr 1fr 1fr 1fr; gap:20px; margin-bottom:20px;">
            <div><label>Cari</label><div style="font-weight:600;">{f['cari_ad']}</div></div>
            <div><label>Tarih</label><div style="font-weight:600;">{f['tarih']}</div></div>
            <div><label>Vade Tarihi</label><div style="font-weight:600;">{f['vade_tarihi'] if f['vade_tarihi'] else '-'}</div></div>
            <div><label>Toplam</label><div style="font-weight:700; font-size:24px; color:var(--success);">{f['toplam']:,.2f} TL</div></div>
        </div>
        <table><tr><th>Kod</th><th>Ürün / Hizmet</th><th>Miktar</th><th>Birim Fiyat</th><th>KDV</th><th>Satır Toplamı</th></tr>{trs}</table>
    </div>""")

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)
