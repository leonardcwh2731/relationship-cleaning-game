from conftest import CLIENT, OTHER, url


def pk(slug, client=CLIENT):
    return f"{url(slug)}_{client}"


def post(http, path, token, **body):
    r = http.post(path, json={"token": token, **body})
    return r.status_code, r.get_json()


def test_every_route_needs_a_valid_code(world):
    assert world["http"].get("/api/queue?token=123456").status_code == 401
    assert post(world["http"], "/api/verdict", "nope", pk=pk("ana-lee"))[0] == 401


def test_queue_is_scoped_to_the_client_and_prefilled(world, token):
    q = world["http"].get(f"/api/queue?token={token}").get_json()
    rows = {r["pk"]: r for r in q["contacts"]}
    assert pk("gia-ross", OTHER) not in rows
    assert rows[pk("ana-lee")]["relationship_type"] == "client"     # seeded AI verdict
    assert rows[pk("eli-park")]["suggestion"] == "do_not_contact"
    assert q["contacts"][0]["pk"] == pk("ana-lee") and q["page1_size"] == 2


def test_cannot_touch_another_clients_contact(world, token):
    code, _ = post(world["http"], "/api/verdict", token, pk=pk("gia-ross", OTHER),
                   relationship_type="prospect")
    assert code == 403


def test_suggestions_are_mutually_exclusive(world, token):
    post(world["http"], "/api/verdict", token, pk=pk("ben-ortiz"), suggestion="important")
    _, body = post(world["http"], "/api/verdict", token, pk=pk("ben-ortiz"),
                   suggestion="do_not_contact")
    v = world["store"].verdicts(CLIENT)[pk("ben-ortiz")]
    assert body["tier"] == "E" and v.suggestion == "do_not_contact" and not v.wrong_linkedin_blank
    assert v.reviewed_at and v.seeded_at


def test_verdicts_stay_out_of_the_contact_table_until_apply(world, token):
    post(world["http"], "/api/verdict", token, pk=pk("ben-ortiz"), relationship_type="client")
    assert world["store"].get_contact(CLIENT, pk("ben-ortiz")).tier == "B"
    code, _ = post(world["http"], "/api/apply-page", token, pks=[pk("ben-ortiz")])
    c = world["store"].get_contact(CLIENT, pk("ben-ortiz"))
    assert code == 202 and c.relationship_type == "client" and c.tier == "A"


def test_light_apply_has_no_llm_no_rank_and_keeps_unreachable_as_d(world, token):
    post(world["http"], "/api/verdict", token, pk=pk("dev-shah"), relationship_type="prospect")
    post(world["http"], "/api/verdict", token, pk=pk("finn-hale"), suggestion="wrong_linkedin")
    post(world["http"], "/api/apply-page", token, pks=[pk("dev-shah"), pk("finn-hale")])
    dev = world["store"].get_contact(CLIENT, pk("dev-shah"))
    finn = world["store"].get_contact(CLIENT, pk("finn-hale"))
    assert (dev.tier, dev.intended_tier, dev.rank) == ("D", "B", None)
    assert finn.tier == "C" and not finn.do_not_contact          # resolved only on Submit
    assert world["game"].classifier.calls == 0


def test_wrong_linkedin_candidates_exclude_own_profile_and_colleagues(world, token):
    _, body = post(world["http"], "/api/wrong-linkedin", token, pk=pk("finn-hale"))
    urls = [c["linkedin_url"] for c in body["candidates"]]
    assert len(urls) == 3 and url("finn-hale") not in urls
    assert url("pat-jones-colleague") not in urls
    assert world["search"].queries == ["finn.hale@acme.example.com LinkedIn"]


def test_swap_replaces_the_row_with_a_fresh_card(world, token):
    post(world["http"], "/api/verdict", token, pk=pk("finn-hale"), suggestion="wrong_linkedin")
    code, body = post(world["http"], "/api/swap", token, pk=pk("finn-hale"),
                      new_linkedin_url="https://linkedin.com/in/Finn-Hale-Real/")
    new = body["contact"]
    assert code == 200 and new["pk"] == pk("finn-hale-real")
    assert new["role"] == "Head of Brand · Northwind" and new["relationship_type"] == ""
    assert new["last_email"] == "finn.hale@acme.example.com"        # inbox history carried
    assert world["store"].get_contact(CLIENT, pk("finn-hale")) is None
    assert pk("finn-hale") not in world["store"].verdicts(CLIENT)


def test_swap_to_a_profile_already_on_the_roster_is_refused(world, token):
    code, _ = post(world["http"], "/api/swap", token, pk=pk("finn-hale"),
                   new_linkedin_url=url("ben-ortiz"))
    assert code == 409


def test_editing_an_applied_row_reopens_it(world, token):
    post(world["http"], "/api/apply-page", token, pks=[pk("ben-ortiz")])
    assert world["store"].verdicts(CLIENT)[pk("ben-ortiz")].applied_at
    post(world["http"], "/api/verdict", token, pk=pk("ben-ortiz"), suggestion="important")
    assert world["store"].verdicts(CLIENT)[pk("ben-ortiz")].applied_at == ""


def _submit_and_wait(world):
    status, thread = world["game"].submit(CLIENT, preview=False)
    thread.join(5)
    return status


def test_submit_resolves_wrong_linkedin_ranks_once_and_classifies_connectors(world, token):
    post(world["http"], "/api/verdict", token, pk=pk("finn-hale"), suggestion="wrong_linkedin")
    post(world["http"], "/api/verdict", token, pk=pk("ben-ortiz"), suggestion="important")
    assert _submit_and_wait(world) == "running"
    cs = {c.pk: c for c in world["store"].contacts(CLIENT)}
    assert cs[pk("finn-hale")].tier == "E" and cs[pk("finn-hale")].do_not_contact
    assert sorted(c.rank for c in cs.values() if c.rank) == [1, 2, 3]
    assert cs[pk("ana-lee")].rank == 1 and cs[pk("ben-ortiz")].important
    assert cs[pk("cara-diaz")].sub_relationship_type == "freelancer"
    assert world["game"].classifier.calls == 3                       # connectors only
    assert world["store"].get_contact(OTHER, pk("gia-ross", OTHER)).rank is None
    sub = world["store"].submission(CLIENT)
    assert sub["status"] == "done"


def test_second_submit_while_running_is_refused(world, token):
    lock = world["game"]._lock_for(CLIENT)
    lock.acquire()
    try:
        assert world["game"].submit(CLIENT, preview=False) == ("already_running", None)
    finally:
        lock.release()


def test_page_time_is_recorded(world, token):
    post(world["http"], "/api/page-time", token, page=2, seconds=231.5)
    assert world["store"].page_times(CLIENT) == {2: 231.5}


def test_operator_routes_need_the_secret(world):
    http = world["http"]
    assert http.post("/operator/send-link", json={}).status_code == 403
    r = http.post("/operator/send-link", headers={"X-Operator-Secret": "test-operator"},
                  json={"client_email": CLIENT, "client_name": "Jordan", "preview": False})
    assert r.status_code == 200 and "/game?token=" in r.get_json()["link"]
