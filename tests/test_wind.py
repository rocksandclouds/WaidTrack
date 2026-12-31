import pytest

from waidtrack import wind

T = "/api/territories/1"
SEAT = {"kind": "highseat", "name": "Eichenkanzel", "lat": 48.051, "lon": 11.054}
ANSWER = {
    "minutely_15": {
        "time": [1800, 2700, 3600, 5400], "wind_direction_10m": [359.7, 10, 90, None],
        "wind_speed_10m": [7.4, 8, 12.6, None], "wind_gusts_10m": [15, 16, None, None],
    },
    "daily": {"sunrise": [1000], "sunset": [2000]},
}


class Calls(list):
    answer = ANSWER


@pytest.fixture
def calls(monkeypatch):
    seen = Calls()

    def fetch(lat, lon):
        seen.append((lat, lon))
        if isinstance(seen.answer, Exception):
            raise seen.answer
        return seen.answer

    wind._cache.clear()
    wind._failed.clear()
    monkeypatch.setattr(wind, "_fetch", fetch)
    return seen


def test_forecast(admin, add_user, browser, calls):
    jo = add_user("jo")
    assert browser().get(T + "/wind").status_code == 401
    # ohne Grenze und Einrichtung ist kein Ort bekannt
    assert jo.get(T + "/wind").status_code == 409 and not calls
    admin.post(T + "/facilities", json=SEAT)
    data = jo.get(T + "/wind").json()
    assert data["steps"] == [
        {"at": 1800, "direction": 0, "speed": 7, "gusts": 15}, {"at": 3600, "direction": 90, "speed": 13, "gusts": 13},
    ]
    assert data["sun"] == [{"rise": 1000, "set": 2000}]
    # gespeichert, und der Anbieter bekommt nur den ungefähren Ort
    assert admin.get(T + "/wind").json() == data and calls == [(48.05, 11.05)]
    admin.put(T + "/boundary", json={"boundary": [[[[11.0, 48.0], [11.2, 48.0], [11.2, 48.2], [11.0, 48.0]]]]})
    jo.get(T + "/wind")
    assert calls[1:] == [(48.1, 11.1)]


def test_provider_down(admin, calls, monkeypatch):
    admin.post(T + "/facilities", json=SEAT)
    good = admin.get(T + "/wind").json()
    now = wind.time.time()
    calls.answer = OSError("weg")
    monkeypatch.setattr(wind.time, "time", lambda: now + 3600)
    # ältere Vorhersage statt Fehler, und nicht bei jeder Anfrage neu versuchen
    assert wind.forecast(48.051, 11.054) == good == wind.forecast(48.051, 11.054)
    assert len(calls) == 2
    monkeypatch.setattr(wind.time, "time", lambda: now + 7 * 3600)
    with pytest.raises(wind.WindError):
        wind.forecast(48.051, 11.054)


def test_unreachable_is_503(admin, calls):
    calls.answer = {"error": True}
    admin.post(T + "/facilities", json=SEAT)
    assert admin.get(T + "/wind").status_code == 503


def test_no_go(admin):
    seat = admin.post(T + "/facilities", json={**SEAT, "no_go": [15, 0, 0, 4]}).json()
    assert seat["no_go"] == [0, 4, 15]
    assert admin.post(T + "/facilities", json=SEAT).json()["no_go"] == []
    for bad in ([16], [-1], ["N"], None):
        assert admin.post(T + "/facilities", json={**SEAT, "no_go": bad}).status_code == 422
