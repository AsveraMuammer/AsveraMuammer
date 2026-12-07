import os
import psycopg2
from psycopg2.extras import DictCursor
from datetime import date
from flask import Flask, request, redirect, render_template_string, session, url_for
from functools import wraps

app = Flask(__name__)
app.secret_key = 'asvera_gizli_anahtar_123' # Oturum güvenliği için
DATABASE_URL = os.environ.get('DATABASE_URL')

# --- ŞİFRE AYARI ---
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
    CREATE TABLE IF NOT EXISTS urunler (id SERIAL PRIMARY KEY, kod TEXT UNIQUE, ad TEXT, birim TEXT, alis_fiyat REAL DEFAULT 0, satis_fiyat REAL DEFAULT 0, stok REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS cariler (id SERIAL PRIMARY KEY, kod TEXT UNIQUE, ad TEXT, tip TEXT, iskonto_orani REAL DEFAULT 0, telefon TEXT, email TEXT);
    CREATE TABLE IF NOT EXISTS faturalar (id SERIAL PRIMARY KEY, no TEXT UNIQUE, tarih TEXT, cari_id INTEGER, tip TEXT, toplam REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS fatura_kalemleri (id SERIAL PRIMARY KEY, fatura_id INTEGER, urun_id INTEGER, miktar REAL, birim_fiyat REAL, kdv_orani REAL DEFAULT 20);
    CREATE TABLE IF NOT EXISTS kasa (id SERIAL PRIMARY KEY, ad TEXT UNIQUE, bakiye REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS banka (id SERIAL PRIMARY KEY, ad TEXT UNIQUE, iban TEXT, bakiye REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS tahsilat (id SERIAL PRIMARY KEY, cari_id INTEGER, tarih TEXT, tutar REAL, tip TEXT, kasa_id INTEGER, banka_id INTEGER, aciklama TEXT);
    CREATE TABLE IF NOT EXISTS odeme (id SERIAL PRIMARY KEY, cari_id INTEGER, tarih TEXT, tutar REAL, tip TEXT, kasa_id INTEGER, banka_id INTEGER, aciklama TEXT);
    ''')
    conn.commit(); c.close(); conn.close()

try:
    init_db()
except Exception as e:
    print(f"Veritabanı hatası: {e}")

# --- GİRİŞ KONTROLÜ İÇİN YARDIMCI FONKSİYON ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

BASE = """
<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ASVERA</title>
<style>body{font-family:Arial;margin:12px;background:#f7f7f7}nav{background:#222;padding:10px;border-radius:6px;margin-bottom:12px}nav a{color:#fff;margin-right:14px;text-decoration:none;font-size:14px}nav a.cikis{float:right;background:#dc3545;padding:2px 8px;border-radius:4px}h1,h2{color:#222}table{border-collapse:collapse;width:100%;margin-top:8px;background:#fff;font-size:13px}th,td{border:1px solid #ddd;padding:6px;text-align:left}th{background:#eee}input,select{padding:6px;margin:3px 0;width:100%;box-sizing:border-box}button{padding:8px 14px;background:#007bff;color:#fff;border:none;cursor:pointer;margin:4px 4px 4px 0;border-radius:4px}.card{background:#fff;padding:12px;border-radius:6px;margin-bottom:14px}.pos{color:#0a7d00;font-weight:bold}.neg{color:#c00;font-weight:bold}.row{display:flex;gap:8px;flex-wrap:wrap}.row>div{flex:1;min-width:180px}</style></head><body>
{% if session.get('logged_in') %}
<nav><a href="/">Ana</a><a href="/urunler">Ürünler</a><a href="/cariler">Cariler</a><a href="/faturalar">Faturalar</a><a href="/kasa">Kasa/Banka</a><a href="/tahsilat">Tahsilat</a><a href="/odeme">Ödeme</a><a href="/cikis" class="cikis">Çıkış Yap</a></nav>
{% endif %}
{{ content|safe }}</body></html>
"""

def page(content): return render_template_string(BASE, content=content)

@app.route('/login', methods=['GET', 'POST'])
def login():
    hata = ""
    if request.method == 'POST':
        if request.form['kullanici'] == KULLANICI_ADI and request.form['sifre'] == SIFRE:
            session['logged_in'] = True
            return redirect('/')
        else:
            hata = "<p style='color:red'>Kullanıcı adı veya şifre yanlış!</p>"
    return page(f"<div class='card' style='max-width:400px;margin:100px auto;'><h2>ASVERA Giriş</h2>{hata}<form method='post'><div>Kullanıcı Adı<input name='kullanici' required></div><div>Şifre<input type='password' name='sifre' required></div><button type='submit'>Giriş Yap</button></form></div>")

@app.route('/cikis')
def cikis():
    session.pop('logged_in', None)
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
    return page(f"<h1>ASVERA Ön Muhasebe</h1><div class='card'><p>Ürün: <b>{urun_say}</b> | Cari: <b>{cari_say}</b> | Fatura: <b>{fatura_say}</b></p><p>Kasa: <b>{kasa_top:,.2f} TL</b> | Banka: <b>{banka_top:,.2f} TL</b></p></div><div class='card'><a href='/urunler'><button>Ürünler</button></a><a href='/cariler'><button>Cariler</button></a><a href='/faturalar'><button>Faturalar</button></a><a href='/kasa'><button>Kasa/Banka</button></a><a href='/tahsilat'><button>Tahsilat</button></a><a href='/odeme'><button>Ödeme</button></a></div>")

@app.route('/urunler', methods=['GET','POST'])
@login_required
def urunler():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        try:
            c.execute("INSERT INTO urunler(kod,ad,birim,alis_fiyat,satis_fiyat,stok) VALUES (%s,%s,%s,%s,%s,%s)", (request.form['kod'], request.form['ad'], request.form['birim'], float(request.form['alis_fiyat']), float(request.form['satis_fiyat']), float(request.form['stok'])))
            conn.commit()
        except Exception as e:
            conn.close(); return page(f"<div class='card'><b>Hata:</b> {e} <br><a href='/urunler'>Geri</a></div>")
        c.close(); conn.close(); return redirect('/urunler')
    c.execute("SELECT * FROM urunler ORDER BY kod"); rows = c.fetchall()
    c.close(); conn.close()
    trs = "".join(f"<tr><td>{r['kod']}</td><td>{r['ad']}</td><td>{r['birim']}</td><td>{r['alis_fiyat']:.2f}</td><td>{r['satis_fiyat']:.2f}</td><td>{r['stok']:.2f}</td></tr>" for r in rows)
    return page(f"<h2>Ürünler</h2><div class='card'><form method='post'><div class='row'><div>Kod<input name='kod' required></div><div>Ad<input name='ad' required></div><div>Birim<input name='birim' value='ADET'></div></div><div class='row'><div>Alış<input name='alis_fiyat' type='number' step='0.01' value='0'></div><div>Satış<input name='satis_fiyat' type='number' step='0.01' value='0'></div><div>Stok<input name='stok' type='number' step='0.01' value='0'></div></div><button type='submit'>Ekle</button></form></div><table><tr><th>Kod</th><th>Ad</th><th>Birim</th><th>Alış</th><th>Satış</th><th>Stok</th></tr>{trs}</table>")

@app.route('/cariler', methods=['GET','POST'])
@login_required
def cariler():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        try:
            c.execute("INSERT INTO cariler(kod,ad,tip,iskonto_orani,telefon,email) VALUES (%s,%s,%s,%s,%s,%s)", (request.form['kod'], request.form['ad'], request.form['tip'], float(request.form['iskonto_orani'] or 0), request.form.get('telefon',''), request.form.get('email','')))
            conn.commit()
        except Exception as e:
            conn.close(); return page(f"<div class='card'><b>Hata:</b> {e} <br><a href='/cariler'>Geri</a></div>")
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
        trs += f"<tr><td>{r['kod']}</td><td>{r['ad']}</td><td>{r['tip']}</td><td>{r['iskonto_orani']}%</td><td class='{cls}'>{bak:,.2f}</td><td><a href='/cariler/{r['id']}/ekstre'>Ekstre</a></td></tr>"
    return page(f"<h2>Cariler</h2><div class='card'><form method='post'><div class='row'><div>Kod<input name='kod' required></div><div>Ad<input name='ad' required></div><div>Tip<select name='tip'><option value='musteri'>Müşteri</option><option value='tedarikci'>Tedarikçi</option></select></div></div><div class='row'><div>İskonto %<input name='iskonto_orani' type='number' step='0.01' value='0'></div><div>Telefon<input name='telefon'></div><div>Email<input name='email' type='email'></div></div><button type='submit'>Ekle</button></form></div><table><tr><th>Kod</th><th>Ad</th><th>Tip</th><th>İskonto</th><th>Bakiye</th><th></th></tr>{trs}</table>")

@app.route('/faturalar')
@login_required
def faturalar():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad, c.kod as cari_kod FROM faturalar f JOIN cariler c ON c.id=f.cari_id ORDER BY f.id DESC"); rows = c.fetchall()
    c.close(); conn.close()
    trs = "".join(f"<tr><td>{r['no']}</td><td>{r['tarih']}</td><td>{r['tip']}</td><td>{r['cari_kod']} - {r['cari_ad']}</td><td>{r['toplam']:,.2f}</td><td><a href='/fatura/{r['id']}'>Detay</a></td></tr>" for r in rows)
    return page(f"<h2>Faturalar</h2><div class='card'><a href='/fatura/yeni'><button>Yeni Fatura Kes</button></a></div><table><tr><th>No</th><th>Tarih</th><th>Tip</th><th>Cari</th><th>Toplam</th><th></th></tr>{trs}</table>")

@app.route('/fatura/yeni', methods=['GET','POST'])
@login_required
def fatura_yeni():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        tip = request.form['tip']; cari_id = int(request.form['cari_id']); tarih = request.form['tarih']
        urun_ids = request.form.getlist('urun_id'); miktarlar = request.form.getlist('miktar'); fiyatlar = request.form.getlist('birim_fiyat'); kdvs = request.form.getlist('kdv')
        if not urun_ids: c.close(); conn.close(); return page("<div class='card'>Kalem yok. <a href='/fatura/yeni'>Geri</a></div>")
        kalemler = []
        for i in range(len(urun_ids)):
            uid = int(urun_ids[i]); mik = float(miktarlar[i]); fiy = float(fiyatlar[i]); kdv = float(kdvs[i])
            c.execute("SELECT * FROM urunler WHERE id=%s",(uid,)); u = c.fetchone()
            if not u: c.close(); conn.close(); return page(f"<div class='card'>Ürün bulunamadı: {uid}</div>")
            if tip == 'satis' and mik > u['stok']: c.close(); conn.close(); return page(f"<div class='card'><b>Yetersiz stok:</b> {u['kod']} (mevcut {u['stok']}, istenen {mik})<br><a href='/fatura/yeni'>Geri</a></div>")
            kalemler.append((uid, mik, fiy, kdv))
        ara = sum(m*f*(1+k/100) for _,m,f,k in kalemler)
        c.execute("SELECT * FROM cariler WHERE id=%s",(cari_id,)); cari = c.fetchone()
        isk = cari['iskonto_orani'] if (tip == 'satis' and cari) else 0
        toplam = ara * (1 - isk/100)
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
    urun_opts = "".join(f"<option value='{u['id']}'>{u['kod']} - {u['ad']} (stok {u['stok']})</option>" for u in urun_rows)
    cari_opts = "".join(f"<option value='{c['id']}'>{c['kod']} - {c['ad']}</option>" for c in cari_rows)
    return page(f"<h2>Yeni Fatura</h2><div class='card'><form method='post'><div class='row'><div>Tip<select name='tip'><option value='satis'>Satış</option><option value='alis'>Alış</option></select></div><div>Tarih<input type='date' name='tarih' value='{date.today().isoformat()}' required></div><div>Cari<select name='cari_id' required>{cari_opts}</select></div></div><hr><div id='kalemler'></div><button type='button' onclick=\"satirEkle()\">+ Kalem Ekle</button><hr><button type='submit'>Kaydet</button></form></div><script>const urunOpts = `{urun_opts}`; function satirEkle(){{const div=document.createElement('div');div.className='row';div.innerHTML=`<div>Ürün<select name='urun_id'>${{urunOpts}}</select></div><div>Miktar<input name='miktar' type='number' step='0.01' value='1'></div><div>Birim Fiyat<input name='birim_fiyat' type='number' step='0.01' value='0'></div><div>KDV %<input name='kdv' type='number' step='0.01' value='20'></div>`;document.getElementById('kalemler').appendChild(div);}} satirEkle();</script>")

@app.route('/fatura/<int:fid>')
@login_required
def fatura_detay(fid):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad, c.kod as cari_kod FROM faturalar f JOIN cariler c ON c.id=f.cari_id WHERE f.id=%s",(fid,)); f = c.fetchone()
    c.execute("SELECT k.*, u.kod as ukod, u.ad as uad FROM fatura_kalemleri k JOIN urunler u ON u.id=k.urun_id WHERE k.fatura_id=%s",(fid,)); kalemler = c.fetchall()
    c.close(); conn.close()
    if not f: return page("<div class='card'>Fatura yok</div>")
    trs = "".join(f"<tr><td>{k['ukod']}</td><td>{k['uad']}</td><td>{k['miktar']}</td><td>{k['birim_fiyat']:.2f}</td><td>{k['kdv_orani']}%</td><td>{(k['miktar']*k['birim_fiyat']*(1+k['kdv_orani']/100)):.2f}</td></tr>" for k in kalemler)
    return page(f"<h2>Fatura {f['no']}</h2><div class='card'><p><b>Tarih:</b> {f['tarih']} | <b>Tip:</b> {f['tip']} | <b>Cari:</b> {f['cari_kod']} - {f['cari_ad']}</p><p><b>Toplam:</b> {f['toplam']:,.2f} TL</p></div><table><tr><th>Kod</th><th>Ürün</th><th>Miktar</th><th>Fiyat</th><th>KDV</th><th>Toplam</th></tr>{trs}</table><br><a href='/faturalar'><button>Geri</button></a>")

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
        except Exception as e: c.close(); conn.close(); return page(f"<div class='card'>Hata: {e} <a href='/kasa'>Geri</a></div>")
        c.close(); conn.close(); return redirect('/kasa')
    c.execute("SELECT * FROM kasa ORDER BY ad"); kasalar = c.fetchall(); c.execute("SELECT * FROM banka ORDER BY ad"); bankalar = c.fetchall(); c.close(); conn.close()
    k_tr = "".join(f"<tr><td>{k['ad']}</td><td>{k['bakiye']:,.2f}</td></tr>" for k in kasalar); b_tr = "".join(f"<tr><td>{b['ad']}</td><td>{b['iban'] or '-'}</td><td>{b['bakiye']:,.2f}</td></tr>" for b in bankalar)
    return page(f"<h2>Kasa / Banka</h2><div class='card'><form method='post'><div class='row'><div>Tip<select name='tip'><option value='kasa'>Kasa</option><option value='banka'>Banka</option></select></div><div>Ad<input name='ad' required></div><div>IBAN (banka)<input name='iban'></div><div>Bakiye<input name='bakiye' type='number' step='0.01' value='0'></div></div><button type='submit'>Ekle</button></form></div><h3>Kasalar</h3><table><tr><th>Ad</th><th>Bakiye</th></tr>{k_tr}</table><h3>Bankalar</h3><table><tr><th>Ad</th><th>IBAN</th><th>Bakiye</th></tr>{b_tr}</table>")

@app.route('/tahsilat', methods=['GET','POST'])
@login_required
def tahsilat():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        kasa_id = request.form.get('kasa_id') or None; banka_id = request.form.get('banka_id') or None
        if (kasa_id and banka_id) or (not kasa_id and not banka_id): c.close(); conn.close(); return page("<div class='card'>Kasa VEYA banka seçilmeli. <a href='/tahsilat'>Geri</a></div>")
        tutar = float(request.form['tutar'])
        if tutar <= 0: c.close(); conn.close(); return page("<div class='card'>Tutar 0'dan büyük olmalı. <a href='/tahsilat'>Geri</a></div>")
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
    trs = "".join(f"<tr><td>{r['tarih']}</td><td>{r['cari_kod']} - {r['cari_ad']}</td><td>{r['tutar']:,.2f}</td><td>{r['tip']}</td><td>{r['kasa_ad'] or r['banka_ad'] or '-'}</td></tr>" for r in rows)
    return page(f"<h2>Tahsilat (Müşteriden Para Aldık)</h2><div class='card'><form method='post'><div class='row'><div>Müşteri<select name='cari_id' required>{m_opts}</select></div><div>Tarih<input type='date' name='tarih' value='{date.today().isoformat()}' required></div><div>Tutar<input name='tutar' type='number' step='0.01' required></div><div>Tip<select name='tip'><option value='nakit'>Nakit</option><option value='havale'>Havale</option><option value='cek'>Çek</option><option value='senet'>Senet</option></select></div></div><div class='row'><div>Kasa<select name='kasa_id'><option value=''>-</option>{k_opts}</select></div><div>Banka<select name='banka_id'><option value=''>-</option>{b_opts}</select></div><div>Açıklama<input name='aciklama'></div></div><button type='submit'>Tahsilat Ekle</button></form></div><table><tr><th>Tarih</th><th>Cari</th><th>Tutar</th><th>Tip</th><th>Kasa/Banka</th></tr>{trs}</table>")

@app.route('/odeme', methods=['GET','POST'])
@login_required
def odeme():
    conn = get_db(); c = conn.cursor()
    if request.method == 'POST':
        kasa_id = request.form.get('kasa_id') or None; banka_id = request.form.get('banka_id') or None
        if (kasa_id and banka_id) or (not kasa_id and not banka_id): c.close(); conn.close(); return page("<div class='card'>Kasa VEYA banka seçilmeli. <a href='/odeme'>Geri</a></div>")
        tutar = float(request.form['tutar'])
        if tutar <= 0: c.close(); conn.close(); return page("<div class='card'>Tutar 0'dan büyük olmalı. <a href='/odeme'>Geri</a></div>")
        uyari = ""
        if kasa_id:
            c.execute("SELECT bakiye FROM kasa WHERE id=%s",(kasa_id,)); kb = c.fetchone()['bakiye']
            if kb < tutar: uyari = f"<div class='card neg'>Uyarı: Kasa bakiyesi yetersiz (mevcut {kb:.2f}). Yine de kaydedildi.</div>"
            c.execute("UPDATE kasa SET bakiye=bakiye-%s WHERE id=%s",(tutar,kasa_id))
        if banka_id:
            c.execute("SELECT bakiye FROM banka WHERE id=%s",(banka_id,)); bb = c.fetchone()['bakiye']
            if bb < tutar: uyari = f"<div class='card neg'>Uyarı: Banka bakiyesi yetersiz (mevcut {bb:.2f}). Yine de kaydedildi.</div>"
            c.execute("UPDATE banka SET bakiye=bakiye-%s WHERE id=%s",(tutar,banka_id))
        c.execute("INSERT INTO odeme(cari_id,tarih,tutar,tip,kasa_id,banka_id,aciklama) VALUES (%s,%s,%s,%s,%s,%s,%s)", (request.form['cari_id'], request.form['tarih'], tutar, request.form['tip'], kasa_id, banka_id, request.form.get('aciklama','')))
        conn.commit(); c.close(); conn.close()
        if uyari: return page(uyari + "<div class='card'><a href='/odeme'>Geri</a></div>")
        return redirect('/odeme')
    c.execute("SELECT o.*, c.ad as cari_ad, c.kod as cari_kod, k.ad as kasa_ad, b.ad as banka_ad FROM odeme o JOIN cariler c ON c.id=o.cari_id LEFT JOIN kasa k ON k.id=o.kasa_id LEFT JOIN banka b ON b.id=o.banka_id ORDER BY o.id DESC"); rows = c.fetchall()
    c.execute("SELECT * FROM cariler WHERE tip='tedarikci' ORDER BY kod"); tedarikciler = c.fetchall()
    c.execute("SELECT * FROM kasa ORDER BY ad"); kasalar = c.fetchall()
    c.execute("SELECT * FROM banka ORDER BY ad"); bankalar = c.fetchall()
    c.close(); conn.close()
    t_opts = "".join(f"<option value='{t['id']}'>{t['kod']} - {t['ad']}</option>" for t in tedarikciler)
    k_opts = "".join(f"<option value='{k['id']}'>{k['ad']}</option>" for k in kasalar)
    b_opts = "".join(f"<option value='{b['id']}'>{b['ad']}</option>" for b in bankalar)
    trs = "".join(f"<tr><td>{r['tarih']}</td><td>{r['cari_kod']} - {r['cari_ad']}</td><td>{r['tutar']:,.2f}</td><td>{r['tip']}</td><td>{r['kasa_ad'] or r['banka_ad'] or '-'}</td></tr>" for r in rows)
    return page(f"<h2>Ödeme (Tedarikçiye Para Verdik)</h2><div class='card'><form method='post'><div class='row'><div>Tedarikçi<select name='cari_id' required>{t_opts}</select></div><div>Tarih<input type='date' name='tarih' value='{date.today().isoformat()}' required></div><div>Tutar<input name='tutar' type='number' step='0.01' required></div><div>Tip<select name='tip'><option value='nakit'>Nakit</option><option value='havale'>Havale</option><option value='cek'>Çek</option><option value='senet'>Senet</option></select></div></div><div class='row'><div>Kasa<select name='kasa_id'><option value=''>-</option>{k_opts}</select></div><div>Banka<select name='banka_id'><option value=''>-</option>{b_opts}</select></div><div>Açıklama<input name='aciklama'></div></div><button type='submit'>Ödeme Ekle</button></form></div><table><tr><th>Tarih</th><th>Cari</th><th>Tutar</th><th>Tip</th><th>Kasa/Banka</th></tr>{trs}</table>")

@app.route('/cariler/<int:cid>/ekstre')
@login_required
def cari_ekstre(cid):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT * FROM cariler WHERE id=%s",(cid,)); cari = c.fetchone()
    if not cari: c.close(); conn.close(); return page("<div class='card'>Cari yok</div>")
    hareketler = []
    c.execute("SELECT * FROM faturalar WHERE cari_id=%s AND tip='satis'",(cid,)); 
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
    return page(f"<h2>Cari Ekstre: {cari['kod']} - {cari['ad']}</h2><div class='card'><p><b>Tip:</b> {cari['tip']} | <b>İskonto:</b> {cari['iskonto_orani']}% | <b>Telefon:</b> {cari['telefon'] or '-'}</p></div><table><tr><th>Tarih</th><th>Hareket</th><th>Belge/Açıklama</th><th>Borç</th><th>Alacak</th></tr>{trs}<tr><th colspan='3'>TOPLAM</th><th>{tb:,.2f}</th><th>{ta:,.2f}</th></tr></table><div class='card'><p><b>Bakiye (Borç - Alacak):</b> {bakiye:,.2f} TL</p><p>{yorum}</p></div><a href='/cariler'><button>Geri</button></a><button onclick='window.print()'>Yazdır</button>")

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)
