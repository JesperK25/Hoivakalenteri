"""Roolirajaukset, jotka pitää tarkistaa palvelimella eikä vain käyttöliittymässä."""
from conftest import TYONTEKIJAN_EMAIL, TYONTEKIJAN_PUHELIN

OMAINEN = "omainen@example.com"
VIERAS = "vieras@example.com"
ESIMIES = "esimies@example.com"


def _tila(ymparisto, otsikot, kaynti_id: int) -> str:
    return ymparisto.client.get(f"/kaynnit/{kaynti_id}", headers=otsikot).json()["status"]


def _merkitse(ymparisto, otsikot, kaynti_id: int):
    return ymparisto.client.post(
        "/poikkeukset/", json={"kaynti_id": kaynti_id, "syy": "omainen_hakee"}, headers=otsikot
    )


# --- Käynnin mukana palautettavat työntekijän tiedot ---------------------------------


def test_omainen_saa_kaynnista_vain_tyontekijan_nimen(ymparisto):
    otsikot = ymparisto.kirjaudu(OMAINEN)
    vastaus = ymparisto.client.get("/kaynnit/", headers=otsikot)

    assert vastaus.status_code == 200
    kaynnit = vastaus.json()
    assert len(kaynnit) == 4
    for kaynti in kaynnit:
        assert set(kaynti["tyontekija"]) == {"id", "full_name"}
    assert TYONTEKIJAN_EMAIL not in vastaus.text
    assert TYONTEKIJAN_PUHELIN not in vastaus.text


def test_yksittainen_kaynti_ei_palauta_yhteystietoja(ymparisto):
    otsikot = ymparisto.kirjaudu(OMAINEN)
    vastaus = ymparisto.client.get(f"/kaynnit/{ymparisto.kaynnit['huominen']}", headers=otsikot)

    assert vastaus.status_code == 200
    assert vastaus.json()["tyontekija"] == {"id": vastaus.json()["tyontekija_id"], "full_name": "Timo Työntekijä"}


def test_esihenkilo_saa_yhteystiedot_kayttajareitilta(ymparisto):
    otsikot = ymparisto.kirjaudu(ESIMIES)
    vastaus = ymparisto.client.get("/users/", headers=otsikot)

    assert vastaus.status_code == 200
    tyontekija = next(k for k in vastaus.json() if k["email"] == TYONTEKIJAN_EMAIL)
    assert tyontekija["phone"] == TYONTEKIJAN_PUHELIN


# --- Poikkeuksen merkitseminen ---------------------------------------------------------


def test_omainen_voi_perua_tulevan_kaynnin(ymparisto):
    otsikot = ymparisto.kirjaudu(OMAINEN)
    kaynti_id = ymparisto.kaynnit["huominen"]

    assert _merkitse(ymparisto, otsikot, kaynti_id).status_code == 200
    assert _tila(ymparisto, otsikot, kaynti_id) == "peruttu"


def test_omainen_voi_perua_taman_paivan_kaynnin(ymparisto):
    otsikot = ymparisto.kirjaudu(OMAINEN)
    kaynti_id = ymparisto.kaynnit["tanaan"]

    assert _merkitse(ymparisto, otsikot, kaynti_id).status_code == 200
    assert _tila(ymparisto, otsikot, kaynti_id) == "peruttu"


def test_omainen_ei_voi_perua_mennytta_kayntia(ymparisto):
    otsikot = ymparisto.kirjaudu(OMAINEN)
    kaynti_id = ymparisto.kaynnit["eilinen"]

    vastaus = _merkitse(ymparisto, otsikot, kaynti_id)

    assert vastaus.status_code == 400
    assert vastaus.json()["detail"] == "Mennyttä käyntiä ei voi enää perua"
    assert _tila(ymparisto, otsikot, kaynti_id) == "suunniteltu"


def test_toteutunutta_kayntia_ei_voi_perua_kukaan(ymparisto):
    kaynti_id = ymparisto.kaynnit["tanaan_toteutunut"]

    for email in (OMAINEN, ESIMIES):
        otsikot = ymparisto.kirjaudu(email)
        vastaus = _merkitse(ymparisto, otsikot, kaynti_id)
        assert vastaus.status_code == 400, email
        assert _tila(ymparisto, otsikot, kaynti_id) == "toteutunut"


def test_esihenkilo_voi_kirjata_poikkeuksen_jalkikateen(ymparisto):
    otsikot = ymparisto.kirjaudu(ESIMIES)
    kaynti_id = ymparisto.kaynnit["eilinen"]

    assert _merkitse(ymparisto, otsikot, kaynti_id).status_code == 200
    assert _tila(ymparisto, otsikot, kaynti_id) == "peruttu"


def test_toisen_asiakkaan_omainen_ei_voi_perua_kayntia(ymparisto):
    otsikot = ymparisto.kirjaudu(VIERAS)

    assert _merkitse(ymparisto, otsikot, ymparisto.kaynnit["huominen"]).status_code == 403


def test_poikkeuksen_poisto_palauttaa_kaynnin_suunnitelluksi(ymparisto):
    otsikot = ymparisto.kirjaudu(OMAINEN)
    kaynti_id = ymparisto.kaynnit["huominen"]
    poikkeus_id = _merkitse(ymparisto, otsikot, kaynti_id).json()["id"]

    assert ymparisto.client.delete(f"/poikkeukset/{poikkeus_id}", headers=otsikot).status_code == 200
    assert _tila(ymparisto, otsikot, kaynti_id) == "suunniteltu"
