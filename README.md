# 🎬 ReplikAI Türkçe Yama Stüdyosu (`ReplikAI-Studio`)

**Oyun Kapalıyken Doğal Dosya Yaması Üreten • Oyun İçi `%0 FPS Kaybı` • `0 ms` Gecikme • `%0 Gemini API Token` • `%100 Şeffaf Açık Kaynak` Türkçe Oyun Yerelleştirme Stüdyosu**

> **Neden ReplikAI-Studio?**
> Ekran yakalama (canlı OCR + overlay) yöntemleri oyun açıkken arka planda sürekli CPU/GPU tüketir ve hızlı sahnelerde gecikme yaratabilir. **ReplikAI Türkçe Yama Stüdyosu** ise profesyonel yerelleştirme ekiplerinin (*OyunÇeviri, Hangar, Calypso* vb.) kullandığı **doğrudan oyun motoru dil arşivi (`RPF7 / GXT2 / Locres / _P.pak`) derleme mimarisini** kullanır.
> Yamayı oyun kapalıyken üretip kurarsınız, **stüdyoyu kapatırsınız** ve oyuna girdiğinizde giriş ekranından ana menüye, akıllı telefon mesajlarından tüm hikaye altyazılarına kadar her şey oyunun kendi motoru tarafından **%0 FPS kaybıyla** doğal Türkçe çizilir!

---

## 🛡️ Güvenlik Felsefesi (%100 Şeffaf Yerel Derleme)

- **İnternetten Hazır `.exe` veya `.dll` İndirilmez:** Üçüncü parti kapalı kutu `OpenIVSetup.exe`, `UnrealPak.exe` veya hazır `.asi/.dll` dosyaları indirilmez ve çalıştırılmaz.
- **Kendi Derleyicinizle Açık Kaynaktan Üretim:** Rockstar RAGE `RPF7` kriptografi ve arşiv motoru ([`native/RageRpfCli/`](native/RageRpfCli/)), MIT lisanslı açık kaynak C# kodlarından bilgisayarınızdaki resmi **Microsoft .NET SDK (`dotnet build`)** ile yerel olarak derlenir ve şifreleme anahtarlarını doğrudan kendi orijinal `GTA5.exe` dosyanızdan okur.
- **SHA-256 Doğrulamalı Otomatik Yedek & Tek Tıkla Orijinale Dönüş:** İlk yama kurulumundan önce oyunun orijinal dil alt arşivleri (`american_rel.rpf`) `SHA-256` özetiyle `projects/backups/` altına yedeklenir. İstediğiniz an **1 saniye içinde** byte-byte orijinal İngilizce dosyalarınıza geri dönebilirsiniz.
- **Sıfır-DLL Doğal RPF7 `NG` (`0x0FEFFFFF`) Şifreleme:** Yeniden paketlenen dil arşivleri Rockstar'ın orijinal 17 turlu `NG` ters-şifreleme tablolarıyla mühürlenir; oyun klasörüne herhangi bir yabancı `.dll` enjekte edilmeden çalışır.

---

## ✨ Öne Çıkan Özellikler

1. **🎯 Çoklu Oyun Motoru Mimarisi**
   - **Rockstar RAGE Engine (`GTA 5 Legacy & Enhanced`, `RDR 2` altyapısı):** `RPF7` (`x64b.rpf`, `update.rpf`, `update2.rpf`) içerisindeki `1.200+` adet ikili `.gxt2` (`2TXG`) dil tablosunu ayıklar, `JOAAT uint32` sıralı derler ve orijinal `NG` şifrelemesiyle paketler.
   - **Unreal Engine 4 & 5 (`Mafia: The Old Country` ve UE4/UE5 Hikaye Oyunları):** Saf Python ile `.locres` (`v1/v2/v3`) okur/yazar ve orijinal `.pak` dosyalarına dokunmadan `Content/Paks/~mods/<Oyun>_ReplikAI_Turkish_P.pak` yama paketi üretir.
   - **Capcom RE Engine (`Resident Evil 2 / 3 / 4 Remake, RE7, Village`):** `GMSG` (`.msg.*`) 16-bayt sarmal XOR şifre çözücü/şifreleyici çekirdeği içerir.
2. **🚀 Sıfır-Token Toplu Nöral Çeviri + Yerel Ollama Desteği**
   - Günlük Gemini/OpenAI API kotanızı **hiç harcamaz**. Çoklu-sunucu paketleme (batching) mimarisiyle saniyede yüzlerce satırı ücretsiz çevirir ve her paketi anında **SQLite** veritabanına kaydeder (`Duraklat / Devam Et` destekli).
   - Dilerseniz `localhost:11434` üzerinden **%100 çevrimdışı yerel Ollama** modellerini kullanabilirsiniz.
3. **🔒 Motor Etiket Kilidi (`tag_locker.py`) & Evren Sözlüğü (`glossary.py`)**
   - `~y~`, `~s~`, `~r~`, `~n~`, `~INPUT_CONTEXT~`, `<C>`, `{0}`, `%s` gibi oyun motoru kontrol kodlarını `[[T0]]` olarak kilitler ve çeviri sonrasında dengeli `~` kontrolü yaparak oyun içi HUD hatalarını ve çökmeleri %100 engeller.
   - *Los Santos, Vinewood, Lamar, Franklin, Michael, Trevor, Arthur Morgan, Raccoon City, Empire Bay* gibi özel isimleri korur; *Story Mode -> Hikaye Modu*, *Settings -> Ayarlar*, *Messages -> Mesajlar* gibi arayüz terimlerini birebir profesyonel karşılıklarıyla eşler.
4. **🔤 Kutucuksuz EFIGS Türkçe Font Koruması**
   - GTA 5'in yerleşik `font_lib_efigs.gfx` fontu `ö, Ö, ü, Ü, ç, Ç` harflerini doğal desteklerken `ğ, ş, ı, İ` harflerinde kutucuk (`□`) gösterebilir. **Güvenli EFIGS Koruması** modu `ö, ü, ç` harflerini koruyup yalnızca eksik 6 glifi temiz şekilde dönüştürerek özel `.gfx` font moduna gerek kalmadan **sıfır kutucuk ve %100 çökmesiz** Türkçe deneyim sunar (özel `.gfx` font kullananlar için **Tam UTF-8** modu da mevcuttur).
5. **✏️ Canlı Metin Editörü (CAT Tablosu)**
   - Çevrilen binlerce satır içinde arama yapabilir, istediğiniz repliğe çift tıklayıp kendi üslubunuza göre düzenleyebilir (`human_edited` satırları yapay zeka bir daha asla ezmez) ve JSON olarak dışa/içe aktarabilirsiniz.

---

## 🚀 Kurulum ve Kullanım

### Gereksinimler
- **Windows 10 / 11 (x64)**
- **Python 3.10+** (`pip install -r requirements.txt`)
- **Microsoft .NET SDK (`dotnet`)** — Açık kaynak `RageRpfCli` C# RPF7 motorunu yerel olarak derlemek için

### Çalıştırma
```powershell
pip install -r requirements.txt
.\baslat.bat
```

### GTA 5 İçin 3 Adımda Türkçe Yama Üretimi
> **Not (Hikaye Modu):** GTA 5 Hikaye Modu'nda modlanmış dil arşiviyle sorunsuz girmek için *Rockstar Games Launcher -> Settings -> BattlEye* seçeneğinin işaretini kaldırmanız önerilir. **GTA Online'a modlu dosyalarla girmeyiniz** (`Tek Tıkla Orijinale Dön` butonuyla 1 saniyede orijinal dosyalara dönebilirsiniz).

1. **1️⃣ Dil Dosyalarını Ayıkla:** Otomatik algılanan `Grand Theft Auto V` seçiliyken tıklayın; `GTA5.exe` üzerinden şifre anahtarları çözülür ve tüm `.gxt2` tabloları SQLite veritabanına aktarılır.
2. **2️⃣ Türkçeye Çevir:** İster hızlı test için **"Ana Menü + Telefon + Ana Hikaye Görevleri"** kapsamını, ister **"Tam Oyun"** kapsamını seçip başlatın. İstediğiniz an duraklatıp kaldığınız yerden devam edebilirsiniz.
3. **3️⃣ Türkçe Yamayı Oyuna Kur:** Saniyeler içinde `.gxt2` dosyaları derlenir, orijinal arşiviniz yedeklenir ve Türkçe yama kurulur. **Programı kapatıp doğrudan GTA 5'e girin!**

---

## 📂 Proje Yapısı

```text
ReplikAI-Studio/
├── main.py                         # Masaüstü uygulaması giriş noktası
├── baslat.bat                      # Tek tıkla Windows başlatıcı
├── native/
│   ├── RageRpfCli/                 # %100 açık kaynak C# RPF7 NG şifre çözücü & paketleyici
│   └── ModsRedirector/             # Opsiyonel açık kaynak C++ dinput8 mods\ yönlendirici kaynağı
├── studio/
│   ├── core/
│   │   ├── gxt2_codec.py           # İkili 2TXG (.gxt2) okuyucu/derleyici & JOAAT hash
│   │   ├── locres_codec.py         # Saf Python Unreal Engine 4/5 .locres & _P.pak derleyici
│   │   ├── re_msg_codec.py         # Capcom RE Engine GMSG sarmal XOR çözücü
│   │   ├── tag_locker.py           # ~y~, ~INPUT_*~, <C>, {0} motor etiket koruyucu
│   │   ├── glossary.py             # GTA5 / RDR2 / RE / Mafia evren ve arayüz sözlüğü
│   │   ├── batch_translator.py     # Sıfır-Token çoklu-sunucu toplu çeviri & yerel Ollama
│   │   ├── project_db.py           # SQLite yerelleştirme veritabanı (CAT)
│   │   └── native_builder.py       # Şeffaf yerel dotnet / MSVC derleme yöneticisi
│   ├── engines/                    # Modüler oyun motoru eklentileri (RAGE, Unreal, RE Engine)
│   └── ui/
│       └── main_window.py          # Modern koyu temalı PySide6 (Qt6) Yama Stüdyosu arayüzü
└── tests/
    └── test_studio_core.py         # Birim ve salt-okunur GTA 5 entegrasyon testleri
```

---

## 📜 Lisans ve Teşekkür
- `native/RageRpfCli` içerisindeki RPF7 kriptografi yardımcıları MIT lisanslı `CodeWalker.Core` (dexyfex / Neodymium) spesifikasyonu temel alınarak uyarlanmıştır.
- Bu yazılım yalnızca kişisel, tek oyunculu (hikaye modu) yerelleştirme ve eğitim amaçlı geliştirilmiştir; telifli hiçbir oyun metni veya oyun ikili dosyası bu depoda barındırılmaz.
