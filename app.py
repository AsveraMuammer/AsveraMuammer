import os
import psycopg2
from psycopg2.extras import DictCursor
from datetime import date
from flask import Flask, request, redirect, render_template_string, session, url_for, jsonify
from functools import wraps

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
    CREATE TABLE IF NOT EXISTS cariler (id SERIAL PRIMARY KEY, kod TEXT UNIQUE, ad TEXT, tip TEXT, iskonto_orani REAL DEFAULT 0, telefon TEXT, email TEXT);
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
    print(f"Veritabanı başlatma hatası: {e}")

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

BASE = """
<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ASVERA ERP</title>
<style>
body{font-family:'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;margin:0;background:#f0f2f5;color:#333;}
nav{background:#2c3e50;padding:10px 20px;display:flex;align-items:center;justify-content:space-between;color:white;}
nav a{color:white;margin-right:15px;text-decoration:none;font-size:14px;font-weight:500;}
nav a:hover{color:#3498db;}
.container{padding:20px;}
.header-title{background:#fff;padding:15px;border-bottom:1px solid #ddd;font-size:20px;font-weight:bold;color:#2c3e50;}
table{border-collapse:collapse;width:100%;background:#fff;font-size:13px;box-shadow:0 1px 3px rgba(0,0,0,0.1);}
th,td{border:1px solid #ddd;padding:8px;text-align:left;}
th{background:#ecf0f1;font-weight:600;}
input,select{padding:8px;margin:3px 0;width:100%;box-sizing:border-box;border:1px solid #ccc;border-radius:4px;font-family:inherit;}
button{padding:10px 16px;background:#3498db;color:#fff;border:none;cursor:pointer;margin:4px 4px 4px 0;border-radius:4px;font-weight:bold;}
button:hover{background:#2980b9;}
button.danger{background:#e74c3c;} button.danger:hover{background:#c0392b;}
button.success{background:#2ecc71;} button.success:hover{background:#27ae60;}
.card{background:#fff;padding:20px;border-radius:8px;margin-bottom:15px;box-shadow:0 1px 3px rgba(0,0,0,0.1);}
.row{display:flex;gap:15px;flex-wrap:wrap;}.row>div{flex:1;min-width:200px;}
.pos{color:#27ae60;font-weight:bold;} .neg{color:#e74c3c;font-weight:bold;}

/* Dashboard Grid */
.dashboard-grid{display:grid;grid-template-columns:repeat(auto-fill, minmax(150px, 1fr));gap:15px;margin-top:20px;}
.dash-card{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:20px;border-radius:8px;color:white;text-decoration:none;font-weight:bold;transition:transform 0.2s;cursor:pointer;text-align:center;}
.dash-card:hover{transform:translateY(-3px);box-shadow:0 4px 8px rgba(0,0,0,0.2);}
.dash-icon{font-size:30px;margin-bottom:10px;}

/* Login Ekranı */
.login-body{background:url('https://images.unsplash.com/photo-1497366216548-37526070297c?ixlib=rb-1.2.1&auto=format&fit=crop&w=1950&q=80') no-repeat center center fixed;background-size:cover;height:100vh;display:flex;align-items:center;justify-content:center;margin:0;}
.login-box{background:rgba(40, 44, 52, 0.85);backdrop-filter:blur(10px);padding:30px;border-radius:10px;width:350px;color:white;box-shadow:0 10px 25px rgba(0,0,0,0.5);}
.login-box h2{text-align:center;margin-bottom:20px;font-weight:300;color:#f1c40f;}
.login-box label{font-size:13px;color:#ccc;}
.login-box input, .login-box select{background:rgba(255,255,255,0.1);border:1px solid rgba(255,255,255,0.2);color:white;}
.login-box select option{color:black;}
.login-btn{width:100%;background:#1abc9c;color:white;padding:12px;border:none;border-radius:4px;font-size:16px;cursor:pointer;margin-top:20px;font-weight:bold;}
.login-btn:hover{background:#16a085;}

/* Modal (Arama Ekranları İçin) */
.modal { display: none; position: fixed; z-index: 1000; left: 0; top: 0; width: 100%; height: 100%; background-color: rgba(0,0,0,0.5); }
.modal-content { background-color: #fff; margin: 5% auto; padding: 20px; border: 1px solid #888; width: 80%; max-width: 800px; border-radius: 8px; box-shadow: 0 4px 8px rgba(0,0,0,0.2); }
.close { color: #aaa; float: right; font-size: 28px; font-weight: bold; cursor: pointer; }
.close:hover { color: black; }
.modal-table-container { max-height: 400px; overflow-y: auto; margin-top: 15px; }
.modal-table-container tr { cursor: pointer; }
.modal-table-container tr:hover { background-color: #f1c40f; color: white; }

/* Fatura Ekranı Özel */
.fatura-table th, .fatura-table td { padding: 5px; }
.fatura-table input { margin: 0; padding: 6px; }
.total-box { background:#2c3e50; color:white; padding:20px; border-radius:8px; text-align:right; font-size:24px; font-weight:bold; margin-top:20px;}
.total-box span { color:#2ecc71; }
</style>
</head><body>
{% if session.get('logged_in') %}
<nav>
    <div>
        <a href="/" style="font-size:18px;font-weight:bold;color:#f1c40f;">ASVERA ERP</a>
        <a href="/urunler">Ürünler</a>
        <a href="/cariler">Cariler</a>
        <a href="/faturalar">Faturalar</a>
        <a href="/kasa">Kasa/Banka</a>
        <a href="/tahsilat">Tahsilat</a>
        <a href="/odeme">Ödeme</a>
    </div>
    <div>
        <span style="font-size:12px;margin-right:15px;">{{ session.get('sirket', 'Şirket') }} | {{ session.get('sube', 'Şube') }} | {{ session.get('donem', 'Dönem') }}</span>
        <a href="/cikis" class="danger" style="background:#e74c3c;padding:5px 10px;border-radius:3px;">Çıkış</a>
    </div>
</nav>
{% endif %}
{{ content|safe }}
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
            hata = "<p style='color:#e74c3c;font-size:13px;'>Kullanıcı adı veya şifre yanlış!</p>"
    c.execute("SELECT * FROM sirketler"); sirketler = c.fetchall()
    c.execute("SELECT * FROM subeler"); subeler = c.fetchall()
    c.close(); conn.close()
    s_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in sirketler)
    sb_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in subeler)
    d_opts = "".join(f"<option value='{y}'>{y}</option>" for y in range(2023, 2031))
    return render_template_string(BASE, content=f"""
    <div class="login-body"><div class="login-box"><h2>Sistem Girişi</h2>{hata}<form method="post">
    <div style="margin-bottom:10px;"><label>Şirket</label><select name="sirket">{s_opts}</select></div>
    <div style="margin-bottom:10px;"><label>Şube</label><select name="sube">{sb_opts}</select></div>
    <div style="margin-bottom:10px;"><label>Dönem</label><select name="donem">{d_opts}</select></div>
    <div style="margin-bottom:10px;"><label>Kullanıcı Adı</label><input name="kullanici" value="admin" required></div>
    <div style="margin-bottom:10px;"><label>Şifre</label><input type="password" name="sifre" required></div>
    <button type="submit" class="login-btn">Giriş Yap ➔</button></form></div></div>""")

@app.route('/cikis')
def cikis():
    session.clear()
    return redirect('/login')

@app.route('/')
@login_required
def index():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM urunler"); urun_say = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM cariler"); cari_say = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM faturalar"); fatura_say = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(bakiye),0) FROM kasa"); kasa_top = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(bakiye),0) FROM banka"); banka_top = c.fetchone()[0]
    c.close(); conn.close()
    return page(f"""
    <div class="header-title">Hızlı Menü</div><div class="container">
    <div class="dashboard-grid">
        <a href="/cariler" class="dash-card" style="background:#e74c3c;"><div class="dash-icon">👥</div>Cari İşlemleri</a>
        <a href="/urunler" class="dash-card" style="background:#f39c12;"><div class="dash-icon">📦</div>Stok İşlemleri</a>
        <a href="/faturalar" class="dash-card" style="background:#2ecc71;"><div class="dash-icon">🧾</div>Fatura İşlemleri</a>
        <a href="/kasa" class="dash-card" style="background:#9b59b6;"><div class="dash-icon">💰</div>Kasa & Banka</a>
        <a href="/tahsilat" class="dash-card" style="background:#3498db;"><div class="dash-icon">📥</div>Tahsilat</a>
        <a href="/odeme" class="dash-card" style="background:#34495e;"><div class="dash-icon">📤</div>Ödeme</a>
    </div>
    <div class="card" style="margin-top:20px;"><h3 style="margin-top:0;">Özet Bilgiler</h3><div class="row">
        <div style="background:#ecf0f1;padding:15px;border-radius:5px;text-align:center;">Kayıtlı Ürün<br><b style="font-size:20px;">{urun_say}</b></div>
        <div style="background:#ecf0f1;padding:15px;border-radius:5px;text-align:center;">Kayıtlı Cari<br><b style="font-size:20px;">{cari_say}</b></div>
        <div style="background:#ecf0f1;padding:15px;border-radius:5px;text-align:center;">Kesilen Fatura<br><b style="font-size:20px;">{fatura_say}</b></div>
        <div style="background:#ecf0f1;padding:15px;border-radius:5px;text-align:center;">Kasa Toplam<br><b style="font-size:20px;color:#27ae60;">{kasa_top:,.2f} TL</b></div>
        <div style="background:#ecf0f1;padding:15px;border-radius:5px;text-align:center;">Banka Toplam<br><b style="font-size:20px;color:#27ae60;">{banka_top:,.2f} TL</b></div>
    </div></div></div>""")

@app.route('/urunler', methods=['GET','POST'])
@login_required
def urunler():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        try:
            c.execute("INSERT INTO urunler(kod,ad,birim,alis_fiyat,satis_fiyat,stok) VALUES (%s,%s,%s,%s,%s,%s)", (request.form['kod'], request.form['ad'], request.form['birim'], float(request.form['alis_fiyat']), float(request.form['satis_fiyat']), float(request.form['stok'])))
            conn.commit()
        except Exception as e:
            conn.close(); return page(f"<div class='container'><div class='card'><b>Hata:</b> {e} <br><a href='/urunler'>Geri</a></div></div>")
        c.close(); conn.close(); return redirect('/urunler')
    c.execute("SELECT * FROM urunler ORDER BY kod"); rows = c.fetchall(); c.close(); conn.close()
    trs = "".join(f"<tr><td>{r['kod']}</td><td>{r['ad']}</td><td>{r['birim']}</td><td>{r['alis_fiyat']:.2f}</td><td>{r['satis_fiyat']:.2f}</td><td>{r['stok']:.2f}</td></tr>" for r in rows)
    return page(f"""<div class="header-title">Ürün / Stok Kartları</div><div class="container"><div class="card"><form method="post">
    <div class="row"><div>Stok Kodu<input name="kod" required></div><div>Ürün Adı<input name="ad" required></div><div>Birim<input name="birim" value="ADET"></div></div>
    <div class="row"><div>Alış Fiyatı<input name="alis_fiyat" type="number" step="0.01" value="0"></div><div>Satış Fiyatı<input name="satis_fiyat" type="number" step="0.01" value="0"></div><div>Açılış Stok<input name="stok" type="number" step="0.01" value="0"></div></div>
    <button type="submit">+ Yeni Ürün Ekle</button></form></div>
    <table><tr><th>Kod</th><th>Ürün Adı</th><th>Birim</th><th>Alış Fiyatı</th><th>Satış Fiyatı</th><th>Stok</th></tr>{trs}</table></div>""")

@app.route('/cariler', methods=['GET','POST'])
@login_required
def cariler():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        try:
            c.execute("INSERT INTO cariler(kod,ad,tip,iskonto_orani,telefon,email) VALUES (%s,%s,%s,%s,%s,%s)", (request.form['kod'], request.form['ad'], request.form['tip'], float(request.form['iskonto_orani'] or 0), request.form.get('telefon',''), request.form.get('email','')))
            conn.commit()
        except Exception as e:
            conn.close(); return page(f"<div class='container'><div class='card'><b>Hata:</b> {e} <br><a href='/cariler'>Geri</a></div></div>")
        c.close(); conn.close(); return redirect('/cariler')
    c.execute("SELECT * FROM cariler ORDER BY kod"); rows = c.fetchall()
    data = []
    for r in rows:
        cid = r['id']
        c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE cari_id=%s AND tip='satis'",(cid,)); satis = c.fetchone()[0]
        c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE cari_id=%s AND tip='alis'",(cid,)); alis = c.fetchone()[0]
        c.execute("SELECT COALESCE(SUM(tutar),0) FROM tahsilat WHERE cari_id=%s",(cid,)); tah = c.fetchone()[0]
        c.execute("SELECT COALESCE(SUM(tutar),0) FROM odeme WHERE cari_id=%s",(cid,)); ode = c.fetchone()[0]
        data.append((r, (satis + ode) - (alis + tah)))
    c.close(); conn.close()
    trs = ""
    for r, bak in data:
        cls = 'pos' if bak >= 0 else 'neg'
        trs += f"<tr><td>{r['kod']}</td><td>{r['ad']}</td><td>{r['tip'].upper()}</td><td>{r['iskonto_orani']}%</td><td class='{cls}'>{bak:,.2f}</td><td><a href='/cariler/{r['id']}/ekstre'>Ekstre Gör</a></td></tr>"
    return page(f"""<div class="header-title">Cari Hesaplar</div><div class="container"><div class="card"><form method="post">
    <div class="row"><div>Cari Kodu<input name="kod" required></div><div>Cari Adı<input name="ad" required></div><div>Tip<select name="tip"><option value="musteri">Müşteri</option><option value="tedarikci">Tedarikçi</option></select></div></div>
    <div class="row"><div>İskonto Oranı (%)<input name="iskonto_orani" type="number" step="0.01" value="0"></div><div>Telefon<input name="telefon"></div><div>E-Posta<input name="email" type="email"></div></div>
    <button type="submit">+ Yeni Cari Ekle</button></form></div>
    <table><tr><th>Kod</th><th>Ünvan</th><th>Tip</th><th>İskonto</th><th>Bakiye (TL)</th><th>İşlem</th></tr>{trs}</table></div>""")

@app.route('/faturalar')
@login_required
def faturalar():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad, c.kod as cari_kod FROM faturalar f JOIN cariler c ON c.id=f.cari_id ORDER BY f.id DESC"); rows = c.fetchall()
    c.close(); conn.close()
    trs = "".join(f"<tr><td>{r['no']}</td><td>{r['tarih']}</td><td>{r['tip'].upper()}</td><td>{r['cari_kod']} - {r['cari_ad']}</td><td>{r['toplam']:,.2f}</td><td><a href='/fatura/{r['id']}'>Detay</a></td></tr>" for r in rows)
    return page(f"""<div class="header-title">Fatura İşlemleri</div><div class="container"><div class="card"><a href='/fatura/yeni'><button>+ Yeni Fatura Kes</button></a></div>
    <table><tr><th>Fatura No</th><th>Tarih</th><th>Tip</th><th>Cari Hesap</th><th>Genel Toplam</th><th>İşlem</th></tr>{trs}</table></div>""")

# --- YENİ NESİL FATURA EKRANI ---
@app.route('/fatura/yeni', methods=['GET','POST'])
@login_required
def fatura_yeni():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        tip = request.form['tip']; cari_id = int(request.form['cari_id']); tarih = request.form['tarih']
        urun_ids = request.form.getlist('urun_id'); miktarlar = request.form.getlist('miktar'); fiyatlar = request.form.getlist('birim_fiyat'); kdvs = request.form.getlist('kdv')
        
        if not urun_ids: c.close(); conn.close(); return page("<div class='container'><div class='card'>Faturaya ürün eklemediniz. <a href='/fatura/yeni'>Geri</a></div></div>")
        
        kalemler = []
        for i in range(len(urun_ids)):
            uid = int(urun_ids[i]); mik = float(miktarlar[i]); fiy = float(fiyatlar[i]); kdv = float(kdvs[i])
            c.execute("SELECT * FROM urunler WHERE id=%s",(uid,)); u = c.fetchone()
            if not u: c.close(); conn.close(); return page(f"<div class='container'><div class='card'>Ürün bulunamadı: {uid}</div></div>")
            if tip == 'satis' and mik > u['stok']: c.close(); conn.close(); return page(f"<div class='container'><div class='card'><b>Yetersiz stok:</b> {u['kod']} (Mevcut: {u['stok']}, İstenen: {mik})<br><a href='/fatura/yeni'>Geri</a></div></div>")
            kalemler.append((uid, mik, fiy, kdv))
            
        ara_toplam = sum(m*f*(1+k/100) for _,m,f,k in kalemler) # KDV dahil hesaplandı
        c.execute("SELECT * FROM cariler WHERE id=%s",(cari_id,)); cari = c.fetchone()
        
        isk_orani = cari['iskonto_orani'] if (tip == 'satis' and cari) else 0
        isk_tutar = ara_toplam * (isk_orani / 100)
        toplam = ara_toplam - isk_tutar
        
        c.execute("SELECT COUNT(*)+1 FROM faturalar"); count = c.fetchone()[0]
        no = f"{tip.upper()[:3]}-{date.today().strftime('%Y%m%d')}-{count:04d}"
        
        c.execute("INSERT INTO faturalar(no,tarih,cari_id,tip,toplam) VALUES (%s,%s,%s,%s,%s) RETURNING id", (no, tarih, cari_id, tip, toplam))
        fid = c.fetchone()['id']
        
        for uid, mik, fiy, kdv in kalemler:
            c.execute("INSERT INTO fatura_kalemleri(fatura_id,urun_id,miktar,birim_fiyat,kdv_orani) VALUES (%s,%s,%s,%s,%s)", (fid, uid, mik, fiy, kdv))
            if tip == 'satis': c.execute("UPDATE urunler SET stok=stok-%s WHERE id=%s",(mik,uid))
            else: c.execute("UPDATE urunler SET stok=stok+%s WHERE id=%s",(mik,uid))
        conn.commit(); c.close(); conn.close(); return redirect('/faturalar')
    
    c.execute("SELECT * FROM urunler ORDER BY kod"); urun_rows = c.fetchall()
    c.execute("SELECT * FROM cariler ORDER BY kod"); cari_rows = c.fetchall()
    c.close(); conn.close()
    
    # JSON formatında JS'e veriyoruz ki modal içinde arama yapabilelim
    import json
    urun_json = json.dumps([{'id': u['id'], 'kod': u['kod'], 'ad': u['ad'], 'fiyat': u['satis_fiyat'], 'stok': u['stok']} for u in urun_rows])
    cari_json = json.dumps([{'id': c['id'], 'kod': c['kod'], 'ad': c['ad'], 'iskonto': c['iskonto_orani']} for c in cari_rows])

    html = f"""
    <div class="header-title">Yeni Fatura Girişi</div>
    <div class="container">
        <form method="post" id="faturaForm">
        <div class="card" style="background:#ecf0f1;">
            <div class="row">
                <div style="flex:1;">Fatura Tipi<select name="tip" id="fatura_tipi" style="font-weight:bold;"><option value="satis">Satış Faturası</option><option value="alis">Alış Faturası</option></select></div>
                <div style="flex:1;">Tarih<input type="date" name="tarih" value="{date.today().isoformat()}" required></div>
                <div style="flex:3;">
                    <label>Cari Hesap</label>
                    <div style="display:flex;">
                        <input type="text" id="cari_adi_goster" placeholder="Cari seçmek için tıklayın..." readonly onclick="openCariModal()" style="background:#fff; cursor:pointer;">
                        <input type="hidden" name="cari_id" id="cari_id_gizli" required>
                        <button type="button" onclick="openCariModal()" style="margin-left:5px; margin-top:3px; margin-bottom:3px;">Seç</button>
                    </div>
                </div>
            </div>
        </div>

        <div class="card" style="padding:0;">
            <table class="fatura-table" id="fatura_tablosu">
                <thead>
                    <tr style="background:#2c3e50; color:white;">
                        <th style="width:30%;">Stok / Hizmet</th>
                        <th style="width:10%;">Miktar</th>
                        <th style="width:15%;">Birim Fiyat</th>
                        <th style="width:10%;">KDV %</th>
                        <th style="width:15%;">Satır Toplamı</th>
                        <th style="width:5%;">Sil</th>
                    </tr>
                </thead>
                <tbody id="fatura_satirlari">
                    <!-- Satırlar buraya gelecek -->
                </tbody>
            </table>
            <div style="padding:15px; background:#fff; border-top:1px solid #ddd;">
                <button type="button" onclick="openStokModal()" class="success">+ Stok / Ürün Ekle</button>
            </div>
        </div>

        <div class="row">
            <div style="flex:2;"></div>
            <div style="flex:1;">
                <div class="card" style="font-size:16px;">
                    <div style="display:flex; justify-content:space-between; margin-bottom:10px;"><span>Ara Toplam (KDV Dahil):</span> <b id="ara_toplam_goster">0,00 TL</b></div>
                    <div style="display:flex; justify-content:space-between; margin-bottom:10px;" id="iskonto_satiri" style="display:none;">
                        <span>İskonto (<span id="iskonto_orani_goster">0</span>%):</span> <b id="iskonto_tutar_goster" style="color:#e74c3c;">0,00 TL</b>
                    </div>
                </div>
                <div class="total-box">
                    GENEL TOPLAM<br>
                    <span id="genel_toplam_goster">0,00 TL</span>
                </div>
                <button type="submit" style="width:100%; padding:15px; font-size:18px; margin-top:15px; background:#e74c3c;">Faturayı Kaydet</button>
            </div>
        </div>
        </form>
    </div>

    <!-- CARİ ARAMA MODALI -->
    <div id="cariModal" class="modal">
        <div class="modal-content">
            <span class="close" onclick="closeCariModal()">&times;</span>
            <h3>Cari Hesap Ara</h3>
            <input type="text" id="cariAramaKutusu" onkeyup="cariAra()" placeholder="Cari kodu veya adı yazın...">
            <div class="modal-table-container">
                <table style="box-shadow:none; margin-top:0;">
                    <thead><tr><th>Kod</th><th>Ünvan</th><th>İskonto</th></tr></thead>
                    <tbody id="cariListesi"></tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- STOK ARAMA MODALI -->
    <div id="stokModal" class="modal">
        <div class="modal-content">
            <span class="close" onclick="closeStokModal()">&times;</span>
            <h3>Stok / Ürün Ara</h3>
            <input type="text" id="stokAramaKutusu" onkeyup="stokAra()" placeholder="Stok kodu veya adı yazın...">
            <div class="modal-table-container">
                <table style="box-shadow:none; margin-top:0;">
                    <thead><tr><th>Kod</th><th>Ürün Adı</th><th>Fiyat</th><th>Stok</th></tr></thead>
                    <tbody id="stokListesi"></tbody>
                </table>
            </div>
        </div>
    </div>

    <script>
    // Veriler
    const urunler = {urun_json};
    const cariler = {cari_json};
    let secilenCariIskonto = 0;

    // --- CARİ MODAL İŞLEMLERİ ---
    function openCariModal() {{ document.getElementById('cariModal').style.display = 'block'; cariAra(); }}
    function closeCariModal() {{ document.getElementById('cariModal').style.display = 'none'; }}
    
    function cariAra() {{
        const q = document.getElementById('cariAramaKutusu').value.toLowerCase();
        const tbody = document.getElementById('cariListesi');
        tbody.innerHTML = '';
        cariler.filter(c => c.kod.toLowerCase().includes(q) || c.ad.toLowerCase().includes(q)).forEach(c => {{
            const tr = document.createElement('tr');
            tr.onclick = () => secCari(c.id, c.kod, c.ad, c.iskonto);
            tr.innerHTML = `<td>${{c.kod}}</td><td>${{c.ad}}</td><td>%${{c.iskonto}}</td>`;
            tbody.appendChild(tr);
        }});
    }}

    function secCari(id, kod, ad, iskonto) {{
        document.getElementById('cari_id_gizli').value = id;
        document.getElementById('cari_adi_goster').value = kod + ' - ' + ad;
        secilenCariIskonto = iskonto;
        closeCariModal();
        hesapla();
    }}

    // --- STOK MODAL İŞLEMLERİ ---
    function openStokModal() {{ document.getElementById('stokModal').style.display = 'block'; stokAra(); }}
    function closeStokModal() {{ document.getElementById('stokModal').style.display = 'none'; }}
    
    function stokAra() {{
        const q = document.getElementById('stokAramaKutusu').value.toLowerCase();
        const tbody = document.getElementById('stokListesi');
        tbody.innerHTML = '';
        urunler.filter(u => u.kod.toLowerCase().includes(q) || u.ad.toLowerCase().includes(q)).forEach(u => {{
            const tr = document.createElement('tr');
            tr.onclick = () => ekleSatir(u.id, u.kod, u.ad, u.fiyat, u.stok);
            tr.innerHTML = `<td>${{u.kod}}</td><td>${{u.ad}}</td><td>${{u.fiyat.toFixed(2)}}</td><td>${{u.stok}}</td>`;
            tbody.appendChild(tr);
        }});
    }}

    // --- FATURA SATIR İŞLEMLERİ ---
    function ekleSatir(id, kod, ad, fiyat, stok) {{
        const tbody = document.getElementById('fatura_satirlari');
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td>
                <b>${{kod}}</b> - ${{ad}}
                <input type="hidden" name="urun_id" value="${{id}}">
                <br><small style="color:gray;">Mevcut Stok: ${{stok}}</small>
            </td>
            <td><input type="number" name="miktar" value="1" min="0.01" step="0.01" oninput="hesapla()" required></td>
            <td><input type="number" name="birim_fiyat" value="${{fiyat}}" min="0" step="0.01" oninput="hesapla()" required></td>
            <td><input type="number" name="kdv" value="20" min="0" max="100" step="0.01" oninput="hesapla()" required></td>
            <td style="text-align:right; font-weight:bold; vertical-align:middle;" class="satir_toplam">0,00 TL</td>
            <td style="text-align:center; vertical-align:middle;"><button type="button" onclick="this.closest('tr').remove(); hesapla();" style="background:#e74c3c; padding:5px 10px; margin:0;">X</button></td>
        `;
        tbody.appendChild(tr);
        closeStokModal();
        hesapla();
    }}

    // --- CANLI HESAPLAMA ---
    function hesapla() {{
        let araToplam = 0;
        const satirlar = document.querySelectorAll('#fatura_satirlari tr');
        
        satirlar.forEach(tr => {{
            const mik = parseFloat(tr.querySelector('input[name="miktar"]').value) || 0;
            const fiy = parseFloat(tr.querySelector('input[name="birim_fiyat"]').value) || 0;
            const kdv = parseFloat(tr.querySelector('input[name="kdv"]').value) || 0;
            
            // Satır toplamı (KDV Dahil)
            const sToplam = mik * fiy * (1 + kdv/100);
            tr.querySelector('.satir_toplam').innerText = sToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}}) + ' TL';
            
            araToplam += sToplam;
        }});

        // İskonto hesaplama
        let iskontoTutar = 0;
        if (secilenCariIskonto > 0) {{
            document.getElementById('iskonto_satiri').style.display = 'flex';
            document.getElementById('iskonto_orani_goster').innerText = secilenCariIskonto;
            iskontoTutar = araToplam * (secilenCariIskonto / 100);
            document.getElementById('iskonto_tutar_goster').innerText = iskontoTutar.toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}}) + ' TL';
        }} else {{
            document.getElementById('iskonto_satiri').style.display = 'none';
        }}

        const genelToplam = araToplam - iskontoTutar;
        
        document.getElementById('ara_toplam_goster').innerText = araToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}}) + ' TL';
        document.getElementById('genel_toplam_goster').innerText = genelToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}}) + ' TL';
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
    if not f: return page("<div class='container'><div class='card'>Fatura yok</div></div>")
    trs = "".join(f"<tr><td>{k['ukod']}</td><td>{k['uad']}</td><td>{k['miktar']}</td><td>{k['birim_fiyat']:.2f}</td><td>{k['kdv_orani']}%</td><td>{(k['miktar']*k['birim_fiyat']*(1+k['kdv_orani']/100)):.2f}</td></tr>" for k in kalemler)
    return page(f"""<div class="header-title">Fatura Detayı: {f['no']}</div><div class="container">
    <div class="card"><div class="row">
        <div><b>Fatura No:</b> {f['no']}</div><div><b>Tarih:</b> {f['tarih']}</div><div><b>Tip:</b> {f['tip'].upper()}</div><div><b>Cari:</b> {f['cari_kod']} - {f['cari_ad']}</div>
    </div><div style="margin-top:20px;font-size:24px;font-weight:bold;color:#2ecc71;">Genel Toplam: {f['toplam']:,.2f} TL</div></div>
    <table><tr><th>Kod</th><th>Ürün / Hizmet</th><th>Miktar</th><th>Birim Fiyat</th><th>KDV</th><th>Satır Toplamı</th></tr>{trs}</table>
    <br><a href='/faturalar'><button>Fatura Listesine Dön</button></a></div>""")

@app.route('/kasa', methods=['GET','POST'])
@login_required
def kasa():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        tip = request.form['tip']
        try:
            if tip == 'kasa': c.execute("INSERT INTO kasa(ad,bakiye) VALUES (%s,%s)", (request.form['ad'], float(request.form.get('bakiye',0))))
            else: c.execute("INSERT INTO banka(ad,iban,bakiye) VALUES (%s,%s,%s)", (request.form['ad'], request.form.get('iban',''), float(request.form.get('bakiye',0))))
            conn.commit()
        except Exception as e: c.close(); conn.close(); return page(f"<div class='container'><div class='card'>Hata: {e} <a href='/kasa'>Geri</a></div></div>")
        c.close(); conn.close(); return redirect('/kasa')
    c.execute("SELECT * FROM kasa ORDER BY ad"); kasalar = c.fetchall()
    c.execute("SELECT * FROM banka ORDER BY ad"); bankalar = c.fetchall()
    c.close(); conn.close()
    k_tr = "".join(f"<tr><td>{k['ad']}</td><td>{k['bakiye']:,.2f}</td></tr>" for k in kasalar); b_tr = "".join(f"<tr><td>{b['ad']}</td><td>{b['iban'] or '-'}</td><td>{b['bakiye']:,.2f}</td></tr>" for b in bankalar)
    return page(f"""<div class="header-title">Kasa & Banka Tanımları</div><div class="container"><div class="card"><form method="post">
    <div class="row"><div>Tip<select name="tip"><option value="kasa">Nakit Kasa</option><option value="banka">Banka Hesabı</option></select></div><div>Ad<input name="ad" required></div><div>IBAN (Banka)<input name="iban"></div><div>Açılış Bakiyesi<input name="bakiye" type="number" step="0.01" value="0"></div></div>
    <button type="submit">+ Ekle</button></form></div>
    <h3>Nakit Kasalar</h3><table><tr><th>Kasa Adı</th><th>Bakiye</th></tr>{k_tr}</table>
    <h3 style="margin-top:20px;">Banka Hesapları</h3><table><tr><th>Banka Adı</th><th>IBAN</th><th>Bakiye</th></tr>{b_tr}</table></div>""")

@app.route('/tahsilat', methods=['GET','POST'])
@login_required
def tahsilat():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        kasa_id = request.form.get('kasa_id') or None; banka_id = request.form.get('banka_id') or None
        if (kasa_id and banka_id) or (not kasa_id and not banka_id): c.close(); conn.close(); return page("<div class='container'><div class='card'>Kasa VEYA banka seçilmeli. <a href='/tahsilat'>Geri</a></div></div>")
        tutar = float(request.form['tutar'])
        if tutar <= 0: c.close(); conn.close(); return page("<div class='container'><div class='card'>Tutar 0'dan büyük olmalı. <a href='/tahsilat'>Geri</a></div></div>")
        c.execute("INSERT INTO tahsilat(cari_id,tarih,tutar,tip,kasa_id,banka_id,aciklama) VALUES (%s,%s,%s,%s,%s,%s,%s)", (request.form['cari_id'], request.form['tarih'], tutar, request.form['tip'], kasa_id, banka_id, request.form.get('aciklama','')))
        if kasa_id: c.execute("UPDATE kasa SET bakiye=bakiye+%s WHERE id=%s",(tutar,kasa_id))
        if banka_id: c.execute("UPDATE banka SET bakiye=bakiye+%s WHERE id=%s",(tutar,banka_id))
        conn.commit(); c.close(); conn.close(); return redirect('/tahsilat')
    c.execute("SELECT t.*, c.ad as cari_ad, c.kod as cari_kod, k.ad as kasa_ad, b.ad as banka_ad FROM tahsilat t JOIN cariler c ON c.id=t.cari_id LEFT JOIN kasa k ON k.id=t.kasa_id LEFT JOIN banka b ON b.id=t.banka_id ORDER BY t.id DESC"); rows = c.fetchall()
    c.execute("SELECT * FROM cariler WHERE tip='musteri' ORDER BY kod"); musteriler = c.fetchall()
    c.execute("SELECT * FROM kasa ORDER BY ad"); kasalar = c.fetchall()
    c.execute("SELECT * FROM banka ORDER BY ad"); bankalar = c.fetchall()
    c.close(); conn.close()
    m_opts = "".join(f"<option value='{m['id']}'>{m['kod']} - {m['ad']}</option>" for m in musteriler)
    k_opts = "".join(f"<option value='{k['id']}'>{k['ad']}</option>" for k in kasalar)
    b_opts = "".join(f"<option value='{b['id']}'>{b['ad']}</option>" for b in bankalar)
    trs = "".join(f"<tr><td>{r['tarih']}</td><td>{r['cari_kod']} - {r['cari_ad']}</td><td style='color:#27ae60;font-weight:bold;'>{r['tutar']:,.2f}</td><td>{r['tip']}</td><td>{r['kasa_ad'] or r['banka_ad'] or '-'}</td></tr>" for r in rows)
    return page(f"""<div class="header-title">Tahsilat İşlemleri</div><div class="container"><div class="card"><form method="post">
    <div class="row"><div>Müşteri<select name="cari_id" required>{m_opts}</select></div><div>Tarih<input type="date" name="tarih" value="{date.today().isoformat()}" required></div><div>Tutar<input name="tutar" type="number" step="0.01" required></div><div>Ödeme Şekli<select name="tip"><option value="nakit">Nakit</option><option value="havale">Havale/EFT</option><option value="cek">Çek</option><option value="senet">Senet</option></select></div></div>
    <div class="row"><div>Kasa<select name="kasa_id"><option value="">-</option>{k_opts}</select></div><div>Banka<select name="banka_id"><option value="">-</option>{b_opts}</select></div><div>Açıklama<input name="aciklama"></div></div>
    <button type="submit">+ Tahsilat Kaydet</button></form></div>
    <table><tr><th>Tarih</th><th>Cari Hesap</th><th>Tutar</th><th>Tip</th><th>Hesap</th></tr>{trs}</table></div>""")

@app.route('/odeme', methods=['GET','POST'])
@login_required
def odeme():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        kasa_id = request.form.get('kasa_id') or None; banka_id = request.form.get('banka_id') or None
        if (kasa_id and banka_id) or (not kasa_id and not banka_id): c.close(); conn.close(); return page("<div class='container'><div class='card'>Kasa VEYA banka seçilmeli. <a href='/odeme'>Geri</a></div></div>")
        tutar = float(request.form['tutar'])
        if tutar <= 0: c.close(); conn.close(); return page("<div class='container'><div class='card'>Tutar 0'dan büyük olmalı. <a href='/odeme'>Geri</a></div></div>")
        uyari = ""
        if kasa_id:
            c.execute("SELECT bakiye FROM kasa WHERE id=%s",(kasa_id,)); kb = c.fetchone()['bakiye']
            if kb < tutar: uyari = f"<div class='container'><div class='card neg'>Uyarı: Kasa bakiyesi yetersiz (mevcut {kb:.2f}). Yine de kaydedildi.</div></div>"
            c.execute("UPDATE kasa SET bakiye=bakiye-%s WHERE id=%s",(tutar,kasa_id))
        if banka_id:
            c.execute("SELECT bakiye FROM banka WHERE id=%s",(banka_id,)); bb = c.fetchone()['bakiye']
            if bb < tutar: uyari = f"<div class='container'><div class='card neg'>Uyarı: Banka bakiyesi yetersiz (mevcut {bb:.2f}). Yine de kaydedildi.</div></div>"
            c.execute("UPDATE banka SET bakiye=bakiye-%s WHERE id=%s",(tutar,banka_id))
        c.execute("INSERT INTO odeme(cari_id,tarih,tutar,tip,kasa_id,banka_id,aciklama) VALUES (%s,%s,%s,%s,%s,%s,%s)", (request.form['cari_id'], request.form['tarih'], tutar, request.form['tip'], kasa_id, banka_id, request.form.get('aciklama','')))
        conn.commit(); c.close(); conn.close()
        if uyari: return page(uyari + "<div class='container'><div class='card'><a href='/odeme'>Geri</a></div></div>")
        return redirect('/odeme')
    c.execute("SELECT o.*, c.ad as cari_ad, c.kod as cari_kod, k.ad as kasa_ad, b.ad as banka_ad FROM odeme o JOIN cariler c ON c.id=o.cari_id LEFT JOIN kasa k ON k.id=o.kasa_id LEFT JOIN banka b ON b.id=o.banka_id ORDER BY o.id DESC"); rows = c.fetchall()
    c.execute("SELECT * FROM cariler WHERE tip='tedarikci' ORDER BY kod"); tedarikciler = c.fetchall()
    c.execute("SELECT * FROM kasa ORDER BY ad"); kasalar = c.fetchall()
    c.execute("SELECT * FROM banka ORDER BY ad"); bankalar = c.fetchall()
    c.close(); conn.close()
    t_opts = "".join(f"<option value='{t['id']}'>{t['kod']} - {t['ad']}</option>" for t in tedarikciler)
    k_opts = "".join(f"<option value='{k['id']}'>{k['ad']}</option>" for k in kasalar)
    b_opts = "".join(f"<option value='{b['id']}'>{b['ad']}</option>" for b in bankalar)
    trs = "".join(f"<tr><td>{r['tarih']}</td><td>{r['cari_kod']} - {r['cari_ad']}</td><td style='color:#e74c3c;font-weight:bold;'>{r['tutar']:,.2f}</td><td>{r['tip']}</td><td>{r['kasa_ad'] or r['banka_ad'] or '-'}</td></tr>" for r in rows)
    return page(f"""<div class="header-title">Ödeme İşlemleri</div><div class="container"><div class="card"><form method="post">
    <div class="row"><div>Tedarikçi<select name="cari_id" required>{t_opts}</select></div><div>Tarih<input type="date" name="tarih" value="{date.today().isoformat()}" required></div><div>Tutar<input name="tutar" type="number" step="0.01" required></div><div>Ödeme Şekli<select name="tip"><option value="nakit">Nakit</option><option value="havale">Havale/EFT</option><option value="cek">Çek</option><option value="senet">Senet</option></select></div></div>
    <div class="row"><div>Kasa<select name="kasa_id"><option value="">-</option>{k_opts}</select></div><div>Banka<select name="banka_id"><option value="">-</option>{b_opts}</select></div><div>Açıklama<input name="aciklama"></div></div>
    <button type="submit" class="danger">- Ödeme Yap</button></form></div>
    <table><tr><th>Tarih</th><th>Cari Hesap</th><th>Tutar</th><th>Tip</th><th>Hesap</th></tr>{trs}</table></div>""")

@app.route('/cariler/<int:cid>/ekstre')
@login_required
def cari_ekstre(cid):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM cariler WHERE id=%s",(cid,)); cari = c.fetchone()
    if not cari: c.close(); conn.close(); return page("<div class='container'><div class='card'>Cari yok</div></div>")
    hareketler = []
    c.execute("SELECT * FROM faturalar WHERE cari_id=%s AND tip='satis'",(cid,))
    for f in c.fetchall(): hareketler.append((f['tarih'], 'Satış Faturası', f['no'], f['toplam'], 0))
    c.execute("SELECT * FROM faturalar WHERE cari_id=%s AND tip='alis'",(cid,))
    for f in c.fetchall(): hareketler.append((f['tarih'], 'Alış Faturası', f['no'], 0, f['toplam']))
    c.execute("SELECT * FROM tahsilat WHERE cari_id=%s",(cid,))
    for t in c.fetchall(): hareketler.append((t['tarih'], 'Tahsilat', t['aciklama'] or '-', 0, t['tutar']))
    c.execute("SELECT * FROM odeme WHERE cari_id=%s",(cid,))
    for o in c.fetchall(): hareketler.append((o['tarih'], 'Ödeme', o['aciklama'] or '-', o['tutar'], 0))
    hareketler.sort(key=lambda x: x[0])
    trs = ""; tb = 0; ta = 0
    for h in hareketler:
        tb += h[3]; ta += h[4]
        trs += f"<tr><td>{h[0]}</td><td>{h[1]}</td><td>{h[2]}</td><td>{h[3]:,.2f}</td><td>{h[4]:,.2f}</td></tr>"
    bakiye = tb - ta
    if cari['tip'] == 'musteri': yorum = f"<span class='pos'>Müşteri bize borçlu: {bakiye:,.2f} TL</span>" if bakiye >= 0 else f"<span class='neg'>Biz müşteriye borçluyuz: {abs(bakiye):,.2f} TL</span>"
    else: yorum = f"<span class='pos'>Tedarikçi bize borçlu: {bakiye:,.2f} TL</span>" if bakiye >= 0 else f"<span class='neg'>Biz tedarikçiye borçluyuz: {abs(bakiye):,.2f} TL</span>"
    c.close(); conn.close()
    return page(f"""<div class="header-title">Cari Ekstre: {cari['kod']} - {cari['ad']}</div><div class="container">
    <div class="card"><div class="row"><div><b>Tip:</b> {cari['tip'].upper()}</div><div><b>İskonto:</b> {cari['iskonto_orani']}%</div><div><b>Telefon:</b> {cari['telefon'] or '-'}</div><div><b>E-Posta:</b> {cari['email'] or '-'}</div></div></div>
    <table><tr><th>Tarih</th><th>Hareket Türü</th><th>Belge / Açıklama</th><th>Borç</th><th>Alacak</th></tr>{trs}<tr style="background:#ecf0f1;font-weight:bold;"><td colspan="3" style="text-align:right;">TOPLAMLAR</td><td>{tb:,.2f}</td><td>{ta:,.2f}</td></tr></table>
    <div class="card" style="margin-top:20px;"><p style="font-size:18px;"><b>Bakiye (Borç - Alacak):</b> {bakiye:,.2f} TL</p><p>{yorum}</p></div>
    <a href='/cariler'><button>Geri Dön</button></a><button onclick='window.print()' style="background:#f39c12;">Yazdır</button></div>""")

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)
