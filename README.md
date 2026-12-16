# LED Companion

Windows masaüstü uygulaması. iPixel Color uyumlu 64 × 16 BLE LED panelini Spotify, saat/hava durumu, görsel, yazı ve GIF modlarında kullanır.

## Özellikler

- Paneli Bluetooth üzerinden bulma, bağlanma ve yeniden deneme
- Spotify parça adı, ilk sanatçı, albüm kapağı ve ilerleme çubuğu
- Saat, tarih ve Open-Meteo hava durumu görünümü
- Görsel, renkli yazı düzenleri ve GIF gönderimi
- Yeniden boyutlanan, panel oranını koruyan canlı önizleme
- Uygulama içi Spotify, panel ve konum ayarları

## Gereksinimler

- Windows 10 veya 11
- Python 3.14 (önerilen) veya bağımlılıkların desteklediği daha yeni bir Python
- Bluetooth LE adaptörü ve iPixel Color uyumlu panel

## Panel uyumluluğu

Bu uygulama genel amaçlı bir LED-matrix sürücüsü değildir. BLE üzerinden iPixel Color protokolü kullanan, `pypixelcolor` tarafından tanınan panelleri hedefler. Bu projede gerçek cihazla doğrulanmış model 64 × 16, iPixel Color BLE panelidir. Başka iPixel panelleri çalışabilir; cihaz türü ve çözünürlük farklı olabileceğinden garanti edilmez. HUB75 paneller, doğrudan GPIO/ESP32 panelleri ve yalnızca Wi-Fi/USB protokolü kullanan ekranlar bu uygulamayla doğrudan çalışmaz.

`pypixelcolor` da iPixel Color cihazları için BLE kitaplığıdır; bu yüzden başka marka adı taşıyan bir panel ancak aynı protokolü kullanıyorsa uyumlu olabilir. [pypixelcolor](https://github.com/lucagoc/pypixelcolor)

## Kaynaktan çalıştırma

PowerShell'de proje klasörüne geç:

```powershell
python -m pip install -r requirements.txt
python .\main.py gui
```

Uygulamayı açınca sağ üstteki `Ayarlar` düğmesini kullan. Panel sekmesinden `Paneli tara` ile cihaz adresini bul. Panel açık, iPixel Color uygulaması ise panelden ayrılmış olmalı.

## Spotify ayarı

1. [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) üzerinden uygulama oluştur.
2. `http://127.0.0.1:8888/callback` adresini Spotify uygulamasının Redirect URI listesine ekle.
3. LED Companion içindeki `Ayarlar > Spotify` alanına Client ID ve Client Secret değerlerini yaz.
4. `Ayarları kaydet` düğmesine basıp Spotify modunu aç.
5. İlk kullanımda tarayıcıdan Spotify izni ver.

Client Secret değerini GitHub'a, hata kaydına veya ekran görüntüsüne koyma. Ayarlar ve Spotify token önbelleği yalnızca Windows kullanıcı profilinde tutulur: `%LOCALAPPDATA%\LED Companion`. Bu dosyalar Windows hesabına özel klasörde düz metin olarak saklanır; bilgisayar hesabını koru.

Hesabına ait Spotify Client Secret daha önce herkese açık bir sohbete ya da depoya gönderildiyse Spotify Developer Dashboard'da yenile.

## Yerel test

Örnek parça ve albüm kapağıyla 64 × 16 görüntü oluştur:

```powershell
python .\main.py test --title "Numb" --artist "Linkin Park" --progress 70 --duration 187 --no-send
```

Çıktı `%LOCALAPPDATA%\LED Companion\work\rendered\now_playing.png` konumuna yazılır. `--no-send` seçeneğini kaldırırsan görüntü kaydedilmiş panele de gönderilir.

## EXE oluşturma

```powershell
.\build_exe.ps1
```

Paket `dist-github-release\LED Companion\LED Companion.exe` konumuna çıkar. Build script `config.json`, Client Secret veya token önbelleğini pakete eklemez.

## Testler

```powershell
python -m unittest discover -s tests -v
python -m compileall -q led_companion main.py "LED Companion.pyw"
```

GitHub Actions bu testleri Windows üzerinde çalıştırır.

## Güvenlik ve kapsam

- `config.json`, `.spotify_token_cache`, build çıktıları ve yerel yedekler `.gitignore` ile dışarıda tutulur.
- Depoya yalnızca boş örnek ayar dosyası (`config.example.json`) girer.
- Uygulama Spotify veya iPixel Color tarafından üretilmemiş, bağımsız bir topluluk projesidir. Spotify adı ve işaretleri Spotify'a aittir.
- Panel donanım yazılımı ve BLE davranışı modele göre değişebilir. Gerçek panele göndermeden önce `--no-send` ile görüntüyü kontrol et.
