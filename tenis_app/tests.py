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
