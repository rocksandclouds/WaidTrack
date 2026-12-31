import io

import pytest
from PIL import Image

T = "/api/territories/1"
H = T + "/harvest"
SEAT = {"kind": "highseat", "name": "Eichenkanzel", "lat": 48.05, "lon": 11.05}
DEER = {
    "species": "Reh", "sex": "w", "animal_type": "Schmalreh", "harvested_on": "2026-05-03", "harvested_at": "20:45", "hunter": "Jo",
    "facility_id": None, "place": "Pirsch am Bach", "shot_lat": 48.051, "shot_lon": 11.051, "lat": 48.052, "lon": 11.052,
    "dressed_weight_g": 12500, "note": "", "private": False,
}


def jpeg(size=(800, 600), exif=None, fmt="JPEG"):
    out = io.BytesIO()
    Image.effect_noise(size, 40).convert("RGB").save(out, fmt, **({"exif": exif} if exif else {}))
    return out.getvalue()


def upload(c, harvest_id, data):
    return c.post(f"{H}/{harvest_id}/photos", content=data, headers={"Content-Type": "image/jpeg"})


def test_record(admin, add_user):
    jo, helper = add_user("jo"), add_user("hilde", "Helfer")
    assert helper.post(H, json=DEER).status_code == 403
    row = jo.post(H, json=DEER).json()
    assert row == {**DEER, "id": row["id"], "owner_id": jo.user_id, "owner_name": "Jo", "photos": []}

    # Einrichtung statt freier Schussposition; ihr Name bleibt nach dem Löschen stehen
    seat = admin.post(T + "/facilities", json=SEAT).json()["id"]
    row = jo.put(f"{H}/{row['id']}", json={**DEER, "facility_id": seat}).json()
    assert (row["place"], row["shot_lat"], row["lat"]) == ("Eichenkanzel", None, 48.052)
    admin.delete(f"{T}/facilities/{seat}")
    row = jo.get(H).json()[0]
    assert (row["facility_id"], row["place"]) == (None, "Eichenkanzel")

    for bad in (
        {"species": " "}, {"sex": "x"}, {"harvested_on": "2026-02-31"}, {"harvested_at": "24:00"}, {"lat": None},
        {"shot_lon": None}, {"dressed_weight_g": 0}, {"facility_id": 99}, {"lat": 91},
    ):
        assert jo.post(H, json={**DEER, **bad}).status_code == 422, bad
    # wer eine Strecke hat, lässt sich nicht löschen
    assert admin.delete(f"/api/admin/users/{jo.user_id}").status_code == 409
    assert jo.delete(f"{H}/{row['id']}").status_code == 204
    assert admin.delete(f"/api/admin/users/{jo.user_id}").status_code == 204


def test_who_sees_what(admin, add_user):
    jo, boss, eva = add_user("jo"), add_user("leiter", "Revierleiter"), add_user("eva", "Gast")
    shown = jo.post(H, json=DEER).json()["id"]
    secret = jo.post(H, json={**DEER, "private": True}).json()["id"]
    photo = {i: upload(jo, i, jpeg()).json()["id"] for i in (shown, secret)}

    def sees(c):
        ids = {r["id"] for r in c.get(H).json()}
        # Fotos genau dann, wenn auch das Stück sichtbar ist
        assert ids == {i for i, p in photo.items() if c.get(f"{H}/photos/{p}.jpg").status_code == 200}
        assert ids == {i for i, p in photo.items() if c.get(f"{H}/photos/{p}.jpg?thumb=true").status_code == 200}
        return ids

    # ohne Freigabe: nur man selbst und Administratoren
    assert sees(jo) == sees(admin) == {shown, secret}
    assert sees(boss) == sees(eva) == set()
    assert boss.put(f"{H}/{shown}", json=DEER).status_code == 404

    assert jo.put(H + "/shares", json={"viewer_ids": [eva.user_id]}).json() == {"viewer_ids": [eva.user_id]}
    assert jo.get(H + "/shares").json() == {"viewer_ids": [eva.user_id]}
    assert sees(eva) == {shown}
    assert sees(boss) == set()
    # Freigabe gilt nur in eine Richtung
    boss_row = boss.post(H, json=DEER).json()["id"]
    assert boss_row not in {r["id"] for r in jo.get(H).json()}

    # sehen heißt nicht ändern, auch nicht für Administratoren
    assert admin.put(f"{H}/{shown}", json=DEER).status_code == 403
    assert admin.delete(f"{H}/{shown}").status_code == 403
    assert admin.delete(f"{H}/photos/{photo[shown]}").status_code == 403
    assert upload(admin, shown, jpeg()).status_code == 403
    assert upload(boss, shown, jpeg()).status_code == 404
    assert boss.delete(f"{H}/photos/{photo[shown]}").status_code == 404

    assert jo.put(H + "/shares", json={"viewer_ids": []}).status_code == 200
    assert sees(eva) == set()
    for wrong in (jo.user_id, 999):
        assert jo.put(H + "/shares", json={"viewer_ids": [wrong]}).status_code == 422


def test_other_territory(admin, add_user):
    from waidtrack.db import session_scope
    from waidtrack.models import Territory

    with session_scope() as db:
        db.add(Territory(name="Nachbarrevier"))
        db.commit()
    other = "/api/territories/2/harvest"
    seat = admin.post("/api/territories/2/facilities", json=SEAT).json()["id"]
    row = admin.post(other, json=DEER).json()["id"]
    photo = admin.post(f"{other}/{row}/photos", content=jpeg(), headers={"Content-Type": "image/jpeg"}).json()["id"]
    jo = add_user("jo")
    assert jo.get(other).status_code == jo.get(f"{other}/photos/{photo}.jpg").status_code == 404
    # auch der Administrator kommt nur über das richtige Revier heran
    assert admin.get(f"{H}/photos/{photo}.jpg").status_code == 404
    assert admin.put(f"{H}/{row}", json=DEER).status_code == 404
    assert admin.delete(f"{H}/photos/{photo}").status_code == 404
    assert jo.post(H, json={**DEER, "facility_id": seat}).status_code == 422


def test_photos(admin, tmp_path):
    from waidtrack import photos
    from waidtrack.db import session_scope

    row = admin.post(H, json=DEER).json()["id"]
    exif = Image.Exif()
    exif[0x0112] = 6  # um 90° gedreht
    exif[0x010F] = "Geheimkamera"
    exif.get_ifd(0x8825).update({1: "N", 2: (48.0, 3.0, 0.0), 3: "E", 4: (11.0, 3.0, 0.0)})
    data = jpeg(exif=exif)
    assert b"Geheimkamera" in data
    photo = upload(admin, row, data).json()["id"]
    r = admin.get(f"{H}/photos/{photo}.jpg")
    assert r.headers["content-type"] == "image/jpeg" and "private" in r.headers["cache-control"]
    stored = Image.open(io.BytesIO(r.content))
    # ohne Aufnahmeort, aber richtig herum
    assert stored.size == (600, 800) and not stored.getexif() and b"Geheimkamera" not in r.content
    assert max(Image.open(io.BytesIO(admin.get(f"{H}/photos/{photo}.jpg?thumb=true").content)).size) == 480

    # ohne Drehung bleibt das Bild gleich, die Metadaten fehlen trotzdem
    del exif[0x0112]
    plain = upload(admin, row, jpeg(exif=exif)).json()["id"]
    assert b"Geheimkamera" not in admin.get(f"{H}/photos/{plain}.jpg").content

    big = io.BytesIO()
    Image.new("RGB", (6000, 5200)).save(big, "JPEG")
    flat = big.getvalue()
    for bad in (b"", b"kein bild", jpeg()[:2000], jpeg(fmt="PNG"), flat, b"\xff\xd8\xff" + b"x" * 5_000_001):
        assert upload(admin, row, bad).status_code == 422
    assert len(list((tmp_path / "photos").iterdir())) == 4

    assert admin.delete(f"{H}/photos/{plain}").status_code == 204
    assert [p["id"] for p in admin.get(H).json()[0]["photos"]] == [photo]
    # Dateien bleiben bis zum Ende der Aufbewahrungsfrist
    with session_scope() as db:
        assert photos.prune(db) == []
        assert len(photos.prune(db, keep_days=-1)) == 2
    assert admin.delete(f"{H}/{row}").status_code == 204
    with session_scope() as db:
        assert len(photos.prune(db, keep_days=-1)) == 2


def test_photo_limit(admin, monkeypatch):
    from waidtrack.web import routes_harvest

    monkeypatch.setattr(routes_harvest, "MAX_PHOTOS", 1)
    row = admin.post(H, json=DEER).json()["id"]
    assert upload(admin, row, jpeg()).status_code == 201
    assert "Höchstens 1" in upload(admin, row, jpeg()).json()["detail"]


@pytest.mark.parametrize("missing", ["species", "harvested_on"])
def test_required(admin, missing):
    assert admin.post(H, json={k: v for k, v in DEER.items() if k != missing}).status_code == 422
