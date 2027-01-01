from datetime import date

from django.test import TestCase
from django.urls import reverse

from .models import Hrac, Soutez, Zapas


class VerejnyPristupTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.soutez = Soutez.objects.create(slug='test_liga', nazev='Test liga 2026', typ='1K')
        cls.hrac1 = Hrac.objects.create(
            jmeno='Jan Testovaci', telefon='+420111222333', email='jan@example.invalid'
        )
        cls.hrac2 = Hrac.objects.create(
            jmeno='Petr Testovaci', telefon='+420444555666', email='petr@example.invalid'
        )
        cls.soutez.hraci.add(cls.hrac1, cls.hrac2)
        cls.zapas = Zapas.objects.create(
            soutez=cls.soutez,
            hrac_domaci=cls.hrac1,
            hrac_hoste=cls.hrac2,
            odehrano=True,
            sety_domaci=2,
            sety_hoste=0,
            datum=date(2026, 11, 1),
        )

    def assert_bez_kontaktu(self, response):
        self.assertNotContains(response, '+420111222333')
        self.assertNotContains(response, 'jan@example.invalid')
        self.assertNotContains(response, '+420444555666')
        self.assertNotContains(response, 'petr@example.invalid')

    def test_uvodni_stranka_verejna_s_tlacitkem_host(self):
        response = self.client.get(reverse('tenis_app:tenis_index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Vstoupit do ligy jako host')
        self.assertContains(response, 'Přihlášení pro hráče a editaci')

    def test_detail_ligy_verejny_bez_kontaktu_a_editace(self):
        response = self.client.get(
            reverse('tenis_app:detail_souteze', kwargs={'soutez_slug': 'test_liga'})
        )
        self.assertEqual(response.status_code, 200)
        self.assert_bez_kontaktu(response)
        self.assertNotContains(response, f'/editovat-vysledek/{self.zapas.id}/')

    def test_dvoukolova_liga_verejna_bez_editace(self):
        soutez2k = Soutez.objects.create(slug='test_liga_2k', nazev='Test liga 2K', typ='2K')
        soutez2k.hraci.add(self.hrac1, self.hrac2)
        zapas = Zapas.objects.create(
            soutez=soutez2k, hrac_domaci=self.hrac1, hrac_hoste=self.hrac2,
            odehrano=True, sety_domaci=2, sety_hoste=1, datum=date(2026, 11, 2),
        )
        response = self.client.get(
            reverse('tenis_app:detail_souteze', kwargs={'soutez_slug': 'test_liga_2k'})
        )
        self.assertEqual(response.status_code, 200)
        self.assert_bez_kontaktu(response)
        self.assertNotContains(response, f'/editovat-vysledek/{zapas.id}/')
        self.assertNotContains(response, '/zadat-vysledek/')

    def test_historie_verejna_bez_kontaktu(self):
        for name in ('prehled_vsech_zapasu', 'prehled_aktualnich_zapasu'):
            with self.subTest(name=name):
                response = self.client.get(reverse(f'tenis_app:{name}'))
                self.assertEqual(response.status_code, 200)
                self.assert_bez_kontaktu(response)

    def test_chranene_stranky_presmeruji_na_prihlaseni(self):
        chranene = [
            reverse('tenis_app:zadat_vysledek'),
            reverse('tenis_app:editovat_vysledek', args=[self.zapas.id]),
            reverse('tenis_app:smazat_vysledek', args=[self.zapas.id]),
            reverse('tenis_app:pridat_hrace'),
            reverse('tenis_app:editovat_hrace', args=[self.hrac1.id]),
            reverse('tenis_app:hraci_prehled'),
            reverse('tenis_app:moje_zapasy'),
            reverse('tenis_app:nastenka'),
            reverse('zebricek_app:zebricek_index'),
        ]
        for url in chranene:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn('login', response.url)
                self.assertIn('next=', response.url)


class OchranaProtiBotumTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.soutez = Soutez.objects.create(slug='bot_liga', nazev='Bot liga', typ='1K')

    def test_robots_txt_zakazuje_historii_a_detaily(self):
        response = self.client.get('/robots.txt')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Disallow: /kaminka/historie/')
        self.assertContains(response, 'Disallow: /kaminka/detail/')
        self.assertContains(response, 'User-agent: GPTBot')

    def test_znamy_scraper_dostane_403(self):
        response = self.client.get(
            reverse('tenis_app:detail_souteze', kwargs={'soutez_slug': 'bot_liga'}),
            HTTP_USER_AGENT='Mozilla/5.0 (compatible; GPTBot/1.2)',
        )
        self.assertEqual(response.status_code, 403)

    def test_googlebot_neni_blokovany_middlewarem(self):
        response = self.client.get(
            reverse('tenis_app:detail_souteze', kwargs={'soutez_slug': 'bot_liga'}),
            HTTP_USER_AGENT='Mozilla/5.0 (compatible; Googlebot/2.1)',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')
        self.assertIn('max-age=300', response['Cache-Control'])

    def test_favicon_nepada_do_404(self):
        response = self.client.get('/favicon.ico')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/static/images/logom.png')


class StatistikaHostuTest(TestCase):
    def test_host_se_zapise_s_ip_a_bot_priznakem(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from django.test import RequestFactory

        from . import traffic_stats

        soutez = Soutez.objects.create(slug='ip_liga', nazev='IP liga', typ='1K')
        request = RequestFactory().get(
            '/detail/ip_liga/',
            HTTP_X_FORWARDED_FOR='203.0.113.7, 10.0.0.1',
            HTTP_USER_AGENT='Mozilla/5.0 (compatible; Googlebot/2.1)',
        )
        from django.contrib.auth.models import AnonymousUser
        request.user = AnonymousUser()

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(traffic_stats, 'STATS_DIR', Path(tmp)):
                traffic_stats.record_competition_view(request, soutez)
                stats = traffic_stats.get_traffic_stats(days=30)
                files = list(Path(tmp).glob('views-*.jsonl'))
                event = json.loads(files[0].read_text(encoding='utf-8').strip())

        self.assertEqual(event['ip'], '203.0.113.7')
        self.assertTrue(event['is_bot'])
        self.assertEqual(stats['anonymous_ips'], 1)
        self.assertEqual(stats['anonymous_bot_views'], 1)
        self.assertEqual(stats['anonymous_ip_rows'][0]['ip'], '203.0.113.7')
        self.assertEqual(stats['recent_rows'][0]['who'], '203.0.113.7')
        self.assertEqual(stats['recent_rows'][0]['competition'], 'IP liga')


class PoskytovatelHostuTest(TestCase):
    def test_datacentrum_se_pozna_lokalne(self):
        from . import traffic_stats

        info = traffic_stats.get_ip_info(['34.185.72.207', '57.141.20.81'])
        self.assertEqual(info['34.185.72.207']['provider'], 'Google Cloud')
        self.assertTrue(info['34.185.72.207']['datacenter'])
        self.assertEqual(info['57.141.20.81']['provider'], 'Meta')

    def test_poskytovatel_a_zeme_z_cache(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from . import traffic_stats

        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'ip-info.json').write_text(json.dumps({
                '109.81.86.140': {
                    'provider': 'T-Mobile Czech Republic',
                    'country': 'CZ',
                    'datacenter': False,
                }
            }), encoding='utf-8')
            with patch.object(traffic_stats, 'STATS_DIR', Path(tmp)):
                info = traffic_stats.get_ip_info(['109.81.86.140'])
        self.assertEqual(info['109.81.86.140']['country'], 'CZ')
        self.assertFalse(info['109.81.86.140']['datacenter'])


class BlokaceGoogleDatacentraTest(TestCase):
    def test_google_cloud_host_dostane_403(self):
        Soutez.objects.create(slug='google_liga', nazev='Google liga', typ='1K')
        response = self.client.get(
            '/detail/google_liga/',
            HTTP_X_FORWARDED_FOR='34.185.72.207',
            HTTP_USER_AGENT='Mozilla/5.0',
        )
        self.assertEqual(response.status_code, 403)

    def test_bezny_host_a_login_zustavaji_pristupne(self):
        Soutez.objects.create(slug='host_liga', nazev='Host liga', typ='1K')
        response = self.client.get(
            '/detail/host_liga/',
            HTTP_X_FORWARDED_FOR='109.81.86.140',
            HTTP_USER_AGENT='Mozilla/5.0',
        )
        self.assertEqual(response.status_code, 200)
        # Přihlašovací stránka není blokovaná ani z Google adresy.
        response = self.client.get(
            '/kaminka/login/',
            HTTP_X_FORWARDED_FOR='34.185.72.207',
            HTTP_USER_AGENT='Mozilla/5.0',
        )
        self.assertNotEqual(response.status_code, 403)


class BlokaceTencentDatacentraTest(TestCase):
    def test_tencent_host_dostane_403(self):
        Soutez.objects.create(slug='tencent_liga', nazev='Tencent liga', typ='1K')
        for ip in ('43.134.38.171', '161.120.171.57', '170.106.11.6'):
            response = self.client.get(
                '/detail/tencent_liga/',
                HTTP_X_FORWARDED_FOR=ip,
                HTTP_USER_AGENT='Mozilla/5.0',
            )
            self.assertEqual(response.status_code, 403, ip)
