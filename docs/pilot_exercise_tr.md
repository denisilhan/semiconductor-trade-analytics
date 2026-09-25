# Alıştırma: Bir filtrenin sonucu neden yok ettiğini açıklamak (15–20 dakika)

Amaç: SQL sonucunu veri kalitesi ve veri tanesi üzerinden savunabilmek.

1. (3 dakika) README komutuyla pilotu çalıştır veya mevcut snapshot'ı replay et.
   Çıktıdaki quality_report.json dosyasını ve 02 numaralı notebook'u aç.
   Bir satırın ülke × partner × yıl × ürün × akış bağlamını kendi cümlenle yaz.
2. (5 dakika) sql/pilot_summary.sql dosyasını sql/exercise_reported_only.sql adıyla
   kopyala. WHERE koşuluna AND isReported = true ekle. README'deki query komutunda
   --sql sql/exercise_reported_only.sql kullanarak aynı DuckDB dosyasını sorgula.
   Satır sayısının neden değiştiğini isAggregate alanıyla birlikte açıkla.
3. (5 dakika) Aynı veride COUNT(*), COUNT(cifvalue) ve SUM(cifvalue) hesaplayan
   küçük bir SELECT yaz. NULL ile sıfırın neden farklı olduğunu açıkla. Ham
   veriyi değiştirme ve COALESCE ile boşluğu sıfıra dönüştürme.
4. (4 dakika) Mülakatta söyleyeceğin dört cümleyi yaz: veri kaynağı ve grain;
   ham veriden sorguya izlenebilirlik; testlerin yakaladığı bir gerçek risk;
   bu satırdan neden ASML geliri veya makine adedi çıkarılamadığı.

Kontrol: isReported filtresi pilot satırını eler; bu sıfır ihracat anlamına gelmez.
COUNT(*) 1, COUNT(cifvalue) 0 ve SUM(cifvalue) NULL olmalıdır. Filtrelenmiş sorguda
satır kalmaması ile parasal değerin sıfır olması aynı olgu değildir.

Sonraki küçük adım: bu dört cümleyi ve sorgunu birlikte değerlendirmek; daha sonra
resmî portalda eşdeğer seçimle sayısal uzlaştırmayı tamamlayarak genişleme kararını
vermek.
