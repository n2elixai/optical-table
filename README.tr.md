[English](README.md) | **Türkçe** | [简体中文](README.zh.md) | [हिन्दी](README.hi.md) | [Español](README.es.md) | [العربية](README.ar.md) | [Français](README.fr.md) | [বাংলা](README.bn.md) | [Português](README.pt.md) | [Bahasa Indonesia](README.id.md) | [Deutsch](README.de.md) | [日本語](README.ja.md) | [License](LICENSE)

# Optik Masa

Ücretsiz bir Blender eklentisi: optik düzeneği sanal masada kurun, gerçeğine dokunmadan önce ışığın nereye gideceğini görün. Lazer, mercek, ayna, kırınım ağı, girişim ve kırınım; gerçek ölçülerle, üç boyutlu, canlı ve 12 dilde.

![Sanal optik masada prizmanın ayırdığı beyaz ışık](docs/images/cover.jpg)

> **Deneme sürümü.** İlk tam sürümden önce eklentiyi deneyecek, optikle uğraşan kişiler arıyoruz. Lütfen [10 dakikalık denemeyi](docs/TRIAL.md) yapın ve her şey çalışsa bile [sonucu bildirin](https://github.com/n2elixai/optical-table/issues/new/choose). En çok Windows ve Linux'tan gelen bildirimler ile gerçek düzenekle yapılan karşılaştırmalar işe yarar.

| | |
|---|---|
| ![Mach-Zehnder girişimölçerinin saçakları](docs/images/interferometer.png) Girişim | ![Çift yarık saçakları ve iğne deliği halkaları](docs/images/diffraction.png) Kırınım |
| ![Kamera ve güç ölçerli spektrometre](docs/images/spectrometer.png) Kamera ve güç ölçer | ![Delik numaralı plan ve parça listesi](docs/images/layout-plan.png) Yazdırılabilir yerleşim planı |

**Denendiği yerler:** macOS'ta Blender 4.2 LTS ve 5.3; aynı sürümler Windows ve Linux'ta yalnızca otomatik testlerle denendi, pencereye bir kişi bakmadı. Sonuçlar ders kitabı formülleri ve [24 literatür sistemiyle](literature/COMPARISON.md) karşılaştırıldı; ölçülmüş bir düzenekle karşılaştırma henüz yok. Sınırlar için [Hesaba katılmayanlar](#hesaba-katılmayanlar) bölümüne bakın.

## Kurulum
1. [Sürümler sayfasından](https://github.com/n2elixai/optical-table/releases) `optical_table-0.12.1.zip` dosyasını indirin, açmayın.
2. Blender: Edit > Preferences > Get Extensions > sağ üstteki ok > **Install from Disk**, dosyayı seçin.
3. 3B görünümde **N** tuşu > **Optics** sekmesi.

## Dil
Eklenti İngilizce açılır. Panelin en üstündeki dünya simgeli listeden değiştirilir ve seçim hatırlanır:
English, Türkçe, 简体中文, हिन्दी, Español, العربية, Français, বাংলা, Português, Bahasa Indonesia, Deutsch, 日本語.
İngilizce ve Türkçeden sonraki sıra toplam konuşan sayısına göredir (Ethnologue 2026).

- Çeviriler anadili konuşanlarca henüz denetlenmedi. Düzeltmek için `optical_table/locale/<dil>.json` dosyasını değiştirmek yeterlidir.
- Blender Hintçe ve Bengalce birleşik harfleri çizemez; bu iki dilde bazı harfler ayrık görünür.
- Var olan parçaların adı dil değişince değişmez. Hintçe, Arapça ve Bengalcede yeni parçalar İngilizce adlandırılır.
- CSV başlıkları her dilde İngilizcedir.

## Kullanım
1. **Yeni optik masa**: boş masa veya hazır örnek. Ayrı bir sahne açar, eldeki sahneye dokunmaz.
2. **Bileşen ekle**: parça 3B imlece en yakın deliğe gelir (imleci taşımak: Shift + sağ tık).
3. Parçayı **G** ile taşıyın, **R Z** ile döndürün; ışın canlı güncellenir. **Deliklere oturt** 25 mm ızgaraya hizalar.
4. Ölçüleri **Seçili bileşen** bölümünden girin. Ölçek (S) kullanmayın.
5. **Sonuçlar**: perdede konum, benek, güç ve yol. Kaynağı seçince yüzey yüzey yol listelenir.
6. Perdeyi seçip **En iyi odağa götür** deyin: demet boyunca lekenin en küçük olduğu yere kayar. Demet son parçadan sonra odaklanmıyorsa perde yerinde kalır.
7. Hizalama hatası: perdeyi seçip **Referans al**, sonra bir parçayı oynatın; kayma mm olarak görünür.

Işık bileşenlere yerel +X yönünde gelir (aynanın ön yüzü yerel -X'e bakar). Açılar buna göredir.

## Işık kaynakları
Yeni kaynaklar gerçekteki gibi davranır ve demetin gerçek genişliğinde, 3 boyutlu parlayan bir gövde olarak çizilir:

- **Lazer demeti**: 1/e² demet çapını ve tam ıraksamayı (mrad) veri sayfasından girin. Iraksama 0 ise çap, dalga boyu ve M² değerinden hesaplanır. İkinci eksen girilirse demet eliptik olur. Demet uzaklaştıkça açılır; mercekte noktaya değil, sonlu bir bele odaklanır.
- **Lazer diyot**: veri sayfasındaki iki açıyı girin. Değerler FWHM olmalıdır; bazı üreticiler 1/e² açısı yazar (onları 1,7'ye bölün).
- **LED / lamba**: ışıyan yüzeyin boyutu, görüş açısı ve tayf genişliği. Geniş koniler 3 boyutlu tek tek ışınlar olarak çizilir.
- Örnekler: **Yeni optik masa > Lazer diyot + mercek** ve **LED + mercek**, her kaynağı çıplak ve mercekle paralel yapılmış hâliyle yan yana gösterir.
- **İdeal ışınlar**: önceki sürümlerin ince çizgileri; yolu izlemek için kullanışlıdır. Eski dosyalar bu modelle açılır.

**Tayf yükle**, dalga boyu yerine üreticinin ölçtüğü tayfı kullanır. **Ayarlar > Işığın çizimi** demet ve ışın görünümü arasında geçer.
Perde, demet genişliğini D4σ olarak verir (Gauss demetinde 1/e² çapına eşittir). Çok ince demetler ekranda kaybolmasın diye biraz kalın çizilir; sayılar bundan etkilenmez.

## Girişim
Aynı **Lazer demeti** veya **Lazer diyot** kaynağından çıkan iki demet perdede üst üste gelince saçaklar perdede ve büyütülmüş olarak **Sonuçlar** bölümünde görünür. Yanında kontrast, saçak aralığı ve yol farkı yazar. Gösterilen güç artık girişimi de içerir.

- Örnekler: **Yeni optik masa > Michelson girişimölçeri** ve **Mach-Zehnder girişimölçeri**.
- Saçakları oynatmak için bir aynayı seçip **İnce kaydırma (µm)** değerini değiştirin. Michelson'da yarım dalga boyu (HeNe lazerde 0,3164 µm) saçakları tam bir aralık kaydırır.
- Gerçek demetler incedir, saçaklar da öyle. Perdedeki **Saçakları büyüt** yalnızca çizimi değiştirir, sayıları değiştirmez.
- **Eşevrelilik uzunluğu**: kontrastın %37'ye düştüğü yol farkı. 0 sınırsız demektir. Beyaz ışık ve tayf genişliği girilmiş lazer, kollar eşit değilse saçaklarını kendiliğinden yitirir.
- LED ve İdeal ışınlar saçak oluşturmaz.
- Ders kitabındaki λ/(2θ) saçak aralığı paralel demet içindir. Açılan demette dalga cephesi eğridir ve aralık farklı çıkar; eklenti bunu hesaba katar.

## Kırınım
**Diyafram**, **İğne deliği** veya **Çift yarık** ile karşılaşan lazer ışığı gerçekteki gibi yayılır: yuvarlak deliğin arkasında halkalar, yarıkların arkasında saçaklar, küçük yuvarlak engelin gölgesinin ortasında parlak bir nokta oluşur. Desen perdede ve **Sonuçlar** bölümünde görünür; açıklığın yakınında, uzağında ve mercek odağında hesaplanır.

- Örnek: **Yeni optik masa > Çift yarık + iğne deliği**.
- Diyaframın **Açıklık** seçeneği: yuvarlak, yarıklar (sayı, genişlik, yükseklik, aralık) veya yuvarlak engel. Yarıkları eğmek için parçayı X çevresinde döndürün.
- Birkaç açıklık art arda gelebilir. Mercek odağına konan iğne deliği demeti temizler (uzaysal süzgeç); geçen gücü **Sonuçlar** ve güç ölçer gösterir.
- Perdedeki **Sönük ışığı belirginleştir** zayıf halkaları görünür yapar, sayılar değişmez. Kesin kesitler için kamera kullanın.
- M² değeri 1'den büyük lazerde desen gerçekteki gibi bulanıklaşır. LED ve ideal ışınlar kırınıma uğramadan geometrik geçer.
- Açıklık demeti belirgin kesmiyorsa (gücün yüz binde birinden azı) demet değişmeden sürer.
- Açıklıktan sonra çizilen demet ve leke boyutu (RMS, D4σ) yalnızca parlak orta bölümü izler. Halka ve saçak boyutlarını görüntüden veya yarı yükseklikteki genişlikten okuyun.

## Polarizasyon
- Her kaynağın bir **Polarizasyon** ayarı var: polarize değil (varsayılan), açısı girilen doğrusal veya dairesel. 0° yatay, 90° dikeydir.
- Bileşenler: **Polarizör**, **λ/2 plaka**, **λ/4 plaka**, başka gecikme ve **Polarize küp** (yatayı geçirir, dikeyi yansıtır).
- Örnek: **Dalga plakası + polarize küp**. Plakanın **Optik eksen açısı**nı çevirdikçe güç bir perdeden ötekine geçer.
- **Sonuçlar**, perdeye tek demet geliyorsa polarizasyonunu yazar. Kaplamasız cam (Brewster açısı) ve tam yansıma da polarizasyonu değiştirir.
- Polarizör, dalga plakası ve polarize küp idealdir: kayıpsız ve tam söndürmeli. Aynalar iki polarizasyon arasına faz farkı eklemez.

## Kırınım ağı ve parabolik ayna
- **Kırınım ağı**: yansıtan veya geçirgen. mm başına çizgiyi, mertebeyi ve bu mertebenin verimini veri sayfasından girin. Çizgiler dikeydir; artı mertebeler yerel +Y yönüne döner. Seçilen mertebe ve istenirse sıfırıncı mertebe izlenir, kalan ışık yitik sayılır. Panel Littrow açısını yazar; mertebe oluşmuyorsa uyarır.
- **Verim verisi yükle**, tek değer yerine üreticinin verim eğrisini kullanır.
- **Parabolik ayna**: yansıyan odak uzaklığını (RFL) ve eksen dışı açıyı veri sayfasından girin. Yerel +X yönünde gelen paralel demet, aynanın yerel +Y yanındaki odakta toplanır; odaktan çıkan ışık paralel döner. Öteki yana odaklamak için aynayı yerel X ekseninde 180° çevirin.
- Örnek: **Yeni optik masa > Spektrometre**.

## Kamera ve güç ölçer
Perdenin **Tür** ayarından ya da **Bileşen ekle** bölümünden seçilir.

- **Kamera**: piksel sayısını ve piksel boyunu girin. **Sonuçlar**, algılayıcıdaki görüntüyü en parlak noktadan geçen yatay ve dikey kesitlerle, tepe şiddetiyle (mW/mm²) ve yarı yükseklikteki genişlikle gösterir. **Kamera görüntüsünü kaydet** 16 bit gri PNG ya da CSV yazar. Geniş görüntülerde pikseller birleştirilir (en çok 192 × 192 hücre); dar lekenin tepesi ve genişliği yine ayrıca, yakından ölçülür.
- **Güç ölçer**: yuvarlak algılayıcıya giren gücü mW ve dBm olarak verir. Işığın bir bölümü algılayıcının dışına düşerse bildirir.
- Görüntü idealdir: gürültü, doyma, poz süresi ve algılayıcının dalga boyuna duyarlılığı yoktur.
- Kesilmiş veya sapmalı demetin ve LED'in görüntüsü ışınlardan yumuşatılarak çizilir; ince ayrıntı ışın sayısıyla sınırlıdır.

## Toleranslar
**Toleranslar** bölümü, parçalar gerçekte biraz kaymış veya dönmüş dursa sonucun ne kadar bozulacağını gösterir.

1. Parçaları yerleştirirken yapabileceğiniz en büyük kaymayı (± mm) ve açı hatasını (± °) yazın. Bir parçayı seçip ona **Kendi** değerini verebilir ya da **Yok** ile tam yerinde sayabilirsiniz.
2. **Toleransları hesapla** deyin. Hesap arka planda sürer, sahnedeki parçalar yerinden oynamaz. Küçük düzenekler birkaç saniye, girişimölçerler yarım dakika kadar sürer.
3. Sonuç iki bölümdür: **Tek tek en büyük etkiler** hangi parçanın hangi yöndeki hatasının en çok bozduğunu, üstteki sayılar ise bütün parçalarda aynı anda rastgele hata varken 10 düzenekten 9'unun altında kaldığı değeri verir.
4. **Ölçüt** olarak leke konumu, leke boyutu, güç veya saçak kontrastını seçip izin verdiğiniz sınırı yazın; düzeneklerin yüzde kaçının sınırda kaldığı görünür.

- Rastgele hatalar ± sınırlar arasında eşit olasılıklıdır ve her hesapta aynıdır; sonuçlar bu yüzden tekrarlanabilir.
- Parça kendi merkezi etrafında döner. Ölçüm yapılan perde, kendi değeri verilmedikçe tam yerinde sayılır.
- Hizalama sonradan düzeltilmiyor varsayılır. Ayar vidalı tutucularda montaj hatasını değil, ayardan sonra kalan hatayı yazın; girişimölçerlerde bu fark çok büyüktür.
- Parçaların kendi üretim hataları (yarıçap, kalınlık, cam) hesaba katılmaz.

## Yerleşim planı ve parça listesi
**Sonuçlar > Yerleşim planını kaydet**, düzeneği gerçek masada kurmak için yazdırılabilir tek bir sayfa hazırlar. Sayfa web tarayıcısında açılır; oradan yazdırabilir veya PDF olarak kaydedebilirsiniz.

- **Çizim:** delikleriyle masanın üstten görünüşü, numaralı parçalar ve ışığın yolu. Numaralar ışığı izler.
- **Yerleşim:** her parçaya en yakın delik, o delikten kayması, açısı ve masadan yüksekliği. Kaymalar çizimde sağa ve yukarı doğrudur. **Deliklere oturt** kaymaları sıfırlar.
- **Parça listesi:** aynı parçalar birlikte sayılır; ölçüleri ve dosyadan yüklenen parçalarda veri kaynağı yazar.
- **Merkez ışının yolu:** kaynaktan ışığın değdiği her yüzeye olan uzaklık.

**Parça listesini CSV olarak kaydet** aynı konumları tablo programı için yazar.

Konumlar ayağa değil optiğe aittir: aynada ön yüz, mercekte merkez ölçülür. Kendi tutucu, ayak ve kelepçeleriniz için yer bırakın; bunlar listede yoktur. Sahnede masa yoksa konumlar orijinden mm olarak verilir.

## Asferik ve silindirik mercek
**Asferik mercek** veya **Silindirik mercek** ekleyip yüzeyin yarıçapını, konik sabitini (k) ve terimlerini veri sayfasından girin.
Terimler sırasıyla r², r⁴, r⁶… katsayılarıdır (mm); veri sayfası r⁴ ile başlıyorsa başa 0 yazın.
Silindirik mercek yatay düzlemde odaklar; **Eksen açısı** 90° yapılınca dikey düzlemde odaklar. **Boy** sıfırdan büyükse mercek dikdörtgendir.

## Herhangi bir üreticinin parçasını yükleme
Işık, yüklediğiniz veriye göre yol alır; parçayı kimin ürettiği önemli değildir. Üç yol var:

**A. Tasarım dosyası**
1. Parçanın **Zemax (.zmx)** veya **CODE V (.seq)** dosyasını indirin. İçinde bunlardan biri olan **.zip** de olur. Zemax arşivi (.zar) olmaz.
2. **Katalog ve kütüphane > Mercek dosyası içe aktar** deyin veya dosyayı 3B görünüme sürükleyin.
3. Eklenti odağı kendisi hesaplayıp dosyadaki değerle karşılaştırır (✓ veya uyarı).
   Yarıçap, kalınlık, cam ve çapı veri sayfasıyla karşılaştırın. Bazı dosyalarda yalnızca serbest açıklık yazar; öyleyse çapı düzeltin. Katalogdaki EFL/BFL'yi yazarsanız fark gösterilir; %1'i aşarsa uyarı çıkar.
4. **Ekle**: parça masaya gelir ve kişisel kütüphanenize kaydolur. Sonra **Kütüphaneden ekle** ile çağırın.

**B. Veri sayfası**: **Veri sayfası değerlerini gir** deyip yarıçap, kalınlık, cam ve çapı yazın. EFL ve BFL siz yazarken karşılaştırılır.

**C. Ölçüm eğrileri**: bir bileşeni seçip **Kaplama verisi yükle** (yansıtma veya geçirgenlik), kaynakta **Tayf yükle** deyin. Dalga boyu ve değer sütunları olan CSV, TXT ve XLSX dosyaları okunur. Her dalga boyunda ne kadar ışığın yansıyacağını veya geçeceğini artık bu eğri belirler; açı ve polarizasyon hesaba katılmaz.

Gerçek dosyalarla denendi: Thorlabs'ten 16, Edmund Optics'ten 6 (.zmx ve .seq), Newport'tan 3 (ikisi .zip içinde), OptoSigma'dan 2 dosya ve bir Newport kaplama tablosu. Hepsinde hesaplanan odak üreticinin değeriyle 0,004 mm içinde aynı. Başka üreticilerin dosyaları henüz denenmedi.

Asferik (konik + çift dereceli terimler), silindirik ve asilindirik mercekler de okunur. Lazer diyot penceresi gibi düz camlar alınmaz, pencerede bildirilir.
Kalıplanmış cam (D-ZK3M, D-LAK6_MOLD) ve B270 verisi yaklaşıktır; ayrıntı `glasses.py` içindedir.

SCHOTT, OHARA, HOYA, CDGM, SUMITA ve HIKARI cam katalogları (1580 cam, veri: refractiveindex.info, CC0) eklentinin içindedir.
Listede olmayan camlar için üreticinin **.agf** kataloğunu alın (formül 1, 2, 6 ve 11). Yoksa dosyadaki nd ve Vd ile yaklaşık hesaplanır; bu yalnızca görünür ışıkta kullanılmalıdır.
Camı bilinmeyen veya yüzeyleri kesişen mercek kırmızı görünür ve ışını keser.

Üretici dosyalarını eklentiyle birlikte dağıtmayın; herkes kendi indirdiğini yüklesin.

## Hesaba katılmayanlar
- Mercek, ayna ve öteki parçaların kenarındaki kırınım; yalnızca diyafram (yuvarlak, yarık, engel) kırınım oluşturur. Mercek kenarının etkisini görmek için önüne diyafram koyun.
- Çok geniş kırınım açıları: hesap küçük açılar içindir, yalnızca birkaç dalga boyu genişliğindeki açıklıklarda sonuç yaklaşıktır. Dar yarıkların polarizasyona etkisi yoktur.
- Mercek sapmalarının saçaklara etkisi: her dalga cephesi düz ya da eğri (ikinci dereceden) bir yüzey sayılır.
- Ayaklar ve parça çerçeveleri yalnızca görseldir, ışını kesmez. Masa, kaynak gövdesi, perde ve mercek kenarı keser.
- Tasarım dosyasındaki asferik/parabolik aynalar, tek dereceli ve toroidal yüzeyler, eğik yüzeyler ve kırınım ağları: dosya reddedilir. Parabolik ayna ve ağ elle eklenebilir.
- Kırınım ağında verimin polarizasyona bağlılığı ve geçirgen ağın camının kalınlığı.
- Ayrı bileşenlerin camları iç içe geçmemeli. Yapışık mercek için "Akromat" veya "Çok yüzeyli" biçimi kullanın.
- Camın içindeki soğurma. Beyaz ışık, eşit güçlü 7 dalga boyudur.

## Testler
Kırınım kapalı formüllerle karşılaştırılır (Airy deseni, 1, 2 ve 5 yarık, Fresnel bölgeleri, Poisson noktası, mercek odağı, yarığın görüntüsü, uzaysal süzgeç, enerji): `tests/test_diffraction.py`
Yerleşim planı (delik numaraları, dış çizgiler, gruplama, 12 dilde sayfa): `tests/test_plan.py`
Toleranslar (ayna dönmesi, mercek kayması, istatistik, kontrast): `tests/test_tolerance.py`
Kırınım ağı, parabolik ayna, kamera ve güç ölçer (ağ denklemi, Littrow, kusursuz odak, daireden geçen Gauss gücü, bıçak kenarı): `tests/test_detect.py`
Girişim ve polarizasyon kapalı formüllerle karşılaştırılır (Malus, Brewster, Fresnel eşkenar camı, dalga plakaları, saçak aralığı, enerji korunumu, Gouy fazı, eşevrelilik): `tests/test_waves.py`
24 literatür sistemiyle karşılaştırma: [literature/COMPARISON.md](literature/COMPARISON.md)

```bash
python3 -m unittest discover tests
```
```bash
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tests/blender_test.py
```

## Lisans
GPL-3.0-or-later, bkz. [LICENSE](LICENSE). Paketteki cam verisi CC0'dır (refractiveindex.info). Eklentinin Blender veya herhangi bir parça üreticisiyle bağlantısı yoktur.
