"""Testien yhteinen ympäristö.

Testit ajetaan muistinvaraista SQLite-kantaa vasten, joten Postgresia tai Dockeria ei
tarvita. Ympäristömuuttujat asetetaan ennen sovelluksen tuontia, jotta testit eivät
koskaan osu oikeaan tietokantaan.
"""
import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "testiavain-ei-tuotantoon"

from dataclasses import dataclass, field  # noqa: E402
from datetime import date, time, timedelta  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.auth import get_password_hash  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Asiakas, AsiakasLinkki, Kaynti, KayntiStatus, Role, User  # noqa: E402
from app.routers import poikkeukset  # noqa: E402

SALASANA = "testi1234"
SALASANA_HASH = get_password_hash(SALASANA)

# Kiinteä "tänään", jotta testit eivät riipu ajopäivästä.
TANAAN = date(2026, 6, 15)

TYONTEKIJAN_EMAIL = "tyontekija@example.com"
TYONTEKIJAN_PUHELIN = "+358401234567"


@dataclass
class Ymparisto:
    client: TestClient
    kaynnit: dict[str, int] = field(default_factory=dict)

    def kirjaudu(self, email: str) -> dict[str, str]:
        vastaus = self.client.post("/auth/login", data={"username": email, "password": SALASANA})
        assert vastaus.status_code == 200, vastaus.text
        return {"Authorization": f"Bearer {vastaus.json()['access_token']}"}


def _kayttaja(email: str, nimi: str, rooli: Role, puhelin: str | None = None) -> User:
    return User(email=email, hashed_password=SALASANA_HASH, full_name=nimi, role=rooli, phone=puhelin)


@pytest.fixture()
def ymparisto(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    Sessio = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def testikanta():
        db = Sessio()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = testikanta
    monkeypatch.setattr(poikkeukset, "_today", lambda: TANAAN)

    db = Sessio()
    esimies = _kayttaja("esimies@example.com", "Elina Esimies", Role.esimies)
    tyontekija = _kayttaja(TYONTEKIJAN_EMAIL, "Timo Työntekijä", Role.tyontekija, TYONTEKIJAN_PUHELIN)
    omainen = _kayttaja("omainen@example.com", "Olli Omainen", Role.omainen)
    vieras = _kayttaja("vieras@example.com", "Ville Vieras", Role.omainen)
    asiakas = Asiakas(full_name="Aino Asiakas", address="Kotikatu 1")
    db.add_all([esimies, tyontekija, omainen, vieras, asiakas])
    db.flush()
    db.add_all(
        [
            AsiakasLinkki(user_id=omainen.id, asiakas_id=asiakas.id),
            AsiakasLinkki(user_id=tyontekija.id, asiakas_id=asiakas.id),
        ]
    )

    def kaynti(paiva: date, tila: KayntiStatus = KayntiStatus.suunniteltu) -> Kaynti:
        return Kaynti(
            asiakas_id=asiakas.id,
            tyontekija_id=tyontekija.id,
            date=paiva,
            start_time=time(8, 0),
            end_time=time(8, 30),
            status=tila,
        )

    rivit = {
        "huominen": kaynti(TANAAN + timedelta(days=1)),
        "tanaan": kaynti(TANAAN),
        "eilinen": kaynti(TANAAN - timedelta(days=1)),
        "tanaan_toteutunut": kaynti(TANAAN, KayntiStatus.toteutunut),
    }
    db.add_all(rivit.values())
    db.commit()
    kaynnit = {nimi: rivi.id for nimi, rivi in rivit.items()}
    db.close()

    with TestClient(app) as client:
        yield Ymparisto(client=client, kaynnit=kaynnit)

    app.dependency_overrides.clear()
