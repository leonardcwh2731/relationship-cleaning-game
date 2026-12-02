from conftest import CLIENT, url


def pk(slug):
    return f"{url(slug)}_{CLIENT}"


def snapshot(store):
    return {c.pk: c.to_dict() for c in store.contacts(CLIENT)}, store.verdicts(CLIENT)


def test_preview_play_never_touches_production(world):
    game, store, http = world["game"], world["store"], world["http"]
    before = snapshot(store)
    code, _ = game.send_link(CLIENT, "Jordan", preview=True)
    assert len(store.contacts(CLIENT, sandbox=True)) == 6
    for body in ({"pk": pk("ben-ortiz"), "suggestion": "do_not_contact"},
                 {"pk": pk("finn-hale"), "suggestion": "wrong_linkedin"}):
        http.post("/api/verdict", json={"token": code, **body})
    http.post("/api/swap", json={"token": code, "pk": pk("finn-hale"),
                                 "new_linkedin_url": url("finn-hale-real")})
    http.post("/api/apply-page", json={"token": code, "pks": [pk("ben-ortiz")]})
    r = http.post("/api/submit", json={"token": code}).get_json()
    assert r["status"] == "acknowledged"
    assert snapshot(store) == before
    sandbox = {c.pk for c in store.contacts(CLIENT, sandbox=True)}
    assert pk("finn-hale-real") in sandbox and pk("finn-hale") not in sandbox
    assert store.verdicts(CLIENT, preview=True)[pk("ben-ortiz")].suggestion == "do_not_contact"
    assert game.classifier.calls == 0


def test_reset_wipes_the_sandbox_and_preview_codes(world):
    game, store, http = world["game"], world["store"], world["http"]
    code, _ = game.send_link(CLIENT, "Jordan", preview=True)
    http.post("/api/page-time", json={"token": code, "page": 1, "seconds": 100})
    game.reset_preview(CLIENT)
    assert store.contacts(CLIENT, sandbox=True) == []
    assert store.verdicts(CLIENT, preview=True) == {}
    assert store.page_times(CLIENT, is_preview=True) == {}
    assert http.get(f"/api/queue?token={code}").status_code == 401
    assert len(store.contacts(CLIENT)) == 6


def test_preview_link_goes_to_the_operator_not_the_client(world):
    world["game"].send_link(CLIENT, "Jordan", preview=True)
    sent = world["game"].mailer.outbox[-1]
    assert sent["to"] != CLIENT and sent["subject"].startswith("[PREVIEW]")
