import os
import psycopg2
from psycopg2.extras import DictCursor
from datetime import date, datetime, timedelta
from flask import Flask, request, redirect, render_template_string, session, url_for, jsonify
from functools import wraps
import json

app = Flask(__name__)
app.secret_key = 'asvera_gizli_anahtar_123'
DATABASE_URL = os.environ.get('DATABASE_URL')

KULLANICI_ADI = "admin"
SIFRE = "Asvera2026!"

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
    CREATE TABLE IF NOT EXISTS faturalar (id SERIAL PRIMARY KEY, no TEXT UNIQUE, tarih TEXT, cari_id INTEGER, tip TEXT, toplam REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS fatura_kalemleri (id SERIAL PRIMARY KEY, fatura_id INTEGER, urun_id INTEGER, miktar REAL, birim_fiyat REAL, kdv_orani REAL DEFAULT 20);
    CREATE TABLE IF NOT EXISTS kasa (id SERIAL PRIMARY KEY, ad TEXT UNIQUE, bakiye REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS banka (id SERIAL PRIMARY KEY, ad TEXT UNIQUE, iban TEXT, bakiye REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS tahsilat (id SERIAL PRIMARY KEY, cari_id INTEGER, tarih TEXT, tutar REAL, tip TEXT, kasa_id INTEGER, banka_id INTEGER, aciklama TEXT);
    CREATE TABLE IF NOT EXISTS odeme (id SERIAL PRIMARY KEY, cari_id INTEGER, tarih TEXT, tutar REAL, tip TEXT, kasa_id INTEGER, banka_id INTEGER, aciklama TEXT);
    ''')
    c.execute("INSERT INTO sirketler (ad) VALUES ('ASVERA TİCARET') ON CONFLICT (ad) DO NOTHING;")
    c.execute("SELECT id FROM sirketler WHERE ad='ASVERA TİCARET';")
    row = c.fetchone()
    if row:
        c.execute("INSERT INTO subeler (sirket_id, ad) VALUES (%s, 'MERKEZ') ON CONFLICT DO NOTHING;", (row['id'],))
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
<!-- Font ve İkonlar -->
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
<style>
:root {
    --primary: #4361ee; --primary-hover: #3a53d0;
    --success: #2ec4b6; --success-hover: #25a89c;
    --danger: #e71d36; --danger-hover: #c9152b;
    --dark: #1e1e24; --light: #f8f9fa; --gray: #6c757d;
    --border: #e9ecef; --card-shadow: 0 4px 20px rgba(0,0,0,0.05);
}
body { font-family: 'Inter', sans-serif; margin: 0; background: #f0f2f5; color: #333; display: flex; height: 100vh; overflow: hidden; }
a { text-decoration: none; color: var(--primary); }

/* Sidebar */
.sidebar { width: 250px; background: var(--dark); color: white; display: flex; flex-direction: column; transition: all 0.3s; }
.sidebar-brand { padding: 20px; font-size: 20px; font-weight: 700; color: white; border-bottom: 1px solid rgba(255,255,255,0.1); display: flex; align-items: center; gap: 10px; }
.sidebar-menu { flex: 1; padding: 20px 0; overflow-y: auto; }
.menu-item { padding: 12px 20px; display: flex; align-items: center; gap: 12px; color: #a0a0a0; font-weight: 500; transition: 0.2s; }
.menu-item:hover, .menu-item.active { background: rgba(255,255,255,0.05); color: white; border-left: 4px solid var(--primary); }
.menu-item i { width: 20px; text-align: center; }

/* Main Content */
.main-content { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
.topbar { background: white; padding: 15px 30px; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); box-shadow: 0 2px 10px rgba(0,0,0,0.02); }
.page-content { padding: 30px; overflow-y: auto; flex: 1; }

/* Kartlar */
.card { background: white; border-radius: 12px; padding: 25px; box-shadow: var(--card-shadow); margin-bottom: 25px; border: 1px solid var(--border); }
.card-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; padding-bottom: 15px; border-bottom: 1px solid var(--border); }
.card-title { font-size: 16px; font-weight: 600; color: var(--dark); display: flex; align-items: center; gap: 8px; }

/* Form Elemanları */
.form-group { margin-bottom: 15px; }
label { display: block; font-size: 12px; font-weight: 600; color: var(--gray); margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.5px; }
input, select, textarea { width: 100%; padding: 10px 14px; border: 1px solid var(--border); border-radius: 8px; font-family: inherit; font-size: 14px; transition: 0.2s; box-sizing: border-box; background: #fcfcfc; }
input:focus, select:focus { border-color: var(--primary); outline: none; box-shadow: 0 0 0 3px rgba(67,97,238,0.1); background: white; }
input[readonly] { background: #e9ecef; cursor: not-allowed; }

/* Butonlar */
.btn { padding: 10px 18px; border: none; border-radius: 8px; font-weight: 600; font-size: 14px; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; transition: 0.2s; font-family: inherit; }
.btn:hover { transform: translateY(-1px); box-shadow: 0 4px 10px rgba(0,0,0,0.15); }
.btn-primary { background: var(--primary); color: white; }
.btn-success { background: var(--success); color: white; }
.btn-danger { background: var(--danger); color: white; }
.btn-outline { background: transparent; border: 1px solid var(--primary); color: var(--primary); }
.btn-outline:hover { background: var(--primary); color: white; }
.btn-sm { padding: 6px 12px; font-size: 12px; }

/* Tablolar */
.table-responsive { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: 12px 15px; text-align: left; border-bottom: 1px solid var(--border); font-size: 14px; }
th { background: #f8f9fa; font-weight: 600; color: var(--gray); font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; }
tr:hover { background: #fcfcfc; }

/* Dashboard Grid */
.dashboard-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 20px; }
.stat-card { background: white; padding: 25px; border-radius: 12px; box-shadow: var(--card-shadow); display: flex; align-items: center; gap: 20px; border: 1px solid var(--border); }
.stat-icon { width: 60px; height: 60px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 24px; color: white; }
.stat-info h3 { margin: 0; font-size: 24px; color: var(--dark); }
.stat-info p { margin: 5px 0 0 0; color: var(--gray); font-size: 13px; font-weight: 500; }

/* Fatura Özel */
.fatura-layout { display: grid; grid-template-columns: 2fr 1fr; gap: 20px; align-items: start; }
.iskonto-panel { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.total-box { background: var(--dark); color: white; border-radius: 12px; padding: 25px; box-shadow: var(--card-shadow); }
.total-row { display: flex; justify-content: space-between; margin-bottom: 12px; font-size: 14px; color: #a0a0a0; }
.total-row.main { margin-top: 20px; padding-top: 20px; border-top: 1px solid rgba(255,255,255,0.1); color: white; font-size: 18px; font-weight: 700; }
.total-row.main span.amount { color: #2ec4b6; font-size: 28px; }

/* Modallar */
.modal { display: none; position: fixed; z-index: 1050; left: 0; top: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.5); backdrop-filter: blur(4px); }
.modal-content { background: white; margin: 5% auto; width: 80%; max-width: 800px; border-radius: 12px; box-shadow: 0 10px 40px rgba(0,0,0,0.2); overflow: hidden; animation: slideDown 0.3s ease; }
@keyframes slideDown { from { transform: translateY(-30px); opacity: 0; } to { transform: translateY(0); opacity: 1; } }
.modal-header { padding: 20px; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; align-items: center; }
.modal-header h3 { margin: 0; font-size: 18px; color: var(--dark); }
.modal-body { padding: 20px; max-height: 60vh; overflow-y: auto; }
.close { cursor: pointer; font-size: 24px; color: var(--gray); }

/* Responsive */
@media (max-width: 992px) { .fatura-layout { grid-template-columns: 1fr; } .sidebar { width: 70px; } .sidebar-brand span, .menu-item span { display: none; } .menu-item { justify-content: center; padding: 15px; } .menu-item i { margin: 0; font-size: 20px; } }
</style>
</head><body>

{% if session.get('logged_in') %}
<div class="sidebar">
    <div class="sidebar-brand"><i class="fas fa-cube text-primary"></i> <span>ASVERA ERP</span></div>
    <div class="sidebar-menu">
        <a href="/" class="menu-item {% if request.path == '/' %}active{% endif %}"><i class="fas fa-home"></i> <span>Ana Sayfa</span></a>
        <a href="/fatura/yeni" class="menu-item {% if request.path == '/fatura/yeni' %}active{% endif %}"><i class="fas fa-file-invoice"></i> <span>Yeni Fatura</span></a>
        <a href="/faturalar" class="menu-item {% if request.path == '/faturalar' %}active{% endif %}"><i class="fas fa-list"></i> <span>Fatura Listesi</span></a>
        <a href="/cariler" class="menu-item {% if request.path == '/cariler' %}active{% endif %}"><i class="fas fa-users"></i> <span>Cari Hesaplar</span></a>
        <a href="/urunler" class="menu-item {% if request.path == '/urunler' %}active{% endif %}"><i class="fas fa-box"></i> <span>Stok Kartları</span></a>
        <a href="/kasa" class="menu-item {% if request.path == '/kasa' %}active{% endif %}"><i class="fas fa-wallet"></i> <span>Kasa / Banka</span></a>
    </div>
</div>
<div class="main-content">
    <div class="topbar">
        <div style="font-weight: 600; color: var(--gray);"><i class="fas fa-building"></i> {{ session.get('sirket') }} / {{ session.get('sube') }} / Dönem: {{ session.get('donem') }}</div>
        <div style="display:flex; align-items:center; gap:20px;">
            <span style="font-weight:500;"><i class="fas fa-user-circle"></i> Yönetici</span>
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
        if request.form['kullanici'] == KULLANICI_ADI and request.form['sifre'] == SIFRE:
            session['logged_in'] = True
            session['sirket'] = request.form['sirket']
            session['sube'] = request.form['sube']
            session['donem'] = request.form['donem']
            return redirect('/')
        else:
            hata = "<div style='background:#ffe3e3; color:#e71d36; padding:10px; border-radius:8px; margin-bottom:15px; font-size:13px;'>Kullanıcı adı veya şifre hatalı!</div>"
    c.execute("SELECT * FROM sirketler"); sirketler = c.fetchall()
    c.execute("SELECT * FROM subeler"); subeler = c.fetchall()
    c.close(); conn.close()
    s_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in sirketler)
    sb_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in subeler)
    d_opts = "".join(f"<option value='{y}'>{y}</option>" for y in range(2023, 2031))
    
    return render_template_string(BASE, content=f"""
    <div style="min-height:100vh; display:flex; align-items:center; justify-content:center; background: linear-gradient(135deg, #1e1e24 0%, #4361ee 100%); width:100%; position:absolute; top:0; left:0;">
        <div style="background:white; padding:40px; border-radius:16px; width:100%; max-width:400px; box-shadow:0 20px 40px rgba(0,0,0,0.2);">
            <div style="text-align:center; margin-bottom:30px;">
                <i class="fas fa-cube" style="font-size:40px; color:var(--primary); margin-bottom:10px;"></i>
                <h2 style="margin:0; font-size:24px; color:var(--dark);">ASVERA ERP</h2>
                <p style="color:var(--gray); font-size:14px; margin-top:5px;">Sisteme giriş yapın</p>
            </div>
            {hata}
            <form method="post">
            <div class="form-group"><label>Şirket</label><select name="sirket">{s_opts}</select></div>
            <div class="form-group"><label>Şube</label><select name="sube">{sb_opts}</select></div>
            <div class="form-group"><label>Dönem</label><select name="donem">{d_opts}</select></div>
            <div class="form-group"><label>Kullanıcı Adı</label><input name="kullanici" value="admin" required></div>
            <div class="form-group"><label>Şifre</label><input type="password" name="sifre" required></div>
            <button type="submit" class="btn btn-primary" style="width:100%; justify-content:center; padding:12px; margin-top:10px;">Giriş Yap <i class="fas fa-arrow-right"></i></button>
            </form>
        </div>
    </div>""")

@app.route('/cikis')
def cikis():
    session.clear()
    return redirect('/login')

@app.route('/')
@login_required
def index():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM urunler"); urun = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM cariler"); cari = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='satis'"); satis = c.fetchone()[0]
    c.close(); conn.close()
    return page(f"""
    <h2 style="margin-top:0; color:var(--dark);">Hoş Geldiniz, Yönetici 👋</h2>
    <p style="color:var(--gray); margin-bottom:30px;">İşte işletmenizin bugünkü özeti.</p>
    
    <div class="dashboard-grid">
        <div class="stat-card">
            <div class="stat-icon" style="background: #4361ee;"><i class="fas fa-box"></i></div>
            <div class="stat-info"><h3>{urun}</h3><p>Kayıtlı Ürün</p></div>
        </div>
        <div class="stat-card">
            <div class="stat-icon" style="background: #2ec4b6;"><i class="fas fa-users"></i></div>
            <div class="stat-info"><h3>{cari}</h3><p>Kayıtlı Cari</p></div>
        </div>
        <div class="stat-card">
            <div class="stat-icon" style="background: #e71d36;"><i class="fas fa-chart-line"></i></div>
            <div class="stat-info"><h3>{satis:,.2f} TL</h3><p>Toplam Satış</p></div>
        </div>
    </div>
    
    <div style="margin-top:40px;">
        <h3 style="color:var(--dark); margin-bottom:15px;">Hızlı İşlemler</h3>
        <div style="display:flex; gap:15px; flex-wrap:wrap;">
            <a href="/fatura/yeni" class="btn btn-primary"><i class="fas fa-plus"></i> Yeni Fatura Kes</a>
            <a href="/cariler" class="btn btn-outline"><i class="fas fa-user-plus"></i> Cari Ekle</a>
            <a href="/urunler" class="btn btn-outline"><i class="fas fa-box-open"></i> Ürün Ekle</a>
        </div>
    </div>""")

# --- CARİLER ---
@app.route('/cariler', methods=['GET','POST'])
@login_required
def cariler():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        try:
            c.execute("INSERT INTO cariler(kod,ad,tip,iskonto_orani,telefon,email,adres) VALUES (%s,%s,%s,%s,%s,%s,%s)", (request.form['kod'], request.form['ad'], request.form['tip'], float(request.form['iskonto_orani'] or 0), request.form.get('telefon',''), request.form.get('email',''), request.form.get('adres','')))
            conn.commit()
        except Exception as e:
            conn.close(); return page(f"<div class='card' style='color:red;'>Hata: {e} <br><a href='/cariler'>Geri</a></div>")
        c.close(); conn.close(); return redirect('/cariler')
    
    c.execute("SELECT * FROM cariler ORDER BY kod"); rows = c.fetchall(); c.close(); conn.close()
    
    trs = "".join(f"<tr><td><b>{r['kod']}</b></td><td>{r['ad']}</td><td>{r['tip'].upper()}</td><td>%{r['iskonto_orani']}</td><td><a href='/cari/sil/{r['id']}' onclick=\"return confirm('Silmek istediğinize emin misiniz?');\" class='btn btn-danger btn-sm'><i class='fas fa-trash'></i> Sil</a></td></tr>" for r in rows)
    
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
    <div class="card" style="padding:0; overflow:hidden;">
        <div class="table-responsive">
            <table><tr><th>Kod</th><th>Ünvan</th><th>Tip</th><th>İskonto</th><th>İşlem</th></tr>{trs}</table>
        </div>
    </div>""")

@app.route('/cari/sil/<int:id>')
@login_required
def cari_sil(id):
    conn = get_db(); c = conn.cursor()
    try: c.execute("DELETE FROM cariler WHERE id=%s", (id,)); conn.commit()
    except: pass 
    c.close(); conn.close(); return redirect('/cariler')

# --- ÜRÜNLER ---
@app.route('/urunler', methods=['GET','POST'])
@login_required
def urunler():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        try:
            c.execute("INSERT INTO urunler(kod,ad,birim,alis_fiyat,satis_fiyat,stok) VALUES (%s,%s,%s,%s,%s,%s)", (request.form['kod'], request.form['ad'], request.form['birim'], float(request.form['alis_fiyat']), float(request.form['satis_fiyat']), float(request.form['stok'])))
            conn.commit()
        except Exception as e:
            conn.close(); return page(f"<div class='card' style='color:red;'>Hata: {e} <br><a href='/urunler'>Geri</a></div>")
        c.close(); conn.close(); return redirect('/urunler')
    
    c.execute("SELECT * FROM urunler ORDER BY kod"); rows = c.fetchall(); c.close(); conn.close()
    
    trs = "".join(f"<tr><td><b>{r['kod']}</b></td><td>{r['ad']}</td><td>{r['stok']} {r['birim']}</td><td>{r['satis_fiyat']:.2f} TL</td><td><a href='/urun/sil/{r['id']}' onclick=\"return confirm('Silmek istediğinize emin misiniz?');\" class='btn btn-danger btn-sm'><i class='fas fa-trash'></i> Sil</a></td></tr>" for r in rows)
    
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
    <div class="card" style="padding:0; overflow:hidden;">
        <div class="table-responsive">
            <table><tr><th>Kod</th><th>Ürün Adı</th><th>Stok</th><th>Satış Fiyatı</th><th>İşlem</th></tr>{trs}</table>
        </div>
    </div>""")

@app.route('/urun/sil/<int:id>')
@login_required
def urun_sil(id):
    conn = get_db(); c = conn.cursor()
    try: c.execute("DELETE FROM urunler WHERE id=%s", (id,)); conn.commit()
    except: pass
    c.close(); conn.close(); return redirect('/urunler')

# --- FATURA LİSTESİ ---
@app.route('/faturalar')
@login_required
def faturalar():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad FROM faturalar f JOIN cariler c ON c.id=f.cari_id ORDER BY f.id DESC"); rows = c.fetchall()
    c.close(); conn.close()
    trs = "".join(f"<tr><td><b>{r['no']}</b></td><td>{r['tarih']}</td><td><span class='badge' style='background:#e3f2fd;color:#4361ee;padding:4px 8px;border-radius:4px;font-size:11px;'>{r['tip'].upper()}</span></td><td>{r['cari_ad']}</td><td style='font-weight:bold; color:var(--success);'>{r['toplam']:,.2f} TL</td><td><a href='/fatura/{r['id']}' class='btn btn-outline btn-sm'><i class='fas fa-eye'></i> Detay</a></td></tr>" for r in rows)
    
    return page(f"""
    <div class="card-header">
        <h2 class="card-title"><i class="fas fa-list"></i> Fatura Listesi</h2>
        <a href="/fatura/yeni" class="btn btn-primary"><i class="fas fa-plus"></i> Yeni Fatura Kes</a>
    </div>
    <div class="card" style="padding:0; overflow:hidden;">
        <div class="table-responsive">
            <table><tr><th>Fatura No</th><th>Tarih</th><th>Tip</th><th>Cari Hesap</th><th>Toplam</th><th>İşlem</th></tr>{trs}</table>
        </div>
    </div>""")

# --- MODERN FATURA EKRANI (TÜM DETAYLAR İÇİNDE) ---
@app.route('/fatura/yeni', methods=['GET','POST'])
@login_required
def fatura_yeni():
    conn = get_db(); c = conn.cursor()
    
    if request.method == 'POST':
        tip = request.form['tip']; cari_id = int(request.form['cari_id']); tarih = request.form['tarih']
        urun_ids = request.form.getlist('urun_id'); miktarlar = request.form.getlist('miktar'); fiyatlar = request.form.getlist('birim_fiyat'); kdvs = request.form.getlist('kdv')
        
        if not urun_ids: c.close(); conn.close(); return page("<div class='card' style='color:red;'>Faturaya ürün eklemediniz. <a href='/fatura/yeni'>Geri Dön</a></div>")
        
        brut_toplam = 0; toplam_kdv = 0
        kalemler = []
        for i in range(len(urun_ids)):
            uid = int(urun_ids[i]); mik = float(miktarlar[i]); fiy = float(fiyatlar[i]); kdv_orani = float(kdvs[i])
            c.execute("SELECT * FROM urunler WHERE id=%s",(uid,)); u = c.fetchone()
            if not u: c.close(); conn.close(); return page(f"<div class='card' style='color:red;'>Ürün bulunamadı: {uid}</div>")
            if tip == 'satis' and mik > u['stok']: c.close(); conn.close(); return page(f"<div class='card' style='color:red;'><b>Yetersiz stok:</b> {u['kod']} (Mevcut: {u['stok']})<br><a href='/fatura/yeni'>Geri</a></div>")
            
            satir_tutar = mik * fiy
            brut_toplam += satir_tutar
            toplam_kdv += satir_tutar * (kdv_orani / 100)
            kalemler.append((uid, mik, fiy, kdv_orani))
            
        isk_satir = float(request.form.get('isk_satir', 0))
        isk_alt1 = float(request.form.get('isk_alt1', 0))
        isk_alt2 = float(request.form.get('isk_alt2', 0))
        isk_alt3 = float(request.form.get('isk_alt3', 0))
        toplam_iskonto = isk_satir + isk_alt1 + isk_alt2 + isk_alt3
        
        ara_toplam = max(0, brut_toplam - toplam_iskonto)
        if brut_toplam > 0: toplam_kdv = toplam_kdv * (ara_toplam / brut_toplam)
        genel_toplam = ara_toplam + toplam_kdv
        
        c.execute("SELECT COUNT(*)+1 FROM faturalar"); count = c.fetchone()[0]
        no = f"{tip.upper()[:3]}-{date.today().strftime('%Y%m%d')}-{count:04d}"
        
        c.execute("INSERT INTO faturalar(no,tarih,cari_id,tip,toplam) VALUES (%s,%s,%s,%s,%s) RETURNING id", (no, tarih, cari_id, tip, genel_toplam))
        fid = c.fetchone()['id']
        
        for uid, mik, fiy, kdv_orani in kalemler:
            c.execute("INSERT INTO fatura_kalemleri(fatura_id,urun_id,miktar,birim_fiyat,kdv_orani) VALUES (%s,%s,%s,%s,%s)", (fid, uid, mik, fiy, kdv_orani))
            if tip == 'satis': c.execute("UPDATE urunler SET stok=stok-%s WHERE id=%s",(mik,uid))
            else: c.execute("UPDATE urunler SET stok=stok+%s WHERE id=%s",(mik,uid))
        conn.commit(); c.close(); conn.close(); return redirect('/faturalar')
    
    c.execute("SELECT * FROM urunler ORDER BY kod"); urun_rows = c.fetchall()
    c.execute("SELECT * FROM cariler ORDER BY kod"); cari_rows = c.fetchall()
    c.close(); conn.close()
    
    urun_json = json.dumps([{'id': u['id'], 'kod': u['kod'], 'ad': u['ad'], 'fiyat': u['satis_fiyat'], 'stok': u['stok']} for u in urun_rows])
    cari_json = json.dumps([{'id': c['id'], 'kod': c['kod'], 'ad': c['ad'], 'iskonto': c['iskonto_orani']} for c in cari_rows])

    html = f"""
    <div class="card-header">
        <h2 class="card-title"><i class="fas fa-file-invoice"></i> Yeni Fatura Girişi</h2>
        <a href="/faturalar" class="btn btn-outline"><i class="fas fa-arrow-left"></i> Geri Dön</a>
    </div>
    <form method="post" id="faturaForm">
    
    <div class="fatura-layout">
        <!-- Sol Taraf: Ürünler ve Fatura Bilgileri -->
        <div>
            <div class="card">
                <div style="display:grid; grid-template-columns: 2fr 1fr 1fr; gap:15px;">
                    <div class="form-group">
                        <label>Cari Hesap (Müşteri)</label>
                        <div style="display:flex; gap:10px;">
                            <input type="text" id="cari_adi_goster" placeholder="Tıklayın..." readonly onclick="openCariModal()" style="background:#fff; cursor:pointer; font-weight:600; color:var(--primary);">
                            <input type="hidden" name="cari_id" id="cari_id_gizli" required>
                            <button type="button" onclick="openCariModal()" class="btn btn-outline"><i class="fas fa-search"></i> Seç</button>
                        </div>
                    </div>
                    <div class="form-group">
                        <label>Fatura Tipi</label>
                        <select name="tip"><option value="satis">Satış Faturası</option><option value="alis">Alış Faturası</option></select>
                    </div>
                    <div class="form-group">
                        <label>Tarih</label>
                        <input type="date" name="tarih" id="f_tarih" value="{date.today().isoformat()}" required onchange="hesaplaVade()">
                    </div>
                </div>
                <div style="display:grid; grid-template-columns: 1fr 1fr 1fr 1fr; gap:15px; margin-top:15px; padding-top:15px; border-top:1px dashed var(--border);">
                    <div class="form-group">
                        <label>Vade Günü</label>
                        <input type="number" id="vade_gun" value="0" onchange="hesaplaVade()">
                    </div>
                    <div class="form-group">
                        <label>Vade Tarihi</label>
                        <input type="date" id="vade_tarihi" readonly style="background:#f8f9fa;">
                    </div>
                    <div class="form-group">
                        <label>Döviz</label>
                        <select><option>TL</option><option>USD</option><option>EUR</option></select>
                    </div>
                    <div class="form-group">
                        <label>Kur</label>
                        <input type="text" value="1,0000">
                    </div>
                </div>
            </div>

            <div class="card" style="padding:0;">
                <div style="padding:20px; border-bottom:1px solid var(--border); display:flex; justify-content:space-between; align-items:center; background:#f8f9fa; border-radius:12px 12px 0 0;">
                    <div style="font-weight:600; color:var(--dark);"><i class="fas fa-shopping-cart"></i> Fatura Kalemleri</div>
                    <button type="button" onclick="openStokModal()" class="btn btn-primary btn-sm"><i class="fas fa-plus"></i> Ürün Ekle</button>
                </div>
                <div class="table-responsive">
                    <table id="fatura_tablosu">
                        <thead>
                            <tr>
                                <th style="width:40px;">#</th>
                                <th>Ürün / Stok Adı</th>
                                <th style="width:100px;">Miktar</th>
                                <th style="width:120px;">Birim Fiyat</th>
                                <th style="width:80px;">KDV %</th>
                                <th style="width:120px;">Tutar</th>
                                <th style="width:50px;"></th>
                            </tr>
                        </thead>
                        <tbody id="fatura_satirlari">
                            <!-- Satırlar buraya -->
                        </tbody>
                    </table>
                </div>
            </div>
        </div>

        <!-- Sağ Taraf: Toplamlar ve İskontolar -->
        <div>
            <div class="card" style="background:#f8f9fa;">
                <div class="card-title" style="font-size:14px; margin-bottom:15px;"><i class="fas fa-percent"></i> İskontolar (Manuel)</div>
                <div class="iskonto-panel">
                    <div class="form-group"><label>Satır İsk.</label><input type="number" id="isk_satir" value="0" step="0.01" oninput="hesapla()"></div>
                    <div class="form-group"><label>Alt İsk. 1</label><input type="number" id="isk_alt1" value="0" step="0.01" oninput="hesapla()"></div>
                    <div class="form-group"><label>Alt İsk. 2</label><input type="number" id="isk_alt2" value="0" step="0.01" oninput="hesapla()"></div>
                    <div class="form-group"><label>Alt İsk. 3</label><input type="number" id="isk_alt3" value="0" step="0.01" oninput="hesapla()"></div>
                </div>
            </div>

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

    <!-- Modallar -->
    <div id="cariModal" class="modal"><div class="modal-content">
        <div class="modal-header"><h3><i class="fas fa-search"></i> Cari Hesap Ara</h3><span class="close" onclick="closeCariModal()">&times;</span></div>
        <div class="modal-body">
            <input type="text" id="cariAramaKutusu" onkeyup="cariAra()" placeholder="Cari kodu veya adı yazın..." style="margin-bottom:15px;">
            <div class="table-responsive" style="max-height:400px;">
                <table><thead><tr><th>Kod</th><th>Ünvan</th><th>İskonto</th></tr></thead><tbody id="cariListesi"></tbody></table>
            </div>
        </div>
    </div></div>

    <div id="stokModal" class="modal"><div class="modal-content">
        <div class="modal-header"><h3><i class="fas fa-search"></i> Stok / Ürün Ara</h3><span class="close" onclick="closeStokModal()">&times;</span></div>
        <div class="modal-body">
            <input type="text" id="stokAramaKutusu" onkeyup="stokAra()" placeholder="Stok kodu veya adı yazın..." style="margin-bottom:15px;">
            <div class="table-responsive" style="max-height:400px;">
                <table><thead><tr><th>Kod</th><th>Ürün Adı</th><th>Fiyat</th><th>Stok</th></tr></thead><tbody id="stokListesi"></tbody></table>
            </div>
        </div>
    </div></div>

    <script>
    const urunler = {urun_json};
    const cariler = {cari_json};
    let siraNo = 1;

    function hesaplaVade() {{
        const tarihInput = document.getElementById('f_tarih').value;
        const gun = parseInt(document.getElementById('vade_gun').value) || 0;
        if(tarihInput) {{
            const d = new Date(tarihInput);
            d.setDate(d.getDate() + gun);
            document.getElementById('vade_tarihi').value = d.toISOString().split('T')[0];
        }}
    }}

    function openCariModal() {{ document.getElementById('cariModal').style.display = 'block'; cariAra(); }}
    function closeCariModal() {{ document.getElementById('cariModal').style.display = 'none'; }}
    function cariAra() {{
        const q = document.getElementById('cariAramaKutusu').value.toLowerCase();
        const tbody = document.getElementById('cariListesi'); tbody.innerHTML = '';
        cariler.filter(c => c.kod.toLowerCase().includes(q) || c.ad.toLowerCase().includes(q)).forEach(c => {{
            const tr = document.createElement('tr');
            tr.onclick = () => secCari(c.id, c.kod, c.ad, c.iskonto);
            tr.innerHTML = `<td><b>${{c.kod}}</b></td><td>${{c.ad}}</td><td>%${{c.iskonto}}</td>`;
            tbody.appendChild(tr);
        }});
    }}
    function secCari(id, kod, ad, iskonto) {{
        document.getElementById('cari_id_gizli').value = id;
        document.getElementById('cari_adi_goster').value = kod + ' - ' + ad;
        if(iskonto > 0) {{
            const brut = document.getElementById('t_brut').innerText.replace(' TL', '').replace('\\.', '').replace(',', '.');
            if(parseFloat(brut) > 0) document.getElementById('isk_alt1').value = (parseFloat(brut) * (iskonto / 100)).toFixed(2);
        }}
        closeCariModal(); hesapla();
    }}

    function openStokModal() {{ document.getElementById('stokModal').style.display = 'block'; stokAra(); }}
    function closeStokModal() {{ document.getElementById('stokModal').style.display = 'none'; }}
    function stokAra() {{
        const q = document.getElementById('stokAramaKutusu').value.toLowerCase();
        const tbody = document.getElementById('stokListesi'); tbody.innerHTML = '';
        urunler.filter(u => u.kod.toLowerCase().includes(q) || u.ad.toLowerCase().includes(q)).forEach(u => {{
            const tr = document.createElement('tr');
            tr.onclick = () => ekleSatir(u.id, u.kod, u.ad, u.fiyat, u.stok);
            tr.innerHTML = `<td><b>${{u.kod}}</b></td><td>${{u.ad}}</td><td>${{u.fiyat.toFixed(2)}} TL</td><td>${{u.stok}}</td>`;
            tbody.appendChild(tr);
        }});
    }}

    function ekleSatir(id, kod, ad, fiyat, stok) {{
        const tbody = document.getElementById('fatura_satirlari');
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td style="text-align:center; font-weight:bold; color:var(--primary);">${{siraNo++}}</td>
            <td>
                <b>${{kod}}</b> - ${{ad}}
                <input type="hidden" name="urun_id" value="${{id}}">
                <div style="font-size:11px; color:var(--gray); margin-top:3px;">Kalan Stok: ${{stok}}</div>
            </td>
            <td><input type="number" name="miktar" value="1" min="0.01" step="0.01" oninput="hesapla()" required style="padding:6px;"></td>
            <td><input type="number" name="birim_fiyat" value="${{fiyat}}" min="0" step="0.01" oninput="hesapla()" required style="padding:6px;"></td>
            <td><input type="number" name="kdv" value="20" min="0" max="100" step="0.01" oninput="hesapla()" required style="padding:6px;"></td>
            <td style="text-align:right; font-weight:600; color:var(--dark); vertical-align:middle;" class="satir_toplam">0,00 TL</td>
            <td style="text-align:center;"><button type="button" onclick="this.closest('tr').remove(); hesapla();" class="btn btn-danger btn-sm" style="padding:6px;"><i class="fas fa-times"></i></button></td>
        `;
        tbody.appendChild(tr); closeStokModal(); hesapla();
    }}

    function hesapla() {{
        let brutToplam = 0; let kdvToplam = 0;
        const satirlar = document.querySelectorAll('#fatura_satirlari tr');
        
        satirlar.forEach(tr => {{
            const mik = parseFloat(tr.querySelector('input[name="miktar"]').value) || 0;
            const fiy = parseFloat(tr.querySelector('input[name="birim_fiyat"]').value) || 0;
            const kdvOrani = parseFloat(tr.querySelector('input[name="kdv"]').value) || 0;
            
            const sToplam = mik * fiy;
            const sKdv = sToplam * (kdvOrani/100);
            
            tr.querySelector('.satir_toplam').innerText = (sToplam + sKdv).toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}}) + ' TL';
            
            brutToplam += sToplam; kdvToplam += sKdv;
        }});

        const iskSatir = parseFloat(document.getElementById('isk_satir').value) || 0;
        const iskAlt1 = parseFloat(document.getElementById('isk_alt1').value) || 0;
        const iskAlt2 = parseFloat(document.getElementById('isk_alt2').value) || 0;
        const iskAlt3 = parseFloat(document.getElementById('isk_alt3').value) || 0;
        
        const toplamIskonto = iskSatir + iskAlt1 + iskAlt2 + iskAlt3;
        const araToplam = Math.max(0, brutToplam - toplamIskonto);
        
        let yeniKdvToplam = 0;
        if(brutToplam > 0) yeniKdvToplam = kdvToplam * (araToplam / brutToplam);

        const genelToplam = araToplam + yeniKdvToplam;
        
        document.getElementById('t_brut').innerText = brutToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}}) + ' TL';
        document.getElementById('t_iskonto').innerText = toplamIskonto.toLocaleString('tr-TR', {{minimumFractionDigits:2}}) + ' TL';
        document.getElementById('t_ara').innerText = araToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}}) + ' TL';
        document.getElementById('t_kdv').innerText = yeniKdvToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}}) + ' TL';
        document.getElementById('t_genel').innerText = genelToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}}) + ' TL';
    }}
    </script>
    """
    return page(html)

@app.route('/fatura/<int:fid>')
@login_required
def fatura_detay(fid):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad, c.kod as cari_kod FROM faturalar f JOIN cariler c ON c.id=f.cari_id WHERE f.id=%s",(fid,)); f = c.fetchone()
    c.execute("SELECT k.*, u.kod as ukod, u.ad as uad FROM fatura_kalemleri k JOIN urunler u ON u.id=k.urun_id WHERE k.fatura_id=%s",(fid,)); kalemler = c.fetchall()
    c.close(); conn.close()
    if not f: return page("<div class='card'>Fatura bulunamadı.</div>")
    trs = "".join(f"<tr><td><b>{k['ukod']}</b></td><td>{k['uad']}</td><td>{k['miktar']}</td><td>{k['birim_fiyat']:.2f} TL</td><td>%{k['kdv_orani']}</td><td style='font-weight:bold; color:var(--primary);'>{(k['miktar']*k['birim_fiyat']*(1+k['kdv_orani']/100)):.2f} TL</td></tr>" for k in kalemler)
    return page(f"""
    <div class="card-header">
        <h2 class="card-title"><i class="fas fa-file-invoice"></i> Fatura Detayı: {f['no']}</h2>
        <div style="display:flex; gap:10px;">
            <button onclick='window.print()' class="btn btn-outline"><i class="fas fa-print"></i> Yazdır</button>
            <a href='/faturalar' class="btn btn-primary"><i class="fas fa-arrow-left"></i> Geri Dön</a>
        </div>
    </div>
    <div class="card">
        <div style="display:grid; grid-template-columns: 1fr 1fr 1fr; gap:20px;">
            <div><label>Cari Hesap</label><div style="font-weight:600; font-size:16px;">{f['cari_kod']} - {f['cari_ad']}</div></div>
            <div><label>Tarih / Tip</label><div style="font-weight:600;">{f['tarih']} <span style="color:var(--gray);">({f['tip'].upper()})</span></div></div>
            <div><label>Genel Toplam</label><div style="font-weight:700; font-size:24px; color:var(--success);">{f['toplam']:,.2f} TL</div></div>
        </div>
    </div>
    <div class="card" style="padding:0; overflow:hidden;">
        <div class="table-responsive">
            <table><tr><th>Kod</th><th>Ürün / Hizmet</th><th>Miktar</th><th>Birim Fiyat</th><th>KDV</th><th>Satır Toplamı</th></tr>{trs}</table>
        </div>
    </div>""")

@app.route('/kasa')
@login_required
def kasa():
    return page("<div class='card'><h2 class='card-title'>Kasa / Banka</h2><p>Bu modül yapım aşamasındadır.</p></div>")

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)
