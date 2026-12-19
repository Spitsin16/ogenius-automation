import io

from fastapi.testclient import TestClient
from PIL import Image


def test_uploaded_cover_is_served_as_public_jpeg(monkeypatch, tmp_path):
    monkeypatch.setenv("POSTGRES_PASSWORD", "test")
    from app.api import assets
    from app.core.settings import Settings
    from app.main import app

    settings = Settings(
        public_asset_base_url="https://example.com/automation",
        asset_directory=str(tmp_path),
    )
    monkeypatch.setattr(assets, "get_settings", lambda: settings)
    source = io.BytesIO()
    Image.new("RGBA", (2000, 1000), (0, 0, 0, 0)).save(source, format="PNG")
    with TestClient(app) as client:
        upload = client.post(
            "/api/automation/assets",
            content=source.getvalue(),
            headers={"Content-Type": "image/png"},
        )
        assert upload.status_code == 201
        url = upload.json()["url"]
        assert url.startswith("https://example.com/automation/assets/") and url.endswith(".jpg")
        image = client.get("/assets/" + url.rsplit("/", 1)[1])
        assert image.status_code == 200
        assert image.headers["content-type"] == "image/jpeg"
        with Image.open(io.BytesIO(image.content)) as normalized:
            assert normalized.size == (1600, 800)
            assert normalized.getpixel((0, 0)) == (255, 255, 255)
