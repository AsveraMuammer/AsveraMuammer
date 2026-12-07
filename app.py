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
/* Birebir Opak Masaüstü Görünümü */
body{font-family:'Tahoma', 'Segoe UI', sans-serif;margin:0;background:#d4d0c8;color:#000; font-size: 11px; overflow-x: hidden;}
.navbar{background:#2b579a;padding:5px 10px;display:flex;align-items:center;justify-content:space-between;color:white; font-size:12px;}
.navbar a{color:white;margin-right:10px;text-decoration:none;font-weight:bold;}
.menubar { background: #ece9d8; padding: 3px 10px; border-bottom: 1px solid #aca899; display:flex; gap:15px; font-size:12px; font-weight:bold;}
.menubar a { color: #000; text-decoration: none; }
.container{ padding: 2px; }

/* Tablo ve Form Öğeleri */
table{border-collapse:collapse;width:100%;background:#fff;font-size:11px;}
th,td{border:1px solid #aca899;padding:2px 4px;text-align:left; white-space: nowrap;}
th{background:#ece9d8;font-weight:normal;}
input,select{padding:2px;margin:0;box-sizing:border-box;border:1px solid #7f9db9;font-family:inherit; font-size:11px; height:20px;}
input:focus, select:focus { outline: 1px solid #2b579a; }
button{padding:2px 8px;background:#ece9d8;color:#000;border:1px solid #aca899;cursor:pointer;font-family:inherit; font-size:11px; height:22px;}
button:active { border: 1px solid #000; background:#d4d0c8; }
button.blue { background: #2b579a; color: white; border: 1px solid #000; }

/* Opak Fatura Ekranı Yerleşimi */
.opak-top-panel { display: flex; gap: 2px; margin-bottom: 2px; }
.opak-box { border: 1px solid #aca899; background: #ece9d8; padding: 3px; flex: 1; }
.opak-box-title { font-weight: bold; color: #000; padding: 0 3px; font-size: 11px; margin-bottom: 2px; }
.opak-row { display: flex; gap: 2px; margin-bottom: 1px; align-items: center; }
.opak-row label { width: 75px; text-align: right; font-size: 11px; padding-right: 2px;}
.opak-row input, .opak-row select { flex: 1; width: 100%; min-width: 0; }
.opak-row .btn-sec { width: 30px; flex: none; padding: 0; height: 20px; font-size:10px;}

/* Grid (Orta Alan) */
.grid-container { height: 250px; overflow-y: auto; border: 1px solid #aca899; background: #fff; margin-bottom:2px;}
.grid-table th { position: sticky; top: 0; z-index: 1; background: #ece9d8; border-right:1px solid #aca899; border-bottom:1px solid #aca899;}
.grid-table td { border-right:1px solid #eee; border-bottom:1px solid #eee;}
.grid-table tr:nth-child(even) { background-color: #f7f7f7; }
.grid-table tr.selected { background-color: #2b579a; color: white; }
.fatura-satir-input { width: 100%; height: 18px; padding: 0; border: none; background: transparent; }
.fatura-satir-input:focus { background: #fff; border: 1px solid #2b579a; }

/* Alt Panel (Toplamlar ve İskontolar) */
.opak-bottom-panel { display: flex; gap: 2px; }
.opak-bottom-left { flex: 1; border: 1px solid #aca899; background: #ece9d8; padding: 3px; }
.opak-bottom-right { flex: 1.2; border: 1px solid #aca899; background: #ece9d8; padding: 3px; display: flex; gap: 10px;}
.iskonto-row { display:flex; align-items:center; gap: 2px; margin-bottom: 2px;}
.iskonto-row label { width: 70px; text-align: right;}
.iskonto-row input { width: 60px; text-align: right; flex:none;}
.totals-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 2px; width: 100%;}
.total-row { display: flex; justify-content: space-between; border-bottom: 1px solid #ccc; padding: 1px 0;}
.total-row b { text-align: right; }

/* Modal */
.modal { display: none; position: fixed; z-index: 1000; left: 0; top: 0; width: 100%; height: 100%; background-color: rgba(0,0,0,0.3); }
.modal-content { background-color: #ece9d8; margin: 5% auto; padding: 2px; border: 2px solid #2b579a; width: 60%; box-shadow: 2px 2px 10px rgba(0,0,0,0.5); }
.modal-header { background: #2b579a; color: white; padding: 3px 5px; font-weight: bold; display:flex; justify-content:space-between;}
.modal-header .close { cursor: pointer; color: white; font-weight:bold;}
.modal-body { padding: 5px; background:#fff;}
.modal-table-container { max-height: 300px; overflow-y: auto; margin-top: 5px; }
.modal-table-container tr { cursor: pointer; }
.modal-table-container tr:hover { background-color: #2b579a; color: white; }
</style>
</head><body>
{% if session.get('logged_in') %}
<div class="navbar">
    <div>
        <a href="/">ASVERA ERP V1.0</a>
    </div>
    <div>
        <span>{{ session.get('sirket') }} | {{ session.get('sube') }} | Dönem: {{ session.get('donem') }}</span>
        <a href="/cikis" style="background:red;padding:2px 5px;margin-left:10px;">Çıkış</a>
    </div>
</div>
<div class="menubar">
    <a href="/">Hızlı Menü</a>
    <a href="/fatura/yeni">Yeni Satış Faturası</a>
    <a href="/faturalar">Fatura Listesi</a>
    <a href="/cariler">Cariler</a>
    <a href="/urunler">Stoklar</a>
    <a href="/kasa">Kasa/Banka</a>
</div>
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
            hata = "<p style='color:red;font-size:12px;'>Hatalı giriş!</p>"
    c.execute("SELECT * FROM sirketler"); sirketler = c.fetchall()
    c.execute("SELECT * FROM subeler"); subeler = c.fetchall()
    c.close(); conn.close()
    s_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in sirketler)
    sb_opts = "".join(f"<option value='{s['ad']}'>{s['ad']}</option>" for s in subeler)
    d_opts = "".join(f"<option value='{y}'>{y}</option>" for y in range(2023, 2031))
    return render_template_string(BASE, content=f"""
    <div style="background:#2b579a; height:100vh; display:flex; align-items:center; justify-content:center;">
    <div style="background:#ece9d8; padding:20px; border:2px solid #aca899; width:300px; box-shadow:5px 5px 15px rgba(0,0,0,0.5);">
    <h3 style="margin-top:0; text-align:center;">Sistem Girişi</h3>{hata}<form method="post">
    <div style="margin-bottom:5px; display:flex; align-items:center;"><label style="width:80px;">Şirket:</label><select name="sirket" style="flex:1;">{s_opts}</select></div>
    <div style="margin-bottom:5px; display:flex; align-items:center;"><label style="width:80px;">Şube:</label><select name="sube" style="flex:1;">{sb_opts}</select></div>
    <div style="margin-bottom:5px; display:flex; align-items:center;"><label style="width:80px;">Dönem:</label><select name="donem" style="flex:1;">{d_opts}</select></div>
    <div style="margin-bottom:5px; display:flex; align-items:center;"><label style="width:80px;">Kullanıcı:</label><input name="kullanici" value="admin" required style="flex:1;"></div>
    <div style="margin-bottom:10px; display:flex; align-items:center;"><label style="width:80px;">Şifre:</label><input type="password" name="sifre" required style="flex:1;"></div>
    <button type="submit" class="blue" style="width:100%; height:30px;">Giriş Yap</button></form></div></div>""")

@app.route('/cikis')
def cikis():
    session.clear()
    return redirect('/login')

@app.route('/')
@login_required
def index():
    return page("""
    <div class="container" style="padding:20px; text-align:center;">
        <h2>ASVERA ERP Hızlı Menü</h2>
        <p>Yukarıdaki menüyü kullanarak işlemlerinize devam edebilirsiniz.</p>
        <a href="/fatura/yeni"><button class="blue" style="padding:20px; font-size:16px;">Yeni Fatura Kes</button></a>
    </div>""")

# --- OPAK BİREBİR FATURA EKRANI ---
@app.route('/fatura/yeni', methods=['GET','POST'])
@login_required
def fatura_yeni():
    conn = get_db(); c = conn.cursor()
    
    if request.method == 'POST':
        tip = request.form['tip']; cari_id = int(request.form['cari_id']); tarih = request.form['tarih']
        urun_ids = request.form.getlist('urun_id'); miktarlar = request.form.getlist('miktar'); fiyatlar = request.form.getlist('birim_fiyat'); kdvs = request.form.getlist('kdv')
        
        if not urun_ids: c.close(); conn.close(); return page("<div class='container'><div class='opak-box'>Ürün eklemediniz.</div></div>")
        
        kalemler = []
        for i in range(len(urun_ids)):
            uid = int(urun_ids[i]); mik = float(miktarlar[i]); fiy = float(fiyatlar[i]); kdv = float(kdvs[i])
            c.execute("SELECT * FROM urunler WHERE id=%s",(uid,)); u = c.fetchone()
            if not u: c.close(); conn.close(); return page(f"<div class='container'><div class='opak-box'>Ürün bulunamadı!</div></div>")
            if tip == 'satis' and mik > u['stok']: c.close(); conn.close(); return page(f"<div class='container'><div class='opak-box'>Yetersiz stok: {u['kod']}</div></div>")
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
    <div class="container">
        <div class="opak-box-title" style="font-size:12px; margin-bottom:5px; background:#2b579a; color:white; padding:3px;">Yeni Satış Faturası</div>
        <form method="post" id="faturaForm">
        
        <div class="opak-top-panel">
            <!-- Müşteri Bilgileri -->
            <div class="opak-box" style="flex: 1.5;">
                <div class="opak-box-title">Müşteri Bilgileri</div>
                <div class="opak-row"><label>Fatura No</label><input type="text" value="OTOMATİK" readonly style="background:#eee;"><label>İşlem Tipi</label><select><option>Normal</option></select></div>
                <div class="opak-row"><label>Cari Kodu</label><input type="text" id="cari_adi_goster" placeholder="Seçiniz..." readonly onclick="openCariModal()" style="background:#fff; cursor:pointer;"><input type="hidden" name="cari_id" id="cari_id_gizli" required><button type="button" class="btn-sec" onclick="openCariModal()">Seç</button><button type="button" class="btn-sec">Ekle</button><button type="button" class="btn-sec">Sil</button><button type="button" class="btn-sec">Detay</button></div>
                <div class="opak-row"><label>Plasiyer</label><select><option>YOK</option></select><label>Adres</label><input type="text" value="-" readonly style="background:#eee;"></div>
                <div class="opak-row"><label>Fatura Tipi</label><select name="tip" id="fatura_tipi"><option value="satis">Satış</option><option value="alis">Alış</option></select><label>Tarih</label><input type="date" name="tarih" id="f_tarih" value="{date.today().isoformat()}" required><label>Saat</label><input type="time" value="{datetime.now().strftime('%H:%M')}"></div>
                <div class="opak-row"><label>Vade Günü</label><input type="number" id="vade_gun" value="0" onchange="hesaplaVade()"><label>Vade Tarihi</label><input type="date" id="vade_tarihi"><label>Döviz</label><select><option>TL</option></select><label>Kur</label><input type="text" value="1,0000" style="width:50px;"></div>
            </div>
            
            <!-- Fatura Bilgileri -->
            <div class="opak-box" style="flex: 1;">
                <div class="opak-box-title">Fatura Bilgileri</div>
                <div class="opak-row"><label>Depo Seçiniz</label><select><option>MERKEZ</option></select></div>
                <div class="opak-row"><label>Belge Tipi</label><select><option>YOK</option></select></div>
                <div class="opak-row"><label>Ödeme Tipi</label><select><option>YOK</option></select></div>
                <div class="opak-row"><label>Ödeme Kanalı</label><select><option>YOK</option></select></div>
                <div class="opak-row"><label>Açıklama</label><input type="text"></div>
            </div>

            <!-- Sevk Bilgileri -->
            <div class="opak-box" style="flex: 1;">
                <div class="opak-box-title">Sevk / İrsaliye Bilgileri</div>
                <div class="opak-row"><label>İrsaliye No</label><input type="text" placeholder="-"></div>
                <div class="opak-row"><label>Sevk Tarihi</label><input type="date"></div>
                <div class="opak-row"><label>Nakliye</label><input type="text" placeholder="-"></div>
                <div class="opak-row"><label>Dosya Ekleri</label><button type="button">Seç</button></div>
            </div>
        </div>

        <!-- Orta Panel (Ürün Grid) -->
        <div style="display:flex; gap:2px; margin-bottom:2px;">
            <button type="button" onclick="openStokModal()">Satır Ekle (Insert)</button>
            <button type="button">Satır Sil (Ctrl+Delete)</button>
            <button type="button">Listeyi Büyüt (F4)</button>
            <button type="button">Excelden Veri Al</button>
        </div>
        <div class="grid-container">
            <table class="grid-table" id="fatura_tablosu">
                <thead>
                    <tr>
                        <th style="width:30px;">Sıra</th>
                        <th style="width:80px;">Ürün Tipi</th>
                        <th style="width:100px;">Stok Kodu</th>
                        <th>Stok Adı</th>
                        <th>Açıklama 1</th>
                        <th style="width:50px;">K.D.V</th>
                        <th style="width:80px;">Miktar</th>
                        <th style="width:80px;">Fiyat</th>
                        <th style="width:80px;">Tutar</th>
                        <th style="width:30px;">Sil</th>
                    </tr>
                </thead>
                <tbody id="fatura_satirlari">
                    <!-- Satırlar buraya -->
                </tbody>
            </table>
        </div>

        <!-- Alt Panel (İskontolar ve Toplamlar) -->
        <div class="opak-bottom-panel">
            <div class="opak-bottom-left">
                <div class="opak-box-title">Alt Toplam Bilgileri</div>
                <div class="iskonto-row"><label>Satır İskonto</label><input type="number" id="isk_satir" value="0" oninput="hesapla()" step="0.01"><label>İskonto (%)</label><input type="number" id="isk_satir_oran" value="0" oninput="hesapla()" step="0.01"></div>
                <div class="iskonto-row"><label>Alt İskonto 1</label><input type="number" id="isk_alt1" value="0" oninput="hesapla()" step="0.01"><input type="text" readonly style="width:40px; background:#eee;"></div>
                <div class="iskonto-row"><label>Alt İskonto 2</label><input type="number" id="isk_alt2" value="0" oninput="hesapla()" step="0.01"><input type="text" readonly style="width:40px; background:#eee;"></div>
                <div class="iskonto-row"><label>Alt İskonto 3</label><input type="number" id="isk_alt3" value="0" oninput="hesapla()" step="0.01"><input type="text" readonly style="width:40px; background:#eee;"></div>
                <div style="margin-top:10px; display:flex; gap:5px;">
                    <button type="button" class="blue" style="flex:1;">Sil (F8)</button>
                    <button type="button" style="flex:1;">Basım (Ctrl+P)</button>
                </div>
            </div>
            
            <div class="opak-bottom-right">
                <div class="totals-grid">
                    <div>
                        <div class="total-row"><span>O.T.V Matrahı</span> <input type="text" value="0,00" readonly style="width:70px; text-align:right;"></div>
                        <div class="total-row"><span>O.T.V 1</span> <input type="text" value="0,00" readonly style="width:70px; text-align:right;"></div>
                        <div class="total-row"><span>O.T.V 2</span> <input type="text" value="0,00" readonly style="width:70px; text-align:right;"></div>
                        <div class="total-row"><span>O.T.V 3</span> <input type="text" value="0,00" readonly style="width:70px; text-align:right;"></div>
                    </div>
                    <div>
                        <div class="total-row"><span>KDV 1</span> <input type="text" value="0,00" readonly style="width:70px; text-align:right;"></div>
                        <div class="total-row"><span>KDV 2</span> <input type="text" value="0,00" readonly style="width:70px; text-align:right;"></div>
                        <div class="total-row"><span>KDV 3</span> <input type="text" value="0,00" readonly style="width:70px; text-align:right;"></div>
                        <div class="total-row"><span>Brüt Toplam</span> <input type="text" id="t_brut" value="0,00" readonly style="width:70px; text-align:right; font-weight:bold;"></div>
                    </div>
                    <div>
                        <div class="total-row"><span>İskonto Tutarı</span> <input type="text" id="t_iskonto" value="0,00" readonly style="width:70px; text-align:right; color:red;"></div>
                        <div class="total-row"><span>Ara Toplam</span> <input type="text" id="t_ara" value="0,00" readonly style="width:70px; text-align:right; font-weight:bold;"></div>
                        <div class="total-row"><span>Toplam K.D.V</span> <input type="text" id="t_kdv" value="0,00" readonly style="width:70px; text-align:right;"></div>
                        <div class="total-row"><span>Tevkifat</span> <input type="text" value="0,00" readonly style="width:70px; text-align:right;"></div>
                        <div class="total-row" style="font-size:14px; color:red; margin-top:5px;"><b>Genel Toplam</b> <input type="text" id="t_genel" value="0,00" readonly style="width:80px; text-align:right; font-weight:bold; color:red;"></div>
                    </div>
                </div>
            </div>
        </div>
        
        <div style="text-align:right; margin-top:5px;">
            <button type="submit" class="blue" style="padding:5px 20px; font-size:14px;">Kaydet ve Çık (F5)</button>
            <button type="button" style="padding:5px 20px; font-size:14px;">Kaydet (F5)</button>
        </div>
        </form>
    </div>

    <!-- Modallar -->
    <div id="cariModal" class="modal"><div class="modal-content">
        <div class="modal-header"><span>Cari Hesap Ara</span><span class="close" onclick="closeCariModal()">X</span></div>
        <div class="modal-body">
            <input type="text" id="cariAramaKutusu" onkeyup="cariAra()" placeholder="Cari kodu veya adı yazın..." style="width:100%; margin-bottom:5px;">
            <div class="modal-table-container"><table>
                <thead><tr><th>Kod</th><th>Ünvan</th><th>İskonto</th></tr></thead><tbody id="cariListesi"></tbody>
            </table></div>
        </div>
    </div></div>

    <div id="stokModal" class="modal"><div class="modal-content">
        <div class="modal-header"><span>Stok / Ürün Ara</span><span class="close" onclick="closeStokModal()">X</span></div>
        <div class="modal-body">
            <input type="text" id="stokAramaKutusu" onkeyup="stokAra()" placeholder="Stok kodu veya adı yazın..." style="width:100%; margin-bottom:5px;">
            <div class="modal-table-container"><table>
                <thead><tr><th>Kod</th><th>Ürün Adı</th><th>Fiyat</th><th>Stok</th></tr></thead><tbody id="stokListesi"></tbody>
            </table></div>
        </div>
    </div></div>

    <script>
    const urunler = {urun_json};
    const cariler = {cari_json};
    let secilenCariIskonto = 0;
    let siraNo = 1;

    // Vade Hesaplama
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
            tr.innerHTML = `<td>${{c.kod}}</td><td>${{c.ad}}</td><td>%${{c.iskonto}}</td>`;
            tbody.appendChild(tr);
        }});
    }}
    function secCari(id, kod, ad, iskonto) {{
        document.getElementById('cari_id_gizli').value = id;
        document.getElementById('cari_adi_goster').value = kod + ' - ' + ad;
        secilenCariIskonto = iskonto;
        // Cari iskontosunu alttaki "Alt İskonto 1" alanına otomatik yaz (Opak mantığı)
        document.getElementById('isk_alt1').value = iskonto;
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
            <td style="text-align:center;" class="sira-no">${{siraNo++}}</td>
            <td>Malzeme</td>
            <td><b>${{kod}}</b><input type="hidden" name="urun_id" value="${{id}}"></td>
            <td>${{ad}} <small style="color:gray;">(Stok: ${{stok}})</small></td>
            <td></td>
            <td><input type="number" class="fatura-satir-input" name="kdv" value="20" min="0" max="100" step="0.01" oninput="hesapla()" required></td>
            <td><input type="number" class="fatura-satir-input" name="miktar" value="1" min="0.01" step="0.01" oninput="hesapla()" required></td>
            <td><input type="number" class="fatura-satir-input" name="birim_fiyat" value="${{fiyat}}" min="0" step="0.01" oninput="hesapla()" required></td>
            <td style="text-align:right; font-weight:bold;" class="satir_toplam">0,00</td>
            <td style="text-align:center;"><button type="button" onclick="this.closest('tr').remove(); hesapla();" style="color:red; border:none; background:transparent; font-weight:bold; cursor:pointer;">X</button></td>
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
            
            tr.querySelector('.satir_toplam').innerText = sToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2, maximumFractionDigits:2}});
            
            brutToplam += sToplam;
            kdvToplam += sKdv;
        }});

        // Elle girilen iskontoları topla (Satır İskontosu ve Alt İskontolar 1,2,3)
        const iskSatir = parseFloat(document.getElementById('isk_satir').value) || 0;
        const iskAlt1 = parseFloat(document.getElementById('isk_alt1').value) || 0; // Cari iskontosu buraya geliyor
        const iskAlt2 = parseFloat(document.getElementById('isk_alt2').value) || 0;
        const iskAlt3 = parseFloat(document.getElementById('isk_alt3').value) || 0;
        
        const toplamIskontoTutar = iskSatir + iskAlt1 + iskAlt2 + iskAlt3;
        
        const araToplam = brutToplam - toplamIskontoTutar;
        
        // KDV'yi iskontodan sonra yeniden hesapla (Basit orantı)
        let yeniKdvToplam = 0;
        if(brutToplam > 0) {{
             yeniKdvToplam = kdvToplam * (araToplam / brutToplam);
        }}

        const genelToplam = araToplam + yeniKdvToplam;
        
        document.getElementById('t_brut').value = brutToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}});
        document.getElementById('t_iskonto').value = toplamIskontoTutar.toLocaleString('tr-TR', {{minimumFractionDigits:2}});
        document.getElementById('t_ara').value = araToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}});
        document.getElementById('t_kdv').value = yeniKdvToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}});
        document.getElementById('t_genel').value = genelToplam.toLocaleString('tr-TR', {{minimumFractionDigits:2}});
    }}
    </script>
    """
    return page(html)

# (Diğer rotalar - cariler, urunler vb. aynı kalacak, kodun uzamaması için buraya kısaca ekliyorum, sen tam kodu yapıştır)
@app.route('/urunler', methods=['GET','POST'])
@login_required
def urunler():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        c.execute("INSERT INTO urunler(kod,ad,birim,alis_fiyat,satis_fiyat,stok) VALUES (%s,%s,%s,%s,%s,%s)", (request.form['kod'], request.form['ad'], request.form['birim'], float(request.form['alis_fiyat']), float(request.form['satis_fiyat']), float(request.form['stok'])))
        conn.commit(); c.close(); conn.close(); return redirect('/urunler')
    c.execute("SELECT * FROM urunler ORDER BY kod"); rows = c.fetchall(); c.close(); conn.close()
    trs = "".join(f"<tr><td>{r['kod']}</td><td>{r['ad']}</td><td>{r['stok']}</td><td>{r['satis_fiyat']}</td></tr>" for r in rows)
    return page(f"<div class='container'><div class='opak-box-title'>Stok Kartları</div><form method='post'><input name='kod' placeholder='Kod' required><input name='ad' placeholder='Ad' required><input name='birim' value='ADET'><input name='alis_fiyat' value='0'><input name='satis_fiyat' value='0'><input name='stok' value='0'><button type='submit'>Ekle</button></form><table><tr><th>Kod</th><th>Ad</th><th>Stok</th><th>Fiyat</th></tr>{trs}</table></div>")

@app.route('/cariler', methods=['GET','POST'])
@login_required
def cariler():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        c.execute("INSERT INTO cariler(kod,ad,tip,iskonto_orani) VALUES (%s,%s,%s,%s)", (request.form['kod'], request.form['ad'], request.form['tip'], float(request.form['iskonto_orani'])))
        conn.commit(); c.close(); conn.close(); return redirect('/cariler')
    c.execute("SELECT * FROM cariler ORDER BY kod"); rows = c.fetchall(); c.close(); conn.close()
    trs = "".join(f"<tr><td>{r['kod']}</td><td>{r['ad']}</td><td>{r['tip']}</td><td>{r['iskonto_orani']}%</td></tr>" for r in rows)
    return page(f"<div class='container'><div class='opak-box-title'>Cari Kartlar</div><form method='post'><input name='kod' placeholder='Kod' required><input name='ad' placeholder='Ad' required><select name='tip'><option value='musteri'>Müşteri</option><option value='tedarikci'>Tedarikçi</option></select><input name='iskonto_orani' value='0' placeholder='İsk%'><button type='submit'>Ekle</button></form><table><tr><th>Kod</th><th>Ad</th><th>Tip</th><th>İsk%</th></tr>{trs}</table></div>")

@app.route('/faturalar')
@login_required
def faturalar():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad FROM faturalar f JOIN cariler c ON c.id=f.cari_id ORDER BY f.id DESC"); rows = c.fetchall(); c.close(); conn.close()
    trs = "".join(f"<tr><td>{r['no']}</td><td>{r['tarih']}</td><td>{r['cari_ad']}</td><td>{r['toplam']}</td><td><a href='/fatura/{r['id']}'>Detay</a></td></tr>" for r in rows)
    return page(f"<div class='container'><div class='opak-box-title'>Fatura Listesi</div><table><tr><th>No</th><th>Tarih</th><th>Cari</th><th>Toplam</th><th>İşlem</th></tr>{trs}</table></div>")

@app.route('/fatura/<int:fid>')
@login_required
def fatura_detay(fid):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad FROM faturalar f JOIN cariler c ON c.id=f.cari_id WHERE f.id=%s",(fid,)); f = c.fetchone()
    c.execute("SELECT k.*, u.ad as uad FROM fatura_kalemleri k JOIN urunler u ON u.id=k.urun_id WHERE k.fatura_id=%s",(fid,)); kalemler = c.fetchall()
    c.close(); conn.close()
    trs = "".join(f"<tr><td>{k['uad']}</td><td>{k['miktar']}</td><td>{k['birim_fiyat']}</td><td>{k['kdv_orani']}%</td></tr>" for k in kalemler)
    return page(f"<div class='container'><div class='opak-box-title'>Fatura Detayı: {f['no']}</div><p>Cari: {f['cari_ad']} | Toplam: {f['toplam']} TL</p><table><tr><th>Ürün</th><th>Miktar</th><th>Fiyat</th><th>KDV</th></tr>{trs}</table><a href='/faturalar'><button>Geri</button></a></div>")

@app.route('/kasa')
@login_required
def kasa():
    return page("<div class='container'><div class='opak-box-title'>Kasa/Banka (Yapım Aşamasında)</div></div>")

@app.route('/tahsilat')
@login_required
def tahsilat():
    return page("<div class='container'><div class='opak-box-title'>Tahsilat (Yapım Aşamasında)</div></div>")

@app.route('/odeme')
@login_required
def odeme():
    return page("<div class='container'><div class='opak-box-title'>Ödeme (Yapım Aşamasında)</div></div>")

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)
