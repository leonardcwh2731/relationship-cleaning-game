"""Real adapters are exercised with a fake transport. No network in tests."""

import json

from cleaning_game.adapters.postmark import PostmarkMailer
from cleaning_game.adapters.rapidapi_linkedin import RapidAPILinkedIn
from cleaning_game.adapters.serper import SerperSearch


class FakeTransport:
    def __init__(self, response):
        self.response, self.calls = response, []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, json.loads(body) if body else None))
        return self.response


def test_serper_posts_query_and_returns_links():
    t = FakeTransport({"organic": [{"link": "https://www.linkedin.com/in/a"}, {"title": "x"}]})
    assert SerperSearch(api_key="k", transport=t).search("a@b.example.com LinkedIn") == [
        "https://www.linkedin.com/in/a"]
    method, endpoint, headers, body = t.calls[0]
    assert method == "POST" and endpoint.endswith("/search") and headers["X-API-KEY"] == "k"
    assert body["q"] == "a@b.example.com LinkedIn"


def test_rapidapi_parses_profile_and_current_role():
    raw = {"data": {"firstName": "Ana", "lastName": "Lee", "headline": "Brand at Contoso",
                    "profilePicture": "https://img.example.com/a.jpg",
                    "position": [{"companyName": "Contoso", "title": "Brand Lead",
                                  "start": {"year": 2023, "month": 4}, "end": {}},
                                 {"companyName": "Fabrikam", "title": "Producer",
                                  "start": {"year": 2019, "month": 1},
                                  "end": {"year": 2023, "month": 3}}]}}
    t = FakeTransport(raw)
    p = RapidAPILinkedIn(api_key="k", host="api.example.com", transport=t).get_profile(
        "https://www.linkedin.com/in/ana-lee")
    assert (p.full_name, p.company, p.positions[1].end) == ("Ana Lee", "Contoso", "2023-03")
    assert "get-profile-data-by-url" in t.calls[0][1]
    assert t.calls[0][2]["x-rapidapi-host"] == "api.example.com"


def test_postmark_sends_on_outbound_stream():
    t = FakeTransport({"MessageID": "m-1"})
    mailer = PostmarkMailer(token="t", sender="team@example.com", transport=t)
    assert mailer.send("c@example.com", "Hi", "<p>x</p>", tag="cleaning-game") == "m-1"
    _, _, headers, body = t.calls[0]
    assert headers["X-Postmark-Server-Token"] == "t" and body["MessageStream"] == "outbound"
