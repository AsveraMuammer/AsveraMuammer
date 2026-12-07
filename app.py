import os
import psycopg2
from psycopg2.extras import DictCursor
from datetime import date
from flask import Flask, request, redirect, render_template_string, session, url_for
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
    print(f"Veritabanı hatası: {e}")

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
/* Genel Opak-vari Tasarım */
body{font-family:'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;margin:0;background:#e8e8e8;color:#333; font-size: 13px;}
nav{background:#2c3e50;padding:8px 15px;display:flex;align-items:center;justify-content:space-between;color:white;}
nav a{color:white;margin-right:15px;text-decoration:none;font-size:13px;font-weight:500;}
nav a:hover{color:#f1c40f;}
.container{padding:10px;}
.header-title{background:#34495e;padding:8px 15px;font-size:15px;font-weight:bold;color:white; border-bottom: 2px solid #f1c40f;}
table{border-collapse:collapse;width:100%;background:#fff;font-size:12px; border: 1px solid #ccc;}
th,td{border:1px solid #ccc;padding:4px 6px;text-align:left;}
th{background:#dcdcdc;font-weight:600;}
input,select{padding:4px;margin:2px 0;width:100%;box-sizing:border-box;border:1px solid #ccc;border-radius:2px;font-family:inherit; font-size:12px;}
button{padding:6px 12px;background:#3498db;color:#fff;border:none;cursor:pointer;margin:2px;border-radius:2px;font-weight:bold; font-size:12px;}
button:hover{background:#2980b9;}
button.danger{background:#e74c3c;} button.danger:hover{background:#c0392b;}
button.success{background:#2ecc71;} button.success:hover{background:#27ae60;}
button.gray{background:#95a5a6; color:white;}

/* Dashboard */
.dashboard-grid{display:grid;grid-template-columns:repeat(auto-fill, minmax(130px, 1fr));gap:10px;}
.dash-card{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:15px;border-radius:4px;color:white;text-decoration:none;font-weight:bold;cursor:pointer;text-align:center; border: 1px solid rgba(0,0,0,0.1);}
.dash-card:hover{box-shadow:0 2px 5px rgba(0,0,0,0.3);}
.dash-icon{font-size:24px;margin-bottom:5px;}

/* Login */
.login-body{background:url('https://images.unsplash.com/photo-1497366216548-37526070297c?ixlib=rb-1.2.1&auto=format&fit=crop&w=1950&q=80') no-repeat center center fixed;background-size:cover;height:100vh;display:flex;align-items:center;justify-content:center;margin:0;}
.login-box{background:rgba(40, 44, 52, 0.9);padding:25px;border-radius:5px;width:320px;color:white;box-shadow:0 5px 15px rgba(0,0,0,0.5);}
.login-box h2{text-align:center;margin-bottom:15px;font-weight:400;color:#f1c40f; font-size:18px;}
.login-box label{font-size:12px;color:#bbb;}
.login-box input, .login-box select{background:rgba(255,255,255,0.1);border:1px solid rgba(255,255,255,0.2);color:white; padding:6px;}
.login-box select option{color:black;}
.login-btn{width:100%;background:#1abc9c;color:white;padding:10px;border:none;border-radius:3px;font-size:14px;cursor:pointer;margin-top:15px;font-weight:bold;}

/* Opak Tarzı Fatura Ekranı */
.opak-panel { display: flex; gap: 5px; margin-bottom: 5px; }
.opak-box { border: 1px solid #bdc3c7; background: #ecf0f1; padding: 5px; flex: 1; }
.opak-box legend { font-weight: bold; color: #2c3e50; padding: 0 5px; font-size: 12px; }
.opak-row { display: flex; gap: 5px; margin-bottom: 3px; align-items: center; }
.opak-row label { width: 80px; text-align: right; font-weight: 600; font-size: 11px; }
.opak-row input, .opak-row select { flex: 1; margin: 0; }
.fatura-satir-input { width: 100%; padding: 2px; border: none; background: transparent; }
.fatura-satir-input:focus { background: #fff; border: 1px solid #3498db; outline: none; }
.opak-table th { background: #bdc3c7; }
.opak-total-panel { background: #dcdde1; border: 1px solid #bdc3c7; padding: 5px; display: flex; gap: 20px; justify-content: flex-end; align-items: center; margin-top: 5px; font-size: 14px; font-weight: bold;}
.opak-total-panel span { color: #c0392b; font-size: 18px; }

/* Modal */
.modal { display: none; position: fixed; z-index: 1000; left: 0; top: 0; width: 100%; height: 100%; background-color: rgba(0,0,0,0.5); }
.modal-content { background-color: #f4f4f4; margin: 5% auto; padding: 10px; border: 1px solid #888; width: 70%; border-radius: 3px; box-shadow: 0 4px 8px rgba(0,0,0,0.2); }
.close { color: #aaa; float: right; font-size: 24px; font-weight: bold; cursor: pointer; }
.close:hover { color: black; }
.modal-table-container { max-height: 350px; overflow-y: auto; margin-top: 10px; }
.modal-table-container tr { cursor: pointer; }
.modal-table-container tr:hover { background-color: #3498db; color: white; }
</style>
</head><body>
{% if session.get('logged_in') %}
<nav>
    <div>
        <a href="/" style="font-size:16px;font-weight:bold;color:#f1c40f;">ASVERA ERP</a>
        <a href="/urunler">Ürünler</a>
        <a href="/cariler">Cariler</a>
        <a href="/faturalar">Faturalar</a>
        <a href="/kasa">Kasa/Banka</a>
        <a href="/tahsilat">Tahsilat</a>
        <a href="/odeme">Ödeme</a>
    </div>
    <div>
        <span style="font-size:11px;margin-right:10px;">{{ session.get('sirket') }} | {{ session.get('sube') }} | {{ session.get('donem') }}</span>
        <a href="/cikis" class="danger" style="background:#e74c3c;padding:3px 8px;border-radius:2px;">Çıkış</a>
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
            hata = "<p style='color:#e74c3c;font-size:12px;'>Hatalı giriş!</p>"
    c.execute("SELECT * FROM sirketler"); sirketler = c.fetchall()
    c.execute("SELECT * FROM subeler"); subeler = c.fetchall()
    c.close(); conn.close()
    s_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in sirketler)
    sb_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in subeler)
    d_opts = "".join(f"<option value='{y}'>{y}</option>" for y in range(2023, 2031))
    return render_template_string(BASE, content=f"""
    <div class="login-body"><div class="login-box"><h2>Sistem Girişi</h2>{hata}<form method="post">
    <div style="margin-bottom:8px;"><label>Şirket</label><select name="sirket">{s_opts}</select></div>
    <div style="margin-bottom:8px;"><label>Şube</label><select name="sube">{sb_opts}</select></div>
    <div style="margin-bottom:8px;"><label>Dönem</label><select name="donem">{d_opts}</select></div>
    <div style="margin-bottom:8px;"><label>Kullanıcı Adı</label><input name="kullanici" value="admin" required></div>
    <div style="margin-bottom:8px;"><label>Şifre</label><input type="password" name="sifre" required></div>
    <button type="submit" class="login-btn">Giriş Yap</button></form></div></div>""")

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
    <div class="opak-box" style="margin-top:15px;"><legend>Özet Bilgiler</legend><div class="opak-row">
        <div style="flex:1; background:#fff; padding:10px; border:1px solid #ccc; text-align:center;">Kayıtlı Ürün<br><b style="font-size:16px;">{urun_say}</b></div>
        <div style="flex:1; background:#fff; padding:10px; border:1px solid #ccc; text-align:center;">Kayıtlı Cari<br><b style="font-size:16px;">{cari_say}</b></div>
        <div style="flex:1; background:#fff; padding:10px; border:1px solid #ccc; text-align:center;">Kesilen Fatura<br><b style="font-size:16px;">{fatura_say}</b></div>
        <div style="flex:1; background:#fff; padding:10px; border:1px solid #ccc; text-align:center;">Kasa Toplam<br><b style="font-size:16px;color:#27ae60;">{kasa_top:,.2f} TL</b></div>
        <div style="flex:1; background:#fff; padding:10px; border:1px solid #ccc; text-align:center;">Banka Toplam<br><b style="font-size:16px;color:#27ae60;">{banka_top:,.2f} TL</b></div>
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
            conn.close(); return page(f"<div class='container'><div class='opak-box'>Hata: {e} <br><a href='/urunler'>Geri</a></div></div>")
        c.close(); conn.close(); return redirect('/urunler')
    c.execute("SELECT * FROM urunler ORDER BY kod"); rows = c.fetchall(); c.close(); conn.close()
    trs = "".join(f"<tr><td>{r['kod']}</td><td>{r['ad']}</td><td>{r['birim']}</td><td>{r['alis_fiyat']:.2f}</td><td>{r['satis_fiyat']:.2f}</td><td>{r['stok']:.2f}</td></tr>" for r in rows)
    return page(f"""<div class="header-title">Ürün / Stok Kartları</div><div class="container"><div class="opak-box"><form method="post">
    <div class="opak-row"><label>Stok Kodu</label><input name="kod" required><label>Ürün Adı</label><input name="ad" required><label>Birim</label><input name="birim" value="ADET"></div>
    <div class="opak-row"><label>Alış Fiyatı</label><input name="alis_fiyat" type="number" step="0.01" value="0"><label>Satış Fiyatı</label><input name="satis_fiyat" type="number" step="0.01" value="0"><label>Açılış Stok</label><input name="stok" type="number" step="0.01" value="0"></div>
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
            conn.close(); return page(f"<div class='container'><div class='opak-box'>Hata: {e} <br><a href='/cariler'>Geri</a></div></div>")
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
        renk = 'green' if bak >= 0 else 'red'
        trs += f"<tr><td>{r['kod']}</td><td>{r['ad']}</td><td>{r['tip'].upper()}</td><td>{r['iskonto_orani']}%</td><td style='color:{renk};font-weight:bold;'>{bak:,.2f}</td><td><a href='/cariler/{r['id']}/ekstre'>Ekstre</a></td></tr>"
    return page(f"""<div class="header-title">Cari Hesaplar</div><div class="container"><div class="opak-box"><form method="post">
    <div class="opak-row"><label>Cari Kodu</label><input name="kod" required><label>Cari Adı</label><input name="ad" required><label>Tip</label><select name="tip"><option value="musteri">Müşteri</option><option value="tedarikci">Tedarikçi</option></select></div>
    <div class="opak-row"><label>İskonto (%)</label><input name="iskonto_orani" type="number" step="0.01" value="0"><label>Telefon</label><input name="telefon"><label>E-Posta</label><input name="email" type="email"></div>
    <button type="submit">+ Yeni Cari Ekle</button></form></div>
    <table><tr><th>Kod</th><th>Ünvan</th><th>Tip</th><th>İskonto</th><th>Bakiye</th><th>İşlem</th></tr>{trs}</table></div>""")

@app.route('/faturalar')
@login_required
def faturalar():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad, c.kod as cari_kod FROM faturalar f JOIN cariler c ON c.id=f.cari_id ORDER BY f.id DESC"); rows = c.fetchall()
    c.close(); conn.close()
    trs = "".join(f"<tr><td>{r['no']}</td><td>{r['tarih']}</td><td>{r['tip'].upper()}</td><td>{r['cari_kod']} - {r['cari_ad']}</td><td>{r['toplam']:,.2f}</td><td><a href='/fatura/{r['id']}'>Detay</a></td></tr>" for r in rows)
    return page(f"""<div class="header-title">Fatura Listesi</div><div class="container"><div class="opak-box"><a href='/fatura/yeni'><button>+ Yeni Fatura Kes</button></a></div>
    <table><tr><th>Fatura No</th><th>Tarih</th><th>Tip</th><th>Cari Hesap</th><th>Toplam</th><th>İşlem</th></tr>{trs}</table></div>""")

# --- OPAK TARZI DEV FATURA EKRANI ---
@app.route('/fatura/yeni', methods=['GET','POST'])
@login_required
def fatura_yeni():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        tip = request.form['tip']; cari_id = int(request.form['cari_id']); tarih = request.form['tarih']
        urun_ids = request.form.getlist('urun_id'); miktarlar = request.form.getlist('miktar'); fiyatlar = request.form.getlist('birim_fiyat'); kdvs = request.form.getlist('kdv')
        
        if not urun_ids: c.close(); conn.close(); return page("<div class='container'><div class='opak-box'>Faturaya ürün eklemediniz. <a href='/fatura/yeni'>Geri</a></div></div>")
        
        kalemler = []
        for i in range(len(urun_ids)):
            uid = int(urun_ids[i]); mik = float(miktarlar[i]); fiy = float(fiyatlar[i]); kdv = float(kdvs[i])
            c.execute("SELECT * FROM urunler WHERE id=%s",(uid,)); u = c.fetchone()
            if not u: c.close(); conn.close(); return page(f"<div class='container'><div class='opak-box'>Ürün bulunamadı: {uid}</div></div>")
            if tip == 'satis' and mik > u['stok']: c.close(); conn.close(); return page(f"<div class='container'><div class='opak-box'><b>Yetersiz stok:</b> {u['kod']} (Mevcut: {u['stok']})<br><a href='/fatura/yeni'>Geri</a></div></div>")
            kalemler.append((uid, mik, fiy, kdv))
            
        ara_toplam = sum(m*f*(1+k/100) for _,m,f,k in kalemler)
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
    
    urun_json = json.dumps([{'id': u['id'], 'kod': u['kod'], 'ad': u['ad'], 'fiyat': u['satis_fiyat'], 'stok': u['stok']} for u in urun_rows])
    cari_json = json.dumps([{'id': c['id'], 'kod': c['kod'], 'ad': c['ad'], 'iskonto': c['iskonto_orani']} for c in cari_rows])

    html = f"""
    <div class="header-title">Satış Faturası İşlemleri</div>
    <div class="container">
        <form method="post" id="faturaForm">
        
        <!-- ÜST PANEL (Opak Tarzı) -->
        <div class="opak-panel">
            <div class="opak-box" style="flex: 1.5;">
                <legend>Müşteri Bilgileri</legend>
                <div class="opak-row"><label>Cari Kodu</label><input type="text" id="cari_adi_goster" placeholder="Tıklayın..." readonly onclick="openCariModal()" style="background:#fff; cursor:pointer; font-weight:bold; color:#c0392b;"><input type="hidden" name="cari_id" id="cari_id_gizli" required><button type="button" onclick="openCariModal()" style="margin-left:2px; padding:2px 5px;">Seç</button></div>
                <div class="opak-row"><label>Fatura Tipi</label><select name="tip" id="fatura_tipi"><option value="satis">Satış</option><option value="alis">Alış</option></select><label>Tarih</label><input type="date" name="tarih" value="{date.today().isoformat()}" required></div>
                <div class="opak-row"><label>Vade Günü</label><input type="number" value="0"><label>Döviz</label><select><option>TL</option><option>USD</option><option>EUR</option></select><label>Kur</label><input type="number" value="1.0000" step="0.0001"></div>
            </div>
            
            <div class="opak-box" style="flex: 1;">
                <legend>Fatura Bilgileri</legend>
                <div class="opak-row"><label>Depo Seçiniz</label><select><option>MERKEZ</option></select></div>
                <div class="opak-row"><label>Ödeme Tipi</label><select><option>Nakit</option><option>Kredi Kartı</option><option>Havale</option></select></div>
                <div class="opak-row"><label>Açıklama</label><input type="text"></div>
            </div>

            <div class="opak-box" style="flex: 1;">
                <legend>Sevk / İrsaliye Bilgileri</legend>
                <div class="opak-row"><label>İrsaliye No</label><input type="text" placeholder="Opsiyonel"></div>
                <div class="opak-row"><label>Sevk Tarihi</label><input type="date"></div>
                <div class="opak-row"><label>Nakliye</label><input type="text" placeholder="Kargo / Plaka"></div>
            </div>
        </div>

        <!-- ORTA PANEL (Ürün Satırları) -->
        <div class="opak-box" style="padding:0; margin-bottom:5px; border:none;">
            <table class="opak-table" id="fatura_tablosu" style="margin:0; border:none;">
                <thead>
                    <tr style="background:#34495e; color:white;">
                        <th style="width:5%;">Sıra</th>
                        <th style="width:35%;">Stok Kodu / Açıklama</th>
                        <th style="width:10%;">Miktar</th>
                        <th style="width:15%;">Birim Fiyat</th>
                        <th style="width:10%;">KDV %</th>
                        <th style="width:15%;">Tutar</th>
                        <th style="width:5%;">Sil</th>
                    </tr>
                </thead>
                <tbody id="fatura_satirlari">
                    <!-- Satırlar buraya gelecek -->
                </tbody>
            </table>
            <div style="padding:5px; background:#ecf0f1; border:1px solid #bdc3c7; border-top:none; display:flex; gap:5px;">
                <button type="button" onclick="openStokModal()" class="success" style="margin:0;">+ Stok Ekle</button>
                <button type="button" class="gray" style="margin:0;">Excel'den Veri Al</button>
            </div>
        </div>

        <!-- ALT PANEL (Toplamlar) -->
        <div class="opak-panel">
            <div class="opak-box" style="flex: 2; background:#fff;">
                <div class="opak-row"><label style="width:100px;">Ara Toplam:</label> <span id="ara_toplam_goster" style="font-weight:bold;">0,00 TL</span></div>
                <div class="opak-row" id="iskonto_satiri" style="display:none;"><label style="width:100px;">İskonto (<span id="iskonto_orani_goster">0</span>%):</label> <span id="iskonto_tutar_goster" style="color:#e74c3c; font-weight:bold;">0,00 TL</span></div>
                <div class="opak-row"><label style="width:100px;">KDV Toplamı:</label> <span id="kdv_toplam_goster" style="font-weight:bold;">0,00 TL</span></div>
            </div>
            <div class="opak-total-panel" style="flex: 1;">
                <div style="text-align:right;">GENEL TOPLAM<br><span id="genel_toplam_goster">0,00 TL</span></div>
            </div>
        </div>
        
        <div style="text-align:right; margin-top:10px;">
            <button type="submit" style="padding:10px 30px; font-size:16px; background:#c0392b;">Kaydet ve Çık (F5)</button>
        </div>
        </form>
    </div>

    <!-- MODALLAR -->
    <div id="cariModal" class="modal"><div class="modal-content">
        <span class="close" onclick="closeCariModal()">&times;</span><h3>Cari Hesap Ara</h3>
        <input type="text" id="cariAramaKutusu" onkeyup="cariAra()" placeholder="Cari kodu veya adı yazın...">
        <div class="modal-table-container"><table>
            <thead><tr><th>Kod</th><th>Ünvan</th><th>İskonto</th></tr></thead><tbody id="cariListesi"></tbody>
        </table></div>
    </div></div>

    <div id="stokModal" class="modal"><div class="modal-content">
        <span class="close" onclick="closeStokModal()">&times;</span><h3>Stok / Ürün Ara</h3>
        <input type="text" id="stokAramaKutusu" onkeyup="stokAra()" placeholder="Stok kodu veya adı yazın...">
        <div class="modal-table-container"><table>
            <thead><tr><th>Kod</th><th>Ürün Adı</th><th>Fiyat</th><th>Stok</th></tr></thead><tbody id="stokListesi"></tbody>
        </table></div>
    </div></div>

    <script>
    const urunler = {urun_json};
    const cariler = {cari_json};
    let secilenCariIskonto = 0;
    let siraNo = 1;

    function openCariModal() {{ document.getElementById('cariModal').style.display = 'block'; cariAra(); }}
    function closeCariModal() {{ document.getElementById('cariModal').style.display = 'none'; }}
    function cariAra() {{
        const q = document.getElementById('cariAramaKutusu').value.toLowerCase();
        const tbody = document.getElementById('cariListesi'); tbody.innerHTML = '';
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
            tr.innerHTML = `<td>${{u.kod}}</td><td>${{u.ad}}</td><td>${{u.fiyat.toFixed(2)}}</td><td>${{u.stok}}</td>`;
            tbody.appendChild(tr);
        }});
    }}

    function ekleSatir(id, kod, ad, fiyat, stok) {{
        const tbody = document.getElementById('fatura_satirlari');
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td style="text-align:center; vertical-align:middle;" class="sira-no">${{siraNo++}}</td>
            <td>
                <b>${{kod}}</b> - ${{ad}}
                <input type="hidden" name="urun_id" value="${{id}}">
                <br><small style="color:gray;">Stok: ${{stok}}</small>
            </td>
            <td><input type="number" class="fatura-satir-input" name="miktar" value="1" min="0.01" step="0.01" oninput="hesapla()" required></td>
            <td><input type="number" class="fatura-satir-input" name="birim_fiyat" value="${{fiyat}}" min="0" step="0.01" oninput="hesapla()" required></td>
            <td><input type="number" class="fatura-satir-input" name="kdv" value="20" min="0" max="100" step="0.01" oninput="hesapla()" required></td>
            <td style="text-align:right; font-weight:bold; vertical-align:middle;" class="satir_toplam">0,00 TL</td>
            <td style="text-align:center; vertical-align:middle;"><button type="button" onclick="this.closest('tr').remove(); hesapla();" style="background:#e74c3c; padding:2px 6px; margin:0;">X</button></td>
        `;
        tbody.appendChild(tr); closeStokModal(); hesapla();
    }}

    function hesapla() {{
        let araToplam = 0; let kdvToplam = 0;
        const satirlar = document.querySelectorAll('#fatura_satirlari tr');
        
        satirlar.forEach(tr => {{
            const mik = parseFloat(tr.querySelector('input[name="miktar"]').value) || 0;
            const fiy = parseFloat(tr.querySelector('input[name="birim_fiyat"]').value) || 0;
            const kdvOrani = parseFloat(tr.querySelector('input[name="kdv"]').value) || 0;
            
            const sToplam = mik * fiy; // KDV hariç tutar
            const sKdv = sToplam * (kdvOrani/100); // KDV tutarı
            
            tr.querySelector('.satir_toplam').innerText = (sToplam + sKdv).toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}}) + ' TL';
            
            araToplam += sToplam;
            kdvToplam += sKdv;
        }});

        let iskontoTutar = 0;
        if (secilenCariIskonto > 0) {{
            document.getElementById('iskonto_satiri').style.display = 'flex';
            document.getElementById('iskonto_orani_goster').innerText = secilenCariIskonto;
            iskontoTutar = araToplam * (secilenCariIskonto / 100);
            document.getElementById('iskonto_tutar_goster').innerText = iskontoTutar.toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}}) + ' TL';
        }} else {{
            document.getElementById('iskonto_satiri').style.display = 'none';
        }}

        const genelToplam = (araToplam - iskontoTutar) + kdvToplam;
        
        document.getElementById('ara_toplam_goster').innerText = araToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}}) + ' TL';
        document.getElementById('kdv_toplam_goster').innerText = kdvToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}}) + ' TL';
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
    if not f: return page("<div class='container'><div class='opak-box'>Fatura yok</div></div>")
    trs = "".join(f"<tr><td>{k['ukod']}</td><td>{k['uad']}</td><td>{k['miktar']}</td><td>{k['birim_fiyat']:.2f}</td><td>{k['kdv_orani']}%</td><td>{(k['miktar']*k['birim_fiyat']*(1+k['kdv_orani']/100)):.2f}</td></tr>" for k in kalemler)
    return page(f"""<div class="header-title">Fatura Detayı: {f['no']}</div><div class="container">
    <div class="opak-box"><div class="opak-row">
        <div style="flex:1;"><b>Fatura No:</b> {f['no']}</div><div style="flex:1;"><b>Tarih:</b> {f['tarih']}</div><div style="flex:1;"><b>Tip:</b> {f['tip'].upper()}</div><div style="flex:2;"><b>Cari:</b> {f['cari_kod']} - {f['cari_ad']}</div>
    </div><div style="margin-top:10px;font-size:18px;font-weight:bold;color:#c0392b; text-align:right;">Genel Toplam: {f['toplam']:,.2f} TL</div></div>
    <table><tr><th>Kod</th><th>Ürün / Hizmet</th><th>Miktar</th><th>Birim Fiyat</th><th>KDV</th><th>Satır Toplamı</th></tr>{trs}</table>
    <br><a href='/faturalar'><button>Geri Dön</button></a><button onclick='window.print()' style="background:#f39c12;">Yazdır</button></div>""")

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
        except Exception as e: c.close(); conn.close(); return page(f"<div class='container'><div class='opak-box'>Hata: {e} <a href='/kasa'>Geri</a></div></div>")
        c.close(); conn.close(); return redirect('/kasa')
    c.execute("SELECT * FROM kasa ORDER BY ad"); kasalar = c.fetchall()
    c.execute("SELECT * FROM banka ORDER BY ad"); bankalar = c.fetchall()
    c.close(); conn.close()
    k_tr = "".join(f"<tr><td>{k['ad']}</td><td>{k['bakiye']:,.2f}</td></tr>" for k in kasalar); b_tr = "".join(f"<tr><td>{b['ad']}</td><td>{b['iban'] or '-'}</td><td>{b['bakiye']:,.2f}</td></tr>" for b in bankalar)
    return page(f"""<div class="header-title">Kasa & Banka Tanımları</div><div class="container"><div class="opak-box"><form method="post">
    <div class="opak-row"><label>Tip</label><select name="tip"><option value="kasa">Nakit Kasa</option><option value="banka">Banka Hesabı</option></select><label>Ad</label><input name="ad" required><label>IBAN (Banka)</label><input name="iban"><label>Açılış Bakiyesi</label><input name="bakiye" type="number" step="0.01" value="0"></div>
    <button type="submit">+ Ekle</button></form></div>
    <h3>Nakit Kasalar</h3><table><tr><th>Kasa Adı</th><th>Bakiye</th></tr>{k_tr}</table>
    <h3 style="margin-top:15px;">Banka Hesapları</h3><table><tr><th>Banka Adı</th><th>IBAN</th><th>Bakiye</th></tr>{b_tr}</table></div>""")

@app.route('/tahsilat', methods=['GET','POST'])
@login_required
def tahsilat():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        kasa_id = request.form.get('kasa_id') or None; banka_id = request.form.get('banka_id') or None
        if (kasa_id and banka_id) or (not kasa_id and not banka_id): c.close(); conn.close(); return page("<div class='container'><div class='opak-box'>Kasa VEYA banka seçilmeli. <a href='/tahsilat'>Geri</a></div></div>")
        tutar = float(request.form['tutar'])
        if tutar <= 0: c.close(); conn.close(); return page("<div class='container'><div class='opak-box'>Tutar 0'dan büyük olmalı. <a href='/tahsilat'>Geri</a></div></div>")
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
    return page(f"""<div class="header-title">Tahsilat İşlemleri</div><div class="container"><div class="opak-box"><form method="post">
    <div class="opak-row"><label>Müşteri</label><select name="cari_id" required>{m_opts}</select><label>Tarih</label><input type="date" name="tarih" value="{date.today().isoformat()}" required><label>Tutar</label><input name="tutar" type="number" step="0.01" required><label>Ödeme Şekli</label><select name="tip"><option value="nakit">Nakit</option><option value="havale">Havale/EFT</option><option value="cek">Çek</option><option value="senet">Senet</option></select></div>
    <div class="opak-row"><label>Kasa</label><select name="kasa_id"><option value="">-</option>{k_opts}</select><label>Banka</label><select name="banka_id"><option value="">-</option>{b_opts}</select><label>Açıklama</label><input name="aciklama"></div>
    <button type="submit">+ Tahsilat Kaydet</button></form></div>
    <table><tr><th>Tarih</th><th>Cari Hesap</th><th>Tutar</th><th>Tip</th><th>Hesap</th></tr>{trs}</table></div>""")

@app.route('/odeme', methods=['GET','POST'])
@login_required
def odeme():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        kasa_id = request.form.get('kasa_id') or None; banka_id = request.form.get('banka_id') or None
        if (kasa_id and banka_id) or (not kasa_id and not banka_id): c.close(); conn.close(); return page("<div class='container'><div class='opak-box'>Kasa VEYA banka seçilmeli. <a href='/odeme'>Geri</a></div></div>")
        tutar = float(request.form['tutar'])
        if tutar <= 0: c.close(); conn.close(); return page("<div class='container'><div class='opak-box'>Tutar 0'dan büyük olmalı. <a href='/odeme'>Geri</a></div></div>")
        uyari = ""
        if kasa_id:
            c.execute("SELECT bakiye FROM kasa WHERE id=%s",(kasa_id,)); kb = c.fetchone()['bakiye']
            if kb < tutar: uyari = f"<div class='container'><div class='opak-box' style='color:red;'>Uyarı: Kasa bakiyesi yetersiz (mevcut {kb:.2f}). Yine de kaydedildi.</div></div>"
            c.execute("UPDATE kasa SET bakiye=bakiye-%s WHERE id=%s",(tutar,kasa_id))
        if banka_id:
            c.execute("SELECT bakiye FROM banka WHERE id=%s",(banka_id,)); bb = c.fetchone()['bakiye']
            if bb < tutar: uyari = f"<div class='container'><div class='opak-box' style='color:red;'>Uyarı: Banka bakiyesi yetersiz (mevcut {bb:.2f}). Yine de kaydedildi.</div></div>"
            c.execute("UPDATE banka SET bakiye=bakiye-%s WHERE id=%s",(tutar,banka_id))
        c.execute("INSERT INTO odeme(cari_id,tarih,tutar,tip,kasa_id,banka_id,aciklama) VALUES (%s,%s,%s,%s,%s,%s,%s)", (request.form['cari_id'], request.form['tarih'], tutar, request.form['tip'], kasa_id, banka_id, request.form.get('aciklama','')))
        conn.commit(); c.close(); conn.close()
        if uyari: return page(uyari + "<div class='container'><div class='opak-box'><a href='/odeme'>Geri</a></div></div>")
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
    return page(f"""<div class="header-title">Ödeme İşlemleri</div><div class="container"><div class="opak-box"><form method="post">
    <div class="opak-row"><label>Tedarikçi</label><select name="cari_id" required>{t_opts}</select><label>Tarih</label><input type="date" name="tarih" value="{date.today().isoformat()}" required><label>Tutar</label><input name="tutar" type="number" step="0.01" required><label>Ödeme Şekli</label><select name="tip"><option value="nakit">Nakit</option><option value="havale">Havale/EFT</option><option value="cek">Çek</option><option value="senet">Senet</option></select></div>
    <div class="opak-row"><label>Kasa</label><select name="kasa_id"><option value="">-</option>{k_opts}</select><label>Banka</label><select name="banka_id"><option value="">-</option>{b_opts}</select><label>Açıklama</label><input name="aciklama"></div>
    <button type="submit" class="danger">- Ödeme Yap</button></form></div>
    <table><tr><th>Tarih</th><th>Cari Hesap</th><th>Tutar</th><th>Tip</th><th>Hesap</th></tr>{trs}</table></div>""")

@app.route('/cariler/<int:cid>/ekstre')
@login_required
def cari_ekstre(cid):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM cariler WHERE id=%s",(cid,)); cari = c.fetchone()
    if not cari: c.close(); conn.close(); return page("<div class='container'><div class='opak-box'>Cari yok</div></div>")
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
    if cari['tip'] == 'musteri': yorum = f"<span style='color:green;font-weight:bold;'>Müşteri bize borçlu: {bakiye:,.2f} TL</span>" if bakiye >= 0 else f"<span style='color:red;font-weight:bold;'>Biz müşteriye borçluyuz: {abs(bakiye):,.2f} TL</span>"
    else: yorum = f"<span style='color:green;font-weight:bold;'>Tedarikçi bize borçlu: {bakiye:,.2f} TL</span>" if bakiye >= 0 else f"<span style='color:red;font-weight:bold;'>Biz tedarikçiye borçluyuz: {abs(bakiye):,.2f} TL</span>"
    c.close(); conn.close()
    return page(f"""<div class="header-title">Cari Ekstre: {cari['kod']} - {cari['ad']}</div><div class="container">
    <div class="opak-box"><div class="opak-row"><label>Tip:</label> {cari['tip'].upper()} <label>İskonto:</label> %{cari['iskonto_orani']} <label>Telefon:</label> {cari['telefon'] or '-'}</div></div>
    <table><tr><th>Tarih</th><th>Hareket Türü</th><th>Belge / Açıklama</th><th>Borç</th><th>Alacak</th></tr>{trs}<tr style="background:#ecf0f1;font-weight:bold;"><td colspan="3" style="text-align:right;">TOPLAMLAR</td><td>{tb:,.2f}</td><td>{ta:,.2f}</td></tr></table>
    <div class="opak-box" style="margin-top:10px;"><div class="opak-row"><label>Bakiye:</label> <span style="font-size:16px;">{bakiye:,.2f} TL</span></div><div class="opak-row"><label>Durum:</label> {yorum}</div></div>
    <a href='/cariler'><button>Geri Dön</button></a><button onclick='window.print()' style="background:#f39c12;">Yazdır</button></div>""")

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)
