"""Runtime settings, kept out of source data and browser state."""
import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]

@dataclass(frozen=True)
class Settings:
    map_profile: str = field(default_factory=lambda: os.getenv("GEOLENS_MAP_PROFILE", "official"))
    storage: Path = field(default_factory=lambda: Path(os.getenv("GEOLENS_STORAGE", str(PROJECT_ROOT / "storage"))).resolve())
    sessions_ttl_seconds: int = field(default_factory=lambda: int(os.getenv("GEOLENS_SESSION_TTL_SECONDS", "86400")))
    question_count: int = field(default_factory=lambda: int(os.getenv("GEOLENS_QUESTION_COUNT", "5")))
    distance_decay_km: float = field(default_factory=lambda: float(os.getenv("GEOLENS_DISTANCE_DECAY_KM", "2000")))
    rate_limit: int = field(default_factory=lambda: int(os.getenv("GEOLENS_RATE_LIMIT", "300")))
    v3_bundle_dir: Path = field(default_factory=lambda: Path(os.getenv("GEOLENS_V3_BUNDLE_DIR", str(PROJECT_ROOT / "datasets" / "v3"))).resolve())
    cors_origins: tuple[str, ...] = field(default_factory=lambda: tuple(s.strip() for s in os.getenv("GEOLENS_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if s.strip()))

    @property
    def db_path(self) -> Path:
        return self.storage / "geolens.sqlite3"

    @property
    def questions_dir(self) -> Path:
        return self.storage / "protected" / "questions"

    @property
    def official_overlay_dir(self) -> Path:
        return Path(os.getenv("GEOLENS_OFFICIAL_OVERLAY_DIR", str(self.maps_dir / "official_overlay"))).resolve()

    @property
    def official_practice_dir(self) -> Path:
        return Path(os.getenv("GEOLENS_OFFICIAL_PRACTICE_DIR", str(self.maps_dir / "official_practice"))).resolve()

    @property
    def maps_dir(self) -> Path:
        return self.storage / "maps"
