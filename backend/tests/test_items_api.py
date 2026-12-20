import hashlib
import io
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from tests.fixtures import images
from wardrobe_lab.config import Settings


def upload(client: TestClient, *files: tuple[str, bytes]) -> dict:
    res = client.post(
        "/api/items",
        files=[("files", (name, data, "application/octet-stream")) for name, data in files],
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_upload_stores_original_byte_for_byte(client: TestClient, settings: Settings) -> None:
    data = images.jpeg_bytes(images.quadrants(2000, 1500), orientation=6, gps=True)
    body = upload(client, ("coat.jpg", data))
    assert len(body["created"]) == 1
    item = body["created"][0]
    prov = item["provenance"]
    assert prov["sha256"] == hashlib.sha256(data).hexdigest()
    assert (prov["source_width"], prov["source_height"]) == (1500, 2000)
    assert (prov["working_width"], prov["working_height"]) == (768, 1024)
    assert prov["exif_orientation"] == 6
    stored = settings.data_dir / "items" / str(item["id"]) / "original.jpg"
    assert stored.read_bytes() == data


def test_served_images_have_no_location_data(client: TestClient) -> None:
    data = images.jpeg_bytes(images.quadrants(), gps=True)
    assert Image.open(io.BytesIO(data)).getexif().get_ifd(images.GPS_IFD)  # fixture has GPS
    item = upload(client, ("gps.jpg", data))["created"][0]
    for kind in ("working", "thumb"):
        res = client.get(item["files"][kind])
        assert res.status_code == 200
        img = Image.open(io.BytesIO(res.content))
        assert len(img.getexif()) == 0
        assert not img.getexif().get_ifd(images.GPS_IFD)


def test_original_is_never_served(client: TestClient) -> None:
    item = upload(client, ("a.jpg", images.jpeg_bytes(images.quadrants())))["created"][0]
    assert client.get(f"/api/items/{item['id']}/files/original").status_code == 422


def test_duplicates_are_detected_by_content(client: TestClient) -> None:
    data = images.jpeg_bytes(images.quadrants())
    first = upload(client, ("one.jpg", data))["created"][0]
    body = upload(client, ("renamed.jpg", data), ("again.jpg", data))
    assert body["created"] == []
    assert [d["existing_id"] for d in body["duplicates"]] == [first["id"], first["id"]]
    assert len(client.get("/api/items").json()) == 1


def test_mixed_batch_reports_each_file(client: TestClient) -> None:
    body = upload(
        client,
        ("good.jpg", images.jpeg_bytes(images.quadrants())),
        ("notes.txt", b"hello"),
        ("anim.gif", images.gif_bytes()),
        ("empty.jpg", b""),
    )
    assert [c["provenance"]["original_filename"] for c in body["created"]] == ["good.jpg"]
    reasons = {r["filename"]: r["reason"] for r in body["rejected"]}
    assert reasons["notes.txt"] == "not an image file"
    assert "GIF" in reasons["anim.gif"]
    assert reasons["empty.jpg"] == "file is empty"


def test_oversized_upload_is_rejected(tmp_path: Path) -> None:
    from wardrobe_lab.main import create_app

    small = Settings(data_dir=tmp_path / "d", max_upload_bytes=1000)
    with TestClient(create_app(small)) as c:
        body = upload(c, ("big.jpg", images.jpeg_bytes(images.quadrants())))
    assert body["rejected"][0]["reason"].startswith("larger than")


def test_client_path_in_filename_is_dropped(client: TestClient) -> None:
    item = upload(client, ("../../etc/coat.jpg", images.jpeg_bytes(images.quadrants())))["created"][
        0
    ]
    assert item["provenance"]["original_filename"] == "coat.jpg"


def test_catalogue_numbers_are_never_reused(client: TestClient) -> None:
    a = upload(client, ("a.jpg", images.jpeg_bytes(images.quadrants(), quality=90)))["created"][0]
    b = upload(client, ("b.jpg", images.jpeg_bytes(images.quadrants(), quality=80)))["created"][0]
    assert client.delete(f"/api/items/{b['id']}").status_code == 204
    c = upload(client, ("c.jpg", images.jpeg_bytes(images.quadrants(), quality=70)))["created"][0]
    assert [a["catalogue_number"], c["catalogue_number"]] == [1, 3]


def test_new_items_have_an_empty_record(client: TestClient) -> None:
    item = upload(client, ("a.jpg", images.jpeg_bytes(images.quadrants())))["created"][0]
    rec = item["record"]
    assert rec["kind"] == "recorded"
    assert all(rec[k] is None for k in ("name", "type", "category", "print_family", "price"))


def test_patch_updates_only_sent_fields(client: TestClient) -> None:
    item = upload(client, ("a.jpg", images.jpeg_bytes(images.quadrants())))["created"][0]
    url = f"/api/items/{item['id']}"
    res = client.patch(
        url,
        json={
            "name": "  Leopard coat ",
            "type": "garment",
            "category": "Coat",
            "print_family": "leopard",
            "acquired_on": "2024-03-02",
            "price": "189.50",
            "times_worn": 12,
        },
    )
    assert res.status_code == 200, res.text
    rec = res.json()["record"]
    assert rec["name"] == "Leopard coat"
    assert rec["category"] == "coat"
    assert rec["price"] == "189.50"
    res = client.patch(url, json={"notes": "Vintage"})
    rec = res.json()["record"]
    assert rec["name"] == "Leopard coat" and rec["notes"] == "Vintage"
    res = client.patch(url, json={"brand": "", "name": None})
    rec = res.json()["record"]
    assert rec["brand"] is None and rec["name"] is None


def test_patch_validation(client: TestClient) -> None:
    item = upload(client, ("a.jpg", images.jpeg_bytes(images.quadrants())))["created"][0]
    url = f"/api/items/{item['id']}"
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    for bad in (
        {"print_family": "polka dot"},
        {"type": "hat"},
        {"times_worn": -1},
        {"price": "-5"},
        {"acquired_on": tomorrow},
        {"sha256": "x"},
    ):
        assert client.patch(url, json=bad).status_code == 422, bad


def test_filters_and_search(client: TestClient) -> None:
    ids = []
    for q in (90, 80, 70):
        ids.append(
            upload(client, (f"{q}.jpg", images.jpeg_bytes(images.quadrants(), quality=q)))[
                "created"
            ][0]["id"]
        )
    client.patch(
        f"/api/items/{ids[0]}",
        json={
            "type": "garment",
            "category": "coat",
            "print_family": "leopard",
            "name": "Long coat",
        },
    )
    client.patch(
        f"/api/items/{ids[1]}", json={"type": "shoe", "category": "boots", "print_family": "zebra"}
    )
    client.patch(
        f"/api/items/{ids[2]}",
        json={
            "type": "garment",
            "category": "scarf",
            "print_family": "leopard",
            "brand": "Coatsworth",
        },
    )

    def got(**params: str) -> list[int]:
        return [i["id"] for i in client.get("/api/items", params=params).json()]

    assert got() == ids
    assert got(type="garment") == [ids[0], ids[2]]
    assert got(print_family="zebra") == [ids[1]]
    assert got(category="COAT") == [ids[0]]
    assert got(q="coat") == [ids[0], ids[2]]
    assert got(type="garment", print_family="leopard", category="scarf") == [ids[2]]


def test_delete_removes_files_and_record(client: TestClient, settings: Settings) -> None:
    item = upload(client, ("a.jpg", images.jpeg_bytes(images.quadrants())))["created"][0]
    item_dir = settings.data_dir / "items" / str(item["id"])
    assert sorted(p.name for p in item_dir.iterdir()) == [
        "original.jpg",
        "thumb.jpg",
        "working.png",
    ]
    assert client.delete(f"/api/items/{item['id']}").status_code == 204
    assert not item_dir.exists()
    assert client.get(f"/api/items/{item['id']}").status_code == 404
    assert client.delete(f"/api/items/{item['id']}").status_code == 404


def test_vocabulary(client: TestClient) -> None:
    v = client.get("/api/vocabulary").json()
    assert v["types"] == ["garment", "accessory", "shoe", "bag"]
    assert "leopard" in v["print_families"] and "none" in v["print_families"]
    assert "coat" in v["category_suggestions"]["garment"]
