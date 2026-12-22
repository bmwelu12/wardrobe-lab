import io

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from tests.fixtures import scenes as S
from tests.test_masks_api import png, upload_scene


def colour(client: TestClient, item_id: int) -> dict:
    res = client.get(f"/api/items/{item_id}/colour")
    assert res.status_code == 200, res.text
    return res.json()


def test_upload_isolates_then_measures_colour(client: TestClient) -> None:
    created = upload_scene(client, S.scenes()[0])  # leopard coat
    assert created["analysis"]["colour"]["state"] == "waiting"
    item = client.get(f"/api/items/{created['id']}").json()  # background tasks have run
    summary = item["analysis"]["colour"]
    assert summary["state"] == "ok" and summary["kind"] == "measured"
    assert summary["k"] == 3
    assert summary["palette"][0]["hex"] == "#C49A6C"
    assert abs(sum(p["share"] for p in summary["palette"]) - 1) < 1e-9

    result = colour(client, created["id"])
    assert result["kind"] == "measured" and result["status"] == "ok"
    prov = result["provenance"]
    assert prov["analyzer"] == "colour.kmeans_lab" and prov["version"] == "1.1.0"
    assert prov["mask_version"] == 1 and prov["params"]["seed"] == 42 and prov["overrides"] is None
    values = result["values"]
    assert values["k_method"] == "silhouette" and len(values["clusters"]) == 3
    assert values["clusters"][0]["role"] == "ground"
    labels = Image.open(io.BytesIO(client.get(result["files"]["labels"]).content))
    assert max(labels.size) == 160 and labels.mode == "L"
    assert set(np.unique(np.asarray(labels))) == {0, 1, 2, 255}


def test_owner_k_is_kept_through_mask_changes_until_reset(client: TestClient) -> None:
    created = upload_scene(client, S.scenes()[0])
    item_id = created["id"]
    auto = colour(client, item_id)

    res = client.post(f"/api/items/{item_id}/colour", json={"k": 2})
    assert res.status_code == 200, res.text
    owner = res.json()
    assert owner["values"]["k_method"] == "owner" and owner["values"]["k"] == 2
    assert owner["provenance"]["overrides"] == {"k": 2}

    # A new mask version triggers re-analysis, which keeps the owner's k.
    client.post(f"/api/items/{item_id}/masks/auto")
    after = colour(client, item_id)
    assert after["provenance"]["mask_version"] == 2
    assert after["values"]["k"] == 2 and after["provenance"]["overrides"] == {"k": 2}

    reset = client.post(f"/api/items/{item_id}/colour", json={"k": None}).json()
    assert reset["values"]["k_method"] == "silhouette" and reset["provenance"]["overrides"] is None
    assert reset["values"]["clusters"] == auto["values"]["clusters"]  # same pixels, same answer


def test_unchanged_input_reuses_the_stored_result(client: TestClient) -> None:
    created = upload_scene(client, S.scenes()[4])
    first = colour(client, created["id"])
    again = client.post(f"/api/items/{created['id']}/colour", json={}).json()
    assert again["id"] == first["id"]
    # Switching back to an earlier mask reuses that mask's result too.
    client.post(f"/api/items/{created['id']}/masks/auto")
    client.put(f"/api/items/{created['id']}/masks/current", json={"version": 1})
    assert colour(client, created["id"])["id"] == first["id"]


def test_no_usable_mask_means_no_colour(client: TestClient) -> None:
    flat = np.full((S.H, S.W, 3), 128, np.uint8)
    res = client.post("/api/items", files=[("files", ("flat.png", png(flat), "image/png"))])
    item_id = res.json()["created"][0]["id"]
    item = client.get(f"/api/items/{item_id}").json()
    assert item["isolation"]["state"] == "failed"
    assert item["analysis"]["colour"] == {
        "kind": "measured",
        "state": "waiting",
        "result_id": None,
        "k": None,
        "palette": None,
        "failure_reason": None,
    }
    assert client.get(f"/api/items/{item_id}/colour").status_code == 404
    res = client.post(f"/api/items/{item_id}/colour", json={})
    assert res.status_code == 422 and "usable mask" in res.json()["detail"]


def test_bad_k_is_rejected(client: TestClient) -> None:
    created = upload_scene(client, S.scenes()[4])
    assert client.post(f"/api/items/{created['id']}/colour", json={"k": 0}).status_code == 422
    assert client.post(f"/api/items/{created['id']}/colour", json={"n": 3}).status_code == 422


def test_result_files_are_scoped_to_their_item(client: TestClient) -> None:
    a = upload_scene(client, S.scenes()[4], "a.png")
    b = upload_scene(client, S.scenes()[1], "b.png")
    rid = colour(client, a["id"])["id"]
    assert client.get(f"/api/items/{b['id']}/results/{rid}/files/labels").status_code == 404
    assert client.get(f"/api/items/{a['id']}/results/{rid}/files/nope").status_code == 404


def test_methods_lists_every_method_with_run_counts(client: TestClient) -> None:
    upload_scene(client, S.scenes()[4])
    methods = {m["name"]: m for m in client.get("/api/methods").json()}
    assert list(methods) == [
        "normalise",
        "colour.correction",
        "segmentation.grabcut",
        "segmentation.interactive",
        "colour.kmeans_lab",
        "print.structure",
        "texture.glcm_fft",
        "similarity",
        "experiment.e001",
        "styling.rules",
    ]
    assert methods["segmentation.grabcut"]["runs"] == 1
    assert methods["segmentation.interactive"]["runs"] == 0  # hand edits counted apart
    assert methods["similarity"]["stage"] == "collection" and methods["similarity"]["runs"] == 0
    assert methods["experiment.e001"]["stage"] == "experiment"
    corr = methods["colour.correction"]
    assert corr["stage"] == "preparation" and corr["runs"] == 0
    client.get("/api/experiments/e001/findings")
    after = {m["name"]: m for m in client.get("/api/methods").json()}
    assert after["experiment.e001"]["runs"] == 1 and after["similarity"]["runs"] == 0
    assert methods["styling.rules"]["stage"] == "styling" and methods["styling.rules"]["runs"] == 0
    client.get("/api/outfits")
    after = {m["name"]: m for m in client.get("/api/methods").json()}
    assert after["styling.rules"]["runs"] == 1
    assert methods["print.structure"]["runs"] == 1
    assert methods["texture.glcm_fft"]["runs"] == 1
    assert methods["normalise"]["runs"] == 1
    assert methods["segmentation.grabcut"]["runs"] == 1
    assert methods["colour.kmeans_lab"]["runs"] == 1
    assert methods["colour.kmeans_lab"]["params"]["merge_delta_e00"] == 3.0
    assert methods["colour.kmeans_lab"]["limitations"]
    assert methods["normalise"]["params"]["long_side"] == 1024


def test_pending_analysis_catches_up(client: TestClient) -> None:
    created = upload_scene(client, S.scenes()[4])
    assert client.post("/api/analysis/pending").json() == {"queued": 0}
    assert client.get(f"/api/items/{created['id']}").json()["analysis"]["colour"]["state"] == "ok"


def test_deleting_an_item_removes_its_results(client: TestClient, settings) -> None:
    created = upload_scene(client, S.scenes()[4])
    colour(client, created["id"])
    assert client.delete(f"/api/items/{created['id']}").status_code == 204
    assert not (settings.data_dir / "items" / str(created["id"])).exists()
