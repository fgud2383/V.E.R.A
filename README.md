# VORION Sohbet — Obsidian & Gold AI Companion

**VORION Sohbet**, ana [V.O.R.I.O.N](https://github.com/fgud2383/Vorion) projesine bağlı çalışan, **sohbet & muhabbet odaklı**, kadın sesli (`Aoede` / `Kore` / `Leda` / `Zephyr`) ve çoklu animasyonlu ayrı masaüstü asistan arayüzüdür.

> Karmaşık görevler, görsel oluşturma ve gelişmiş otomasyonlar ana **V.O.R.I.O.N** (Vori) uygulamasında kalır; **VORION Sohbet** ise samimi günlük sohbet, müzik/uygulama kısayolları ve canlı anime HUD deneyimine odaklanır.

## Özellikler
- **Obsidian & Gold Tema**: Ana V.O.R.I.O.N kimliğiyle uyumlu siyah/altın buzlu cam (glassmorphism) arayüz ve özel kanatlı altın logo.
- **3 Durumlu Canlı Karakter Animasyonu**: `Dinleme/Selamlama`, `Konuşma` ve `Düşünme` pozları duruma göre otomatik değişir + altın enerji parçacıkları ve ses dalgası animasyonu.
- **Kadın Ses Profilleri**: Gemini Live üzerinden `Aoede`, `Kore`, `Leda`, `Zephyr` kadın sesleri.
- **Yüksek DPI Keskinliği & Görev Çubuğu Desteği**: Windows ölçeklemede net yazı tipi/görseller ve özel simgeli görev çubuğu görünürlüğü.
- **Canlı Sistem & Hava Durumu**: Gerçek zamanlı CPU/RAM/GPU/DISK sparkline grafikleri ve Open-Meteo hava durumu.

## Kurulum ve Çalıştırma
1. Ana `V.O.R.I.O.N` projesini bu klasörle aynı dizine koyun:
   ```
   Klasor/
   ├── V.O.R.I.O.N/
   └── VORION-Sohbet/
   ```
   *(Farklı bir klasördeyse `VORION-Sohbet/vorion_path.txt` dosyasına ana V.O.R.I.O.N yolunu yazabilirsiniz.)*
2. `BASLAT_SOHBET.bat` dosyasına çift tıklayın.
3. Sadece arayüz önizlemesi için:
   ```powershell
   ..\V.O.R.I.O.N\venv\Scripts\python.exe run_vorion_chat.py --preview
   ```
