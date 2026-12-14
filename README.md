<div align="center">

# 🎬 ReplikAI Türkçe Yama Stüdyosu

### PC Hikaye Oyunları İçin Açık Kaynaklı, Doğal Dosya Yaması Üretim, Çeviri (CAT) ve Kurulum Stüdyosu

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![.NET SDK](https://img.shields.io/badge/.NET%20Core-Yerel%20Derleme-512BD4?style=for-the-badge&logo=dotnet&logoColor=white)](https://dotnet.microsoft.com/)
[![PySide6](https://img.shields.io/badge/UI-Qt6%20%2F%20PySide6-41CD52?style=for-the-badge&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![FPS Impact](https://img.shields.io/badge/Oyun%20%C4%B0%C3%A7i%20FPS%20Kayb%C4%B1-%250%20\(S%C4%B1f%C4%B1r\)-2EA043?style=for-the-badge)](#neden-do%C4%9Fal-dosya-yamas%C4%B1)
[![Zero Token](https://img.shields.io/badge/API%20Maliyeti-%250%20Token-00B4D8?style=for-the-badge)](#-s%C4%B1f%C4%B1r-token-toplu-%C3%A7eviri--cat-edit%C3%B6r%C3%BC)
[![Security](https://img.shields.io/badge/G%C3%BCvenlik-S%C4%B1f%C4%B1r%20D%C4%B1%C5%9F%20EXE%2FDLL-2EC4B6?style=for-the-badge&logo=shield&logoColor=white)](#%EF%B8%8F-s%C4%B1f%C4%B1r-d%C4%B1%C5%9F-binary-g%C3%BCvenlik-manifestosu)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B?style=for-the-badge)](LICENSE)

**İnternetten kapalı kutu `.exe` yama kurucuları indirmeden, ücretli yapay zeka token'ı harcamadan ve oyun sırasında arka planda hiçbir program çalıştırmadan; PC hikaye oyunlarının kendi dil arşivlerini ayıklayıp Türkçeye çeviren, düzenleyen ve oyuna doğal Türkçe yama olarak kuran açık kaynaklı masaüstü yerelleştirme stüdyosu.**

[Ekran Görüntüleri](#-oyun-içi-ekran-görüntüleri-doğal-türkçe-yama) •
[Vizyon & Karşılaştırma](#-neden-doğal-dosya-yaması) •
[Güvenlik Manifestosu](#%EF%B8%8F-sıfır-dış-binary-güvenlik-manifestosu) •
[Çoklu Oyun Motoru Mimarisi](#-modüler-çoklu-oyun-motoru-mimarisi) •
[Öne Çıkan Özellikler](#-öne-çıkan-mühendislik-özellikleri) •
[Kurulum & Kullanım](#%EF%B8%8F-kurulum-ve-3-adımda-yama-üretimi) •
[Proje Yapısı](#%EF%B8%8F-proje-yapısı) •
[SSS](#-sıkça-sorulan-sorular-sss)

</div>

---

## 📸 Oyun İçi Ekran Görüntüleri (Doğal Türkçe Yama)

> Aşağıdaki ekran görüntülerinin tamamı **ReplikAI Türkçe Yama Stüdyosu** ile sıfır harici araç, sıfır ücretli API token'ı ve oyun sırasında **%0 FPS kaybı** ile üretilip doğrudan oyunun kendi motoruna işlenen doğal Türkçe yamalardan alınmıştır.

### 🤠 Red Dead Redemption 2 — RPF8 + TFIT2 + RSC8 `.yldb` + Yerel C++ VFS Yönlendirici
*(Orijinal RSA-2048 imzalı `.rpf` arşivlerine **0 bayt dokunmadan**, kutucuksuz orijinal Western fontu ve 0 ms yerel arayüz/altyazı tepkisi)*

| Ana Menü (Doğal Türkçe Arayüz & Tuş İkonları) | Duraklatma Menüsü (Orijinal Font & Kutucuksuz) |
| :---: | :---: |
| ![RDR 2 Ana Menü Türkçe](docs/screenshots/rdr2_main_menu.jpg) | ![RDR 2 Duraklatma Menüsü Türkçe](docs/screenshots/rdr2_pause_menu.jpg) |

### 🌴 Grand Theft Auto V — RPF7 NG + İkili `.gxt2` (Sıfır DLL / Sıfır `.asi`)
*(Açılış ekranından akıllı telefona, HUD uyarılarından oyun içi altyazılara kadar 42 arşiv / 1.500+ tablo %100 doğal Türkçe)*

| Telefon & Diyalog Altyazısı (`0 ms` Doğal Altyazı) | Oyun İçi HUD & Sistem Bildirimleri |
| :---: | :---: |
| ![GTA 5 Telefon ve Altyazı Türkçe](docs/screenshots/gta5_phone_subtitle.jpg) | ![GTA 5 HUD Bildirimleri Türkçe](docs/screenshots/gta5_hud_notifications.jpg) |

<details>
<summary><b>📄 GTA V Açılış & Yasal Uyarı Ekranını Görüntüle (Giriş Ekranından İtibaren %100 Türkçe)</b></summary>
<br>

![GTA 5 Açılış ve Yasal Uyarı Ekranı Türkçe](docs/screenshots/gta5_legal_loading.png)

</details>

---

## 🎯 Neden Doğal Dosya Yaması?

Resmi Türkçe dil desteği bulunmayan yüzlerce tek oyunculu (hikaye tabanlı) PC oyununda oyuncular iki sorunla karşılaşır:
1. İnternetteki kaynağı belirsiz `.exe` yama kurucuları ciddi **zararlı yazılım / trojan** riski taşır.
2. Ekran yakalama (canlı OCR + overlay) araçları ise oyun açıkken arka planda sürekli görüntü işlediği için işlemci/ekran kartı yükü oluşturabilir ve hızlı sahnelerde gecikme yaratabilir.

**ReplikAI Türkçe Yama Stüdyosu**, profesyonel oyun çeviri gruplarının kullandığı **Doğrudan Motor Dil Tablosu Derleme (Offline Native Patching)** mimarisini kişisel bilgisayarınıza getirir:

| Kriter | Canlı Ekran Yakalama (OCR Overlay) | **ReplikAI Türkçe Yama Stüdyosu (Doğal Yama)** |
| :--- | :--- | :--- |
| **Çalışma Zamanı** | Oyun açıkken arka planda sürekli çalışır | **Oyun kapalıyken 1 kez üretir ve kurulur; oyun sırasında kapalıdır** |
| **FPS & CPU/GPU Etkisi** | Ekran yakalama + OCR işlem yükü | **%0 FPS Kaybı • %0 CPU/GPU Yükü** |
| **Tepki Gecikmesi** | `100–300 ms` yakalama gecikmesi | **0.0 ms (Oyunun kendi motoru tarafından çizilir)** |
| **Kapsama Alanı** | Yalnızca ekranda o an yakalanabilen bölgeler | **%100 Kapsama (Giriş ekranı, ana menü, telefon, envanter, diyaloglar, DLC'ler)** |
| **Görsel Kalite** | Oyun üstü harici pencere katmanı (`Borderless` şartı) | **Tam Ekran (`Exclusive Fullscreen`) dahil oyunun orijinal font, renk ve animasyonu** |
| **Orijinale Dönüş** | Programı kapatmak yeterli | **`SHA-256` yedekten Tek Tıkla (~1 saniye) %100 orijinal İngilizceye dönüş** |

```mermaid
flowchart LR
    A["Kurulu PC Oyunu<br/>(Oyun Kapalı)"] --> B["1. Dil Arşivi Ayıklayıcı<br/>(RPF7 / Locres / Pak / Msg)"]
    B --> C["SQLite CAT Veritabanı<br/>(Tekilleştirilmiş Metin & Hash Havuzu)"]
    C --> D["Etiket Kilidi + Evren Sözlüğü<br/>([[T0]], [[G0]] Koruma)"]
    D --> E["2. Sıfır-Token Toplu Nöral Motor<br/>veya Yerel Ollama AI"]
    E --> F["Canlı Metin Editörü<br/>(İnsan Düzenleme & JSON İçe/Dışa Aktarım)"]
    F --> G["3. İkili Yama Derleyici & SHA-256 Yedek<br/>(GXT2 / _P.pak / Kutucuksuz Font)"]
    G --> H["Doğal Türkçe Oyun<br/>(%0 FPS Kaybı • 0ms Gecikme)"]
```

---

## 🛡️ Sıfır Dış Binary Güvenlik Manifestosu

ReplikAI Türkçe Yama Stüdyosu **güvensiz üçüncü parti araçlara sıfır bağımlılık** ilkesiyle tasarlanmıştır:

- **İnternetten Hazır `.exe` veya `.dll` İndirilmez:** Üçüncü parti kapalı kaynak arşiv açıcılar (`OpenIVSetup.exe`, `UnrealPak.exe` vb.) veya hazır `.asi / .dll` enjektörleri indirilmez ve çalıştırılmaz.
- **Şeffaf Yerel Açık Kaynak Derleme:** İkili arşiv motorları ([`native/RageRpfCli/`](native/RageRpfCli/)), depodaki %100 okunabilir açık kaynak C# kodlarından doğrudan sizin bilgisayarınızdaki resmi **Microsoft .NET SDK (`dotnet build`)** ile yerel olarak derlenir.
- **Telifsiz & Temiz Depo:** Şifreleme anahtarları hiçbir zaman kodda veya GitHub üzerinde saklanmaz; çalışma anında kullanıcının kendi yasal oyun yürütülebilir dosyasından yerel olarak türetilir.
- **SHA-256 Doğrulamalı Otomatik Yedek:** İlk yama kurulumundan önce yalnızca ilgili dil alt arşivleri `SHA-256` bütünlük özetiyle `projects/backups/` dizinine yedeklenir. **Tek Tıkla Orijinale Dön** butonu saniyeler içinde oyunu byte-byte orijinal haline döndürür.

---

## 🧩 Modüler Çoklu Oyun Motoru Mimarisi

Her oyun stüdyosu metinlerini farklı bir ikili (binary) formatta paketler. ReplikAI Türkçe Yama Stüdyosu tek bir oyuna kilitli değildir; `studio/engines/` altındaki **Modüler Motor Eklentisi (Engine Plugin)** mimarisi sayesinde tüm motorlar aynı **Sıfır-Token Toplu Çeviri**, **Etiket Kilidi**, **SQLite CAT Editörü** ve **Evren Sözlüğü** çekirdeğini paylaşır:

| Oyun Motoru Ailesi | Dosya & Arşiv Yapısı | Örnek Oyun Ekosistemi | Modül Durumu |
| :--- | :--- | :--- | :--- |
| **Rockstar RAGE (RPF7)** | `RPF7` (`NG 0x0FEFFFFF`) + İkili `2TXG (.gxt2)` + `JOAAT` Hash | GTA V (42 arşiv / 1.500+ `.gxt2` tablosu + DLC desteği) | ✅ **Tam Aktif (Oyun İçi Doğrulandı)** |
| **Rockstar RAGE v8 (RPF8)** | `RPF8` + `TFIT2` + `Oodle` + `RSC8 v5 (.yldb)` + Yerel C++ VFS | Red Dead Redemption 2 (4.249 `.yldb` tablosu, orijinal `.rpf`'e 0 bayt dokunmadan) | ✅ **Tam Aktif (RPF8 + YLDB + C++ VFS)** |
| **Unreal Engine 4 & 5** | `Pak v3–v11` (`AES-256` + Açık Kaynak `Oodle`/`Zlib`) + `.locres v1–v3` + `_P.pak` | *Mafia: The Old Country* dahil yüzlerce UE4/UE5 AAA & bağımsız hikaye oyunu (orijinal `.pak`'e 0 bayt dokunmadan) | ✅ **Tam Aktif (UE5 Pak v11 + AES + Oodle + `_P.pak`)** |
| **Capcom RE Engine** | `.pak` + `GMSG (.msg.*)` 16-Bayt Sarmal XOR UTF-16LE Tablosu | Modern hayatta kalma / korku oyunları | 🟢 **Çekirdek Hazır (`GMSG` XOR Çözücü/Şifreleyici)** |
| **Unity / 4A / Özel Motorlar** | `Unity AssetBundles`, `4A VFS`, `UE2/UE3 .int/.upk` | *Metro*, *BioShock* tarzı hikaye klasikleri ve bağımsız oyunlar | 🔧 **Modüler Eklenti Yolu (`BasePatchEngine` Arayüzü Hazır)** |

> Yeni bir oyuna veya oyun motoruna geçmek istediğinizde çeviri motoru veya arayüz baştan yazılmaz; yalnızca ilgili motorun dosya okuyucu/paketleyici sınıfı `studio/engines/` altına eklenir.

---

## ✨ Öne Çıkan Mühendislik Özellikleri

- **🚀 Sıfır-Token Çoklu-Sunucu Toplu Çeviri (`ZeroTokenBatchTranslator`):**
  - Günlük ücretli AI (Gemini / OpenAI) API kotalarınızı **sıfır token** tüketerek korur.
  - Satırları özel ayırıcılarla 22'li paketler halinde birleştirip 4 paralel sunucu üzerinden çevirir; tekilleştirilmiş (deduplicated) SQLite çeviri hafızası sayesinde tekrar eden oyun içi satırları yalnızca 1 kez çevirip tüm dosyalara anında uygular.
  - **Duraklat & Kaldığı Yerden Devam Et:** Çeviriyi istediğiniz an duraklatabilir, o ana kadar çevrilen kısımla yamayı kurup oyunda test edebilir ve sonra kaldığınız yerden devam edebilirsiniz.
- **🏠 %100 Çevrimdışı Yerel Yapay Zeka (`Ollama`) Seçeneği:**
  - İnternetsiz veya yerel LLM tercih edenler için `http://127.0.0.1:11434` üzerinden yerel `Ollama` (`gemma2`, `llama3` vb.) modelleriyle doğrudan entegre çalışır.
- **🔒 Akıllı Motor Etiket Kilidi & Onarıcı (`tag_locker.py`):**
  - Oyun motorlarının renk, tuş ikonu ve satır sonu kodlarını (`~y~`, `~s~`, `~INPUT_CONTEXT~`, `<C>`, `</C>`, `<ICON ...>`, `{0}`, `%s`, `\n`) çeviri öncesinde `[[T0]]`, `[[T1]]` jetonlarına dönüştürür.
  - Çeviri sonrasında tüm etiketlerin eksiksiz korunduğunu ve `~` ayırıcılarının çift sayıda (dengeli) olduğunu matematiksel olarak doğrular; böylece bozuk etiket kaynaklı HUD kaymaları ve oyun çökmeleri %100 önlenir.
- **📚 Evren Özel İsim & Arayüz Sözlüğü (`glossary.py`):**
  - Karakter adlarını, kurgusal şehir/semt isimlerini ve kurum kısaltmalarını kilitleyerek yapay zekanın özel isimleri komik kelimelere çevirmesini engeller.
  - *Story Mode $\rightarrow$ Hikaye Modu*, *Settings $\rightarrow$ Ayarlar*, *Brief $\rightarrow$ Diyalog Geçmişi*, *Key Bindings $\rightarrow$ Tuş Atamaları* gibi standart oyun menüsü terimlerini sıfır gecikmeyle profesyonel karşılıklarıyla eşler.
- **🔤 Kutucuksuz (`□`) Türkçe Karakter & Font Uyumluluk Modu:**
  - Yerleşik Avrupa (`EFIGS`) fontu kullanan oyunlarda `ö, Ö, ü, Ü, ç, Ç` harflerini doğal UTF-8 olarak korurken yalnızca fontta bulunmayan glifleri (`ğ, ş, ı, İ`) temiz şekilde dönüştüren **Güvenli EFIGS Koruması** sayesinde özel `.gfx/.swf` font dosyası yamalamaya gerek kalmadan ekranda **sıfır bozuk kutucuk** garantisi verir. Tam Türkçe font destekli oyunlar için **Tam UTF-8** modu tek tıkla seçilebilir.
- **🛡️ Çökmesiz Bellek & İkili Tablo Kalkanı (`Memory-Safe Binary Compiler`):**
  - Oyun motorlarının C++ bellek ayırıcılarında (`EmbeddedAlloc` / `CText`) taşma oluşmaması için ikili `.gxt2` tablolarında **kesin artan (monotonik) offset dizilimi** (`offset[i+1] > offset[i]`) ve dinamik C++ yığın parametrelerinin (`~1~` tam sayı / `~a~` metin işaretçisi) birebir sıra doğrulaması uygulanır.
  - Alt arşivler (`american_rel.rpf`) ölü blok boşlukları kalmayacak şekilde sıfırdan (**defragmented**) ve ham tablo düzeniyle inşa edilip diske yazılmadan önce kendi kendini kriptografik olarak doğrular; geçici derleme işlemleri bulut senkronizasyon (OneDrive vb.) klasörlerini yormamak için `%TEMP%` üzerinde izole yürütülür.
- **✏️ Canlı CAT Metin Editörü & İnsan Düzenleme Koruması:**
  - Binlerce oyun repliği içinde kelime, dosya adı veya `0xHASH` araması yapabilirsiniz.
  - Tabloda çift tıklayarak kendi düzelttiğiniz satırlar `human_edited` olarak işaretlenir ve sonraki toplu yapay zeka çevirilerinde **asla üzerine yazılmaz**. Çevirilerinizi `.json` olarak dışa/içe aktarabilirsiniz.

---

## 🛠️ Kurulum ve 3 Adımda Yama Üretimi

### Gereksinimler
- **İşletim Sistemi:** Windows 10 / 11 (64-bit)
- **Python:** 3.10 veya üzeri
- **Microsoft .NET SDK (`dotnet`):** Yerel açık kaynak RPF arşiv motorunu derlemek için

### 1. Repoyu Klonlayın ve Bağımlılıkları Kurun
```powershell
git clone https://github.com/BerkeKeklicek/ReplikAI-Studio.git
cd ReplikAI-Studio
pip install -r requirements.txt
```

### 2. Stüdyoyu Başlatın
Doğrudan `baslat.bat` dosyasına çift tıklayın veya terminalden çalıştırın:
```powershell
python main.py
```

### 3. Üç Tıkla Türkçe Yama Üretin ve Kurun
1. **🎯 Oyunu Seçin & `1️⃣ Dil Dosyalarını Ayıkla`:** Stüdyo bilgisayarınızdaki Steam / Epic Games / Rockstar kütüphanelerini tarar (veya `📂 Oyun Klasörü Seç...` ile istediğiniz dizini seçebilirsiniz). Kapsam menüsünden ister hızlı hikaye paketini ister tüm DLC'ler dahil **%100 Tam Kapsam** seçeneğini belirleyip ayıklayın.
2. **`2️⃣ Türkçeye Çevir`:** Sıfır-Token toplu çeviriyi başlatın. İlerleme çubuğundan anlık hızı ve örnek çevirileri izleyebilir, istediğiniz an duraklatabilirsiniz.
3. **`3️⃣ Türkçe Yamayı Oyuna Kur`:** Saniyeler içinde ikili dil dosyaları derlenir, `SHA-256` orijinal yedeğiniz alınır ve yama kurulur. **Stüdyoyu kapatıp doğrudan oyuna girin!**

---

## 🏗️ Proje Yapısı

```text
ReplikAI-Studio/
├── main.py                         # Qt6 masaüstü uygulaması giriş noktası
├── baslat.bat                      # Windows tek tıkla başlatıcı
├── requirements.txt                # Resmi PyPI Python bağımlılıkları
├── LICENSE                         # MIT açık kaynak lisansı
├── native/
│   ├── RageRpfCli/                 # %100 açık kaynak C# RPF7 NG şifre çözücü & paketleyici (GTA V)
│   ├── RageRpf8Cli/                # %100 açık kaynak C# RPF8 + TFIT2 + Oodle ayıklayıcı (RDR 2)
│   ├── Rdr2VfsRedirector/          # %100 açık kaynak C++ RDR 2 fiPackfile VFS yönlendirici (version.dll)
│   ├── OozDecompress/              # %100 açık kaynak C++ Oodle (Kraken/Mermaid/Selkie/Leviathan) çözücü
│   └── ModsRedirector/             # Opsiyonel açık kaynak C++ dinput8 mods\ yönlendirici kaynağı
├── studio/
│   ├── core/
│   │   ├── gxt2_codec.py           # İkili 2TXG (.gxt2) okuyucu/derleyici, JOAAT hash & EFIGS font modu
│   │   ├── yldb_codec.py           # Saf Python RDR 2 RSC8 v5 (.yldb) yerinde okuyucu & derleyici
│   │   ├── ue_pak_reader.py        # UE4/UE5 Pak (v3-v11) Windows BCrypt AES-256 + Ooz/Zlib okuyucu
│   │   ├── locres_codec.py         # Saf Python Unreal Engine 4/5 .locres (v1-v3) & Pak v8/v11 _P.pak derleyici
│   │   ├── re_msg_codec.py         # Capcom RE Engine GMSG 16-bayt sarmal XOR çözücü/şifreleyici
│   │   ├── tag_locker.py           # ~y~, ~INPUT_*~, <C>, {0}, %s motor etiket kilidi ve onarıcı
│   │   ├── glossary.py             # Evren özel isim kilidi ve oyun arayüzü sözlüğü
│   │   ├── batch_translator.py     # Sıfır-Token çoklu-sunucu toplu çeviri & yerel Ollama motoru
│   │   ├── project_db.py           # SQLite tabanlı CAT yerelleştirme veritabanı ve çeviri hafızası
│   │   └── native_builder.py       # Şeffaf yerel dotnet / ziglang / MSVC derleme yöneticisi
│   ├── engines/
│   │   ├── base_engine.py          # Modüler oyun motoru arayüzü ve yerel kütüphane tarayıcısı
│   │   ├── rage_gta5.py            # Rockstar RAGE (RPF7 + GXT2 + DLC + SHA-256 Yedek/Geri Yükleme)
│   │   ├── rage_rdr2.py            # Rockstar RAGE v8 (RPF8 + TFIT2 + YLDB + Yerel C++ VFS Yönlendirici)
│   │   └── other_engines.py        # Unreal Engine (.locres -> ~mods/_P.pak) ve Capcom RE eklentileri
│   └── ui/
│       └── main_window.py          # Modern koyu temalı PySide6 (Qt6) Yama Üretim & CAT Tablo arayüzü
└── tests/
    └── test_studio_core.py         # Birim, kriptografi döngüsü ve başsız (headless) arayüz testleri
```

---

## ❓ Sıkça Sorulan Sorular (SSS)

<details>
<summary><b>1. Yamayı kurduktan sonra oyuna girerken bu programı açık tutmam gerekiyor mu?</b></summary>
<br>
<b>Hayır!</b> ReplikAI Türkçe Yama Stüdyosu yamayı doğrudan oyunun dil dosyalarına üretip kurar. Kurulum bittiğinde programı tamamen kapatırsınız; oyun sırasında arka planda hiçbir şey çalışmaz ve <b>%0 FPS kaybı</b> yaşarsınız.
</details>

<details>
<summary><b>2. Çevrimiçi (Online) modlara modlanmış dosyalarla girebilir miyim?</b></summary>
<br>
Bu stüdyo yalnızca <b>tek oyunculu hikaye modları (Single-Player Story Mode)</b> için tasarlanmıştır. Dosya bütünlüğü kontrolü (BattlEye, EAC vb.) yapan oyunlarda hikaye moduna girerken başlatıcı ayarlarından anti-cheat seçeneğini kapatmanız ve Online moda girmeden önce stüdyodaki <b>↩️ Tek Tıkla Orijinale Dön</b> butonuyla orijinal dosyaları geri yüklemeniz önerilir.
</details>

<details>
<summary><b>3. Oyundaki bazı cümlelerin çevirisini kendi istediğim gibi değiştirebilir miyim?</b></summary>
<br>
Evet! <b>2. Canlı Metin Editörü (CAT Tablosu)</b> sekmesinden istediğiniz kelimeyi aratıp Türkçe sütununa çift tıklayarak kendi çevirinizi yazabilirsiniz. Düzenlediğiniz satırlar <code>human_edited</code> olarak kilitlenir, ardından <b>3️⃣ Türkçe Yamayı Oyuna Kur</b> butonuna bastığınızda güncellenmiş metinler anında oyuna işlenir.
</details>

---

## 📄 Lisans ve Teşekkür

Bu proje **[MIT Lisansı](LICENSE)** altında açık kaynaklı olarak dağıtılmaktadır. `native/RageRpfCli` içerisindeki RPF7 veri yapıları MIT lisanslı `CodeWalker.Core` açık kaynak spesifikasyonu temel alınarak uyarlanmıştır. Bu depoda telifli hiçbir oyun ikili dosyası, şifreleme anahtarı veya oyun metni barındırılmaz.
