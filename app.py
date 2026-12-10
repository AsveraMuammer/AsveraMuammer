import os
from datetime import date, datetime
from functools import wraps
from flask import Flask, redirect, render_template_string, request, session, url_for
import psycopg2
from psycopg2.extras import DictCursor

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "asvera_opak_v3_donem_2026")

DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)


def get_db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL ortam değişkeni tanımlı değil.")
    return psycopg2.connect(DATABASE_URL, cursor_factory=DictCursor)


def aktif_donem():
    return str(session.get("donem") or "2026")


def _migrate_column(conn, table, column, coldef):
    """Tek bir kolon eklemeyi kendi transaction'ında dener, hata olursa yutar."""
    try:
        cur = conn.cursor()
        cur.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {coldef};")
        conn.commit()
        cur.close()
    except Exception as e:
        conn.rollback()
        print(f"[MIGRATE] {table}.{column} eklenemedi: {e}")


def init_db():
    conn = get_db()
    c = conn.cursor()

    # 1. Önce tabloları oluştur (yoksa)
    c.execute("""
    CREATE TABLE IF NOT EXISTS sirketler (id SERIAL PRIMARY KEY, ad TEXT UNIQUE);
    CREATE TABLE IF NOT EXISTS subeler (id SERIAL PRIMARY KEY, sirket_id INTEGER, ad TEXT);
    CREATE TABLE IF NOT EXISTS depolar (id SERIAL PRIMARY KEY, kod TEXT UNIQUE, ad TEXT, yetkili TEXT);
    CREATE TABLE IF NOT EXISTS urunler (id SERIAL PRIMARY KEY, kod TEXT);
    CREATE TABLE IF NOT EXISTS cariler (id SERIAL PRIMARY KEY, kod TEXT);
    CREATE TABLE IF NOT EXISTS faturalar (id SERIAL PRIMARY KEY, no TEXT);
    CREATE TABLE IF NOT EXISTS fatura_kalemleri (id SERIAL PRIMARY KEY, fatura_id INTEGER);
    CREATE TABLE IF NOT EXISTS kasa (id SERIAL PRIMARY KEY, ad TEXT);
    CREATE TABLE IF NOT EXISTS banka (id SERIAL PRIMARY KEY, ad TEXT);
    CREATE TABLE IF NOT EXISTS dekontlar (id SERIAL PRIMARY KEY, dekont_no TEXT);
    CREATE TABLE IF NOT EXISTS cek_senet (id SERIAL PRIMARY KEY, portfoy_no TEXT);
    CREATE TABLE IF NOT EXISTS is_emirleri (id SERIAL PRIMARY KEY, emri_no TEXT);
    CREATE TABLE IF NOT EXISTS personel (id SERIAL PRIMARY KEY, sicil_no TEXT);
    CREATE TABLE IF NOT EXISTS sabit_giderler (id SERIAL PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS servis_kayitlari (id SERIAL PRIMARY KEY, servis_no TEXT);
    CREATE TABLE IF NOT EXISTS pazaryeri_siparisler (id SERIAL PRIMARY KEY, siparis_no TEXT);
    CREATE TABLE IF NOT EXISTS kullanicilar (id SERIAL PRIMARY KEY, kullanici_adi TEXT UNIQUE, sifre TEXT, rol TEXT, cari_id INTEGER);
    CREATE TABLE IF NOT EXISTS siparisler (id SERIAL PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS stok_hareketleri (id SERIAL PRIMARY KEY, urun_id INTEGER);
    CREATE TABLE IF NOT EXISTS uretim_receteleri (id SERIAL PRIMARY KEY);
    """)
    conn.commit()
    c.close()

    # 2. Eksik kolonları TEK TEK ekle (her biri kendi transaction'ında)
    migrasyonlar = [
        # urunler
        ("urunler", "donem", "TEXT DEFAULT '2026'"),
        ("urunler", "ad", "TEXT"),
        ("urunler", "kategori", "TEXT DEFAULT 'Merdiven'"),
        ("urunler", "birim", "TEXT DEFAULT 'Adet'"),
        ("urunler", "gtip", "TEXT DEFAULT ''"),
        ("urunler", "alis_fiyat", "REAL DEFAULT 0"),
        ("urunler", "satis_fiyat", "REAL DEFAULT 0"),
        ("urunler", "kritik_stok", "REAL DEFAULT 10"),
        ("urunler", "stok", "REAL DEFAULT 0"),
        # cariler
        ("cariler", "donem", "TEXT DEFAULT '2026'"),
        ("cariler", "ad", "TEXT"),
        ("cariler", "tip", "TEXT"),
        ("cariler", "vergi_no", "TEXT DEFAULT ''"),
        ("cariler", "risk_limiti", "REAL DEFAULT 0"),
        ("cariler", "iskonto_orani", "REAL DEFAULT 0"),
        ("cariler", "telefon", "TEXT DEFAULT ''"),
        # faturalar
        ("faturalar", "donem", "TEXT DEFAULT '2026'"),
        ("faturalar", "tarih", "TEXT"),
        ("faturalar", "vade_tarihi", "TEXT"),
        ("faturalar", "cari_id", "INTEGER"),
        ("faturalar", "depo_id", "INTEGER DEFAULT 1"),
        ("faturalar", "tip", "TEXT"),
        ("faturalar", "belge_turu", "TEXT DEFAULT 'E-Fatura'"),
        ("faturalar", "toplam", "REAL DEFAULT 0"),
        # fatura_kalemleri
        ("fatura_kalemleri", "urun_id", "INTEGER"),
        ("fatura_kalemleri", "miktar", "REAL"),
        ("fatura_kalemleri", "birim_fiyat", "REAL"),
        ("fatura_kalemleri", "kdv_orani", "REAL DEFAULT 20"),
        # kasa
        ("kasa", "donem", "TEXT DEFAULT '2026'"),
        ("kasa", "doviz", "TEXT DEFAULT 'TRY'"),
        ("kasa", "bakiye", "REAL DEFAULT 0"),
        # banka
        ("banka", "donem", "TEXT DEFAULT '2026'"),
        ("banka", "iban", "TEXT"),
        ("banka", "doviz", "TEXT DEFAULT 'TRY'"),
        ("banka", "bakiye", "REAL DEFAULT 0"),
        # dekontlar
        ("dekontlar", "donem", "TEXT DEFAULT '2026'"),
        ("dekontlar", "tarih", "TEXT"),
        ("dekontlar", "tur", "TEXT"),
        ("dekontlar", "cari_id", "INTEGER"),
        ("dekontlar", "tutar", "REAL DEFAULT 0"),
        ("dekontlar", "aciklama", "TEXT"),
        # cek_senet
        ("cek_senet", "donem", "TEXT DEFAULT '2026'"),
        ("cek_senet", "tur", "TEXT"),
        ("cek_senet", "yon", "TEXT"),
        ("cek_senet", "cari_id", "INTEGER"),
        ("cek_senet", "vade_tarihi", "TEXT"),
        ("cek_senet", "banka_adi", "TEXT"),
        ("cek_senet", "tutar", "REAL DEFAULT 0"),
        ("cek_senet", "durum", "TEXT DEFAULT 'Portföyde'"),
        # is_emirleri
        ("is_emirleri", "donem", "TEXT DEFAULT '2026'"),
        ("is_emirleri", "tarih", "TEXT"),
        ("is_emirleri", "mamul_id", "INTEGER"),
        ("is_emirleri", "miktar", "REAL DEFAULT 1"),
        ("is_emirleri", "durum", "TEXT DEFAULT 'Tamamlandı'"),
        # personel
        ("personel", "ad_soyad", "TEXT"),
        ("personel", "departman", "TEXT"),
        ("personel", "gorev", "TEXT"),
        ("personel", "net_maas", "REAL DEFAULT 0"),
        ("personel", "sgk_maliyeti", "REAL DEFAULT 0"),
        ("personel", "durum", "TEXT DEFAULT 'Aktif'"),
        # sabit_giderler
        ("sabit_giderler", "donem", "TEXT DEFAULT '2026'"),
        ("sabit_giderler", "donem_ay", "TEXT"),
        ("sabit_giderler", "kategori", "TEXT"),
        ("sabit_giderler", "ad", "TEXT"),
        ("sabit_giderler", "tutar", "REAL DEFAULT 0"),
        ("sabit_giderler", "aciklama", "TEXT"),
        # servis_kayitlari
        ("servis_kayitlari", "donem", "TEXT DEFAULT '2026'"),
        ("servis_kayitlari", "tarih", "TEXT"),
        ("servis_kayitlari", "cari_id", "INTEGER"),
        ("servis_kayitlari", "urun_ad", "TEXT"),
        ("servis_kayitlari", "ariza", "TEXT"),
        ("servis_kayitlari", "tutar", "REAL DEFAULT 0"),
        ("servis_kayitlari", "durum", "TEXT DEFAULT 'Açık'"),
        # pazaryeri_siparisler
        ("pazaryeri_siparisler", "donem", "TEXT DEFAULT '2026'"),
        ("pazaryeri_siparisler", "platform", "TEXT"),
        ("pazaryeri_siparisler", "tarih", "TEXT"),
        ("pazaryeri_siparisler", "musteri_ad", "TEXT"),
        ("pazaryeri_siparisler", "urun_ad", "TEXT"),
        ("pazaryeri_siparisler", "miktar", "REAL DEFAULT 1"),
        ("pazaryeri_siparisler", "tutar", "REAL DEFAULT 0"),
        ("pazaryeri_siparisler", "komisyon", "REAL DEFAULT 0"),
        ("pazaryeri_siparisler", "kargo", "REAL DEFAULT 0"),
        # siparisler
        ("siparisler", "donem", "TEXT DEFAULT '2026'"),
        ("siparisler", "cari_id", "INTEGER"),
        ("siparisler", "tarih", "TEXT"),
        ("siparisler", "durum", "TEXT DEFAULT 'bekliyor'"),
        ("siparisler", "toplam", "REAL DEFAULT 0"),
        # stok_hareketleri
        ("stok_hareketleri", "tarih", "TEXT"),
        ("stok_hareketleri", "tip", "TEXT"),
        ("stok_hareketleri", "belge_no", "TEXT"),
        ("stok_hareketleri", "cari_id", "INTEGER"),
        ("stok_hareketleri", "giris", "REAL DEFAULT 0"),
        ("stok_hareketleri", "cikis", "REAL DEFAULT 0"),
        ("stok_hareketleri", "birim_fiyat", "REAL DEFAULT 0"),
    ]
    for tbl, col, coldef in migrasyonlar:
        _migrate_column(conn, tbl, col, coldef)

    # 3. Eski NULL dönemleri 2026'ya çek
    for tbl in ["urunler", "cariler", "faturalar", "kasa", "banka", "dekontlar", "cek_senet",
                "is_emirleri", "sabit_giderler", "servis_kayitlari", "pazaryeri_siparisler", "siparisler"]:
        try:
            cur = conn.cursor()
            cur.execute(f"UPDATE {tbl} SET donem = '2026' WHERE donem IS NULL OR donem = '';")
            conn.commit()
            cur.close()
        except Exception as e:
            conn.rollback()
            print(f"[UPDATE] {tbl}.donem güncellenemedi: {e}")

    # 4. Şimdi varsayılan verileri ekle
    c = conn.cursor()
    try:
        c.execute("INSERT INTO sirketler (ad) VALUES ('ASVERA') ON CONFLICT (ad) DO NOTHING;")
        conn.commit()
    except: conn.rollback()

    try:
        c.execute("SELECT id FROM sirketler WHERE ad='ASVERA';")
        s_row = c.fetchone()
        if s_row:
            for sb in ["MERKEZ", "BÜYÜKKAYACIK OSB"]:
                try:
                    c.execute("SELECT id FROM subeler WHERE ad=%s", (sb,))
                    if not c.fetchone():
                        c.execute("INSERT INTO subeler (sirket_id, ad) VALUES (%s, %s);", (s_row["id"], sb))
                        conn.commit()
                except: conn.rollback()
    except: conn.rollback()

    try:
        c.execute("INSERT INTO depolar (kod, ad, yetkili) VALUES ('D-01', 'MERKEZ MAMUL DEPOSU', 'Depo Sorumlusu') ON CONFLICT (kod) DO NOTHING;")
        conn.commit()
    except: conn.rollback()

    try:
        c.execute("INSERT INTO kasa (donem, ad, doviz, bakiye) VALUES ('2026', 'MERKEZ TL KASA', 'TRY', 0) ON CONFLICT (donem, ad) DO NOTHING;")
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"[INSERT kasa] {e}")

    try:
        c.execute("SELECT id FROM cariler WHERE donem='2026' AND kod='120-01'")
        cari = c.fetchone()
        if not cari:
            c.execute("INSERT INTO cariler (donem, kod, ad, tip, iskonto_orani, risk_limiti) VALUES ('2026', '120-01', 'ANADOLU YAPI MARKET A.Ş.', 'musteri', 10, 250000) RETURNING id")
            cari_id = c.fetchone()["id"]
            conn.commit()
        else:
            cari_id = cari["id"]
    except Exception as e:
        conn.rollback()
        print(f"[INSERT cariler] {e}")
        cari_id = None

    try:
        c.execute("INSERT INTO kullanicilar (kullanici_adi, sifre, rol) VALUES ('ASVERA', 'Asvera2026!', 'admin') ON CONFLICT (kullanici_adi) DO NOTHING;")
        c.execute("INSERT INTO kullanicilar (kullanici_adi, sifre, rol) VALUES ('admin', 'Asvera2026!', 'admin') ON CONFLICT (kullanici_adi) DO NOTHING;")
        if cari_id:
            c.execute("INSERT INTO kullanicilar (kullanici_adi, sifre, rol, cari_id) VALUES ('bayi1', '123456', 'bayi', %s) ON CONFLICT (kullanici_adi) DO NOTHING;", (cari_id,))
        conn.commit()
    except Exception as e:
        conn.rollback()
        print(f"[INSERT kullanicilar] {e}")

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
<title>Opak ERP Software V.3 | ASVERA</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
<style>
* { box-sizing: border-box; }
html, body {
    margin: 0; padding: 0; height: 100%;
    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    font-size: 12px; background: #d8dce3; color: #1e293b; overflow: hidden;
}
a { text-decoration: none; color: inherit; }
.top-menubar {
    background: #3d4351; color: #f1f5f9; display: flex; align-items: center;
    flex-wrap: wrap; min-height: 30px; padding: 0 6px; border-bottom: 1px solid #2b303b;
    position: relative; z-index: 1000;
}
.menu-root { position: relative; }
.menu-root > a { display: block; padding: 7px 9px; font-size: 11.5px; color: #f8fafc; white-space: nowrap; }
.menu-root:hover > a { background: #525a6c; color: #fff; }
.dropdown {
    display: none; position: absolute; top: 100%; left: 0; min-width: 215px;
    background: #ffffff; color: #1e293b; border: 1px solid #94a3b8;
    box-shadow: 0 6px 18px rgba(0,0,0,0.22); z-index: 2000;
}
.menu-root:hover .dropdown { display: block; }
.dropdown a {
    display: flex; align-items: center; gap: 8px; padding: 7px 12px;
    font-size: 12px; border-bottom: 1px solid #f1f5f9; color: #1e293b;
}
.dropdown a:hover { background: #2563eb; color: #ffffff; }
.workspace { display: flex; height: calc(100vh - 58px); }
.left-rail {
    width: 38px; background: #3d4351; display: flex; flex-direction: column;
    align-items: center; padding-top: 6px; border-right: 1px solid #2b303b;
    flex-shrink: 0; overflow-y: auto;
}
.rail-btn {
    width: 34px; height: 31px; display: flex; align-items: center; justify-content: center;
    color: #e2e8f0; font-size: 13px; border-radius: 3px; margin-bottom: 2px;
}
.rail-btn:hover { background: #525a6c; color: #fff; }
.center-pane { flex: 1; display: flex; flex-direction: column; background: #d8dce3; overflow: hidden; }
.tab-strip {
    height: 26px; background: #cfd5df; border-bottom: 1px solid #b4bcc8;
    display: flex; align-items: flex-end; padding: 0 6px; gap: 4px;
}
.tab-item {
    background: #ffffff; border: 1px solid #b4bcc8; border-bottom: none;
    padding: 4px 10px; font-size: 11.5px; font-weight: 600; color: #334155;
    border-radius: 3px 3px 0 0; display: inline-flex; align-items: center; gap: 8px;
}
.tab-close {
    background: #94a3b8; color: #fff; border-radius: 50%; width: 13px; height: 13px;
    display: inline-flex; align-items: center; justify-content: center; font-size: 9px;
}
.canvas-area { flex: 1; overflow: auto; padding: 10px 14px; }
.metro-row { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 4px; }
.tile {
    width: 118px; height: 68px; padding: 7px 8px; display: flex; flex-direction: column;
    justify-content: space-between; cursor: pointer; user-select: none;
}
.tile:hover { filter: brightness(1.06); outline: 2px solid #1e293b; }
.tile-win { width: 14px; height: 14px; display: grid; grid-template-columns: 1fr 1fr; gap: 2px; }
.tile-win span { background: currentColor; display: block; }
.tile-label { font-size: 11px; font-weight: 600; text-align: right; line-height: 1.15; }
.status-bar {
    height: 28px; background: #f1f3f6; border-top: 1px solid #b8c0cc;
    display: flex; align-items: center; justify-content: space-between;
    padding: 0 10px; font-size: 11.5px; color: #1e293b;
}
.status-left { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.status-select { padding: 1px 6px; font-size: 11px; border: 1px solid #cbd5e1; background: #fff; height: 20px; }
.win-panel { background: #ffffff; border: 1px solid #aeb7c4; border-radius: 3px; padding: 14px; margin-bottom: 12px; }
.win-header {
    display: flex; justify-content: space-between; align-items: center;
    padding-bottom: 8px; margin-bottom: 12px; border-bottom: 1px solid #e2e8f0;
}
.win-header h2 { margin: 0; font-size: 14px; font-weight: 700; color: #0f172a; }
.form-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(155px, 1fr)); gap: 10px; }
.fld label { display: block; font-size: 11px; font-weight: 600; color: #475569; margin-bottom: 3px; }
input, select { width: 100%; padding: 6px 8px; border: 1px solid #cbd5e1; border-radius: 3px; font-size: 12px; background: #fff; }
.btn {
    padding: 6px 12px; border: 1px solid transparent; border-radius: 3px; font-size: 12px;
    font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; gap: 6px;
}
.btn-blue { background: #2563eb; color: #fff; }
.btn-green { background: #059669; color: #fff; }
.btn-dark { background: #3d4351; color: #fff; }
table { width: 100%; border-collapse: collapse; background: #fff; }
th {
    background: #e9edf4; color: #1e293b; font-size: 11px; font-weight: 700;
    padding: 7px 9px; text-align: left; border: 1px solid #cbd5e1;
}
td { padding: 6px 9px; border: 1px solid #e2e8f0; font-size: 12px; }
tr:hover td { background: #f1f5f9; }
.badge { padding: 2px 7px; border-radius: 3px; font-size: 11px; font-weight: 700; }
.bg-ok { background: #dcfce7; color: #166534; }
.bg-warn { background: #fef3c7; color: #92400e; }
.bg-err { background: #fee2e2; color: #991b1b; }
</style>
</head>
<body>

{% if session.get('logged_in') %}
<div class="top-menubar">
    <div class="menu-root"><a href="/">Dosya</a><div class="dropdown"><a href="/"><i class="fas fa-th"></i> Hızlı Menü</a><a href="/donem-devri"><i class="fas fa-sync-alt"></i> Dönem Devri</a><a href="/cikis"><i class="fas fa-sign-out-alt"></i> Oturumu Kapat</a></div></div>
    <div class="menu-root"><a href="/finans/raporlar">İşlemler</a><div class="dropdown"><a href="/finans/raporlar">Aylık Kâr-Zarar</a><a href="/sabit-giderler">Sabit Giderler</a></div></div>
    <div class="menu-root"><a href="/stok">Stok ve Hizmet</a><div class="dropdown"><a href="/stok">Stok Kartı Tanım</a><a href="/stok/hareketler">Stok Hareketleri</a><a href="/depolar">Stok Durumu</a></div></div>
    <div class="menu-root"><a href="/cariler">Cari</a><div class="dropdown"><a href="/cariler">Cari Durumu</a><a href="/finans/raporlar">Borç Alacak</a></div></div>
    <div class="menu-root"><a href="/faturalar">Fatura</a><div class="dropdown"><a href="/fatura/yeni?tip=satis">Satış Fatura</a><a href="/fatura/yeni?tip=alis">Alış Fatura</a><a href="/faturalar">Fatura Rapor</a></div></div>
    <div class="menu-root"><a href="/kasa">Kasa</a><div class="dropdown"><a href="/kasa">Kasa</a></div></div>
    <div class="menu-root"><a href="/kasa">Banka</a><div class="dropdown"><a href="/kasa">Banka Hesapları</a><a href="/dekont">EFT / Havale İşlemleri</a><a href="/cek-senet">Kredi ve Çek - Senet Öde</a></div></div>
    <div class="menu-root"><a href="/dekont">Dekont</a></div>
    <div class="menu-root"><a href="/cek-senet">Çek ve Senet</a><div class="dropdown"><a href="/cek-senet">Çek Kayıt</a><a href="/cek-senet">Senet Kayıt</a><a href="/cek-senet">Çek Listesi</a><a href="/cek-senet">Senet Listesi</a></div></div>
    <div class="menu-root"><a href="/uretim">Üretim</a><div class="dropdown"><a href="/uretim">Üretim Yönetim</a><a href="/uretim">Üretim Sonu Veri Girişi</a></div></div>
    <div class="menu-root"><a href="/personel">Personel</a></div>
    <div class="menu-root"><a href="/perakende">Perakende Satış</a></div>
    <div class="menu-root"><a href="/muhasebe">Muhasebe</a></div>
    <div class="menu-root"><a href="/e-islemler">E-İşlemler</a></div>
    <div class="menu-root"><a href="/servisler">Servisler</a></div>
    <div class="menu-root"><a href="/pazaryeri">Sanal Pazar İşlemleri</a></div>
    <div class="menu-root"><a href="/bayi">Mağaza & Mobil</a></div>
</div>

<div class="workspace">
    <div class="left-rail">
        <a href="/" class="rail-btn" title="Hızlı Menü"><i class="fas fa-arrow-right"></i></a>
        <a href="/depolar" class="rail-btn" title="Depo"><i class="fas fa-dolly"></i></a>
        <a href="/cariler" class="rail-btn" title="Cari"><i class="fas fa-user"></i></a>
        <a href="/stok" class="rail-btn" title="Stok"><i class="fas fa-file-alt"></i></a>
        <a href="/kasa" class="rail-btn" title="Kasa/Banka"><i class="fas fa-money-bill-wave"></i></a>
        <a href="/donem-devri" class="rail-btn" title="Dönem Devri"><i class="fas fa-sync-alt"></i></a>
        <a href="/faturalar" class="rail-btn" title="Fatura"><i class="fas fa-file-invoice"></i></a>
        <a href="/cek-senet" class="rail-btn" title="Çek/Senet"><i class="fas fa-money-check"></i></a>
        <a href="/uretim" class="rail-btn" title="Üretim"><i class="fas fa-cog"></i></a>
        <a href="/pazaryeri" class="rail-btn" title="Pazaryeri"><i class="fas fa-shopping-cart"></i></a>
        <a href="/finans/raporlar" class="rail-btn" title="Raporlar"><i class="fas fa-chart-line"></i></a>
    </div>
    <div class="center-pane">
        <div class="tab-strip">
            <div class="tab-item">
                <span>{{ active_tab or 'Hızlı Menü' }} • Dönem {{ session.get('donem', '2026') }}</span>
                <a href="/" class="tab-close">×</a>
            </div>
        </div>
        <div class="canvas-area">
            {{ content|safe }}
        </div>
    </div>
</div>

<div class="status-bar">
    <div class="status-left">
        <span>Şirket <strong>{{ session.get('sirket', 'ASVERA') }}</strong></span>
        <span>Şube <strong>{{ session.get('sube', 'MERKEZ') }}</strong></span>
        <form method="post" action="/context-degistir" style="display:inline-flex;align-items:center;gap:6px;margin:0;">
            <select name="sube" class="status-select" onchange="this.form.submit()">
                <option value="MERKEZ" {% if session.get('sube')=='MERKEZ' %}selected{% endif %}>Şube Değiştir (MERKEZ)</option>
                <option value="BÜYÜKKAYACIK OSB" {% if session.get('sube')=='BÜYÜKKAYACIK OSB' %}selected{% endif %}>BÜYÜKKAYACIK OSB</option>
            </select>
            <span>Dönem <strong>{{ session.get('donem', '2026') }}</strong></span>
            <select name="donem" class="status-select" onchange="this.form.submit()">
                <option value="2025" {% if session.get('donem')=='2025' %}selected{% endif %}>2025</option>
                <option value="2026" {% if session.get('donem')=='2026' %}selected{% endif %}>2026</option>
                <option value="2027" {% if session.get('donem')=='2027' %}selected{% endif %}>2027</option>
            </select>
        </form>
        <a href="/donem-devri" style="color:#1d4ed8;font-weight:700;">[Dönem Devri Yap]</a>
        <span>Kullanıcı <strong>{{ session.get('kullanici', 'ASVERA') }}</strong></span>
    </div>
    <div style="font-weight:700;color:#334155;">OPAK ERP | DÖNEM İZOLASYONLU</div>
</div>
{% else %}
    {{ content|safe }}
{% endif %}
</body>
</html>"""

def page(html, tab="Hızlı Menü"):
    return render_template_string(BASE, content=html, active_tab=tab)

def tile(href, label, bg, fg="#ffffff"):
    return f"""
    <a href="{href}" class="tile" style="background:{bg};color:{fg};">
        <div class="tile-win"><span></span><span></span><span></span><span></span></div>
        <div class="tile-label">{label}</div>
    </a>
    """

@app.route("/context-degistir", methods=["POST"])
@login_required
def context_degistir():
    if request.form.get("sube"): session["sube"] = request.form["sube"]
    if request.form.get("donem"): session["donem"] = str(request.form["donem"])
    return redirect(request.referrer or "/")

@app.route("/donem-devri", methods=["GET", "POST"])
@login_required
def donem_devri():
    mesaj = ""
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        kaynak = str(request.form["kaynak_donem"])
        hedef = str(request.form["hedef_donem"])
        if kaynak == hedef:
            mesaj = "<div class='badge bg-err' style='padding:8px;margin-bottom:10px;'>Kaynak ve hedef dönem aynı olamaz.</div>"
        else:
            try:
                c.execute("SELECT kod, ad, kategori, birim, gtip, alis_fiyat, satis_fiyat, kritik_stok, stok FROM urunler WHERE donem=%s", (kaynak,))
                for u in c.fetchall():
                    c.execute("INSERT INTO urunler (donem, kod, ad, kategori, birim, gtip, alis_fiyat, satis_fiyat, kritik_stok, stok) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (donem, kod) DO UPDATE SET stok = EXCLUDED.stok",
                              (hedef, u["kod"], u["ad"], u["kategori"], u["birim"], u["gtip"], u["alis_fiyat"], u["satis_fiyat"], u["kritik_stok"], u["stok"]))
                c.execute("SELECT kod, ad, tip, vergi_no, risk_limiti, iskonto_orani, telefon FROM cariler WHERE donem=%s", (kaynak,))
                for cr in c.fetchall():
                    c.execute("INSERT INTO cariler (donem, kod, ad, tip, vergi_no, risk_limiti, iskonto_orani, telefon) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (donem, kod) DO NOTHING",
                              (hedef, cr["kod"], cr["ad"], cr["tip"], cr["vergi_no"], cr["risk_limiti"], cr["iskonto_orani"], cr["telefon"]))
                c.execute("SELECT ad, doviz, bakiye FROM kasa WHERE donem=%s", (kaynak,))
                for k in c.fetchall():
                    c.execute("INSERT INTO kasa (donem, ad, doviz, bakiye) VALUES (%s,%s,%s,%s) ON CONFLICT (donem, ad) DO UPDATE SET bakiye = EXCLUDED.bakiye", (hedef, k["ad"], k["doviz"], k["bakiye"]))
                c.execute("SELECT ad, iban, doviz, bakiye FROM banka WHERE donem=%s", (kaynak,))
                for b in c.fetchall():
                    c.execute("INSERT INTO banka (donem, ad, iban, doviz, bakiye) VALUES (%s,%s,%s,%s,%s) ON CONFLICT (donem, ad) DO UPDATE SET bakiye = EXCLUDED.bakiye", (hedef, b["ad"], b["iban"], b["doviz"], b["bakiye"]))
                conn.commit()
                session["donem"] = hedef
                mesaj = f"<div class='badge bg-ok' style='padding:8px;margin-bottom:10px;'>{kaynak} → {hedef} dönem devri tamamlandı.</div>"
            except Exception as e:
                conn.rollback()
                mesaj = f"<div class='badge bg-err' style='padding:8px;margin-bottom:10px;'>Hata: {e}</div>"
    c.close(); conn.close()
    return page(f"""
    <div class="win-panel">
        <div class="win-header"><h2>Dönem Devri</h2></div>
        {mesaj}
        <form method="post" class="form-row">
            <div class="fld"><label>Kaynak Dönem</label><select name="kaynak_donem"><option>2025</option><option selected>2026</option><option>2027</option></select></div>
            <div class="fld"><label>Hedef Dönem</label><select name="hedef_donem"><option>2026</option><option selected>2027</option></select></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button type="submit" class="btn btn-green">Devri Başlat</button></div>
        </form>
    </div>
    """, tab="Dönem Devri")

@app.route("/login", methods=["GET", "POST"])
def login():
    err = ""
    conn = get_db(); c = conn.cursor()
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
            session["donem"] = str(request.form["donem"])
            c.close(); conn.close()
            return redirect("/")
        err = "<div style='background:#fee2e2;color:#991b1b;padding:8px;margin-bottom:10px;'>Hatalı giriş bilgileri.</div>"
    c.execute("SELECT ad FROM sirketler"); sirketler = c.fetchall()
    c.execute("SELECT ad FROM subeler"); subeler = c.fetchall()
    c.close(); conn.close()
    return render_template_string(BASE, active_tab="Giriş", content=f"""
    <div style="height:100vh;display:flex;align-items:center;justify-content:center;background:#3d4351;">
        <div style="background:#fff;width:360px;padding:26px;border:1px solid #94a3b8;">
            <h3 style="margin:0 0 14px;">Opak ERP V.3 | ASVERA Giriş</h3>
            {err}
            <form method="post">
                <div class="fld" style="margin-bottom:8px;"><label>Şirket</label><select name="sirket">{''.join(f"<option value='{x['ad']}'>{x['ad']}</option>" for x in sirketler)}</select></div>
                <div class="fld" style="margin-bottom:8px;"><label>Şube</label><select name="sube">{''.join(f"<option value='{x['ad']}'>{x['ad']}</option>" for x in subeler)}</select></div>
                <div class="fld" style="margin-bottom:8px;"><label>Dönem</label><select name="donem"><option>2025</option><option selected>2026</option><option>2027</option></select></div>
                <div class="fld" style="margin-bottom:8px;"><label>Kullanıcı</label><input name="kullanici" value="ASVERA" required></div>
                <div class="fld" style="margin-bottom:14px;"><label>Şifre</label><input type="password" name="sifre" required></div>
                <button type="submit" class="btn btn-dark" style="width:100%;justify-content:center;">Giriş Yap</button>
            </form>
        </div>
    </div>""")

@app.route("/cikis")
def cikis():
    session.clear()
    return redirect("/login")

@app.route("/")
@login_required
def index():
    d = aktif_donem()
    row1 = tile("/cariler", "Cari Durumu", "#ff0000", "#000000") + tile("/finans/raporlar", "Borç Alacak", "#ff8080", "#000000") + tile("/finans/raporlar", "Hizmet Analiz Raporu", "#404040", "#ffffff") + '<div style="width:362px;"></div>' + tile("/pazaryeri", "Pazaryeri Sipariş", "#00ffff", "#000000")
    row2 = tile("/depolar", "Stok Durumu", "#ffff00", "#000000") + tile("/stok", "Stok Kartı Tanım", "#ffffdf", "#000000") + tile("/donem-devri", f"Dönem Devri ({d})", "#fde68a", "#000000")
    row3 = tile("/fatura/yeni?tip=satis", "Satış Fatura", "#00ff00", "#000000") + tile("/fatura/yeni?tip=alis", "Alış Fatura", "#80ff80", "#000000") + tile("/faturalar", "Fatura Rapor", "#404040", "#ffffff")
    row4 = tile("/kasa", "Banka Borç Alacak Raporu", "#000000", "#ffffff") + tile("/dekont", "EFT / Havale İşlemleri", "#666666", "#ffffff") + tile("/cek-senet", "Kredi ve Çek - Senet Öde", "#4d4d4d", "#ffffff") + tile("/cek-senet", "Banka Çek Senet Raporu", "#808080", "#ffffff")
    row5 = tile("/cek-senet", "Çek Kayıt", "#0000ff", "#000000") + tile("/cek-senet", "Senet Kayıt", "#004080", "#ffffff") + tile("/cek-senet", "Çek Cari Ciro", "#6666ff", "#000000") + tile("/cek-senet", "Senet Cari Ciro", "#4d4d66", "#ffffff") + tile("/cek-senet", "Çek Listesi", "#9999ff", "#000000") + tile("/cek-senet", "Senet Listesi", "#b3b3ff", "#000000")
    row6 = tile("/kasa", "Kasa", "#ff0080", "#000000") + tile("/kasa", "Kasa Son Durum", "#ff80c0", "#000000")
    row7 = tile("/uretim", "Üretim Yönetim", "#808000", "#000000") + tile("/uretim", "Üretim Sonu Veri Girişi", "#b3d919", "#000000")
    row8 = tile("/e-islemler", "Gidecek E-Faturalar", "#008080", "#ffffff") + tile("/e-islemler", "Gidecek E-Arşiv", "#00b3b3", "#000000") + tile("/e-islemler", "Gelen Alış Faturaları", "#009999", "#000000") + tile("/finans/raporlar", "İnteraktif Raporlar", "#404040", "#ffffff")
    return page(f"""
    <div class="metro-row">{row1}</div><div class="metro-row">{row2}</div><div class="metro-row">{row3}</div>
    <div class="metro-row">{row4}</div><div class="metro-row">{row5}</div><div class="metro-row">{row6}</div>
    <div class="metro-row">{row7}</div><div class="metro-row">{row8}</div>
    """, tab="Hızlı Menü")

@app.route("/stok", methods=["GET", "POST"])
@login_required
def stok():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            c.execute("""INSERT INTO urunler (donem, kod, ad, kategori, birim, gtip, alis_fiyat, satis_fiyat, kritik_stok, stok)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (donem, kod) DO UPDATE SET ad=EXCLUDED.ad, stok=EXCLUDED.stok""",
            (d, request.form["kod"], request.form["ad"], request.form.get("kategori","Merdiven"), request.form.get("birim","Adet"), request.form.get("gtip",""), float(request.form.get("alis_fiyat",0) or 0), float(request.form.get("satis_fiyat",0) or 0), float(request.form.get("kritik_stok",10) or 10), float(request.form.get("stok",0) or 0)))
            conn.commit()
        except Exception as e:
            conn.rollback()
            return page(f"<div class='win-panel'><div class='badge bg-err'>Hata: {e}</div></div>")
    c.execute("SELECT * FROM urunler WHERE donem=%s ORDER BY id DESC", (d,)); liste = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{u['donem']}</td><td><b>{u['kod']}</b></td><td>{u['ad']}</td><td>{u['kategori']}</td><td>{float(u['alis_fiyat'] or 0):,.2f} ₺</td><td>{float(u['satis_fiyat'] or 0):,.2f} ₺</td><td><b>{float(u['stok'] or 0):,.0f}</b></td></tr>" for u in liste)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Stok Kartı Tanım (Dönem: {d})</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Kod</label><input name="kod" required></div>
            <div class="fld"><label>Ad</label><input name="ad" required></div>
            <div class="fld"><label>Kategori</label><select name="kategori"><option>Merdiven</option><option>Kurutmalık</option><option>Ütü Masası</option><option>Kamp</option></select></div>
            <div class="fld"><label>Alış</label><input type="number" step="0.01" name="alis_fiyat" value="0"></div>
            <div class="fld"><label>Satış</label><input type="number" step="0.01" name="satis_fiyat" value="0"></div>
            <div class="fld"><label>Stok</label><input type="number" name="stok" value="0"></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-blue">Kaydet</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Dönem</th><th>Kod</th><th>Ad</th><th>Kategori</th><th>Alış</th><th>Satış</th><th>Stok</th></tr>{rows}</table></div>
    """, tab="Stok")

@app.route("/stok/hareketler")
@login_required
def stok_hareketler():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    c.execute("""SELECT sh.*, u.kod as u_kod, u.ad as u_ad, ca.ad as cari_ad 
        FROM stok_hareketleri sh JOIN urunler u ON u.id=sh.urun_id
        LEFT JOIN cariler ca ON ca.id=sh.cari_id
        WHERE u.donem=%s ORDER BY sh.id DESC LIMIT 500""", (d,))
    rows = c.fetchall(); c.close(); conn.close()
    trs = ""
    for r in rows:
        tip = "<span class='badge bg-ok'>GİRİŞ</span>" if r['tip']=='giris' else "<span class='badge bg-err'>ÇIKIŞ</span>"
        trs += f"<tr><td>{r['tarih']}</td><td>{tip}</td><td>{r['belge_no']}</td><td>{r['u_kod']} - {r['u_ad']}</td><td>{r['cari_ad'] or '-'}</td><td>{r['giris'] if r['giris'] else ''}</td><td>{r['cikis'] if r['cikis'] else ''}</td><td>{float(r['birim_fiyat'] or 0):,.2f} ₺</td></tr>"
    return page(f"""<div class="win-panel"><div class="win-header"><h2>Stok Hareketleri</h2></div>
    <table><tr><th>Tarih</th><th>İşlem</th><th>Belge</th><th>Ürün</th><th>Cari</th><th>Giriş</th><th>Çıkış</th><th>Fiyat</th></tr>{trs}</table></div>""", tab="Stok Hareketleri")

@app.route("/depolar", methods=["GET", "POST"])
@login_required
def depolar():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            c.execute("INSERT INTO depolar (kod, ad, yetkili) VALUES (%s,%s,%s) ON CONFLICT (kod) DO NOTHING", (request.form["kod"], request.form["ad"], request.form.get("yetkili","")))
            conn.commit()
        except: conn.rollback()
    c.execute("SELECT * FROM depolar ORDER BY id"); deps = c.fetchall()
    c.execute("SELECT * FROM urunler WHERE donem=%s ORDER BY kod", (d,)); stoklar = c.fetchall()
    c.close(); conn.close()
    d_rows = "".join(f"<tr><td>{x['kod']}</td><td>{x['ad']}</td><td>{x['yetkili'] or '-'}</td></tr>" for x in deps)
    s_rows = "".join(f"<tr><td>{s['donem']}</td><td>{s['kod']}</td><td>{s['ad']}</td><td>{float(s['stok'] or 0):,.0f}</td></tr>" for s in stoklar)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Depolar</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Kod</label><input name="kod" required></div>
            <div class="fld"><label>Ad</label><input name="ad" required></div>
            <div class="fld"><label>Yetkili</label><input name="yetkili"></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-blue">Ekle</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Kod</th><th>Depo</th><th>Yetkili</th></tr>{d_rows}</table></div>
    <div class="win-panel"><table><tr><th>Dönem</th><th>Kod</th><th>Ad</th><th>Stok</th></tr>{s_rows}</table></div>
    """, tab="Depolar")

@app.route("/cariler", methods=["GET", "POST"])
@login_required
def cariler():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            c.execute("INSERT INTO cariler (donem, kod, ad, tip, vergi_no, risk_limiti, iskonto_orani, telefon) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (donem, kod) DO NOTHING",
                      (d, request.form["kod"], request.form["ad"], request.form["tip"], request.form.get("vergi_no",""), float(request.form.get("risk_limiti",0) or 0), float(request.form.get("iskonto_orani",0) or 0), request.form.get("telefon","")))
            conn.commit()
        except Exception as e:
            conn.rollback()
            return page(f"<div class='win-panel'><div class='badge bg-err'>Hata: {e}</div></div>")
    c.execute("SELECT * FROM cariler WHERE donem=%s ORDER BY id DESC", (d,)); liste = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{x['donem']}</td><td><b>{x['kod']}</b></td><td>{x['ad']}</td><td>{x['tip']}</td><td>%{float(x['iskonto_orani'] or 0):.0f}</td><td>{float(x['risk_limiti'] or 0):,.2f} ₺</td></tr>" for x in liste)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Cari Durumu (Dönem: {d})</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Kod</label><input name="kod" required></div>
            <div class="fld"><label>Ünvan</label><input name="ad" required></div>
            <div class="fld"><label>Tip</label><select name="tip"><option value="musteri">Alıcı</option><option value="tedarikci">Satıcı</option></select></div>
            <div class="fld"><label>İskonto %</label><input type="number" name="iskonto_orani" value="0"></div>
            <div class="fld"><label>Risk</label><input type="number" name="risk_limiti" value="100000"></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-blue">Kaydet</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Dönem</th><th>Kod</th><th>Ünvan</th><th>Tip</th><th>İskonto</th><th>Risk</th></tr>{rows}</table></div>
    """, tab="Cari")

@app.route("/fatura/yeni", methods=["GET", "POST"])
@login_required
def yeni_fatura():
    d = aktif_donem()
    default_tip = request.args.get("tip", "satis")
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            cari_id = int(request.form["cari_id"]); urun_id = int(request.form["urun_id"])
            miktar = float(request.form["miktar"]); birim_fiyat = float(request.form["birim_fiyat"])
            kdv = float(request.form.get("kdv_orani",20)); tip = request.form["tip"]; tarih = request.form["tarih"]
            vade_tarihi = request.form.get("vade_tarihi") or tarih
            if miktar <= 0: return page("<div class='win-panel'><div class='badge bg-err'>Miktar 0'dan büyük olmalı.</div></div>")
            toplam = miktar * birim_fiyat * (1 + kdv/100.0)
            no = request.form.get("no") or f"{d}-{int(datetime.now().timestamp())}"
            if tip == "satis":
                c.execute("SELECT stok FROM urunler WHERE id=%s AND donem=%s", (urun_id, d))
                s = c.fetchone()
                if s and float(s['stok'] or 0) < miktar:
                    c.close(); conn.close()
                    return page(f"<div class='win-panel'><div class='badge bg-err'>Yetersiz stok! Mevcut: {s['stok']}</div></div>")
            c.execute("INSERT INTO faturalar (donem, no, tarih, vade_tarihi, cari_id, tip, belge_turu, toplam) VALUES (%s,%s,%s,%s,%s,%s,'E-Fatura',%s) RETURNING id",
                      (d, no, tarih, vade_tarihi, cari_id, tip, toplam))
            fid = c.fetchone()["id"]
            c.execute("INSERT INTO fatura_kalemleri (fatura_id, urun_id, miktar, birim_fiyat, kdv_orani) VALUES (%s,%s,%s,%s,%s)", (fid, urun_id, miktar, birim_fiyat, kdv))
            if tip == "satis":
                c.execute("UPDATE urunler SET stok=stok-%s WHERE id=%s AND donem=%s", (miktar, urun_id, d))
                c.execute("INSERT INTO stok_hareketleri (urun_id, tarih, tip, belge_no, cari_id, cikis, birim_fiyat) VALUES (%s,%s,'cikis',%s,%s,%s,%s)", (urun_id, tarih, no, cari_id, miktar, birim_fiyat))
            else:
                c.execute("UPDATE urunler SET stok=stok+%s WHERE id=%s AND donem=%s", (miktar, urun_id, d))
                c.execute("INSERT INTO stok_hareketleri (urun_id, tarih, tip, belge_no, cari_id, giris, birim_fiyat) VALUES (%s,%s,'giris',%s,%s,%s,%s)", (urun_id, tarih, no, cari_id, miktar, birim_fiyat))
            conn.commit()
            c.close(); conn.close()
            return redirect("/faturalar")
        except Exception as e:
            conn.rollback(); c.close(); conn.close()
            return page(f"<div class='win-panel'><div class='badge bg-err'>Hata: {e}</div></div>")
    c.execute("SELECT id, kod, ad FROM cariler WHERE donem=%s ORDER BY ad", (d,)); cariler = c.fetchall()
    c.execute("SELECT id, kod, ad, satis_fiyat FROM urunler WHERE donem=%s ORDER BY ad", (d,)); urunler = c.fetchall()
    c.close(); conn.close()
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Fatura Girişi (Dönem: {d})</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Yön</label><select name="tip"><option value="satis" {'selected' if default_tip=='satis' else ''}>Satış</option><option value="alis" {'selected' if default_tip=='alis' else ''}>Alış</option></select></div>
            <div class="fld"><label>Tarih</label><input type="date" name="tarih" value="{date.today().isoformat()}" required></div>
            <div class="fld"><label>Vade</label><input type="date" name="vade_tarihi"></div>
            <div class="fld"><label>Belge No</label><input name="no" placeholder="Otomatik"></div>
            <div class="fld"><label>Cari</label><select name="cari_id">{''.join(f"<option value='{x['id']}'>{x['kod']} - {x['ad']}</option>" for x in cariler)}</select></div>
            <div class="fld"><label>Stok</label><select name="urun_id">{''.join(f"<option value='{x['id']}'>{x['kod']} - {x['ad']}</option>" for x in urunler)}</select></div>
            <div class="fld"><label>Miktar</label><input type="number" step="0.01" name="miktar" value="1" required></div>
            <div class="fld"><label>Birim Fiyat</label><input type="number" step="0.01" name="birim_fiyat" required></div>
            <div class="fld"><label>KDV %</label><input type="number" name="kdv_orani" value="20"></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button type="submit" class="btn btn-green">Kaydet</button></div>
        </form>
    </div>
    """, tab="Fatura Girişi")

@app.route("/faturalar")
@login_required
def faturalar():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad FROM faturalar f LEFT JOIN cariler c ON c.id=f.cari_id WHERE f.donem=%s ORDER BY f.id DESC", (d,))
    liste = c.fetchall(); c.close(); conn.close()
    rows = "".join(f"<tr><td>{f['donem']}</td><td><b>{f['no']}</b></td><td>{f['tip'].upper()}</td><td>{f['tarih']}</td><td>{f['vade_tarihi'] or '-'}</td><td>{f['cari_ad'] or '-'}</td><td><b>{float(f['toplam'] or 0):,.2f} ₺</b></td></tr>" for f in liste)
    return page(f"""<div class="win-panel"><div class="win-header"><h2>Fatura Rapor (Dönem: {d})</h2><a href="/fatura/yeni" class="btn btn-blue">+ Yeni</a></div>
    <table><tr><th>Dönem</th><th>No</th><th>Yön</th><th>Tarih</th><th>Vade</th><th>Cari</th><th>Toplam</th></tr>{rows}</table></div>""", tab="Faturalar")

@app.route("/kasa", methods=["GET", "POST"])
@login_required
def kasa():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            if request.form["htip"] == "kasa":
                c.execute("INSERT INTO kasa (donem, ad, bakiye) VALUES (%s,%s,%s) ON CONFLICT (donem, ad) DO UPDATE SET bakiye=EXCLUDED.bakiye", (d, request.form["ad"], float(request.form.get("bakiye",0) or 0)))
            else:
                c.execute("INSERT INTO banka (donem, ad, iban, bakiye) VALUES (%s,%s,%s,%s) ON CONFLICT (donem, ad) DO UPDATE SET bakiye=EXCLUDED.bakiye", (d, request.form["ad"], request.form.get("iban",""), float(request.form.get("bakiye",0) or 0)))
            conn.commit()
        except: conn.rollback()
    c.execute("SELECT * FROM kasa WHERE donem=%s", (d,)); ks = c.fetchall()
    c.execute("SELECT * FROM banka WHERE donem=%s", (d,)); bn = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{x['donem']}</td><td>KASA</td><td>{x['ad']}</td><td>-</td><td><b>{float(x['bakiye'] or 0):,.2f} ₺</b></td></tr>" for x in ks)
    rows += "".join(f"<tr><td>{x['donem']}</td><td>BANKA</td><td>{x['ad']}</td><td>{x['iban'] or '-'}</td><td><b>{float(x['bakiye'] or 0):,.2f} ₺</b></td></tr>" for x in bn)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Kasa & Banka</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Tür</label><select name="htip"><option value="kasa">Kasa</option><option value="banka">Banka</option></select></div>
            <div class="fld"><label>Ad</label><input name="ad" required></div>
            <div class="fld"><label>IBAN</label><input name="iban"></div>
            <div class="fld"><label>Bakiye</label><input type="number" step="0.01" name="bakiye" value="0"></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-blue">Kaydet</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Dönem</th><th>Tür</th><th>Ad</th><th>IBAN</th><th>Bakiye</th></tr>{rows}</table></div>
    """, tab="Kasa")

@app.route("/dekont", methods=["GET", "POST"])
@login_required
def dekont():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            c.execute("INSERT INTO dekontlar (donem, dekont_no, tarih, tur, cari_id, tutar, aciklama) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                      (d, f"DK-{d}-{int(datetime.now().timestamp())}", request.form["tarih"], request.form["tur"], int(request.form["cari_id"]), float(request.form["tutar"]), request.form.get("aciklama","")))
            conn.commit()
        except: conn.rollback()
    c.execute("SELECT id, ad FROM cariler WHERE donem=%s ORDER BY ad", (d,)); cariler = c.fetchall()
    c.execute("SELECT dk.*, c.ad as cari_ad FROM dekontlar dk LEFT JOIN cariler c ON c.id=dk.cari_id WHERE dk.donem=%s ORDER BY dk.id DESC", (d,)); liste = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{x['donem']}</td><td>{x['dekont_no']}</td><td>{x['tarih']}</td><td>{x['tur']}</td><td>{x['cari_ad'] or '-'}</td><td><b>{float(x['tutar'] or 0):,.2f} ₺</b></td></tr>" for x in liste)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Dekont</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Tarih</label><input type="date" name="tarih" value="{date.today().isoformat()}" required></div>
            <div class="fld"><label>Tür</label><select name="tur"><option>Gelen Havale</option><option>Giden Havale</option></select></div>
            <div class="fld"><label>Cari</label><select name="cari_id">{''.join(f"<option value='{x['id']}'>{x['ad']}</option>" for x in cariler)}</select></div>
            <div class="fld"><label>Tutar</label><input type="number" step="0.01" name="tutar" required></div>
            <div class="fld"><label>Açıklama</label><input name="aciklama"></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-blue">İşle</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Dönem</th><th>No</th><th>Tarih</th><th>Tür</th><th>Cari</th><th>Tutar</th></tr>{rows}</table></div>
    """, tab="Dekont")

@app.route("/cek-senet", methods=["GET", "POST"])
@login_required
def cek_senet():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            c.execute("INSERT INTO cek_senet (donem, portfoy_no, tur, yon, cari_id, vade_tarihi, banka_adi, tutar, durum) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                      (d, f"CS-{d}-{int(datetime.now().timestamp())}", request.form["tur"], request.form["yon"], int(request.form["cari_id"]), request.form["vade_tarihi"], request.form.get("banka_adi",""), float(request.form["tutar"]), request.form["durum"]))
            conn.commit()
        except: conn.rollback()
    c.execute("SELECT id, ad FROM cariler WHERE donem=%s ORDER BY ad", (d,)); cariler = c.fetchall()
    c.execute("SELECT cs.*, c.ad as cari_ad FROM cek_senet cs LEFT JOIN cariler c ON c.id=cs.cari_id WHERE cs.donem=%s ORDER BY cs.vade_tarihi", (d,)); liste = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{x['donem']}</td><td>{x['portfoy_no']}</td><td>{x['tur']}</td><td>{x['cari_ad'] or '-'}</td><td>{x['vade_tarihi']}</td><td><b>{float(x['tutar'] or 0):,.2f} ₺</b></td><td>{x['durum']}</td></tr>" for x in liste)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Çek / Senet</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Tür</label><select name="tur"><option>Çek</option><option>Senet</option></select></div>
            <div class="fld"><label>Yön</label><select name="yon"><option>Müşteri</option><option>Kendi</option></select></div>
            <div class="fld"><label>Cari</label><select name="cari_id">{''.join(f"<option value='{x['id']}'>{x['ad']}</option>" for x in cariler)}</select></div>
            <div class="fld"><label>Vade</label><input type="date" name="vade_tarihi" value="{date.today().isoformat()}" required></div>
            <div class="fld"><label>Banka</label><input name="banka_adi"></div>
            <div class="fld"><label>Tutar</label><input type="number" step="0.01" name="tutar" required></div>
            <div class="fld"><label>Durum</label><select name="durum"><option>Portföyde</option><option>Ciro</option><option>Tahsil</option></select></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-blue">Kaydet</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Dönem</th><th>No</th><th>Tür</th><th>Cari</th><th>Vade</th><th>Tutar</th><th>Durum</th></tr>{rows}</table></div>
    """, tab="Çek/Senet")

@app.route("/uretim", methods=["GET", "POST"])
@login_required
def uretim():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            mid = int(request.form["mamul_id"]); mik = float(request.form["miktar"])
            c.execute("INSERT INTO is_emirleri (donem, emri_no, tarih, mamul_id, miktar, durum) VALUES (%s,%s,%s,%s,%s,'Tamamlandı')",
                      (d, f"URT-{d}-{int(datetime.now().timestamp())}", date.today().isoformat(), mid, mik))
            c.execute("UPDATE urunler SET stok=stok+%s WHERE id=%s AND donem=%s", (mik, mid, d))
            conn.commit()
        except: conn.rollback()
    c.execute("SELECT id, kod, ad FROM urunler WHERE donem=%s ORDER BY ad", (d,)); urunler = c.fetchall()
    c.execute("SELECT ie.*, u.ad as mamul FROM is_emirleri ie JOIN urunler u ON u.id=ie.mamul_id WHERE ie.donem=%s ORDER BY ie.id DESC", (d,)); emirler = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{e['donem']}</td><td>{e['emri_no']}</td><td>{e['tarih']}</td><td>{e['mamul']}</td><td>{float(e['miktar'] or 0):,.0f}</td></tr>" for e in emirler)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Üretim</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Mamul</label><select name="mamul_id">{''.join(f"<option value='{u['id']}'>{u['kod']} - {u['ad']}</option>" for u in urunler)}</select></div>
            <div class="fld"><label>Miktar</label><input type="number" name="miktar" value="10"></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-green">İşle</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Dönem</th><th>Emir</th><th>Tarih</th><th>Mamul</th><th>Miktar</th></tr>{rows}</table></div>
    """, tab="Üretim")

@app.route("/personel", methods=["GET", "POST"])
@login_required
def personel():
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            c.execute("INSERT INTO personel (sicil_no, ad_soyad, departman, gorev, net_maas, sgk_maliyeti) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (sicil_no) DO NOTHING",
                      (request.form["sicil_no"], request.form["ad_soyad"], request.form["departman"], request.form["gorev"], float(request.form["net_maas"]), float(request.form["sgk_maliyeti"])))
            conn.commit()
        except: conn.rollback()
    c.execute("SELECT * FROM personel ORDER BY id DESC"); liste = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{p['sicil_no']}</td><td>{p['ad_soyad']}</td><td>{p['departman']}</td><td>{float(p['net_maas'] or 0):,.2f} ₺</td><td>{float(p['sgk_maliyeti'] or 0):,.2f} ₺</td></tr>" for p in liste)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Personel</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Sicil</label><input name="sicil_no" required></div>
            <div class="fld"><label>Ad Soyad</label><input name="ad_soyad" required></div>
            <div class="fld"><label>Departman</label><input name="departman" value="Üretim"></div>
            <div class="fld"><label>Görev</label><input name="gorev"></div>
            <div class="fld"><label>Maaş</label><input type="number" step="0.01" name="net_maas" required></div>
            <div class="fld"><label>SGK</label><input type="number" step="0.01" name="sgk_maliyeti" required></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-blue">Ekle</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Sicil</th><th>Ad Soyad</th><th>Departman</th><th>Maaş</th><th>SGK</th></tr>{rows}</table></div>
    """, tab="Personel")

@app.route("/perakende", methods=["GET", "POST"])
@login_required
def perakende():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            uid = int(request.form["urun_id"]); mik = float(request.form["miktar"])
            c.execute("SELECT satis_fiyat FROM urunler WHERE id=%s AND donem=%s", (uid, d))
            row = c.fetchone()
            if row:
                fiyat = float(row["satis_fiyat"] or 0)
                c.execute("UPDATE urunler SET stok=stok-%s WHERE id=%s AND donem=%s", (mik, uid, d))
                c.execute("SELECT id FROM kasa WHERE donem=%s LIMIT 1", (d,))
                k_row = c.fetchone()
                if k_row: c.execute("UPDATE kasa SET bakiye=bakiye+%s WHERE id=%s", (fiyat*mik, k_row['id']))
                conn.commit()
        except: conn.rollback()
    c.execute("SELECT id, kod, ad, satis_fiyat FROM urunler WHERE donem=%s ORDER BY ad", (d,)); urunler = c.fetchall()
    c.close(); conn.close()
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Perakende</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Ürün</label><select name="urun_id">{''.join(f"<option value='{u['id']}'>{u['kod']} - {u['ad']} ({float(u['satis_fiyat'] or 0):,.2f} ₺)</option>" for u in urunler)}</select></div>
            <div class="fld"><label>Adet</label><input type="number" name="miktar" value="1"></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-green">Sat</button></div>
        </form>
    </div>
    """, tab="Perakende")

@app.route("/muhasebe")
@login_required
def muhasebe():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='satis' AND donem=%s", (d,)); satis = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='alis' AND donem=%s", (d,)); alis = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(bakiye),0) FROM kasa WHERE donem=%s", (d,)); kasa_b = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(bakiye),0) FROM banka WHERE donem=%s", (d,)); banka_b = float(c.fetchone()[0])
    c.close(); conn.close()
    mizan = [("100","KASA",kasa_b,0),("102","BANKA",banka_b,0),("120","ALICILAR",satis,0),("320","SATICILAR",0,alis),("600","SATISLAR",0,satis)]
    rows = "".join(f"<tr><td><b>{k}</b></td><td>{a}</td><td>{b:,.2f} ₺</td><td>{al:,.2f} ₺</td><td><b>{b-al:,.2f} ₺</b></td></tr>" for k,a,b,al in mizan)
    return page(f"""<div class="win-panel"><div class="win-header"><h2>Mizan</h2></div><table><tr><th>Kod</th><th>Hesap</th><th>Borç</th><th>Alacak</th><th>Bakiye</th></tr>{rows}</table></div>""", tab="Muhasebe")

@app.route("/e-islemler")
@login_required
def e_islemler():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT f.*, c.ad as cari_ad FROM faturalar f LEFT JOIN cariler c ON c.id=f.cari_id WHERE f.donem=%s ORDER BY f.id DESC", (d,))
    liste = c.fetchall(); c.close(); conn.close()
    rows = "".join(f"<tr><td>{f['donem']}</td><td>{f['no']}</td><td>{f['belge_turu']}</td><td>{f['tip'].upper()}</td><td>{f['cari_ad'] or '-'}</td><td>{float(f['toplam'] or 0):,.2f} ₺</td></tr>" for f in liste)
    return page(f"""<div class="win-panel"><div class="win-header"><h2>E-İşlemler</h2></div><table><tr><th>Dönem</th><th>No</th><th>Belge</th><th>Yön</th><th>Cari</th><th>Tutar</th></tr>{rows}</table></div>""", tab="E-İşlemler")

@app.route("/servisler", methods=["GET", "POST"])
@login_required
def servisler():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            c.execute("INSERT INTO servis_kayitlari (donem, servis_no, tarih, cari_id, urun_ad, ariza, tutar, durum) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                      (d, f"SRV-{d}-{int(datetime.now().timestamp())}", date.today().isoformat(), int(request.form["cari_id"]), request.form["urun_ad"], request.form["ariza"], float(request.form.get("tutar",0) or 0), request.form["durum"]))
            conn.commit()
        except: conn.rollback()
    c.execute("SELECT id, ad FROM cariler WHERE donem=%s ORDER BY ad", (d,)); cariler = c.fetchall()
    c.execute("SELECT s.*, c.ad as cari_ad FROM servis_kayitlari s LEFT JOIN cariler c ON c.id=s.cari_id WHERE s.donem=%s ORDER BY s.id DESC", (d,)); liste = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{x['donem']}</td><td>{x['servis_no']}</td><td>{x['cari_ad'] or '-'}</td><td>{x['urun_ad']}</td><td>{x['ariza']}</td><td>{float(x['tutar'] or 0):,.2f} ₺</td></tr>" for x in liste)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Servisler</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Cari</label><select name="cari_id">{''.join(f"<option value='{x['id']}'>{x['ad']}</option>" for x in cariler)}</select></div>
            <div class="fld"><label>Ürün</label><input name="urun_ad" required></div>
            <div class="fld"><label>Arıza</label><input name="ariza" required></div>
            <div class="fld"><label>Ücret</label><input type="number" step="0.01" name="tutar" value="0"></div>
            <div class="fld"><label>Durum</label><select name="durum"><option>Açık</option><option>Tamamlandı</option></select></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-blue">Kaydet</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Dönem</th><th>No</th><th>Cari</th><th>Ürün</th><th>Açıklama</th><th>Tutar</th></tr>{rows}</table></div>
    """, tab="Servisler")

@app.route("/pazaryeri", methods=["GET", "POST"])
@login_required
def pazaryeri():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            c.execute("INSERT INTO pazaryeri_siparisler (donem, platform, siparis_no, tarih, musteri_ad, urun_ad, miktar, tutar, komisyon, kargo) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (siparis_no) DO NOTHING",
                      (d, request.form["platform"], request.form["siparis_no"], date.today().isoformat(), request.form["musteri_ad"], request.form["urun_ad"], float(request.form["miktar"]), float(request.form["tutar"]), float(request.form.get("komisyon",0) or 0), float(request.form.get("kargo",0) or 0)))
            conn.commit()
        except: conn.rollback()
    c.execute("SELECT * FROM pazaryeri_siparisler WHERE donem=%s ORDER BY id DESC", (d,)); liste = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{p['donem']}</td><td><b>{p['platform']}</b></td><td>{p['siparis_no']}</td><td>{p['musteri_ad']}</td><td>{float(p['tutar'] or 0):,.2f} ₺</td><td><b>{float((p['tutar'] or 0)-(p['komisyon'] or 0)-(p['kargo'] or 0)):,.2f} ₺</b></td></tr>" for p in liste)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Pazaryeri</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Platform</label><select name="platform"><option>Trendyol</option><option>Hepsiburada</option><option>N11</option></select></div>
            <div class="fld"><label>Sipariş No</label><input name="siparis_no" required></div>
            <div class="fld"><label>Müşteri</label><input name="musteri_ad" required></div>
            <div class="fld"><label>Ürün</label><input name="urun_ad" required></div>
            <div class="fld"><label>Adet</label><input type="number" name="miktar" value="1"></div>
            <div class="fld"><label>Tutar</label><input type="number" step="0.01" name="tutar" required></div>
            <div class="fld"><label>Komisyon</label><input type="number" step="0.01" name="komisyon" value="0"></div>
            <div class="fld"><label>Kargo</label><input type="number" step="0.01" name="kargo" value="0"></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-blue">Ekle</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Dönem</th><th>Platform</th><th>No</th><th>Müşteri</th><th>Brüt</th><th>Net</th></tr>{rows}</table></div>
    """, tab="Pazaryeri")

@app.route("/sabit-giderler", methods=["GET", "POST"])
@login_required
def sabit_giderler():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            c.execute("INSERT INTO sabit_giderler (donem, donem_ay, kategori, ad, tutar, aciklama) VALUES (%s,%s,%s,%s,%s,%s)",
                      (d, request.form["donem_ay"], request.form["kategori"], request.form["ad"], float(request.form["tutar"]), request.form.get("aciklama","")))
            conn.commit()
        except: conn.rollback()
    c.execute("SELECT * FROM sabit_giderler WHERE donem=%s ORDER BY id DESC", (d,)); liste = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{g['donem']}</td><td>{g['donem_ay']}</td><td>{g['kategori']}</td><td>{g['ad']}</td><td><b>{float(g['tutar'] or 0):,.2f} ₺</b></td></tr>" for g in liste)
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Sabit Giderler</h2></div>
        <form method="post" class="form-row">
            <div class="fld"><label>Ay</label><input type="month" name="donem_ay" value="{d}-12" required></div>
            <div class="fld"><label>Kategori</label><select name="kategori"><option>Kira</option><option>SMMM</option><option>Elektrik</option><option>Diğer</option></select></div>
            <div class="fld"><label>Gider</label><input name="ad" required></div>
            <div class="fld"><label>Tutar</label><input type="number" step="0.01" name="tutar" required></div>
            <div class="fld"><label>Not</label><input name="aciklama"></div>
            <div class="fld" style="display:flex;align-items:flex-end;"><button class="btn btn-blue">Kaydet</button></div>
        </form>
    </div>
    <div class="win-panel"><table><tr><th>Dönem</th><th>Ay</th><th>Kategori</th><th>Gider</th><th>Tutar</th></tr>{rows}</table></div>
    """, tab="Sabit Giderler")

@app.route("/finans/raporlar")
@login_required
def finans_raporlar():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='satis' AND donem=%s", (d,)); satis = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(toplam),0) FROM faturalar WHERE tip='alis' AND donem=%s", (d,)); alis = float(c.fetchone()[0])
    c.execute("SELECT COALESCE(SUM(tutar),0) FROM sabit_giderler WHERE donem=%s", (d,)); sabit = float(c.fetchone()[0])
    c.close(); conn.close()
    return page(f"""
    <div class="win-panel"><div class="win-header"><h2>Finansal Rapor</h2></div>
        <table>
            <tr><th>Kalem</th><th>Dönem ({d})</th></tr>
            <tr><td>Satış</td><td><b>{satis:,.2f} ₺</b></td></tr>
            <tr><td>Alış</td><td>{alis:,.2f} ₺</td></tr>
            <tr><td>Sabit Gider</td><td>{sabit:,.2f} ₺</td></tr>
            <tr><th>Net</th><th>{satis-alis-sabit:,.2f} ₺</th></tr>
        </table>
    </div>
    """, tab="Raporlar")

@app.route("/bayi", methods=["GET", "POST"])
@login_required
def bayi():
    d = aktif_donem()
    conn = get_db(); c = conn.cursor()
    if request.method == "POST":
        try:
            uid = int(request.form["urun_id"]); mik = float(request.form["miktar"])
            c.execute("SELECT satis_fiyat FROM urunler WHERE id=%s AND donem=%s", (uid, d))
            row = c.fetchone()
            if row:
                c.execute("INSERT INTO siparisler (donem, cari_id, tarih, durum, toplam) VALUES (%s,%s,%s,'bekliyor',%s)",
                          (d, session.get("cari_id"), date.today().isoformat(), float(row["satis_fiyat"] or 0) * mik))
                conn.commit()
        except: conn.rollback()
    c.execute("SELECT * FROM urunler WHERE donem=%s ORDER BY ad", (d,)); urunler = c.fetchall()
    c.close(); conn.close()
    rows = "".join(f"<tr><td>{u['kod']}</td><td>{u['ad']}</td><td>{float(u['satis_fiyat'] or 0):,.2f} ₺</td><td><form method='post' style='display:flex;gap:4px;'><input type='hidden' name='urun_id' value='{u['id']}'><input type='number' name='miktar' value='1' style='width:65px;'><button class='btn btn-blue'>Sipariş</button></form></td></tr>" for u in urunler)
    return page(f"""<div class="win-panel"><div class="win-header"><h2>Bayi Kataloğu (Dönem: {d})</h2></div><table><tr><th>Kod</th><th>Ürün</th><th>Fiyat</th><th>İşlem</th></tr>{rows}</table></div>""", tab="Bayi")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
