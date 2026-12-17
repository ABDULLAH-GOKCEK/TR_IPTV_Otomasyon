# PROJE KİMLİĞİ VE AJAN KURALLARI — TR_IPTV_Otomasyon

## Proje Amacı
Türkiye'nin şifresiz (Free-to-Air / FTA) ulusal yayın yapan 17 TV kanalını kesin sıralamayla (`tr_ulusal.m3u`) sunan, kırılan linkleri otomatik tespit edip güncelleyen tam otonom IPTV M3U yönetim sistemi.

## Kesin Kanal Sıralaması (Değiştirilemez)
1. TRT 1 | 2. ATV | 3. KANAL D | 4. SHOW TV | 5. STAR TV | 6. BEYAZ TV | 7. KANAL 7 | 8. TV8 | 9. TRT HABER | 10. ATV HABER (A Haber) | 11. CNN TÜRK | 12. ÜLKE TV | 13. TGRT HABER | 14. NTV | 15. TRT SPOR | 16. ATV SPOR (A Spor) | 17. TV 8.5

## Zorunlu Çalışma Kuralları (Tüm Yapay Zeka Araçları İçin)
- **Uyumluluk:** Yalnızca yasal, şifresiz (FTA) ve açık kaynaklı doğrulanmış yayın akışlarını kullan. DRM aşma veya yetkisiz kaynak ekleme kesinlikle yasaktır.
- **M3U Standardı:** Üretilen `tr_ulusal.m3u` dosyası `#EXTM3U` ile başlamalı; her kanal için `tvg-id`, `tvg-logo`, `group-title` etiketlerini eksiksiz içermeli ve Hiremco / VLC / TiviMate oynatıcılarında anında açılmalıdır.
- **Otomasyon:** GitHub Actions iş akışı (`.github/workflows/update_m3u.yml`) düşük kaynak tüketecek şekilde çalışmalı ve yalnızca gerçek link değişikliği olduğunda commit atmalıdır.
- **Devir Teslim Kuralı:** Oturumu kapatmadan veya araç değiştirmeden önce yapılan tüm değişiklikleri `PROGRESS.md` dosyasına işle.
